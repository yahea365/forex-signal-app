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
