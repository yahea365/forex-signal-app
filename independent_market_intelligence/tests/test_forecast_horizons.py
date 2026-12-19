import pytest

from app.research.forecast_horizons import build_family_horizons


def test_m5_horizons_are_duration_aligned_for_all_four_families():
    plan=build_family_horizons("M5")
    assert plan["SCALP"]["horizon_bars"]==3
    assert plan["SWING"]["horizon_bars"]==48
    assert plan["MULTI_DAY"]["horizon_bars"]==576
    assert plan["FUTURE_TURNING_POINT"]["horizon_bars"]==12
    assert all(not row["resolution_limited"] for row in plan.values())


def test_h1_horizons_preserve_family_duration_targets():
    plan=build_family_horizons("H1")
    assert plan["SCALP"]["horizon_bars"]==1
    assert plan["SWING"]["horizon_bars"]==4
    assert plan["MULTI_DAY"]["horizon_bars"]==48
    assert plan["FUTURE_TURNING_POINT"]["horizon_bars"]==1
    assert plan["SCALP"]["resolution_limited"] is True
    assert plan["FUTURE_TURNING_POINT"]["resolution_limited"] is False


def test_coarse_timeframe_discloses_when_one_bar_exceeds_family_target():
    plan=build_family_horizons("D1")
    assert plan["SCALP"]["horizon_bars"]==1
    assert plan["SCALP"]["resolution_limited"] is True
    assert plan["SCALP"]["effective_horizon_seconds"]==86400


def test_unsupported_timeframe_is_rejected():
    with pytest.raises(ValueError,match="unsupported timeframe"):
        build_family_horizons("TICK")
