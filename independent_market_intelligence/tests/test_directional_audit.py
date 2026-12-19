import pytest

from app.research.directional_audit import summarize_directional_outcomes


def outcome(family="SCALP", symbol="EURUSD", session="LONDON",
            expected="UP", realized="UP"):
    return {
        "family": family, "symbol": symbol, "session": session,
        "expected_path_direction": expected,
        "realized_path_direction": realized,
        "directional_hit": expected == realized,
        "directional_error_category": "DIRECTIONAL_HIT" if expected == realized else "DIRECTIONAL_MISS_UP_VS_DOWN",
    }


def test_directional_audit_reports_wilson_interval_and_is_descriptive():
    rows = [outcome() for _ in range(80)] + [outcome(expected="UP", realized="DOWN") for _ in range(20)]
    report = summarize_directional_outcomes(rows, min_sample=100)
    group = report["groups"][0]
    assert group["closed_directional_forecasts"] == 100
    assert group["directional_hits"] == 80
    assert group["directional_hit_rate_descriptive"] == 0.8
    assert len(group["wilson_95_interval"]) == 2
    assert group["sample_sufficient_for_review"] is True
    assert group["threshold_change"] == 0.0
    assert group["operational_promotion"] == "DISABLED"
    assert "not trade win rate" in group["interpretation"]


def test_audit_never_mixes_family_pair_or_session():
    report = summarize_directional_outcomes([
        outcome("SCALP", "EURUSD", "LONDON"),
        outcome("SWING", "EURUSD", "LONDON", "DOWN", "UP"),
        outcome("SCALP", "GBPUSD", "LONDON"),
        outcome("SCALP", "EURUSD", "ASIA"),
    ], min_sample=30)
    assert report["group_count"] == 4


def test_missing_expected_direction_is_counted_but_not_scored():
    row = outcome()
    row["expected_path_direction"] = None
    row["directional_hit"] = None
    report = summarize_directional_outcomes([row])
    assert report["scored_outcomes"] == 0
    assert report["ignored_no_direction_forecast"] == 1
    assert report["group_count"] == 0


@pytest.mark.parametrize("bad", [
    {**outcome(), "directional_hit": False},
    {**outcome(), "family": "UNKNOWN"},
    {**outcome(), "realized_path_direction": "SIDEWAYS"},
])
def test_invalid_outcome_contract_rejected(bad):
    with pytest.raises(ValueError):
        summarize_directional_outcomes([bad])


def test_minimum_sample_is_bounded():
    with pytest.raises(ValueError):
        summarize_directional_outcomes([], min_sample=10)

    
def test_audit_separates_issue_time_market_regime_and_behavior():
    a = outcome()
    b = outcome()
    a["market_regime_at_issue"] = "TRENDING"
    a["market_behavior_at_issue"] = "DIRECTIONAL_IMPULSE"
    b["market_regime_at_issue"] = "RANGING"
    b["market_behavior_at_issue"] = "CHOPPY_ROTATION"
    report = summarize_directional_outcomes([a, b], min_sample=30)
    assert report["group_count"] == 2
    scopes = {tuple(sorted(g["scope"].items())) for g in report["groups"]}
    assert any(("market_regime_at_issue", "TRENDING") in scope for scope in scopes)
    assert any(("market_behavior_at_issue", "CHOPPY_ROTATION") in scope for scope in scopes)
