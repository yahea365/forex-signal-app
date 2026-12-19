from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import json
from pathlib import Path

BERLIN=ZoneInfo("Europe/Berlin")

def build_daily_audit(signal_store, now=None, output_dir=None):
    now=now or datetime.now(timezone.utc)
    local=now.astimezone(BERLIN)
    rows=signal_store.list(limit=500)
    counts={}
    for row in rows:
        key=f'{row["family"]}:{row["status"]}'
        counts[key]=counts.get(key,0)+1
    report={
        "audit_date":local.date().isoformat(),
        "timezone":"Europe/Berlin",
        "scheduled_local_time":"22:30",
        "generated_at":now.isoformat(),
        "signals_reviewed":len(rows),
        "status_counts":counts,
        "limitations":["No validated market feed is configured.",
          "No performance claim can be made without complete TP/SL outcomes and cost-adjusted backtests.",
          "Autonomous promotion of new methods is disabled until all five evidence gates pass."],
        "actions":["Retain current methods in shadow research.",
          "Collect independently sourced, timestamped market snapshots and outcome labels.",
          "Run temporal out-of-sample and net-of-cost evaluation before any promotion."]
    }
    if output_dir:
        target=Path(output_dir); target.mkdir(parents=True,exist_ok=True)
        (target/f'{report["audit_date"]}.json').write_text(
            json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report
