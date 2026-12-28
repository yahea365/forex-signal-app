"""Reliable nightly research orchestration.

Each audit stage is isolated so one failing subsystem cannot suppress the
remaining checks. Reports are atomically replaced and remain research-only.
"""
import json
import os
import tempfile
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.audit.daily import build_daily_audit
from app.research.autonomy import run_autonomous_review
from app.research.nightly_evaluator import run_nightly_snapshot_evaluations
from app.research.research_calendar import inventor_status
from app.research.probability_calibration import evaluate_ledger_probability_calibration
from app.research.scheduled_market_scan import (
    market_scan_config, MarketScanConfigurationError, run_scheduled_market_scan,
)
from app.data.provider_client import ProviderConfig, ProviderNotConfigured

_scheduler = None


def _scheduler_config():
    """Read schedule settings at startup, after the app has loaded its .env."""
    enabled = os.getenv("IMI_ENABLE_SCHEDULER", "true").strip().lower() in {"1", "true", "yes"}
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
    timezone_name = os.getenv("IMI_TIMEZONE", "Europe/Berlin").strip()
    if not timezone_name:
        raise ValueError("IMI_TIMEZONE must not be empty")
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"IMI_TIMEZONE is not a recognized IANA timezone: {timezone_name}") from exc
    try:
        weekly_hour = int(os.getenv("IMI_WEEKLY_QUALITY_HOUR", "20"))
        weekly_minute = int(os.getenv("IMI_WEEKLY_QUALITY_MINUTE", "0"))
    except ValueError as exc:
        raise ValueError("IMI_WEEKLY_QUALITY_HOUR and IMI_WEEKLY_QUALITY_MINUTE must be integers") from exc
    if not 0 <= weekly_hour <= 23:
        raise ValueError("IMI_WEEKLY_QUALITY_HOUR must be between 0 and 23")
    if not 0 <= weekly_minute <= 59:
        raise ValueError("IMI_WEEKLY_QUALITY_MINUTE must be between 0 and 59")
    return {
        "hour": hour, "minute": minute, "timezone": timezone_name,
        "weekly_hour": weekly_hour, "weekly_minute": weekly_minute,
    }


def _atomic_json_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _run_stage(name, operation):
    started = datetime.now(timezone.utc)
    try:
        result = operation()
        result_status = result.get("status") if isinstance(result, dict) else None
        stage_status = "SKIPPED" if isinstance(result_status, str) and result_status.startswith("SKIPPED") else "SUCCESS"
        return {
            "stage": name, "status": stage_status,
            "started_at": started.isoformat(),
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "result": result,
        }
    except Exception as exc:  # Keep later independent audits running.
        return {
            "stage": name, "status": "FAILED",
            "started_at": started.isoformat(),
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc)[:1000],
            "traceback": traceback.format_exc(limit=8)[-6000:],
        }


def _run_organization_nightly_audit(limit=2000):
    """Audit stored family reports nightly and persist immutable receipts."""
    from app.research import organizational_api
    from app.research.organizational_self_audit import audit_family_report

    reports = organizational_api.REGISTRY.list(None, limit)
    receipts = []
    for report in reports:
        receipt = audit_family_report(report)
        stored = organizational_api.SELF_AUDIT_REGISTRY.append(receipt)
        receipts.append({
            "audit_id": receipt["audit_id"],
            "family": receipt["family"],
            "status": receipt["status"],
            "blocking_findings": receipt["blocking_findings"],
            "warning_findings": receipt["warning_findings"],
            "idempotent_replay": stored.get("idempotent_replay", False),
        })
    return {
        "status": "COMPLETED",
        "reports_seen": len(reports),
        "audits_persisted": len(receipts),
        "blocking_audits": sum(item["status"] == "NOT_READY_BLOCKING_FINDINGS" for item in receipts),
        "items": receipts,
        "scientific_validity_claimed": False,
        "promotion": "FORBIDDEN",
    }


