from datetime import datetime, timezone

import pytest

from app.research.session_tool_routing import build_session_context, _session_for


def test_london_session_uses_iana_dst_in_winter_and_summer():
    winter = build_session_context("2026-01-05T08:30:00Z")
    summer = build_session_context("2026-07-06T07:30:00Z")

    assert winter["session_id"] == "ASIA_EUROPE"
    assert summer["session_id"] == "ASIA_EUROPE"
    assert winter["market_sessions"]["EUROPE"]["utc_offset_minutes"] == 0
    assert summer["market_sessions"]["EUROPE"]["utc_offset_minutes"] == 60


def test_new_york_london_overlap_shifts_with_us_and_uk_dst():
    winter = build_session_context("2026-01-05T13:30:00Z")
    summer = build_session_context("2026-07-06T12:30:00Z")

    assert winter["session_id"] == "EUROPE_US_OVERLAP"
    assert summer["session_id"] == "EUROPE_US_OVERLAP"
    assert winter["market_sessions"]["US"]["utc_offset_minutes"] == -300
    assert summer["market_sessions"]["US"]["utc_offset_minutes"] == -240


def test_tokyo_session_is_evaluated_in_tokyo_local_time():
    result = build_session_context("2026-01-05T01:00:00Z")
    assert result["session_id"] == "ASIA"
    assert result["market_sessions"]["ASIA"]["local_time"].startswith("2026-01-05T10:00:00")


def test_weekend_is_not_mislabeled_as_an_active_fx_session():
    result = build_session_context("2026-01-04T12:00:00Z")
    assert result["session_id"] == "WEEKEND_OR_MARKET_CLOSED"
    assert result["active_sessions"] == []


def test_holiday_calendar_closes_market_and_records_calendar_version():
    calendar = {
        "version": "test-calendar-2026.1",
        "days": {"EUROPE": {"2026-12-25": "CLOSED"}},
    }
    result = build_session_context("2026-12-25T10:00:00Z", holiday_calendar=calendar)
    assert "EUROPE" not in result["active_sessions"]
    assert result["holiday_calendar_status"] == "VERIFIED_VERSIONED_CALENDAR"
    assert result["holiday_calendar_version"] == "test-calendar-2026.1"
    assert result["market_sessions"]["EUROPE"]["calendar_status"] == "CLOSED_BY_CALENDAR"


def test_early_close_calendar_record_is_applied():
    calendar = {
        "version": "test-calendar-2026.1",
        "days": {"US": {"2026-12-24": {"status": "EARLY_CLOSE", "close": "12:00"}}},
    }
    before = build_session_context("2026-12-24T16:30:00Z", holiday_calendar=calendar)
    after = build_session_context("2026-12-24T18:00:00Z", holiday_calendar=calendar)
    assert "US" in before["active_sessions"]
    assert "US" not in after["active_sessions"]
    assert before["market_sessions"]["US"]["calendar_status"] == "EARLY_CLOSE_APPLIED"


def test_missing_holiday_calendar_is_explicitly_unverified():
    result = build_session_context("2026-01-05T09:00:00Z")
    assert result["holiday_calendar_status"] == "NOT_CONFIGURED"
    assert result["holiday_calendar_required_for_definitive_market_open"] is True


def test_naive_timestamp_uses_explicit_observer_timezone():
    result = build_session_context("2026-01-05T09:00:00", observer_timezone="Europe/Berlin")
    assert result["observer_timezone"] == "Europe/Berlin"
    assert result["timestamp_utc"] == "2026-01-05T08:00:00+00:00"


def test_unknown_timezone_fails_closed():
    with pytest.raises(ValueError, match="unknown observer timezone"):
        build_session_context("2026-01-05T09:00:00", observer_timezone="Mars/Phobos")


def test_compatibility_session_wrapper_is_dst_aware():
    assert _session_for("2026-07-06T07:30:00Z") == "ASIA_EUROPE"
    assert _session_for("2026-01-05T08:30:00Z") == "ASIA_EUROPE"
