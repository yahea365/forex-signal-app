from datetime import datetime, timedelta, timezone

import pytest

from app.research.central_brain import (
    FAMILIES, analyze_context, forecast_path, market_session, run_central_brain,
)


def candles_for(symbol="EURUSD", count=100, slope=0.00015):
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = []
    price = 1.10 if symbol != "USDJPY" else 150.0
    for i in range(count):
        close = price * (1 + slope * i)
        open_ = price * (1 + slope * max(0, i - 1))
        high = max(open_, close) * 1.0002
        low = min(open_, close) * 0.9998
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": open_, "high": high, "low": low, "close": close,
        })
    return rows


def test_session_uses_timezone_aware_timestamp_and_reports_overlap():
    assert market_session("2026-12-19T14:00:00Z") == "LONDON_NEW_YORK_OVERLAP"
    with pytest.raises(ValueError):
        market_session("2026-12-19T14:00:00")


def test_context_and_path_scenarios_are_bounded_and_labeled_research_only():
    rows = candles_for()
    context, features = analyze_context("EURUSD", rows)
    path = forecast_path(context, features)
    assert context.symbol == "EURUSD"
    assert context.observations == len(rows)
    assert len(path["central_path"]) == 3
    assert path["status"] == "RESEARCH_ONLY_UNVALIDATED"
    assert path["invalidation_band"][0] < path["reference_price"] < path["invalidation_band"][1]


def test_central_brain_keeps_four_families_independent_and_no_forced_signals():
    result = run_central_brain({
        "EURUSD": candles_for("EURUSD"),
        "GBPUSD": candles_for("GBPUSD", slope=0.0001),
        "USDJPY": candles_for("USDJPY", slope=-0.0001),
    })
    assert result["trading"] == "DISABLED"
    assert len(result["family_assessments"]) == 12
    assert set(result["family_counts"]) == set(FAMILIES)
    assert result["candidate_budget"]["selected"] <= 12
    assert result["cross_pair_context"]["policy"] == "CONTEXT_ONLY_NO_HARD_VETO"
    assert result["cross_pair_context"]["consensus"] == "USD_WEAK"
    assert result["cross_pair_context"]["agreement_ratio"] == 1.0
    assert set(result["future_path_scenarios"]) == {"EURUSD", "GBPUSD", "USDJPY"}


def test_central_brain_rejects_bad_or_insufficient_data():
    with pytest.raises(ValueError):
        run_central_brain({"EURUSD": candles_for(count=30)})
    with pytest.raises(ValueError):
        run_central_brain({"AUDUSD": candles_for()})


def test_candidate_budget_does_not_force_signals():
    flat = candles_for(slope=0.0)
    result = run_central_brain({"EURUSD": flat})
    assert result["candidate_budget"]["selected"] == 0



def test_behavioral_engine_detects_expansion_rejection_and_raises_stress():
    rows = candles_for()
    for row in rows[-10:]:
        center = row["close"]
        row["high"] = center * 1.0015
        row["low"] = center * 0.9985
    context, features = analyze_context("EURUSD", rows)
    assert context.behavior == "EXPANSION_WITH_REJECTION"
    assert context.market_stress >= 65
    result = run_central_brain({"EURUSD": rows})
    assessments = result["family_assessments"]
    assert all(item["threshold"] >= 61 for item in assessments)


def test_behavioral_profile_reports_momentum_range_and_wick_metrics():
    result = run_central_brain({"EURUSD": candles_for()})
    profile = result["behavioral_profiles"]["EURUSD"]
    assert profile["behavior"] in {
        "DIRECTIONAL_IMPULSE", "MIXED_TRANSITION", "RANGE_COMPRESSION",
        "WICK_REJECTION", "CHOPPY_ROTATION", "EXPANSION_WITH_REJECTION"
    }
    assert 0 <= profile["wick_rejection_ratio"] <= 1
    assert profile["range_expansion_ratio"] >= 0
    assert isinstance(profile["momentum_shift"], float)