def execute_weekly_quality_cycle(now=None, output_dir=None, limit=2000, outcome_ledger=None):
    """Build and persist the independent weekly process-quality review."""
    from app.research import organizational_api
    from app.research.organizational_self_audit import audit_family_report
    from app.research.weekly_quality_office import build_weekly_quality_report

    now = now or datetime.now(timezone.utc)
    reports = organizational_api.REGISTRY.list(None, limit)
    receipts = []
    for report in reports:
        receipt = audit_family_report(report)
        organizational_api.SELF_AUDIT_REGISTRY.append(receipt)
        receipts.append(receipt)
    weekly = build_weekly_quality_report(reports, receipts, now=now)
    if outcome_ledger is not None and callable(getattr(outcome_ledger, "candidate_outcome_events", None)):
        from app.research.nightly_signal_review import (
            build_matured_outcomes_from_ledger, build_nightly_signal_review,
        )
        ledger_review = build_matured_outcomes_from_ledger(outcome_ledger)
        if ledger_review.get("status") == "COMPLETED":
            matured = ledger_review.get("items", [])
            validated = bool(matured) and all(
                item.get("data_validated") is True and item.get("costs_validated") is True
                for item in matured
            )
            weekly["matured_signal_review"] = {
                **build_nightly_signal_review(
                    matured_outcomes=matured, issued_counts={}, target_counts={},
                    data_costs_validated=validated,
                    review_time="WEEKLY_QUALITY_REVIEW",
                ),
                "source_ledger_integrity": ledger_review.get("ledger_integrity"),
                "source_candidate_count": ledger_review.get("resolved_candidate_count", 0),
                "risk_unit_semantics": ledger_review.get("risk_unit_semantics"),
            }
        else:
            weekly["matured_signal_review"] = {
                "quality_status": "NOT_VERIFIABLE",
                "status": ledger_review.get("status"),
                "source_ledger_integrity": ledger_review.get("integrity"),
            }
    stored = organizational_api.QUALITY_OFFICE_REGISTRY.append(weekly)
    output = Path(output_dir) if output_dir else Path(__file__).resolve().parents[2] / "data" / "audits"
    _atomic_json_write(output / "weekly_quality_office_report.json", {**weekly, **stored})
    archive = f"weekly_quality_{now.strftime('%Y%m%dT%H%M%SZ')}_{stored['report_id']}.json"
    _atomic_json_write(output / archive, {**weekly, **stored})
    return {**weekly, **stored}


