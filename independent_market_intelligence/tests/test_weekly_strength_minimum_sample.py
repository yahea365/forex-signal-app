from datetime import datetime, timezone

from app.research.organizational import FAMILY_SPECS
from app.research.weekly_quality_office import build_weekly_quality_report


def _report():
    return {
        "family": "SCALP",
        "manager_id": FAMILY_SPECS["SCALP"]["manager_id"],
        "report_to_chief": True,
        "manager_status": "REVIEW_COMPLETE",
        "manager_recommendation": "FOR_CHIEF_REVIEW_ONLY",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "snapshot": {"snapshot_id": "snap-1", "snapshot_sha256": "a" * 64,
                     "source_timestamp": "2026-12-21T10:00:00+00:00",
                     "symbol": "EURUSD", "timeframe": "M5"},
        "candidate": {"direction": "BUY", "reference_price": 1.1},
        "market_context": {"session": "LONDON", "regime": "TREND"},
        "tool_ids": ["IMI-CANDLE-IMAGING-001"],
        "scanner_review": {"suite_status": "COMPLETED", "scanner_payload_integrity": "VERIFIED",
                           "scanners": [{"scanner_id": "IMI-CANDLE-IMAGING-001", "status": "COMPLETED"}]},
        "risk_exit_review": {"family": "SCALP", "engine_id": FAMILY_SPECS["SCALP"]["exit_unit_id"],
                             "status": "RESEARCH_PLAN_AVAILABLE"},
        "gate_result": {"approved": True},
        "specialist_dissent": [],
    }


def test_weekly_quality_office_defers_strength_claims_on_small_sample():
    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    reports = [_report() for _ in range(4)]
    result = build_weekly_quality_report(reports, [], now=now)
    assert result["families"]["SCALP"]["strengths"] == []
    assert any("Insufficient weekly sample" in action
               for action in result["families"]["SCALP"]["reinforcement_actions"])
