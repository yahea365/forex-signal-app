import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.audit.daily import build_daily_audit
from app.research.autonomy import run_autonomous_review
from app.research.nightly_evaluator import run_nightly_snapshot_evaluations

_scheduler = None


def _scheduler_config():
    """Read schedule settings at startup, after the app has loaded its .env."""
    enabled = os.getenv("IMI_ENABLE_SCHEDULER", "false").strip().lower() in {"1", "true", "yes"}
    if not enabled:
        return None

    try:
        hour = int(os.getenv("IMI_AUDIT_HOUR", "22"))
        minute = int(os.getenv("IMI_AUDIT_MINUTE", "30"))
    except ValueError as exc:
        raise ValueError("IMI_AUDIT_HOUR and IMI_AUDIT_MINUTE must be integers") from exc
    if not 0 <= hour <= 23:
        raise ValueError("IMI_AUDIT_HOUR must be between 0 and 23")
    if not 0 <= minute <= 59:
        raise ValueError("IMI_AUDIT_MINUTE must be between 0 and 59")

    timezone = os.getenv("IMI_TIMEZONE", "Europe/Berlin").strip()
    if not timezone:
        raise ValueError("IMI_TIMEZONE must not be empty")
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"IMI_TIMEZONE is not a recognized IANA timezone: {timezone}") from exc
    return {"hour": hour, "minute": minute, "timezone": timezone}


def start_daily_audit(signal_store, experiment_store=None, snapshot_store=None):
    global _scheduler
    schedule = _scheduler_config()
    if schedule is None:
        return None
    if _scheduler and _scheduler.running:
        return _scheduler

    output = Path(__file__).resolve().parents[2] / "data" / "audits"

    def nightly_cycle():
        evaluation_report = {"status": "SKIPPED_NO_SNAPSHOT_REGISTRY", "evaluated": 0}
        if snapshot_store is not None and experiment_store is not None:
            evaluation_report = run_nightly_snapshot_evaluations(snapshot_store, experiment_store)
        build_daily_audit(signal_store, output_dir=output, experiment_store=experiment_store)
        run_autonomous_review(signal_store, experiment_store, output / "autonomous")
        import json
        (output / "nightly_snapshot_evaluation.json").write_text(
            json.dumps(evaluation_report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    _scheduler = BackgroundScheduler(timezone=schedule["timezone"])
    _scheduler.add_job(
        nightly_cycle,
        CronTrigger(
            hour=schedule["hour"],
            minute=schedule["minute"],
            timezone=schedule["timezone"],
        ),
        id="imi-nightly-research-audit",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    _scheduler.start()
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