def execute_nightly_cycle(signal_store, experiment_store=None, snapshot_store=None,
                          output_dir=None, schedule=None, now=None,
                          invention_registry=None, assessment_registry=None,
                          outcome_ledger=None, tool_evidence_registry=None):
    """Run all nightly stages independently and persist one health summary."""
    now = now or datetime.now(timezone.utc)
    schedule = schedule or {"hour": 22, "minute": 30, "timezone": "Europe/Berlin"}
    output = Path(output_dir) if output_dir else Path(__file__).resolve().parents[2] / "data" / "audits"
    output.mkdir(parents=True, exist_ok=True)
    scheduled_time = f'{schedule["hour"]:02d}:{schedule["minute"]:02d}'
    stages = []

    def evaluate():
        if snapshot_store is None or experiment_store is None:
            return {"status": "SKIPPED_NO_SNAPSHOT_REGISTRY", "evaluated": 0}
        return run_nightly_snapshot_evaluations(snapshot_store, experiment_store)

    stages.append(_run_stage("MARKET_DATA_EVALUATION", evaluate))
    def calibrate_probabilities():
        if outcome_ledger is None:
            return {"status": "SKIPPED_OUTCOME_LEDGER_NOT_CONFIGURED",
                    "forecast_records_seen": 0, "model_context_reports": []}
        return evaluate_ledger_probability_calibration(outcome_ledger)

    stages.append(_run_stage("PROBABILITY_CALIBRATION_AUDIT", calibrate_probabilities))
    stages.append(_run_stage(
        "SIGNAL_OUTCOME_AUDIT",
        lambda: build_daily_audit(
            signal_store, now=now, output_dir=output,
            experiment_store=experiment_store, scheduled_local_time=scheduled_time,
            invention_registry=invention_registry,
            outcome_ledger=outcome_ledger,
            tool_evidence_registry=tool_evidence_registry,
        ),
    ))
    if outcome_ledger is not None:
        def review_matured_signal_outcomes():
            if not callable(getattr(outcome_ledger, "candidate_outcome_events", None)):
                return {"status": "SKIPPED_OUTCOME_LEDGER_CONTRACT_UNAVAILABLE"}
            from app.research.nightly_signal_review import (
                build_matured_outcomes_from_ledger, build_nightly_signal_review,
            )
            ledger_review = build_matured_outcomes_from_ledger(outcome_ledger)
            if ledger_review.get("status") != "COMPLETED":
                return {"status": ledger_review.get("status", "FAILED"),
                        "ledger_integrity": ledger_review.get("integrity")}
            matured = ledger_review.get("items", [])
            validated = bool(matured) and all(
                item.get("data_validated") is True and item.get("costs_validated") is True
                for item in matured
            )
            signal_review = build_nightly_signal_review(
                matured_outcomes=matured, issued_counts={}, target_counts={},
                data_costs_validated=validated, review_time=f"{scheduled_time} {schedule['timezone']}",
            )
            result = {
                **signal_review,
                "source_ledger_integrity": ledger_review.get("ledger_integrity"),
                "source_candidate_count": ledger_review.get("resolved_candidate_count", 0),
                "matured_outcome_count": ledger_review.get("matured_outcome_count", 0),
                "risk_unit_semantics": ledger_review.get("risk_unit_semantics"),
            }
            _atomic_json_write(output / "nightly_signal_review.json", result)
            return result

        stages.append(_run_stage("MATURED_SIGNAL_REVIEW", review_matured_signal_outcomes))

    stages.append(_run_stage(
        "AUTONOMOUS_RESEARCH_REVIEW",
        lambda: run_autonomous_review(
            signal_store, experiment_store, output / "autonomous", now=now,
            invention_registry=invention_registry,
            assessment_registry=assessment_registry,
        ),
    ))
    stages.append(_run_stage(
        "INVENTOR_CALENDAR",
        lambda: inventor_status(now=now, timezone_name=schedule["timezone"]),
    ))
    stages.append(_run_stage(
        "ORGANIZATION_WHOLE_CHART_SELF_AUDIT",
        _run_organization_nightly_audit,
    ))

    failed = [stage["stage"] for stage in stages if stage["status"] == "FAILED"]
    skipped = [stage["stage"] for stage in stages if stage["status"] == "SKIPPED"]
    report = {
        "run_id": str(uuid.uuid4()),
        "mode": "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT",
        "started_at": now.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "timezone": schedule["timezone"],
        "scheduled_local_time": scheduled_time,
        "stage_status": "PARTIAL_FAILURE" if failed else "PARTIAL" if skipped else "SUCCESS",
        "failed_stages": failed,
        "skipped_stages": skipped,
        "stages": stages,
        "promotion": "DISABLED",
        "trading": "DISABLED",
        "data_integrity_note": "A successful scheduler run is not evidence of market-data validity or strategy profitability.",
    }
    from app.research.nightly_executive_registry import NightlyExecutiveReportRegistry
    nightly_registry = NightlyExecutiveReportRegistry(
        str(Path(__file__).resolve().parents[2] / "data" / "nightly_executive_reports.sqlite3")
    )
    executive_receipt = nightly_registry.append(report)
    report["executive_ledger_receipt"] = executive_receipt
    _atomic_json_write(output / "nightly_research_report.json", report)
    archive_name = f"nightly_{now.strftime('%Y%m%dT%H%M%SZ')}_{report['run_id']}.json"
    _atomic_json_write(output / archive_name, report)
    return report


