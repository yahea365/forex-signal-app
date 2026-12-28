"""Evidence-bound rule-based trading signal generation from real validated provider candles.

Signals are executable trade plans, not claimed probabilities or validated profitability.
Provider absence/staleness, inadequate bars, invalid costs or weak setup => NO_SIGNAL.
Broker automation remains a separate demo-only integration.
"""
from __future__ import annotations

import hmac
import json
import math
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query

from app.data.provider_client import fetch_provider_snapshot
from app.data.snapshot_registry import SnapshotRegistry
from app.data.contracts import MarketSnapshot
from app.data.biquote_live import fetch_biquote_live_quotes, BiQuoteUnavailable
from app.research.family_contract import FAMILY_TIMEFRAMES
from app.research.chief_decision_registry import ChiefDecisionRegistry
from app.research.family_market_engines import run_family_engine, ENGINE_VERSIONS
from app.data.biquote_context import fetch_biquote_economic_calendar
from app.data.market_calendar_provider import fetch_market_calendar_evidence
from app.research.market_calendar_gate import evaluate_market_calendar_gate

def get_market_calendar_evidence(
    symbol: str, family: str, live_quote: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    return fetch_market_calendar_evidence(symbol, family, live_quote)

router = APIRouter(prefix="/api/signals", tags=["verified-data trading signal plans"])
BASE = Path(__file__).resolve().parents[2]
DB = BASE / "data" / "active_signal_ledger.sqlite3"
FAMILY_TF = FAMILY_TIMEFRAMES
DEFAULT_SYMBOLS = ["EURUSD", "GBPUSD", "USDJPY"]
LIVE_EXECUTION_SYMBOLS = frozenset(DEFAULT_SYMBOLS)
MIN_BARS = 120


@router.get("/family-engines")
def family_engine_status(authorization: str | None = Header(default=None)):
    _auth(authorization)
    minimum_bars={"SCALP":40,"SWING":60,"MULTI_DAY":120,"FUTURE_TURNING_POINT":120}
    methods={
        "SCALP":"Five-bar momentum plus 12-candle upper/lower wick-pressure and range-compression diagnostics; OHLC proxy only.",
        "SWING":"10/30/50-bar trend alignment, higher-high/higher-low or lower-high/lower-low structure, and ATR pullback distance.",
        "MULTI_DAY":"60-bar drift, path efficiency and 20-bar versus 60-bar realized-volatility regime; macro confirmation remains missing.",
        "FUTURE_TURNING_POINT":"Confirmed local pivot and reversal candidate detection; no calibrated turning probability or win-rate claim.",
    }
    missing={
        "SCALP":["tick direction","order-book depth","trade volume"],
        "SWING":["true traded volume","broker-specific transaction costs"],
        "MULTI_DAY":["central-bank rates","macro surprises","DXY/cross-asset confirmation","carry and swap"],
        "FUTURE_TURNING_POINT":["true order flow","macro catalyst confirmation","forward validation"],
    }
    return {
        "status":"CONFIGURED_NOT_FORWARD_VALIDATED",
        "decision_flow":"FAMILY_ENGINE_CANDIDATE_GATE -> FAMILY_MANAGER_REVIEW -> CHIEF_APPROVAL -> PAPER_TRADING",
        "broker_execution":"NOT_CONFIGURED",
        "items":[{
            "family":family,"primary_timeframe":FAMILY_TF[family],
            "engine_version":ENGINE_VERSIONS[family],
            "minimum_closed_candles":minimum_bars[family],
            "method":methods[family],"missing_evidence":missing[family],
            "status":"CONFIGURED_RESEARCH_ENGINE_NOT_FORWARD_VALIDATED",
            "standalone_publication_authority":False,
            "chief_approval_required":True,
            "paper_trading_only":True,
        } for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")],
    }


@router.get("/market-calendar/{symbol}")
def market_calendar_status(
    symbol: str,
    family: str = Query(default="SCALP"),
    authorization: str | None = Header(default=None),
):
    """Expose source-backed holiday/session evidence to the IMI calendar UI."""
    _auth(authorization)
    pair = str(symbol or "").strip().upper()
    horizon = str(family or "").strip().upper()
    if horizon not in FAMILY_TF:
        raise HTTPException(status_code=400, detail="unsupported signal family")
    evidence = get_market_calendar_evidence(pair, horizon, None)
    if evidence is None:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "MARKET_CALENDAR_UNVERIFIED",
                "signal_publication": "BLOCKED",
                "reason": "one or more required holiday or exchange-calendar sources are unavailable or incomplete",
            },
        )
    return {
        "symbol": pair,
        "family": horizon,
        "calendar_status": "AVAILABLE",
        "signal_publication_status": "NOT_EVALUATED_CALENDAR_ONLY",
        "calendar_version": evidence["calendar_version"],
        "retrieved_at": evidence["retrieved_at"],
        "valid_until": evidence["valid_until"],
        "timezone": evidence["timezone"],
        "sources": evidence["sources"],
        "source_timezones": evidence["source_timezones"],
        "covered_currencies": evidence["covered_currencies"],
        "covered_countries": evidence["covered_countries"],
        "pair_status": evidence["pair_status"][pair],
        "session_context": evidence["session_context"],
        "spread_status": "NOT_EVALUATED_NO_LIVE_QUOTE",
    }


