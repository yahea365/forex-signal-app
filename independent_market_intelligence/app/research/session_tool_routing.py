"""Evidence-based specialist tool routing by pair, session, family and news context.

Tools are ranked from matured, validated outcomes only. Sparse or unverified records
are not promoted; the router returns an explicit fallback/abstain reason.
"""
from __future__ import annotations
from datetime import datetime
from collections import defaultdict

MIN_MATURED_TRADES=30
MIN_WIN_RATE_PCT=70.0

def _session_for(timestamp: str, timezone_name: str="UTC") -> str:
    """Map ISO timestamp hour to broad FX sessions; caller should pass UTC timestamps."""
    dt=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
    hour=dt.hour
    if 0 <= hour < 7: return "ASIA"
    if 7 <= hour < 12: return "EUROPE"
    if 12 <= hour < 16: return "EUROPE_US_OVERLAP"
    if 16 <= hour < 21: return "US"
    return "ROLLOVER"

def build_tool_performance_index(matured_records: list[dict]) -> dict:
    grouped=defaultdict(list)
    for r in matured_records:
        if str(r.get("outcome","")).upper() not in {"WIN","LOSS","BREAKEVEN"}: continue
        if not all(r.get(k) for k in ("tool_id","family","symbol","session_id")): continue
        if r.get("data_validated") is not True or r.get("costs_validated") is not True: continue
        grouped[(r["tool_id"],r["family"],r["symbol"],r["session_id"],r.get("news_id","NO_NEWS_TAG"))].append(r)
    index=[]
    for (tool,family,symbol,session,news),rows in grouped.items():
        decisive=[r for r in rows if str(r["outcome"]).upper() in {"WIN","LOSS"}]
        wins=sum(str(r["outcome"]).upper()=="WIN" for r in decisive)
        net=sum(float(r.get("net_r",0) or 0) for r in rows)
        wr=100*wins/len(decisive) if decisive else None
        index.append({"tool_id":tool,"family":family,"symbol":symbol,"session_id":session,
            "news_id":news,"matured_count":len(rows),"decisive_count":len(decisive),
            "win_rate_pct":round(wr,2) if wr is not None else None,"net_r":round(net,4),
            "eligible_for_specialist_routing":len(decisive)>=MIN_MATURED_TRADES and
                wr is not None and wr>=MIN_WIN_RATE_PCT and net>0})
    return {"index_type":"IMI_TOOL_CONTEXT_PERFORMANCE","records":index,
            "minimum_matured_decisive_trades":MIN_MATURED_TRADES,
            "promotion_requires_valid_data_costs_and_positive_net_expectancy":True}

def recommend_tools(*,index: dict,symbol: str,family: str,session_id: str,
                    news_id: str|None=None) -> dict:
    rows=index.get("records",[])
    exact=[r for r in rows if r.get("symbol")==symbol and r.get("family")==family
           and r.get("session_id")==session_id and r.get("eligible_for_specialist_routing")]
    if news_id:
        exact_news=[r for r in exact if r.get("news_id")==news_id]
        if exact_news: exact=exact_news
    exact.sort(key=lambda r:(r.get("win_rate_pct") or 0,r.get("net_r") or 0,
                             r.get("decisive_count") or 0),reverse=True)
    return {"symbol":symbol,"family":family,"session_id":session_id,"news_id":news_id,
        "recommended_tools":[{"tool_id":r["tool_id"],"win_rate_pct":r["win_rate_pct"],
            "matured_count":r["matured_count"],"net_r":r["net_r"],
            "matched_news_id":r["news_id"]} for r in exact],
        "routing_status":"SPECIALIST_TOOLS_AVAILABLE" if exact else "NO_CONTEXT_MATCH_USE_FAMILY_BASELINE",
        "must_not_treat_unverified_or_sparse_tools_as_high_score":True}