def start_daily_audit(signal_store, experiment_store=None, snapshot_store=None,
                      invention_registry=None, assessment_registry=None,
                      outcome_ledger=None, tool_evidence_registry=None):
    global _scheduler
    schedule = _scheduler_config()
    if schedule is None:
        return None
    if _scheduler and _scheduler.running:
        return _scheduler

    output = Path(__file__).resolve().parents[2] / "data" / "audits"

    def nightly_cycle():
        execute_nightly_cycle(
            signal_store, experiment_store, snapshot_store,
            output_dir=output, schedule=schedule,
            invention_registry=invention_registry,
            assessment_registry=assessment_registry,
            outcome_ledger=outcome_ledger,
            tool_evidence_registry=tool_evidence_registry,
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

    def weekly_quality_cycle():
        execute_weekly_quality_cycle(output_dir=output, outcome_ledger=outcome_ledger)

    _scheduler.add_job(
        weekly_quality_cycle,
        CronTrigger(
            day_of_week="sun",
            hour=schedule["weekly_hour"],
            minute=schedule["weekly_minute"],
            timezone=schedule["timezone"],
        ),
        id="imi-weekly-quality-office",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=6 * 3600,
    )

    def monitor_paper_positions():
        from app.research.paper_portfolio_api import monitor_open_paper_positions
        return monitor_open_paper_positions()

    _scheduler.add_job(
        monitor_paper_positions,
        IntervalTrigger(seconds=300),
        id="imi-paper-position-monitor",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )

    # Market polling is opt-in and never prevents the independent nightly audits.
    try:
        scan_config = market_scan_config()
        if scan_config is not None:
            provider_kind = os.getenv("IMI_MARKET_DATA_PROVIDER", "biquote").strip().lower()
            approved_sources = {
                item.strip().casefold()
                for item in os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",")
                if item.strip()
            }
            if provider_kind == "yahoo":
                if os.getenv("IMI_YAHOO_RESEARCH_ACK", "false").strip().lower() not in {"1", "true", "yes"}:
                    raise MarketScanConfigurationError(
                        "Yahoo public chart history requires explicit IMI_YAHOO_RESEARCH_ACK=true"
                    )
                # Yahoo's public chart interface is research-only, non-redistributable,
                # and never treated as a licensed execution feed.
            elif provider_kind == "biquote":
                if "biquote_public_mt5_feed" not in approved_sources:
                    raise MarketScanConfigurationError(
                        "BIQUOTE_PUBLIC_MT5_FEED must appear in IMI_APPROVED_DATA_SOURCES"
                    )
                # Public, keyless, read-only snapshot feed; market scans remain shadow-only.
            elif provider_kind == "stooq":
                if "stooq_fx_history" not in approved_sources:
                    raise MarketScanConfigurationError(
                        "STOOQ_FX_HISTORY must appear in IMI_APPROVED_DATA_SOURCES"
                    )
                if not os.getenv("IMI_PROVIDER_LICENSE_REF", "").strip() or not os.getenv("IMI_PROVIDER_DATASET_ID", "").strip():
                    raise MarketScanConfigurationError(
                        "Stooq requires explicit terms reference and dataset identity"
                    )
            else:
                provider_config = ProviderConfig.from_env()
                if provider_config.provider_id.casefold() not in approved_sources:
                    raise MarketScanConfigurationError(
                        "configured market provider must appear in IMI_APPROVED_DATA_SOURCES"
                    )
    except (MarketScanConfigurationError, ProviderNotConfigured) as exc:
        _atomic_json_write(output / "market_scan_configuration_error.json", {
            "status": "DISABLED_INVALID_OR_INCOMPLETE_CONFIGURATION",
            "error": str(exc)[:500],
            "market_scan": "NOT_STARTED",
        })
        scan_config = None
    if scan_config is not None and snapshot_store is not None:
        def scheduled_market_scan():
            return run_scheduled_market_scan(
                snapshot_store,
                symbols=scan_config["symbols"],
                output_dir=output,
                signal_store=signal_store,
            )

        _scheduler.add_job(
            scheduled_market_scan,
            IntervalTrigger(
                minutes=scan_config["interval_minutes"],
                timezone=schedule["timezone"],
            ),
            id="imi-scheduled-market-scan",
            next_run_time=datetime.now(ZoneInfo(schedule["timezone"])),
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=scan_config["interval_minutes"] * 60,
        )
    _scheduler.start()
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
