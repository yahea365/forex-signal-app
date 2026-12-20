import pytest
from datetime import datetime, timedelta, timezone
from app.research.event_intelligence import validate_event_calendar, evaluate_pre_release_analogs


def test_future_scheduled_event_is_allowed_when_published_before_asof():
    result = validate_event_calendar([{
        "event_id": "cpi-1", "event_type": "CPI", "scheduled_at": "2026-01-05T13:30:00Z",
        "published_at": "2026-01-01T10:00:00Z", "currency": "USD",
        "impact": "HIGH", "title": "CPI",
    }], "2026-01-05T13:00:00Z", "calendar-vendor", "dataset-1", "licence-1", True)
    assert result["status"] == "VALID_POINT_IN_TIME_EVENT_CALENDAR"
    assert result["high_impact_events"][0]["minutes_to_release"] == 30


def test_future_publication_is_rejected_to_prevent_lookahead():
    result = validate_event_calendar([{
        "event_id": "cpi-1", "event_type": "CPI", "scheduled_at": "2026-01-05T13:30:00Z",
        "published_at": "2026-01-05T13:05:00Z", "currency": "USD",
        "impact": "HIGH", "title": "CPI",
    }], "2026-01-05T13:00:00Z", "calendar-vendor", "dataset-1", "licence-1", True)
    assert result["status"] == "INCOMPLETE_OR_INVALID"
    assert "event_0_lookahead_publication" in result["errors"]


def _history():
    rows = []
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for i in range(40):
        day = start + timedelta(days=i)
        rows.append({
            "event_id": f"hist-{i}", "event_type": "CPI", "currency": "USD",
            "published_at": (day + timedelta(hours=10)).isoformat(),
            "scheduled_at": (day + timedelta(hours=13, minutes=30)).isoformat(),
            "outcome_observed_at": (day + timedelta(hours=13, minutes=35)).isoformat(),
            "feature_vector": {"prior_surprise": i / 10, "rates_change": i / 100},
            "realized_move_bps": 5 if i % 4 else -3,
            "spread_bps": 0.5, "commission_bps": 0.2,
            "slippage_bps": 0.3, "swap_bps": 0,
            "date_cluster": day.date().isoformat(),
        })
    return rows


def test_pre_release_analogs_are_cost_aware_and_never_claim_probability():
    current = {
        "event_type": "CPI", "currency": "USD",
        "published_at": "2026-01-05T10:00:00Z",
        "scheduled_at": "2026-01-05T13:30:00Z",
        "feature_vector": {"prior_surprise": 2.0, "rates_change": 0.2},
    }
    result = evaluate_pre_release_analogs(current, _history(), "2026-01-05T13:00:00Z")
    assert result["analog_count"] == 40
    assert result["all_in_costs_reconciled"] is True
    assert result["estimated_probability"] is None
    assert result["future_outcomes_used"] is False


def test_pre_release_analogs_rejects_future_outcome_lookahead():
    current = {
        "event_type": "CPI", "currency": "USD",
        "published_at": "2026-01-05T10:00:00Z",
        "scheduled_at": "2026-01-05T13:30:00Z",
        "feature_vector": {"prior_surprise": 2.0, "rates_change": 0.2},
    }
    history = _history()
    history[0]["outcome_observed_at"] = "2026-01-05T14:00:00Z"
    result = evaluate_pre_release_analogs(current, history, "2026-01-05T13:00:00Z")
    assert result["rejected_record_counts"]["future_outcome"] == 1
    assert result["future_outcomes_used"] is False


def test_pre_release_analogs_requires_aware_timestamps():
    current = {
        "event_type": "CPI", "currency": "USD",
        "published_at": "2026-01-05T10:00:00",
        "scheduled_at": "2026-01-05T13:30:00Z",
        "feature_vector": {"prior_surprise": 2.0},
    }
    with pytest.raises(ValueError):
        evaluate_pre_release_analogs(current, [], "2026-01-05T13:00:00Z")


def test_pre_release_requires_future_event_and_rejects_outcome_features():
    current = {
        "event_type": "CPI", "currency": "USD",
        "published_at": "2026-01-05T10:00:00Z",
        "scheduled_at": "2026-01-05T13:30:00Z",
        "feature_vector": {"actual_surprise": 0.2},
    }
    with pytest.raises(ValueError, match="feature names"):
        evaluate_pre_release_analogs(current, _history(), "2026-01-05T13:00:00Z")
    current["feature_vector"] = {"prior_surprise": 0.2}
    with pytest.raises(ValueError, match="future scheduled event"):
        evaluate_pre_release_analogs(current, _history(), "2026-01-05T14:00:00Z")
