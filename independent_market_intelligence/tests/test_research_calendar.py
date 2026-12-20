from datetime import datetime, timezone
from app.research.research_calendar import inventor_status


def test_inventor_pauses_on_christmas_but_calendar_is_local():
    status = inventor_status(datetime(2026, 12, 25, 12, tzinfo=timezone.utc))
    assert status["inventor_enabled"] is False
    assert status["reason"] == "RESEARCH_HOLIDAY_PAUSE"


def test_inventor_resumes_after_christmas():
    status = inventor_status(datetime(2026, 12, 27, 12, tzinfo=timezone.utc))
    assert status["inventor_enabled"] is True


def test_operator_can_pause_or_override_holiday():
    now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
    assert inventor_status(now, env={"IMI_INVENTOR_PAUSED": "true"})["reason"] == "OPERATOR_PAUSE"
    assert inventor_status(now, env={"IMI_INVENTOR_FORCE_ENABLED": "true"})["reason"] == "OPERATOR_OVERRIDE"
