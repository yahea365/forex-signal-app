import json
import pytest

import app.core.scheduler as scheduler


class FakeScheduler:
    def __init__(self, timezone):
        self.timezone = timezone
        self.jobs = []
        self.running = False
        self.shutdown_called = False

    def add_job(self, function, trigger, **kwargs):
        self.jobs.append((function, trigger, kwargs))

    def start(self):
        self.running = True

    def shutdown(self, wait=False):
        self.shutdown_called = True
        self.running = False


class FakeCronTrigger:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


@pytest.fixture(autouse=True)
def reset_scheduler(monkeypatch):
    scheduler._scheduler = None
    monkeypatch.setattr(scheduler, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "CronTrigger", FakeCronTrigger)
    yield
    scheduler.stop_scheduler()


def test_scheduler_runs_nightly_by_default(monkeypatch):
    monkeypatch.delenv("IMI_ENABLE_SCHEDULER", raising=False)
    result = scheduler.start_daily_audit(object())
    assert result.running is True
    assert result.timezone == "Europe/Berlin"
    assert result.jobs[0][2]["id"] == "imi-nightly-research-audit"
    assert result.jobs[1][2]["id"] == "imi-weekly-quality-office"
    assert result.jobs[2][2]["id"] == "imi-paper-position-monitor"
    assert result.jobs[2][2]["max_instances"] == 1


def test_scheduler_can_be_disabled_explicitly(monkeypatch):
    monkeypatch.setenv("IMI_ENABLE_SCHEDULER", "false")
    assert scheduler.start_daily_audit(object()) is None
    assert scheduler._scheduler is None


def test_scheduler_uses_operator_configured_time_and_timezone(monkeypatch):
    monkeypatch.setenv("IMI_ENABLE_SCHEDULER", "true")
    monkeypatch.setenv("IMI_AUDIT_HOUR", "21")
    monkeypatch.setenv("IMI_AUDIT_MINUTE", "45")
    monkeypatch.setenv("IMI_TIMEZONE", "Europe/Berlin")
    result = scheduler.start_daily_audit(object())
    assert result.running is True
    assert result.timezone == "Europe/Berlin"
    assert result.jobs[0][1].kwargs == {
        "hour": 21, "minute": 45, "timezone": "Europe/Berlin",
    }
    assert result.jobs[1][1].kwargs == {
        "day_of_week": "sun", "hour": 20, "minute": 0,
        "timezone": "Europe/Berlin",
    }
    assert result.jobs[0][2]["id"] == "imi-nightly-research-audit"
    assert result.jobs[0][2]["max_instances"] == 1
    assert result.jobs[1][1].kwargs["day_of_week"] == "sun"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("IMI_AUDIT_HOUR", "24"), ("IMI_AUDIT_HOUR", "-1"),
        ("IMI_AUDIT_MINUTE", "60"), ("IMI_AUDIT_MINUTE", "nope"),
        ("IMI_TIMEZONE", ""), ("IMI_TIMEZONE", "Mars/Phobos"),
        ("IMI_WEEKLY_QUALITY_HOUR", "24"), ("IMI_WEEKLY_QUALITY_MINUTE", "60"),
    ],
)
def test_invalid_scheduler_configuration_fails_closed(monkeypatch, key, value):
    monkeypatch.setenv("IMI_ENABLE_SCHEDULER", "true")
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        scheduler.start_daily_audit(object())
    assert scheduler._scheduler is None


def test_scheduler_start_is_idempotent(monkeypatch):
    monkeypatch.setenv("IMI_ENABLE_SCHEDULER", "true")
    first = scheduler.start_daily_audit(object())
    second = scheduler.start_daily_audit(object())
    assert second is first
    assert len(first.jobs) == 3


def test_stop_scheduler_shuts_down_running_scheduler(monkeypatch):
    monkeypatch.setenv("IMI_ENABLE_SCHEDULER", "true")
    result = scheduler.start_daily_audit(object())
    scheduler.stop_scheduler()
    assert result.shutdown_called is True
    assert scheduler._scheduler is None


def test_nightly_stages_are_isolated_and_report_is_persisted(tmp_path, monkeypatch):
    calls = []

    def fail_evaluation(*args, **kwargs):
        calls.append("evaluation")
        raise RuntimeError("snapshot registry temporarily unavailable")

    def audit(*args, **kwargs):
        calls.append("audit")
        return {"signals_reviewed": 4, "audit_date": "2026-12-20"}

    def calibration(ledger):
        calls.append("calibration")
        assert ledger is shared_outcome_ledger
        return {"status": "DESCRIPTIVE_ONLY", "forecast_records_seen": 0}

    def autonomy(*args, **kwargs):
        calls.append("autonomy")
        return {"mode": "AUTONOMOUS_RESEARCH_REVIEW_ONLY", "inventions_persisted": 0}

    def calendar(*args, **kwargs):
        calls.append("calendar")
        return {"inventor_enabled": False, "reason": "RESEARCH_HOLIDAY_PAUSE"}

    monkeypatch.setattr(scheduler, "run_nightly_snapshot_evaluations", fail_evaluation)
    monkeypatch.setattr(scheduler, "build_daily_audit", audit)
    shared_outcome_ledger = object()
    monkeypatch.setattr(scheduler, "evaluate_ledger_probability_calibration", calibration)
    monkeypatch.setattr(scheduler, "run_autonomous_review", autonomy)
    monkeypatch.setattr(scheduler, "inventor_status", calendar)
    def organization_audit():
        calls.append("organization_audit")
        return {"status": "COMPLETED", "reports_seen": 0}
    monkeypatch.setattr(scheduler, "_run_organization_nightly_audit", organization_audit)

    report = scheduler.execute_nightly_cycle(
        object(), object(), object(), output_dir=tmp_path,
        schedule={"hour": 22, "minute": 30, "timezone": "Europe/Berlin"},
        outcome_ledger=shared_outcome_ledger,
    )

    assert calls == ["evaluation", "calibration", "audit", "autonomy", "calendar", "organization_audit"]
    assert report["stage_status"] == "PARTIAL_FAILURE"
    assert report["failed_stages"] == ["MARKET_DATA_EVALUATION"]
    assert report["stages"][1]["stage"] == "PROBABILITY_CALIBRATION_AUDIT"
    assert report["stages"][1]["status"] == "SUCCESS"
    assert report["promotion"] == "DISABLED"
    saved = json.loads((tmp_path / "nightly_research_report.json").read_text())
    assert saved["run_id"] == report["run_id"]
    assert saved["stages"][1]["status"] == "SUCCESS"
    archives = list(tmp_path.glob("nightly_20*.json"))
    assert len(archives) == 1
    assert json.loads(archives[0].read_text())["run_id"] == report["run_id"]


