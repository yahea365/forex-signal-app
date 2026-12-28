from datetime import datetime, timedelta, timezone

import pytest

from app.research.market_calendar_gate import evaluate_market_calendar_gate


NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


def evidence(**overrides):
    value = {
        "provider_id": "TEST_OFFICIAL_CALENDAR",
        "source_id": "calendar-feed-2026-12-28",
        "source_url": "https://calendar.example.test/forex",
        "calendar_version": "2026.12.28.1",
        "timezone": "Europe/Berlin",
        "retrieved_at": (NOW - timedelta(minutes=5)).isoformat(),
        "valid_until": (NOW + timedelta(hours=12)).isoformat(),
        "coverage_status": "COMPLETE",
        "covered_currencies": ["EUR", "USD"],
        "required_countries": ["DE", "US"],
        "covered_countries": ["DE", "US"],
        "required_exchange_calendars": ["EUREX", "NYSE", "CME_FX"],
        "covered_exchange_calendars": ["EUREX", "NYSE", "CME_FX"],
        "session_context": {
            "session_id": "EUROPE_US_OVERLAP",
            "active_sessions": ["EUROPE", "US"],
            "holiday_calendar_status": "VERIFIED_VERSIONED_CALENDAR",
            "holiday_calendar_version": "test-calendar-v1",
        },
        "pair_status": {
            "EURUSD": {
                "market_status": "OPEN",
                "hours_status": "NORMAL",
                "holiday_status": "NONE",
                "liquidity_status": "NORMAL",
                "spread_status": "NORMAL",
            }
        },
    }
    value.update(overrides)
    return value


def test_fresh_complete_normal_pair_calendar_passes():
    result = evaluate_market_calendar_gate(
        evidence(), symbol="EURUSD", family="SCALP", now=NOW
    )
    assert result["approved"] is True
    assert result["status"] == "PASS"
    assert result["calendar_version"] == "2026.12.28.1"
    assert result["age_seconds"] == 300


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (None, "CALENDAR_EVIDENCE_MISSING"),
        ({}, "MISSING_PROVIDER_ID"),
        (evidence(coverage_status="PARTIAL"), "CALENDAR_COVERAGE_NOT_VERIFIED"),
        (evidence(covered_currencies=["EUR"]), "PAIR_CURRENCY_COVERAGE_INCOMPLETE"),
        (evidence(retrieved_at=(NOW - timedelta(days=2)).isoformat()), "CALENDAR_DATA_STALE"),
        (evidence(retrieved_at=(NOW + timedelta(minutes=3)).isoformat()), "CALENDAR_TIMESTAMP_IN_FUTURE"),
        (evidence(valid_until=(NOW - timedelta(seconds=1)).isoformat()), "CALENDAR_ATTESTATION_EXPIRED"),
        (evidence(source_url="http://calendar.example.test"), "INVALID_SOURCE_URL"),
        (evidence(timezone="Mars/Phobos"), "INVALID_CALENDAR_TIMEZONE"),
    ],
)
def test_missing_or_untrusted_calendar_evidence_fails_closed(payload, reason):
    result = evaluate_market_calendar_gate(
        payload, symbol="EURUSD", family="SCALP", now=NOW
    )
    assert result["approved"] is False
    assert result["status"] == "BLOCKED"
    assert reason in result["reasons"]


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("market_status", "CLOSED", "MARKET_NOT_CONFIRMED_OPEN"),
        ("hours_status", "EARLY_CLOSE", "NON_STANDARD_MARKET_HOURS"),
        ("holiday_status", "PUBLIC_HOLIDAY", "HOLIDAY_STATUS_NOT_CLEAR"),
        ("liquidity_status", "REDUCED", "LIQUIDITY_NOT_NORMAL"),
        ("spread_status", "ABNORMAL", "SPREAD_STATUS_NOT_NORMAL"),
    ],
)
def test_holidays_early_closes_and_abnormal_conditions_block(field, value, reason):
    payload = evidence()
    payload["pair_status"]["EURUSD"][field] = value
    result = evaluate_market_calendar_gate(
        payload, symbol="EURUSD", family="SWING", now=NOW
    )
    assert result["approved"] is False
    assert reason in result["reasons"]


def test_gate_is_family_and_pair_specific():
    result = evaluate_market_calendar_gate(
        evidence(), symbol="GBPUSD", family="MULTI_DAY", now=NOW
    )
    assert result["approved"] is False
    assert "PAIR_CURRENCY_COVERAGE_INCOMPLETE" in result["reasons"]
    assert "PAIR_MARKET_STATUS_MISSING" in result["reasons"]


def test_invalid_family_and_naive_reference_time_block():
    result = evaluate_market_calendar_gate(
        evidence(), symbol="EURUSD", family="UNKNOWN", now=datetime(2026, 12, 28, 12)
    )
    assert result["approved"] is False
    assert "INVALID_SIGNAL_FAMILY" in result["reasons"]
    assert "REFERENCE_TIME_MUST_BE_AWARE" in result["reasons"]


def test_missing_country_coverage_blocks_even_when_currency_names_are_present():
    payload = evidence(covered_countries=["DE"])
    result = evaluate_market_calendar_gate(
        payload, symbol="EURUSD", family="SCALP", now=NOW
    )
    assert result["approved"] is False
    assert "COUNTRY_COVERAGE_INCOMPLETE" in result["reasons"]


def test_missing_exchange_calendar_coverage_blocks():
    payload = evidence(covered_exchange_calendars=["EUREX"])
    result = evaluate_market_calendar_gate(
        payload, symbol="EURUSD", family="SCALP", now=NOW
    )
    assert result["approved"] is False
    assert "EXCHANGE_CALENDAR_COVERAGE_INCOMPLETE" in result["reasons"]