def _expected_no_signal_reason(exc: Exception) -> str | None:
    """Map explicit execution-safety rejections to NO_SIGNAL, not provider failures."""
    detail = str(exc).strip().lower()
    if detail == "live spread is too large relative to the setup risk":
        return "SPREAD_TOO_LARGE_FOR_SETUP"
    if detail == "invalid live quote geometry":
        return "INVALID_LIVE_QUOTE_GEOMETRY"
    return None

def _expected_market_data_block_reason(exc: Exception) -> str | None:
    """Map explicitly stale/closed public-feed windows to a no-signal outcome."""
    detail = str(exc).strip().lower()
    if "no fresh live bid/ask quote" in detail:
        return "LIVE_QUOTE_NOT_FRESH"
    if "latest completed candle is stale" in detail or "latest completed candle" in detail and "future timestamp" in detail:
        return "MARKET_CLOSED_OR_CANDLES_STALE"
    if "eligible closed bars" in detail and "required" in detail:
        return "INSUFFICIENT_FRESH_CLOSED_BARS"
    return None



def _economic_calendar_context(symbol: str, payload: dict | None,
                               now: datetime | None = None) -> dict:
    if not payload:
        return {
            "status":"UNAVAILABLE_RISK_UNKNOWN","matched_events":[],
            "block_new_signal":False,
            "warning":"Economic calendar feed unavailable; Chief must review macro/news risk manually.",
        }
    current=(now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    currencies={symbol[:3].upper(),symbol[3:].upper()}
    matched=[]
    blocked=[]
    for event in payload.get("items",[]):
        if str(event.get("currency","")).upper() not in currencies:
            continue
        mode=str(event.get("time_mode") or event.get("timeMode") or "tentative").lower()
        stamp=event.get("timestamp") or event.get("time")
        try:
            event_time=datetime.fromisoformat(str(stamp).replace("Z","+00:00")).astimezone(timezone.utc)
        except (TypeError,ValueError):
            continue
        minutes=(event_time-current).total_seconds()/60.0
        event_item={
            "event_id":event.get("event_id") or event.get("eventId"),
            "title":event.get("name") or event.get("title"),
            "currency":event.get("currency"),
            "importance":str(event.get("importance","")).lower(),
            "timestamp":event_time.isoformat(),"time_mode":mode,
            "minutes_to_event":round(minutes,1),
            "actual":event.get("actual"),"forecast":event.get("forecast"),
            "previous":event.get("previous"),"source_url":event.get("source_url") or event.get("sourceUrl"),
        }
        if -15 <= minutes <= 1440:
            matched.append(event_item)
        if (event_item["importance"]=="high" and mode=="exact" and -15 <= minutes <= 30):
            blocked.append(event_item)
    return {
        "status":"AVAILABLE_PROVIDER_COVERAGE_NOT_INDEPENDENTLY_AUDITED",
        "provider_id":payload.get("provider_id","BIQUOTE_PUBLIC_ECONOMIC_CALENDAR"),
        "retrieved_at":payload.get("retrieved_at"),
        "feed_completeness":"NOT_INDEPENDENTLY_VERIFIED",
        "matched_events":matched,
        "high_impact_event_window":blocked,
        "block_new_signal":bool(blocked),
        "warning":None if matched else "No matching provider event returned; calendar coverage is not independently complete.",
    }


def _auth(value: str | None) -> None:
    expected = os.getenv("IMI_API_TOKEN", "").strip()
    supplied = (value or "").removeprefix("Bearer ").strip()
    if not expected or len(expected) < 32 or not supplied or not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=401, detail="Valid IMI API token required")


