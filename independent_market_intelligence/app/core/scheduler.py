import os
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from app.audit.daily import build_daily_audit
from app.research.autonomy import run_autonomous_review
from app.research.nightly_evaluator import run_nightly_snapshot_evaluations
from pathlib import Path

_scheduler=None

def start_daily_audit(signal_store, experiment_store=None, snapshot_store=None):
    global _scheduler
    if os.getenv("IMI_ENABLE_SCHEDULER","false").lower() not in {"1","true","yes"}:
        return None
    if _scheduler and _scheduler.running:
        return _scheduler
    output=Path(__file__).resolve().parents[2]/"data"/"audits"
    def nightly_cycle():
        evaluation_report={"status":"SKIPPED_NO_SNAPSHOT_REGISTRY","evaluated":0}
        if snapshot_store is not None and experiment_store is not None:
            evaluation_report=run_nightly_snapshot_evaluations(snapshot_store,experiment_store)
        build_daily_audit(signal_store,output_dir=output,experiment_store=experiment_store)
        run_autonomous_review(signal_store,experiment_store,output/"autonomous")
        import json
        (output/"nightly_snapshot_evaluation.json").write_text(
            json.dumps(evaluation_report,ensure_ascii=False,indent=2),encoding="utf-8")
    _scheduler=BackgroundScheduler(timezone="Europe/Berlin")
    _scheduler.add_job(nightly_cycle,
        CronTrigger(hour=22,minute=30,timezone="Europe/Berlin"),
        id="imi-nightly-research-audit",replace_existing=True,coalesce=True,
        max_instances=1,misfire_grace_time=3600)
    _scheduler.start()
    return _scheduler

def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler=None