def test_nightly_report_does_not_label_skipped_evaluation_as_success(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    monkeypatch.setattr(
        scheduler, "build_daily_audit",
        lambda *args, **kwargs: {"status": "SUCCESS", "signals_reviewed": 0},
    )
    monkeypatch.setattr(
        scheduler, "run_autonomous_review",
        lambda *args, **kwargs: {"status": "SUCCESS", "families_reviewed": 4},
    )
    monkeypatch.setattr(
        scheduler, "inventor_status",
        lambda **kwargs: {"inventor_enabled": True, "reason": "SCHEDULED_RESEARCH_DAY"},
    )
    report = scheduler.execute_nightly_cycle(
        object(), object(), None, output_dir=tmp_path,
        now=datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc),
    )
    assert report["stages"][0]["status"] == "SKIPPED"
    assert report["skipped_stages"] == ["MARKET_DATA_EVALUATION", "PROBABILITY_CALIBRATION_AUDIT"]
    assert report["stage_status"] == "PARTIAL"


def test_nightly_cycle_passes_shared_ledgers_to_autonomy(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    captured = {}
    monkeypatch.setattr(scheduler, "run_nightly_snapshot_evaluations",
                        lambda *args: {"status": "SKIPPED_COST_MODEL_NOT_CONFIGURED"})
    monkeypatch.setattr(scheduler, "build_daily_audit",
                        lambda *args, **kwargs: {"status": "SUCCESS"})
    def autonomy(*args, **kwargs):
        captured.update(kwargs)
        return {"status": "SUCCESS"}
    monkeypatch.setattr(scheduler, "run_autonomous_review", autonomy)
    monkeypatch.setattr(scheduler, "inventor_status",
                        lambda **kwargs: {"inventor_enabled": True})
    monkeypatch.setattr(scheduler, "evaluate_ledger_probability_calibration",
                        lambda ledger: {"status": "DESCRIPTIVE_ONLY"})
    inventions, assessments, outcomes = object(), object(), object()
    scheduler.execute_nightly_cycle(
        object(), object(), object(), output_dir=tmp_path,
        now=datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc),
        invention_registry=inventions, assessment_registry=assessments,
        outcome_ledger=outcomes,
    )
    assert captured["invention_registry"] is inventions
    assert captured["assessment_registry"] is assessments

def test_weekly_quality_cycle_persists_report(monkeypatch, tmp_path):
    from datetime import datetime, timezone
    from app.research import organizational_api

    class EmptyReportRegistry:
        def list(self, family=None, limit=2000):
            return []

    class EmptyAuditRegistry:
        def append(self, receipt):
            return {"audit_id": receipt["audit_id"], "idempotent_replay": False}

    class QualityRegistry:
        def append(self, report):
            return {"report_id": "WQO-TEST", "report_sha256": "a" * 64}

    monkeypatch.setattr(organizational_api, "REGISTRY", EmptyReportRegistry())
    monkeypatch.setattr(organizational_api, "SELF_AUDIT_REGISTRY", EmptyAuditRegistry())
    monkeypatch.setattr(organizational_api, "QUALITY_OFFICE_REGISTRY", QualityRegistry())

    result = scheduler.execute_weekly_quality_cycle(
        now=datetime(2026, 12, 20, 20, 0, tzinfo=timezone.utc),
        output_dir=tmp_path,
    )
    assert result["report_id"] == "WQO-TEST"
    assert result["organization_status"] == "SHADOW_RESEARCH_ONLY"
    assert (tmp_path / "weekly_quality_office_report.json").is_file()
    assert len(list(tmp_path.glob("weekly_quality_20*.json"))) == 1

def test_nightly_organization_audit_persists_each_family_report(monkeypatch):
    from app.research import organizational_api

    report = {"family": "SCALP"}
    persisted = []

    class Reports:
        def list(self, family=None, limit=2000):
            assert family is None
            assert limit == 2000
            return [report]

    class Audits:
        def append(self, receipt):
            persisted.append(receipt)
            return {"audit_id": receipt["audit_id"], "idempotent_replay": False}

    monkeypatch.setattr(organizational_api, "REGISTRY", Reports())
    monkeypatch.setattr(organizational_api, "SELF_AUDIT_REGISTRY", Audits())
    result = scheduler._run_organization_nightly_audit()
    assert result["status"] == "COMPLETED"
    assert result["reports_seen"] == 1
    assert result["audits_persisted"] == 1
    assert result["blocking_audits"] == 1
    assert persisted[0]["family"] == "SCALP"
    assert persisted[0]["promotion"] == "FORBIDDEN"