def _ema(values: list[float], period: int) -> float:
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result


def _atr(candles: list[dict], period: int = 14) -> float:
    trs = []
    for i in range(1, len(candles)):
        c, p = candles[i], candles[i - 1]
        trs.append(max(float(c["high"]) - float(c["low"]),
                      abs(float(c["high"]) - float(p["close"])),
                      abs(float(c["low"]) - float(p["close"]))))
    return sum(trs[-period:]) / period


def _rsi(closes: list[float], period: int = 14) -> float:
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(0.0, x) for x in changes[-period:]]
    losses = [max(0.0, -x) for x in changes[-period:]]
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def build_signal(snapshot: dict, family: str) -> dict:
    family = str(family).strip().upper()
    candles = snapshot.get("candles")
    if family not in FAMILY_TF:
        return {"status": "NO_SIGNAL", "reason": "UNSUPPORTED_FAMILY", "family": family}
    if snapshot.get("timeframe") != FAMILY_TF[family]:
        return {"status": "NO_SIGNAL", "reason": "FAMILY_TIMEFRAME_MISMATCH",
                "family": family, "required_timeframe": FAMILY_TF[family],
                "received_timeframe": snapshot.get("timeframe")}
    if not isinstance(candles, list) or len(candles) < MIN_BARS:
        return {"status": "NO_SIGNAL", "reason": "INSUFFICIENT_VALIDATED_CANDLES", "family": family}
    closes = [float(c["close"]) for c in candles]
    if any(not math.isfinite(x) or x <= 0 for x in closes):
        return {"status": "NO_SIGNAL", "reason": "INVALID_PRICE_SERIES", "family": family}
    last = candles[-1]
    entry = closes[-1]
    atr = _atr(candles)
    if not math.isfinite(atr) or atr <= 0:
        return {"status": "NO_SIGNAL", "reason": "ATR_UNAVAILABLE", "family": family}

    # Each family must pass its own dedicated horizon engine. OHLC-only proxies
    # are retained as evidence and are never described as true order flow.
    try:
        diagnostic_snapshot = MarketSnapshot(
            symbol=snapshot["symbol"], timeframe=snapshot["timeframe"],
            candles=tuple(candles), source=snapshot.get("source","UNKNOWN"),
            source_timestamp=snapshot.get("source_timestamp") or last.get("timestamp"),
            snapshot_id=snapshot.get("snapshot_id","UNREGISTERED-SNAPSHOT"),
            status="VALID",
        )
        family_evidence = run_family_engine(diagnostic_snapshot, family)
    except Exception as exc:
        return {"status":"NO_SIGNAL","reason":"FAMILY_ENGINE_VALIDATION_FAILED",
                "reason_detail":type(exc).__name__,"family":family,
                "snapshot_id":snapshot.get("snapshot_id")}

    if family == "FUTURE_TURNING_POINT":
        candidates=(family_evidence.get("turning_point_diagnostic") or {}).get("candidates") or []
        if not candidates:
            return {"status":"NO_SIGNAL","reason":"NO_CONFIRMED_TURNING_POINT",
                    "family":family,"snapshot_id":snapshot.get("snapshot_id"),
                    "family_engine_evidence":family_evidence}
        direction=candidates[0]["direction"]
        bullish=direction=="BUY"
        bearish=direction=="SELL"
        rsi=_rsi(closes)
        fast=_ema(closes[-100:],20)
        slow=_ema(closes[-100:],50)
        risk=atr*1.6
        turning_point_candidate=candidates[0]
    else:
        fast, slow = _ema(closes[-100:], 20), _ema(closes[-100:], 50)
        rsi = _rsi(closes)
        recent = candles[-21:-1]
        prior_high = max(float(x["high"]) for x in recent)
        prior_low = min(float(x["low"]) for x in recent)
        bullish = entry > fast > slow and 52 <= rsi <= 72 and entry > prior_high
        bearish = entry < fast < slow and 28 <= rsi <= 48 and entry < prior_low
        if bullish == bearish:
            return {"status":"NO_SIGNAL","reason":"SETUP_NOT_CONFIRMED_OR_CONFLICTING",
                    "family":family,"snapshot_id":snapshot.get("snapshot_id"),
                    "family_engine_evidence":family_evidence}
        direction="BUY" if bullish else "SELL"
        if family_evidence.get("diagnostic_bias") != direction:
            return {"status":"NO_SIGNAL","reason":"FAMILY_ENGINE_DISAGREEMENT",
                    "family":family,"directional_setup":direction,
                    "family_diagnostic_bias":family_evidence.get("diagnostic_bias"),
                    "snapshot_id":snapshot.get("snapshot_id"),
                    "family_engine_evidence":family_evidence}
        risk=atr*1.6
        turning_point_candidate=None

    sign=1.0 if bullish else -1.0
    sl=entry-sign*risk
    tps=[entry+sign*risk*r for r in (1.5,2.5,3.5)]
    if not math.isfinite(entry) or entry<=0 or not math.isfinite(sl) or sl<=0:
        return {"status":"NO_SIGNAL","reason":"PRICE_LEVEL_VALIDATION_FAILED","family":family}
    if (bullish and not sl < entry < tps[0] < tps[1] < tps[2]) or (bearish and not tps[2] < tps[1] < tps[0] < entry < sl):
        return {"status":"NO_SIGNAL", "reason": "PRICE_LEVEL_VALIDATION_FAILED", "family": family}
    engine_version=ENGINE_VERSIONS[family]
    return {
        "signal_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"imi-signal:{snapshot['symbol']}:{snapshot['timeframe']}:{family}:{direction}:{last['timestamp']}:{engine_version}")),
        "status": "ACTIVE_RULE_BASED_SIGNAL",
        "candidate_state": "PENDING_CHIEF_REVIEW",
        "chief_decision_required": True,
        "organization_output": "PENDING_CHIEF_APPROVAL",
        "signal_type": "REAL_MARKET_DATA_FAMILY_ENGINE_TRADE_PLAN_NOT_PERFORMANCE_VALIDATED",
        "family": family, "symbol": snapshot["symbol"], "timeframe": snapshot["timeframe"],
        "direction": direction, "entry": round(entry, 8), "stop_loss": round(sl, 8),
        "take_profits": [round(x, 8) for x in tps],
        "risk_distance": round(risk, 8), "atr14": round(atr, 8), "rsi14": round(rsi, 4),
        "ema20": round(fast, 8), "ema50": round(slow, 8),
        "market_timestamp": last["timestamp"], "created_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_id": snapshot["snapshot_id"], "snapshot_sha256": snapshot.get("checksum_sha256"),
        "source": snapshot.get("source"), "source_license_ref": snapshot.get("source_license_ref"),
        "provider_dataset_id": snapshot.get("provider_dataset_id"),
        "strategy_version": engine_version,
        "family_engine_evidence": family_evidence,
        "turning_point_candidate": turning_point_candidate,
        "score_semantics": "RULE_CONDITION_COUNT_NOT_PROBABILITY",
        "setup_checks": {
            "ema_trend": bool(family!="FUTURE_TURNING_POINT"),
            "rsi_filter": bool(family!="FUTURE_TURNING_POINT"),
            "20_bar_breakout": bool(family!="FUTURE_TURNING_POINT"),
            "family_specific_engine": True,
            "atr_risk_levels": True,
        },
        "validation_status": "NOT_YET_FORWARD_VALIDATED",
        "trading": "NOT_EXECUTED",
    }


