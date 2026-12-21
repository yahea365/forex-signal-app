from datetime import datetime, timezone

from app.research.weekly_quality_office import build_weekly_quality_report


def test_weekly_quality_office_defers_strength_claims_on_small_sample():
    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    reports = [
        {"family": "SCALP", "status": "PASS", "component_scores": {"traceability": 99.0}}
        for _ in range(4)
    ]
    report = build_weekly_quality_report(reports, [], now=now)
    assert report["families"]["SCALP"]["strengths"] == []
    assert any("Insufficient weekly sample" in action
               for action in report["families"]["SCALP"]["reinforcement_actions"])
