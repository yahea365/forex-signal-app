from datetime import datetime, timedelta, timezone

import pytest

from app.research.event_reaction_study import study_event_reactions


def attested_event(published="2026-12-19T10:02:00+00:00", currency="USD"):
    return {
        "provider_id": "OFFICIAL_RELEASE_FEED:BLS_CPI",
        "publication_source_id": "OFFICIAL_RELEASE_FEED:BLS_CPI",
        "evidence_id": "event-cpi-001",
        "publication_evidence_id": "event-cpi-001",
        "event_name": "Consumer Price Index",
        "event_family": "CPI",
        "currency": currency,
        "actual_published_at": published,
        "retrieved_at": "2026-12-19T11:00:00+00:00",
        "publication_time_provenance": {
            "provider_id": "OFFICIAL_RELEASE_FEED:BLS_CPI",
            "evidence_id": "event-cpi-001",
            "source_url": "https://www.bls.gov/feed/cpi.rss",
            "source_field": "pubdate",
            "captured_at": "2026-12-19T11:00:00+00:00",
        },
    }


def candles():
    start = datetime(2026, 12, 19, 9, 55, tzinfo=timezone.utc)
    closes = [1.1000, 1.1000, 1.1010, 1.1020, 1.1015]
    return [
        {"timestamp": (start + timedelta(minutes=5 * i)).isoformat(), "close": close}
        for i, close in enumerate(closes)
    ]


def costs():
    return {"spread": 0.8, "commission": 0.4, "slippage": 0.8, "swap": 0.5}


def test_event_reaction_uses_last_pre_release_close_and_real_post_release_bars():
    result = study_event_reactions(
        candles(), [attested_event()], "EURUSD", [1, 2],
        costs(), "documented broker cost schedule v1",
    )
    assert result["event_count_measured"] == 1
    event = result["events"][0]
    assert event["baseline_close_at"] == "2026-12-19T10:00:00+00:00"
    assert event["first_post_release_close_at"] == "2026-12-19T10:05:00+00:00"
    assert event["horizons"][0]["status"] == "MEASURED"
    assert event["horizons"][0]["signed_move_bps"] > 0
    assert event["horizons"][0]["movement_exceeds_cost"] is True
    assert result["operational_promotion"] == "DISABLED"


def test_event_reaction_never_invents_missing_future_bars():
    result = study_event_reactions(
        candles()[:3], [attested_event()], "EURUSD", [1, 3],
        costs(), "test costs",
    )
    assert result["events"][0]["horizons"][0]["status"] == "MEASURED"
    assert result["events"][0]["horizons"][1]["status"] == "INSUFFICIENT_FUTURE_BARS"
    assert result["summaries"][1]["sample_size"] == 0


def test_event_reaction_rejects_missing_or_invalid_publication_provenance():
    event = attested_event()
    event["publication_time_provenance"]["source_url"] = "http://example.com/feed"
    result = study_event_reactions(
        candles(), [event], "EURUSD", [1], costs(), "test costs",
    )
    assert result["event_count_measured"] == 0
    assert result["event_count_rejected_or_unmatched"] == 1


def test_event_reaction_filters_other_currency_and_requires_explicit_costs():
    result = study_event_reactions(
        candles(), [attested_event(currency="GBP")], "EURUSD", [1],
        costs(), "test costs",
    )
    assert result["event_count_measured"] == 0
    with pytest.raises(ValueError, match="cost_components_bps"):
        study_event_reactions(
            candles(), [attested_event()], "EURUSD", [1],
            {"spread": 1.0}, "test costs",
        )


def test_event_reaction_rejects_bar_open_semantics_and_naive_timestamps():
    with pytest.raises(ValueError, match="BAR_CLOSE"):
        study_event_reactions(
            candles(), [attested_event()], "EURUSD", [1], costs(),
            "test costs", timestamp_semantics="BAR_OPEN",
        )
    broken = candles()
    broken[1]["timestamp"] = "2026-12-19T10:00:00"
    with pytest.raises(ValueError, match="timezone-aware"):
        study_event_reactions(
            broken, [attested_event()], "EURUSD", [1], costs(), "test costs",
        )


def test_event_reaction_rejects_non_integer_horizon_without_internal_error():
    with pytest.raises(ValueError, match="horizon"):
        study_event_reactions(
            candles(), [attested_event()], "EURUSD", [1, [2]],
            costs(), "test costs",
        )


def test_event_reaction_reports_pre_event_drift_and_grouped_summaries():
    result = study_event_reactions(
        candles(), [attested_event()], "EURUSD", [1, 2],
        costs(), "test costs", pre_event_lookback_bars=1,
    )
    event = result["events"][0]
    assert event["pre_event_drift"]["status"] == "MEASURED"
    assert event["pre_event_drift"]["lookback_bars"] == 1
    assert result["pre_event_policy"] == "LAST_CLOSE_N_BARS_BEFORE_BASELINE"
    grouped = result["grouped_summaries"]
    assert any(item["event_family"] == "CPI" and item["currency"] == "USD"
               and item["horizon_bars"] == 1 and item["sample_size"] == 1
               for item in grouped)


def test_overlapping_release_windows_are_flagged_as_dependent_and_duplicates_deduplicated():
    first = attested_event()
    second = attested_event(published="2026-12-19T10:03:00+00:00")
    second["evidence_id"] = "event-cpi-002"
    second["publication_evidence_id"] = "event-cpi-002"
    second["publication_time_provenance"]["evidence_id"] = "event-cpi-002"
    second["event_name"] = "Consumer Price Index revision"
    result = study_event_reactions(
        candles(), [first, second, first], "EURUSD", [1, 2],
        costs(), "test costs",
    )
    assert result["event_count_measured"] == 2
    assert result["events"][0]["overlapping_event_count"] == 1
    assert result["events"][1]["overlapping_event_count"] == 1
    assert result["overlap_diagnostics"]["events_with_overlapping_windows"] == 2
    assert result["events"][0]["independent_observation"] is False
    assert result["grouped_summaries"][0]["independence_warning"] == "EVENTS_MAY_BE_CLUSTERED_OR_CONFOUNDED"


def test_pre_event_window_is_explicitly_missing_when_history_is_too_short():
    result = study_event_reactions(
        candles(), [attested_event()], "EURUSD", [1],
        costs(), "test costs", pre_event_lookback_bars=3,
    )
    assert result["events"][0]["pre_event_drift"]["status"] == "INSUFFICIENT_PRE_EVENT_BARS"


def test_pre_event_lookback_must_be_bounded_integer():
    with pytest.raises(ValueError, match="pre_event_lookback_bars"):
        study_event_reactions(
            candles(), [attested_event()], "EURUSD", [1],
            costs(), "test costs", pre_event_lookback_bars=True,
        )
