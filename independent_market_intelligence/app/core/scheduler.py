import os
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from app.audit.daily import build_daily_audit
from app.research.autonomy import run_autonomous_review
from pathlib import Path

_scheduler=None

def start_daily_audit(signal_store, experiment_store=None):
    global _scheduler
    if os.getenv("IMI_ENABLE_SCHEDULER","false").lower() not in {"1","true","yes"}:
        return None
    if _scheduler and _scheduler.running:
        return _scheduler
    output=Path(__file__).resolve().parents[2]/"data"/"audits"
    def nightly_cycle():
        build_daily_audit(signal_store,output_dir=output,experiment_store=experiment_store)
        run_autonomous_review(signal_store,experiment_store,output/"autonomous")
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
