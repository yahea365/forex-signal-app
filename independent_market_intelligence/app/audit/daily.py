from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import json
from pathlib import Path

BERLIN=ZoneInfo("Europe/Berlin")
FAMILIES=("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")


def _session_from_timestamp(value):
    if not isinstance(value, str):
        return "UNKNOWN"
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None:
            return "UNKNOWN"
        hour=dt.astimezone(timezone.utc).hour
    except (TypeError,ValueError):
        return "UNKNOWN"
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 16:
        return "OVERLAP"
    if 16 <= hour < 21:
        return "NEW_YORK"
    if 0 <= hour < 7:
        return "ASIA"
    return "OFF_HOURS"


def build_daily_audit(signal_store, now=None, output_dir=None, experiment_store=None,
                      scheduled_local_time="22:30", outcome_ledger=None,
                      tool_evidence_registry=None, invention_registry=None):
    now=now or datetime.now(timezone.utc)
    local=now.astimezone(BERLIN)
    rows=signal_store.list_all() if hasattr(signal_store, "list_all") else signal_store.list(limit=500)
    counts={}
    per_family={}
    segment_groups={}
    tool_groups={}
    for family in FAMILIES:
        family_rows=[r for r in rows if r["family"]==family]
        outcomes={"HIT_TP":0,"HIT_SL":0,"EXPIRED":0,"ACTIVE":0,"WAIT":0,"CANCELLED":0}
        for row in family_rows:
            status=row["status"]
            outcomes[status]=outcomes.get(status,0)+1
        resolved=outcomes["HIT_TP"]+outcomes["HIT_SL"]
        win_rate=(outcomes["HIT_TP"]/resolved) if resolved else None
        per_family[family]={
            "total":len(family_rows),"outcomes":outcomes,"resolved":resolved,
            "profitable_signals":outcomes["HIT_TP"],"losing_signals":outcomes["HIT_SL"],
            "pending_signals":outcomes["ACTIVE"]+outcomes["WAIT"],
            "observed_win_rate":win_rate,
            "score_0_100":round(win_rate*100,2) if win_rate is not None else None,
            "score_label":"DESCRIPTIVE_WIN_RATE_SCORE_NOT_VALIDATED",
            "sample_quality":"MINIMUM_SAMPLE_NOT_MET" if resolved<20 else "DESCRIPTIVE_SAMPLE_20_PLUS",
            "tools_used":sorted({str(r.get("tool_id") or r.get("tool") or "BASELINE_ONLY") for r in family_rows}),
            "assessment":"INSUFFICIENT_OUTCOMES" if resolved==0 else
              ("REVIEW_LOSSES" if outcomes["HIT_SL"] else "NO_STOP_LOSSES_OBSERVED")
        }
    for row in rows:
        key=f'{row["family"]}:{row["status"]}'
        counts[key]=counts.get(key,0)+1
        session=row.get("session") or _session_from_timestamp(row.get("created_at"))
        regime=row.get("regime") or "UNKNOWN"
        event_context=row.get("event_context") or "UNKNOWN"
        event_type=row.get("event_type") or "UNKNOWN"
        tool=row.get("tool_id") or row.get("tool") or "BASELINE_ONLY"
        segment=(row.get("family","UNKNOWN"),session,regime,event_context,event_type)
        for target,key_tuple in ((segment_groups,segment),(tool_groups,segment+(tool,))):
            item=target.setdefault(key_tuple,{"total":0,"HIT_TP":0,"HIT_SL":0,"ACTIVE":0,
                                             "EXPIRED":0,"WAIT":0,"CANCELLED":0})
            item["total"]+=1
            item[row["status"]]=item.get(row["status"],0)+1
    def summarize(groups, include_tool=False):
        result=[]
        for key,item in sorted(groups.items()):
            resolved=item["HIT_TP"]+item["HIT_SL"]
            record={
                "family":key[0],"session":key[1],"regime":key[2],
                "event_context":key[3],"event_type":key[4],
                "total":item["total"],"resolved":resolved,
                "take_profits":item["HIT_TP"],"stop_losses":item["HIT_SL"],
                "observed_win_rate":item["HIT_TP"]/resolved if resolved else None,
                "evidence_status":"DESCRIPTIVE_ONLY",
            }
            if include_tool:
                record["tool_id"]=key[5]
            result.append(record)
        return result
    if outcome_ledger is None:
        from app.research.outcome_ledger import OutcomeLedger
        ledger_path = Path(__file__).resolve().parents[2] / "data" / "outcome_ledger.sqlite3"
        if ledger_path.exists():
            outcome_ledger = OutcomeLedger(str(ledger_path))
    if outcome_ledger is not None:
        from app.audit.outcome_ledger_audit import build_outcome_ledger_audit
        candidate_audit = build_outcome_ledger_audit(outcome_ledger)
    else:
        candidate_audit = {
            "status": "NOT_CONFIGURED",
            "registered_candidates": 0,
            "resolved_outcomes": 0,
            "pending_candidates": 0,
        }
    experiments=experiment_store.list(limit=500) if experiment_store else []
    experiment_counts={}
    for item in experiments:
        status=item.get("status","UNKNOWN")
        experiment_counts[status]=experiment_counts.get(status,0)+1
    tool_evidence=[]
    if tool_evidence_registry is not None:
        tool_evidence=tool_evidence_registry.list(limit=500)
    new_tool_evidence=[item for item in tool_evidence
        if str(item.get("recorded_at","")).startswith(local.date().isoformat())]
    registered_inventions=[]
    if invention_registry is not None:
        registered_inventions=invention_registry.list(limit=500)
    new_inventions=[item for item in registered_inventions
        if str(item.get("created_at","")).startswith(local.date().isoformat())]
    report={
        "audit_date":local.date().isoformat(),"timezone":"Europe/Berlin",
        "scheduled_local_time":scheduled_local_time,"generated_at":now.isoformat(),
        "signals_reviewed":len(rows),"status_counts":counts,"per_family":per_family,
        "family_score_semantics":"score_0_100 is observed TP/(TP+SL)*100; descriptive only, not a predictive or scientifically validated score; scores are withheld when there are no resolved outcomes and sample adequacy is separately labeled.",
        "tool_inventory":{"signal_tool_ids_by_family":{family:per_family[family]["tools_used"] for family in FAMILIES},
            "registered_tool_evidence_count":len(tool_evidence),
            "new_tool_evidence_today":[{"evidence_id":item.get("evidence_id"),"recorded_at":item.get("recorded_at"),"tool":(item.get("evidence") or {}).get("tool"),"family":(item.get("evidence") or {}).get("family"),"source_trust":item.get("source_trust"),"promotion":item.get("promotion")} for item in new_tool_evidence],
            "new_research_inventions_today":[{"invention_id":item.get("invention_id"),"created_at":item.get("created_at"),"family":item.get("family"),"name":(item.get("specification") or {}).get("name"),"grammar_version":item.get("grammar_version"),"status":"REGISTERED_RESEARCH_PROPOSAL_NOT_IMPLEMENTED_TOOL"} for item in new_inventions]},
        "candidate_outcome_ledger":candidate_audit,
        "segment_reviews":summarize(segment_groups),
        "tool_attribution":summarize(tool_groups,include_tool=True),
        "experiments_reviewed":len(experiments),"experiment_status_counts":experiment_counts,
        "limitations":["No validated market feed is configured by default.",
          "Observed win rate is descriptive only and is not a validated forecast.",
          "Missing session/regime/event metadata is labeled UNKNOWN and is never inferred as a verified segment.",
          "Walk-forward experiments are research screens; formal multiple-testing control and independent review remain required.",
          "No net performance can be claimed until spread, commission, slippage and swap are fully represented.",
          "Automatic method promotion is disabled."],
        "actions":["Investigate families with HIT_SL outcomes before changing their methods.",
          "Review family/session/regime/event/tool segments with adequate independent observations.",
          "Review rejected/insufficient experiments and collect more independent evidence.",
          "Run temporal out-of-sample and net-of-cost evaluation before any promotion."]
    }
    if output_dir:
        target=Path(output_dir); target.mkdir(parents=True,exist_ok=True)
        (target/f'{report["audit_date"]}.json').write_text(
            json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report
