from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BERLIN=ZoneInfo("Europe/Berlin")

def build_daily_audit(signal_store, now=None):
    now=now or datetime.now(timezone.utc)
    local=now.astimezone(BERLIN)
    rows=signal_store.list(limit=500)
    counts={}
    for row in rows:
        key=f'{row["family"]}:{row["status"]}'
        counts[key]=counts.get(key,0)+1
    return {
        "audit_date":local.date().isoformat(),
        "timezone":"Europe/Berlin",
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
