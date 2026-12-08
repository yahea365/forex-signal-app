"""Elia Trade V4: fourth reversal engine + deterministic predictive ensemble.
Research module only. No broker execution and no calibrated win probabilities.
"""
from __future__ import annotations
from dataclasses import asdict
from math import isfinite
from typing import Optional
from elia_ai_engine_v3 import MarketSnapshot, Bar, Signal, _quality, _valid_bars, _atr, _rsi, _pip, _trend, scalp, swing, multi_day, analyst_overlay

def reversal(s: MarketSnapshot) -> Optional[Signal]:
    """Engine 4: local liquidity sweep/reclaim + momentum exhaustion + HTF context."""
    ok, _ = _quality(s)
    if not ok or not _valid_bars(s.m15) or not _valid_bars(s.h1):
        return None
    bars=s.m15
    last, prev=bars[-1], bars[-2]
    atr=_atr(bars)
    if not isfinite(atr) or atr <= 0:
        return None
    rsi=_rsi(bars)
    window=bars[-9:-1]
    lo=min(x.low for x in window); hi=max(x.high for x in window)
    # Require a sweep beyond a recent extreme, close back inside, and a directional body.
    buy_sweep=last.low < lo and last.close > lo and last.close > last.open
    sell_sweep=last.high > hi and last.close < hi and last.close < last.open
    # A reversal must show a meaningful rejection wick relative to candle range.
    rng=max(last.high-last.low, _pip(s.symbol))
    lower_wick=min(last.open,last.close)-last.low
    upper_wick=last.high-max(last.open,last.close)
    buy_reject=lower_wick/rng >= 0.35 and rsi <= 42
    sell_reject=upper_wick/rng >= 0.35 and rsi >= 58
    buy=buy_sweep and buy_reject
    sell=sell_sweep and sell_reject
    if buy == sell:
        return None
    direction="BUY" if buy else "SELL"
    entry=s.ask if buy else s.bid
    sl_dist=max(1.35*atr, _pip(s.symbol)*7)
    tp_dist=max(1.5*atr, _pip(s.symbol)*8)
    sl=entry-sl_dist if buy else entry+sl_dist
    tp=entry+tp_dist if buy else entry-tp_dist
    context=_trend(s.h1)
    aligned=(context==1 if buy else context==-1) if context else None
    return Signal(s.symbol,"REVERSAL",direction,entry,sl,[tp],240,3.0,
      "ستاپ برگشت؛ احتمال برد کالیبره نشده",aligned,
      ["موتور چهارم: sweep/reclaim در M15",f"RSI M15={rsi:.1f}",
       "رد قیمت با سایه کندل تأیید شد"],
      "بازگشت قیمت و بسته‌شدن آن بیرون محدوده sweep یا لمس SL",
      "در صورت شکست پایدار سوی مخالف، سناریوی ادامه روند فعال می‌شود",
      max(0.0,(s.ask-s.bid)/_pip(s.symbol)))

def _predictive_brain(results: list[dict]) -> dict:
    """Explain agreement/disagreement; scores are votes, never probabilities."""
    votes=[]
    for item in results:
        for sig in item["signals"]:
            votes.append((sig["engine"],sig["direction"],float(sig["score"])))
    if not votes:
        return {"state":"WAIT","direction":"WAIT","agreement":0,
                "score":0,"label":"داده/ستاپ کافی نیست؛ پیش‌بینی صادر نشد",
                "probability":None,"reasons":["هیچ موتور مستقلی ستاپ معتبر نداد."]}
    totals={d:sum(score for _,side,score in votes if side==d) for d in ("BUY","SELL")}
    direction=max(totals,key=totals.get)
    opposite="SELL" if direction=="BUY" else "BUY"
    chosen=[x for x in votes if x[1]==direction]
    agreement=len(chosen)/len(votes)
    margin=totals[direction]-totals[opposite]
    state="CONSENSUS" if len(chosen)>=2 and agreement>=0.66 and margin>=1.5 else "MIXED"
    return {"state":state,"direction":direction if state=="CONSENSUS" else "WAIT",
            "agreement":round(agreement,3),"score":round(margin,2),
            "label":"هم‌جهتی چند موتور؛ نه احتمال برد" if state=="CONSENSUS" else "اختلاف موتورها؛ انتظار برای تأیید",
            "probability":None,
            "reasons":[f"{engine}: {side} ({score:g})" for engine,side,score in votes]}

def analyze_v4(s: MarketSnapshot, analyst=None) -> dict:
    """Run four independent engines and a transparent consensus layer."""
    outputs=[]
    for engine,fn in (("SCALP",scalp),("SWING",swing),("MULTI_DAY",multi_day),("REVERSAL",reversal)):
        sig=fn(s)
        outputs.append({"engine":engine,"signals":[asdict(sig)] if sig else []})
    ok,blocked=_quality(s)
    brain=_predictive_brain(outputs) if ok else {
      "state":"BLOCKED","direction":"WAIT","agreement":0,"score":0,
      "label":"داده نامعتبر؛ مغز پیش‌بینی مسدود شد","probability":None,"reasons":blocked}
    return {"symbol":s.symbol,"engines":outputs,"predictive_brain":brain,
      "analyst_forecast":analyst_overlay(s,analyst),"execution_enabled":False,
      "probabilities_calibrated":False,
      "warning":"این موتور پژوهشی است؛ بدون feed زنده، ثبت نتایج و آزمون walk-forward سیگنال عملیاتی محسوب نمی‌شود."}
