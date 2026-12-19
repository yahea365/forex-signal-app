from app.research.event_state import derive_event_state
import pytest

AS_OF = "2026-12-19T10:00:00Z"
RETRIEVED = "2026-12-19T09:59:00Z"


def event(**overrides):
    row = {
        "evidence_id": "EV-1", "provider_id": "FINNHUB", "currency": "USD",
        "impact": "HIGH", "event_name": "Employment report",
        "scheduled_at": "2026-12-19T10:00:00Z", "actual": 100,
    }
    row.update(overrides)
    return row


def derive(records, **kwargs):
    return derive_event_state(
        symbol="EURUSD", as_of_timestamp=AS_OF, calendar_records=records,
        calendar_source="FINNHUB", calendar_retrieved_at=RETRIEVED, **kwargs,
    )


def test_schedule_at_snapshot_time_is_release_window_not_confirmed_release():
    result = derive([event()])
    assert result["state"] == "RELEASE_WINDOW"
    assert result["events"][0]["actual_published_at"] is None
    assert result["news_tool_policy"] == "CALENDAR_CONTEXT_ONLY"


def test_actual_value_does_not_substitute_for_publication_timestamp():
    result = derive([event(scheduled_at="2026-12-19T09:50:00Z")])
    assert result["state"] == "UNKNOWN"
    assert result["events"][0]["state"] == "RELEASE_TIME_UNVERIFIED"
    assert result["news_tool_policy"] == "BLOCKED"


def test_explicit_actual_publication_time_confirms_post_release():
    result = derive([event(scheduled_at="2026-12-19T09:00:00Z",
                           actual_published_at="2026-12-19T09:50:00Z",
                           publication_time_provenance={
                               "provider_id":"FINNHUB","evidence_id":"EV-1",
                               "source_url":"https://example.com/economic-release",
                               "source_field":"published_at",
                               "captured_at":"2026-12-19T09:55:00Z",
                           })])
    assert result["state"] == "POST_RELEASE"
    assert result["news_tool_policy"] == "RELEASE_RESEARCH_ONLY"


def test_unattested_publication_timestamp_cannot_confirm_post_release():
    result = derive([event(scheduled_at="2026-12-19T09:00:00Z",
                           actual_published_at="2026-12-19T09:50:00Z")])
    assert result["state"] == "UNKNOWN"
    assert result["news_tool_policy"] == "BLOCKED"
    assert "RECORD_0_PUBLICATION_PROVENANCE_MISSING" in result["uncertainty_reasons"]


def test_publication_after_snapshot_is_not_visible_to_historical_snapshot():
    result = derive([event(scheduled_at="2026-12-19T09:00:00Z",
                           actual_published_at="2026-12-19T10:01:00Z")])
    assert result["state"] == "UNKNOWN"
    assert result["relevant_event_count"] == 0


def test_calendar_retrieved_after_snapshot_blocks_both_tool_families():
    result = derive_event_state(
        symbol="EURUSD", as_of_timestamp=AS_OF, calendar_records=[event()],
        calendar_source="FINNHUB", calendar_retrieved_at="2026-12-19T10:01:00Z",
    )
    assert result["state"] == "UNKNOWN"
    assert result["news_tool_policy"] == "BLOCKED"
    assert result["normal_market_tool_policy"] == "BLOCKED"


def test_upcoming_high_impact_event_enters_pre_event_window():
    result = derive([event(scheduled_at="2026-12-19T10:10:00Z")])
    assert result["state"] == "PRE_EVENT"
    assert result["normal_market_tool_policy"] == "CONTEXT_ONLY"


def test_no_relevant_event_is_normal_and_low_impact_is_ignored():
    result = derive([event(impact="LOW")])
    assert result["state"] == "NORMAL"
    assert result["normal_market_tool_policy"] == "ALLOWED"
    assert result["news_tool_policy"] == "BLOCKED"


def test_currency_and_source_are_scoped():
    result = derive([event(currency="JPY"), event(evidence_id="EV-2", provider_id="OTHER")])
    assert result["state"] == "UNKNOWN"
    assert result["normal_market_tool_policy"] == "BLOCKED"


def test_invalid_naive_timestamp_fails_closed_and_invalid_window_is_rejected():
    result = derive([event(scheduled_at="2026-12-19T10:00:00")])
    assert result["state"] == "UNKNOWN"
    assert result["normal_market_tool_policy"] == "BLOCKED"
    with pytest.raises(ValueError):
        derive([], pre_event_window_seconds=-1)


def test_invalid_symbol_is_rejected():
    with pytest.raises(ValueError):
        derive_event_state(
            symbol="EUR", as_of_timestamp=AS_OF, calendar_records=[],
            calendar_source="FINNHUB", calendar_retrieved_at=RETRIEVED,
        )


def test_any_unresolved_relevant_record_blocks_normal_state_even_with_clean_event():
    result = derive([
        event(impact="LOW"),
        event(evidence_id="EV-2", provider_id="UNEXPECTED_SOURCE"),
    ])
    assert result["state"] == "UNKNOWN"
    assert result["normal_market_tool_policy"] == "BLOCKED"


def test_unknown_impact_is_not_silently_treated_as_low_or_normal():
    result = derive([event(impact="UNKNOWN")])
    assert result["state"] == "UNKNOWN"
    assert result["news_tool_policy"] == "BLOCKED"
    assert result["normal_market_tool_policy"] == "BLOCKED"