def _init() -> None:
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS signals(
          signal_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, family TEXT NOT NULL,
          market_timestamp TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)""")
        con.commit()


def _save(signal: dict) -> None:
    _init()
    with sqlite3.connect(DB) as con:
        con.execute("INSERT OR IGNORE INTO signals VALUES(?,?,?,?,?,?)",
                    (signal["signal_id"], signal["symbol"], signal["family"],
                     signal["market_timestamp"], signal["created_at"],
                     json.dumps(signal, ensure_ascii=False, allow_nan=False)))
        con.commit()


@router.post("/generate")
def generate_signals(authorization: str | None = Header(default=None),
                     symbols: str = Query(default=",".join(DEFAULT_SYMBOLS), max_length=160)):
    _auth(authorization)
    requested = [x.strip().upper() for x in symbols.split(",") if x.strip()]
    if not requested or len(requested) > 20 or len(set(requested)) != len(requested) or any(
        x not in LIVE_EXECUTION_SYMBOLS for x in requested
    ):
        raise HTTPException(status_code=422, detail="Signal generation currently requires live BiQuote coverage: EURUSD, GBPUSD, USDJPY")
    items, failures = [], []
    try:
        calendar_payload=fetch_biquote_economic_calendar(limit=200,countries=None,importance="high")
        calendar_status="AVAILABLE"
    except Exception as exc:
        calendar_payload=None
        calendar_status=f"UNAVAILABLE:{type(exc).__name__}"
    registry = SnapshotRegistry(str(BASE / "data" / "snapshots.sqlite3"))
    for symbol in requested:
        try:
            live_data = fetch_biquote_live_quotes(symbols=(symbol,))
            live_quote = next((q for q in live_data.get("quotes", []) if q.get("symbol") == symbol), None)
            if not live_quote or live_quote.get("freshness") != "FRESH":
                raise BiQuoteUnavailable("no fresh live Bid/Ask quote; signal generation blocked")
        except Exception as exc:
            blocked_reason = _expected_market_data_block_reason(exc)
            for family, timeframe in FAMILY_TF.items():
                record = {
                    "status": "NO_SIGNAL", "symbol": symbol, "family": family,
                    "timeframe": timeframe,
                    "reason": blocked_reason or type(exc).__name__,
                }
                if blocked_reason:
                    record["reason_detail"] = "Live quote freshness unavailable; no candidate was produced."
                    items.append(record)
                else:
                    failures.append(record)
            continue
        calendar_context=_economic_calendar_context(symbol,calendar_payload)
        if calendar_context["block_new_signal"]:
            for family,timeframe in FAMILY_TF.items():
                items.append({
                    "status":"NO_SIGNAL","reason":"HIGH_IMPACT_EVENT_WINDOW",
                    "symbol":symbol,"family":family,"timeframe":timeframe,
                    "economic_calendar_context":calendar_context,
                })
            continue
        for family, timeframe in FAMILY_TF.items():
            verified = None
            try:
                payload = fetch_provider_snapshot(symbol, timeframe)
                stored = registry.save(payload)
                verified = registry.get(payload["snapshot_id"])
                if not verified or verified.get("checksum_sha256") != stored.get("checksum_sha256"):
                    raise ValueError("Snapshot checksum verification failed")
                snapshot = MarketSnapshot(symbol=verified["symbol"], timeframe=verified["timeframe"],
                    candles=tuple(verified["candles"]), source=verified["source"],
                    source_timestamp=verified["source_timestamp"], snapshot_id=verified["snapshot_id"], status="VALID")
                snapshot.validate(min_bars=MIN_BARS)
                result = build_signal(verified, family)
                result["economic_calendar_context"]=calendar_context
                if calendar_status != "AVAILABLE":
                    result["chief_review_warning"]="ECONOMIC_CALENDAR_UNAVAILABLE_RISK_UNKNOWN"
                if result.get("status") == "ACTIVE_RULE_BASED_SIGNAL":
                    # Use current provider Bid/Ask for the actual entry, never the last
                    # historical candle close. Re-anchor all risk levels to that quote.
                    entry = float(live_quote["ask"] if result["direction"] == "BUY" else live_quote["bid"])
                    spread = float(live_quote["spread"])
                    risk = float(result["risk_distance"])
                    if not math.isfinite(entry) or entry <= 0 or not math.isfinite(spread) or spread < 0:
                        raise ValueError("invalid live quote geometry")
                    if risk <= 0 or spread > risk * 0.10:
                        raise ValueError("live spread is too large relative to the setup risk")
                    reference_entry=float(result["entry"])
                    entry_tolerance=max(spread*2.0,risk*0.20)
                    if abs(entry-reference_entry)>entry_tolerance:
                        items.append({
                            "status":"NO_SIGNAL","reason":"ENTRY_DRIFT_EXCEEDED",
                            "symbol":symbol,"family":family,"timeframe":timeframe,
                            "snapshot_id":result.get("snapshot_id"),
                            "reference_entry":reference_entry,"live_entry":entry,
                            "maximum_drift":entry_tolerance,
                        })
                        continue
                    sign = 1.0 if result["direction"] == "BUY" else -1.0
                    result["entry"] = round(entry, 8)
                    result["stop_loss"] = round(entry - sign * risk, 8)
                    result["take_profits"] = [round(entry + sign * risk * r, 8) for r in (1.5, 2.5, 3.5)]
                    result["live_quote"] = {
                        "provider_id": live_data["provider_id"],
                        "bid": live_quote["bid"], "ask": live_quote["ask"],
                        "spread": live_quote["spread"],
                        "timestamp": live_quote["timestamp"],
                        "age_seconds": live_quote["quote_age_seconds"],
                        "freshness": live_quote["freshness"],
                        "entry_side": "ASK" if result["direction"] == "BUY" else "BID",
                    }
                    result["entry_basis"] = "CURRENT_BIQUOTE_ASK_BID"
                    try:
                        calendar_evidence = get_market_calendar_evidence(symbol, family, live_quote)
                    except Exception:
                        calendar_evidence = None
                    calendar_gate = evaluate_market_calendar_gate(
                        calendar_evidence,
                        symbol=symbol,
                        family=family,
                    )
                    result["market_calendar_gate"] = calendar_gate
                    if not calendar_gate["approved"]:
                        items.append({
                            "status": "NO_SIGNAL",
                            "reason": "MARKET_CALENDAR_UNVERIFIED",
                            "symbol": symbol,
                            "family": family,
                            "timeframe": timeframe,
                            "snapshot_id": result.get("snapshot_id"),
                            "candidate_direction": result.get("direction"),
                            "market_calendar_gate": calendar_gate,
                            "chief_review_warning": "CALENDAR_NOT_VERIFIED_NO_SIGNAL_PUBLISHED",
                        })
                        continue
                    result["validation_status"] = "NOT_YET_FORWARD_VALIDATED"
                    _save(result)
                items.append(result)
            except Exception as exc:
                # A valid setup rejected by live spread/quote geometry is a no-signal,
                # not a provider outage. Keep genuine snapshot/provider errors separate.
                safety_reason = _expected_no_signal_reason(exc)
                if safety_reason:
                    items.append({
                        "status": "NO_SIGNAL", "reason": safety_reason,
                        "symbol": symbol, "family": family, "timeframe": timeframe,
                        "snapshot_id": verified.get("snapshot_id") if verified else None,
                        "live_quote": {
                            "bid": live_quote.get("bid"), "ask": live_quote.get("ask"),
                            "spread": live_quote.get("spread"), "timestamp": live_quote.get("timestamp"),
                        },
                    })
                    continue
                blocked_reason = _expected_market_data_block_reason(exc)
                if blocked_reason:
                    items.append({
                        "status": "NO_SIGNAL", "reason": blocked_reason,
                        "reason_detail": "Latest eligible closed candle is outside the freshness window; no stale signal was created.",
                        "symbol": symbol, "family": family, "timeframe": timeframe,
                        "snapshot_id": verified.get("snapshot_id") if verified else None,
                    })
                    continue
                failure = {"symbol": symbol, "family": family, "timeframe": timeframe,
                           "status": "NO_SIGNAL", "reason": type(exc).__name__}
                if isinstance(exc, ValueError):
                    failure["reason_detail"] = str(exc)[:160] or "local validation rejected the snapshot"
                failures.append(failure)
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "count": len(items),
            "active_signals": sum(x.get("status") == "ACTIVE_RULE_BASED_SIGNAL" for x in items),
            "no_signal": sum(x.get("status") == "NO_SIGNAL" for x in items),
            "signals": items, "provider_failures": failures,
            "economic_calendar_status": calendar_status,
            "market_calendar_gate_policy": "REQUIRED_FAIL_CLOSED_FOR_ALL_FOUR_FAMILIES",
            "market_calendar_provider_status": (
                 "AVAILABLE" if any(x.get("market_calendar_gate", {}).get("approved") for x in items)
                 else "NO_VALID_ATTESTATION" if any(x.get("reason") == "MARKET_CALENDAR_UNVERIFIED" for x in items)
                 else "NOT_EVALUATED_NO_ACTIONABLE_SETUP"
             ),
            "execution": "DISABLED_BY_REQUEST_UNTIL_DEMO_BRIDGE_IS_SEPARATELY_VALIDATED",
            "performance_claim": "NONE; rule-based signal plan requires forward testing and all-in-cost outcome audit"}


@router.get("/active")
def active_signals(limit: int = Query(default=100, ge=1, le=500),
                   authorization: str | None = Header(default=None)):
    _auth(authorization)
    _init()
    with sqlite3.connect(DB) as con:
        rows = con.execute("SELECT payload FROM signals ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    decision_db = BASE / "data" / "chief_signal_decisions.sqlite3"
    registry = ChiefDecisionRegistry(str(decision_db)) if decision_db.exists() else None
    items = []
    seen = set()
    for row in rows:
        signal = json.loads(row[0])
        signal_id = signal.get("signal_id")
        decision = registry.latest(signal_id) if registry and signal_id else None
        signal["chief_decision_status"] = decision.get("decision") if decision else "PENDING"
        signal["chief_decision_id"] = decision.get("decision_id") if decision else None
        signal["chief_approval_id"] = decision.get("decision_id") if decision and decision.get("decision") == "APPROVE" else None
        signal["chief_approved_at"] = decision.get("decided_at") if decision and decision.get("decision") == "APPROVE" else None
        signal["paper_trading_eligible"] = bool(decision and decision.get("decision") == "APPROVE")
        items.append(signal)
        if signal_id:
            seen.add(str(signal_id))

    # Include verified research-store cards as candidates in the same Chief inbox.
    # The SignalStore is the research source of truth; these remain PENDING until
    # a matching Chief decision is recorded and never bypass family-manager review.
    try:
        from app.main import STORE, SNAPSHOTS
        for stored in STORE.list(limit=limit):
            signal_id = str(stored.get("id") or "")
            if not signal_id or signal_id in seen:
                continue
            if stored.get("status") != "ACTIVE" or stored.get("direction") not in {"BUY", "SELL"}:
                continue
            signal = dict(stored)
            signal["signal_id"] = signal_id
            signal["timeframe"] = signal.get("horizon")
            signal["market_timestamp"] = signal.get("source_timestamp")
            signal["entry"] = signal.get("reference_price")
            signal["take_profits"] = signal.get("targets") or []
            snapshot = SNAPSHOTS.get(str(signal.get("snapshot_id") or ""))
            if snapshot:
                signal["snapshot_sha256"] = snapshot.get("checksum_sha256")
                signal["source_license_ref"] = snapshot.get("source_license_ref")
                signal["provider_dataset_id"] = snapshot.get("provider_dataset_id")
            decision = registry.latest(signal_id) if registry else None
            signal["chief_decision_status"] = decision.get("decision") if decision else "PENDING"
            signal["chief_decision_id"] = decision.get("decision_id") if decision else None
            signal["chief_approval_id"] = decision.get("decision_id") if decision and decision.get("decision") == "APPROVE" else None
            signal["chief_approved_at"] = decision.get("decided_at") if decision and decision.get("decision") == "APPROVE" else None
            signal["paper_trading_eligible"] = bool(decision and decision.get("decision") == "APPROVE")
            items.append(signal)
            seen.add(signal_id)
            if len(items) >= limit:
                break
    except Exception:
        # Keep the existing active-signal ledger readable if research-store enrichment is unavailable.
        pass

    return {"items": items[:limit], "count": len(items[:limit]),
            "ledger": "CHIEF_DECISION_LEDGER_PLUS_RESEARCH_SIGNAL_STORE",
            "decision_authority": "CHIEF_DECISION_ENGINEER",
            "performance_claim": "NOT_FORWARD_VALIDATED"}
