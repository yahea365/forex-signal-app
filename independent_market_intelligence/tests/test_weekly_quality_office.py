from datetime import datetime, timezone

from app.research.organizational import FAMILY_SPECS, canonical_sha256
from app.research.weekly_quality_office import (
    WeeklyQualityOfficeRegistry,
    build_weekly_quality_report,
)


def _report(family="SCALP"):
    return {
        "family": family,
        "manager_id": FAMILY_SPECS[family]["manager_id"],
        "manager_authority": "FAMILY_REVIEW_AND_REPORT_ONLY",
        "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
        "report_to_chief": True,
        "manager_status": "REVIEW_COMPLETE",
        "manager_recommendation": "FOR_CHIEF_REVIEW_ONLY",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "snapshot": {
            "snapshot_id": "snap-1", "snapshot_sha256": "a" * 64,
            "source_timestamp": "2026-12-20T10:00:00+00:00",
            "symbol": "EURUSD", "timeframe": "M5",
        },
        "candidate": {"direction": "BUY", "reference_price": 1.1},
        "market_context": {"session": "LONDON", "regime": "TREND"},
        "tool_ids": ["IMI-CANDLE-IMAGING-001"],
        "scanner_review": {
            "suite_status": "COMPLETED", "scanner_payload_integrity": "VERIFIED",
            "scanners": [{"scanner_id": "IMI-CANDLE-IMAGING-001", "status": "COMPLETED"}],
        },
        "risk_exit_review": {
            "family": family, "engine_id": FAMILY_SPECS[family]["exit_unit_id"],
            "status": "RESEARCH_PLAN_AVAILABLE",
        },
        "gate_result": {"approved": True},
        "specialist_dissent": [],
    }


def test_weekly_quality_report_scores_process_not_prediction():
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    report = _report()
    digest = canonical_sha256(report)
    receipt = {
        "source_report_sha256": digest,
        "status": "PROCESS_CHECKS_PASSED_SCIENTIFIC_VALIDITY_STILL_REQUIRES_OOS",
    }
    result = build_weekly_quality_report([report], [receipt], now=now)
    assert result["family_reports_in_window"] == 1
    assert result["families"]["SCALP"]["status"] == "PROVISIONAL_LOW_SAMPLE"
    assert result["families"]["SCALP"]["process_quality_score"] is not None
    assert "NOT_PREDICTIVE_ACCURACY_OR_PROFITABILITY" in result["families"]["SCALP"]["score_semantics"]
    assert result["families"]["SWING"]["status"] == "NO_WEEKLY_EVIDENCE"
    assert result["management_summary"]["automated_reward_or_penalty"] is False


def test_weekly_quality_report_excludes_undated_and_out_of_window_reports():
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    undated = _report()
    undated["snapshot"]["source_timestamp"] = None
    old = _report("SWING")
    old["snapshot"]["source_timestamp"] = "2026-12-01T10:00:00+00:00"
    result = build_weekly_quality_report([undated, old], [], now=now)
    assert result["family_reports_in_window"] == 0
    assert result["excluded_undated_reports"] == 1
    assert result["families"]["SCALP"]["status"] == "NO_WEEKLY_EVIDENCE"


def test_weekly_quality_office_registry_is_append_only_and_idempotent(tmp_path):
    report = build_weekly_quality_report([], [], now=datetime(2026, 12, 20, tzinfo=timezone.utc))
    registry = WeeklyQualityOfficeRegistry(str(tmp_path / "weekly.sqlite3"))
    first = registry.append(report)
    second = registry.append(report)
    assert first["report_id"] == second["report_id"]
    assert second["idempotent_replay"] is True
    listed = registry.list()
    assert len(listed) == 1
    assert listed[0]["report_sha256"] == first["report_sha256"]

def test_weekly_quality_office_does_not_treat_unknown_audit_status_as_pass():
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    report = _report()
    digest = canonical_sha256(report)
    invalid_receipt = {"source_report_sha256": digest, "status": "UNKNOWN_OR_MALFORMED"}
    result = build_weekly_quality_report([report], [invalid_receipt], now=now)
    assert result["families"]["SCALP"]["components"]["scientific_gate_and_audit_discipline"] < 100
    assert result["families"]["SCALP"]["status"] == "PROVISIONAL_LOW_SAMPLE"
