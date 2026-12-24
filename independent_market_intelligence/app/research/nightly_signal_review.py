"""Nightly signal outcome review and organization improvement report.

This is a deterministic report builder. A scheduler and persistent signal-outcome
store must call it; importing this module does not claim that a nightly job ran.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone

WIN_RATE_TARGET=70.0
MIN_TOOL_SAMPLE=30

def build_nightly_signal_review(*, matured_outcomes: list[dict], issued_counts: dict[str,int],
                                target_counts: dict[str,int], data_costs_validated: bool,
                                review_time: str="22:30 Europe/Berlin") -> dict:
    by_family=defaultdict(list); by_tool=defaultdict(list)
    unresolved=0; invalid=0
    for item in matured_outcomes:
        outcome=str(item.get("outcome","")).upper()
        if outcome not in {"WIN","LOSS","BREAKEVEN"}:
            unresolved+=1
            continue
        if not item.get("signal_id") or not item.get("family") or not item.get("net_r") is not None:
            invalid+=1
            continue
        by_family[item["family"]].append(item)
        if item.get("tool_id"):
            by_tool[item["tool_id"]].append(item)

    def stats(items):
        wins=sum(str(x.get("outcome","")).upper()=="WIN" for x in items)
        losses=sum(str(x.get("outcome","")).upper()=="LOSS" for x in items)
        n=wins+losses
        net=sum(float(x.get("net_r",0) or 0) for x in items)
        return {"matured_count":len(items),"decisive_count":n,"wins":wins,"losses":losses,
                "win_rate_pct":round(100*wins/n,2) if n else None,"net_r_total":round(net,4),
                "positive_expectancy":net>0 if n else None}

    families={family:stats(items) for family,items in by_family.items()}
    tools={tool:stats(items) for tool,items in by_tool.items()}
    weak_tools=[tool for tool,result in tools.items()
                if result["decisive_count"]>=MIN_TOOL_SAMPLE and
                (result["win_rate_pct"]<WIN_RATE_TARGET or not result["positive_expectancy"])]
    volume_gaps={family:{"issued":int(issued_counts.get(family,0)),
                         "target":int(target_counts.get(family,0)),
                         "shortfall":max(0,int(target_counts.get(family,0))-int(issued_counts.get(family,0)))}
                 for family in target_counts}
    quality_measured=bool(data_costs_validated and any(x["decisive_count"] for x in families.values()))
    overall=stats([x for items in by_family.values() for x in items])
    return {
        "report_type":"IMI_NIGHTLY_SIGNAL_REVIEW",
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "scheduled_review_time":review_time,
        "execution_status":"REVIEW_DATA_PROCESSED" if matured_outcomes else "NO_MATURED_OUTCOMES",
        "overall":overall,"families":families,"tools":tools,"weak_tool_ids":weak_tools,
        "volume_gaps":volume_gaps,"unresolved_outcomes":unresolved,"invalid_records":invalid,
        "quality_status":"MEASURED" if quality_measured else "NOT_VERIFIABLE",
        "win_rate_target_pct":WIN_RATE_TARGET,
        "report_recipients":["CHIEF_DECISION_ENGINEER","EXTERNAL_AI_ADVISOR"],
        "improvement_queue":[
            {"action":"DIAGNOSE_AND_REPAIR_OR_RECALIBRATE","tool_id":tool,
             "reason":"matured sample shows sub-target win rate or non-positive net expectancy"}
            for tool in weak_tools
        ]+[{"action":"INVESTIGATE_SIGNAL_VOLUME_SHORTFALL","family":family,
             "shortfall":row["shortfall"]} for family,row in volume_gaps.items() if row["shortfall"]],
        "automatic_tool_retirement":False,"automatic_model_promotion":False,
        "live_execution_enabled":False,
    }
