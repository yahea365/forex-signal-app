import pytest

from app.research.forecast_error_diagnostics import build_forecast_error_diagnostics


def outcome(family="SCALP", session="LONDON", hit=False):
    return {"family": family, "symbol": "EURUSD", "session": session,
            "market_regime_at_issue": "TRENDING", "timeframe": "M5",
            "directional_hit": hit}


def test_forecast_errors_are_grouped_without_cross_family_or_session_pooling():
    rows = [outcome(hit=False) for _ in range(6)]
    rows += [outcome(hit=True) for _ in range(4)]
    rows += [outcome(family="FUTURE_TURNING_POINT", hit=False) for _ in range(5)]
    rows += [outcome(session="ASIA", hit=False) for _ in range(3)]
    result = build_forecast_error_diagnostics(rows)
    assert result["context_count"] == 3
    assert result["scored_forecast_count"] == 18
    groups = {(x["family"], x["session"]): x for x in result["diagnostics"]}
    assert groups[("SCALP", "LONDON")]["directional_forecast_miss_count"] == 6
    assert groups[("FUTURE_TURNING_POINT", "LONDON")]["directional_forecast_evaluation_count"] == 5


def test_unscored_forecasts_are_not_counted_as_hits_or_misses():
    result = build_forecast_error_diagnostics([
        {**outcome(), "directional_hit": None},
        outcome(hit=True),
    ])
    assert result["scored_forecast_count"] == 1
    assert result["diagnostics"][0]["directional_forecast_miss_count"] == 0


def test_invalid_forecast_outcome_context_or_hit_type_is_rejected():
    with pytest.raises(ValueError):
        build_forecast_error_diagnostics([outcome(family="UNKNOWN")])
    with pytest.raises(ValueError):
        build_forecast_error_diagnostics([{**outcome(), "directional_hit": "false"}])
