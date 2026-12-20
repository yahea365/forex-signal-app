import pytest
from app.research.news_intelligence import validate_news_feed, high_impact_release_window

EVENT = {
    "event_id": "us-cpi-2026-01", "timestamp": "2026-01-05T13:30:00Z",
    "currency": "USD", "impact": "HIGH", "title": "CPI",
}


def test_news_feed_validates_asof_provenance_and_impact():
    result = validate_news_feed([EVENT], "2026-01-05T14:00:00Z", True,
                                "provider-x", "dataset-1", "licence-ref")
    assert result["feed_status"] == "VALID_ASOF_COMPLETE"
    assert len(result["high_impact_events"]) == 1
    assert result["signal_voting"] == "FORBIDDEN"


def test_future_news_lookahead_and_missing_provenance_fail_closed():
    future = {**EVENT, "timestamp": "2026-01-05T15:00:00Z"}
    result = validate_news_feed([future], "2026-01-05T14:00:00Z", True,
                                None, "dataset-1", "licence-ref")
    assert result["feed_status"] == "INCOMPLETE_OR_INVALID"
    assert "event_0_future_lookahead" in result["errors"]
    assert result["provenance_fields_present"] is False


def test_incomplete_feed_never_claims_complete_even_if_empty():
    result = validate_news_feed([], "2026-01-05T14:00:00Z", False,
                                "provider-x", "dataset-1", "licence-ref")
    assert result["feed_status"] == "INCOMPLETE_OR_INVALID"


@pytest.mark.parametrize("claimed_complete", ["yes", 1, 0, None, [], {}])
def test_truthy_or_non_boolean_completeness_claim_is_rejected(claimed_complete):
    result = validate_news_feed([EVENT], "2026-01-05T14:00:00Z", claimed_complete,
                                "provider-x", "dataset-1", "licence-ref")
    assert result["feed_status"] == "INCOMPLETE_OR_INVALID"
    assert result["feed_complete_attested"] is False
    assert "feed_completeness_must_be_explicit_boolean_true" in result["errors"]


def test_empty_feed_cannot_claim_calendar_coverage():
    result = validate_news_feed([], "2026-01-05T14:00:00Z", True,
                                "provider-x", "dataset-1", "licence-ref")
    assert result["feed_status"] == "INCOMPLETE_OR_INVALID"
    assert result["feed_complete_attested"] is True
    assert "empty_feed_cannot_prove_calendar_coverage" in result["errors"]


def test_release_window_only_uses_high_impact_events():
    medium = {**EVENT, "impact": "MEDIUM"}
    result = high_impact_release_window([EVENT, medium], "2026-01-05T13:10:00Z")
    assert result["high_impact_window_active"] is True
    assert len(result["events"]) == 1
    assert result["events"][0]["window_state"] == "PRE_RELEASE"


def test_news_timestamp_requires_timezone_and_bad_window_rejected():
    result = validate_news_feed([{**EVENT, "timestamp": "2026-01-05T13:30:00"}],
                                "2026-01-05T14:00:00Z", True,
                                "provider-x", "dataset-1", "licence-ref")
    assert result["feed_status"] == "INCOMPLETE_OR_INVALID"
    assert "event_0_invalid_timestamp" in result["errors"]
    with pytest.raises(ValueError):
        high_impact_release_window([EVENT], "2026-01-05T14:00:00Z", -1, 2)
