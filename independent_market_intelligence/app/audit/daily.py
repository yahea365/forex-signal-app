from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import json
from pathlib import Path

BERLIN=ZoneInfo("Europe/Berlin")
FAMILIES=("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")

def build_daily_audit(signal_store, now=None, output_dir=None):
    now=now or datetime.now(timezone.utc)
    local=now.astimezone(BERLIN)
    rows=signal_store.list(limit=500)
    counts={}
    per_family={}
    for family in FAMILIES:
        family_rows=[r for r in rows if r["family"]==family]
        outcomes={"HIT_TP":0,"HIT_SL":0,"EXPIRED":0,"ACTIVE":0,"WAIT":0,"CANCELLED":0}
        for row in family_rows:
            status=row["status"]
            outcomes[status]=outcomes.get(status,0)+1
        resolved=outcomes["HIT_TP"]+outcomes["HIT_SL"]
        per_family[family]={
            "total":len(family_rows),"outcomes":outcomes,
            "resolved":resolved,
            "observed_win_rate":(outcomes["HIT_TP"]/resolved) if resolved else None,
            "assessment":"INSUFFICIENT_OUTCOMES" if resolved==0 else
              ("REVIEW_LOSSES" if outcomes["HIT_SL"] else "NO_STOP_LOSSES_OBSERVED")
        }
    for row in rows:
        key=f'{row["family"]}:{row["status"]}'
        counts[key]=counts.get(key,0)+1
    report={
        "audit_date":local.date().isoformat(),"timezone":"Europe/Berlin",
        "scheduled_local_time":"22:30","generated_at":now.isoformat(),
        "signals_reviewed":len(rows),"status_counts":counts,"per_family":per_family,
        "limitations":["No validated market feed is configured.",
          "Observed win rate is descriptive only and is not a validated forecast.",
          "No net performance can be claimed until spread, commission, slippage and swap are included.",
          "Autonomous promotion of new methods is disabled until all evidence gates pass."],
        "actions":["Investigate families with HIT_SL outcomes before changing their methods.",
          "Collect independently sourced, timestamped market snapshots and complete outcome labels.",
          "Run temporal out-of-sample and net-of-cost evaluation before any promotion."]
    }
    if output_dir:
        target=Path(output_dir); target.mkdir(parents=True,exist_ok=True)
        (target/f'{report["audit_date"]}.json').write_text(
            json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report
