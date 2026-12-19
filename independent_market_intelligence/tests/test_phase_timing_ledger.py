from datetime import datetime, timedelta

import pytest

from app.research.phase_timing_ledger import evaluate_phase_timing, validate_phase_levels


def forecast(**overrides):
    row = {
        "forecast_id": "phase-01", "issued_at": "2026-12-19T08:00:00+00:00",
        "symbol": "EURUSD", "family": "SWING", "session": "LONDON",
        "anchor_price": 1.1000, "expected_path_direction": "UP",
        "target_price": 1.1020, "invalidation_price": 1.0980,
        "horizon_bars": 3,
    }
    row.update(overrides)
    return row


def bars(ranges, start="2026-12-19T08:05:00+00:00"):
    t = datetime.fromisoformat(start)
    return [{
        "timestamp": (t + timedelta(minutes=5*i)).isoformat(),
        "open": lo, "high": hi, "low": lo, "close": hi,
    } for i, (lo, hi) in enumerate(ranges)]


def test_target_first_touch_and_time_are_recorded():
    out = evaluate_phase_timing(forecast(), bars([
        (1.0990, 1.1005), (1.1005, 1.1022), (1.1000, 1.1010)
    ]))
    assert out["first_touch_sequence"] == "TARGET_TOUCHED_NO_INVALIDATION"
    assert out["target_first_touch_bar"] == 2
    assert out["time_to_target_bars"] == 2
    assert out["invalidation_first_touch_bar"] is None


def test_invalidation_first_touch():
    out = evaluate_phase_timing(forecast(), bars([
        (1.0978, 1.0990), (1.0990, 1.1000), (1.1000, 1.1025)
    ]))
    assert out["first_touch_sequence"] == "INVALIDATION_FIRST"
    assert out["invalidation_first_touch_bar"] == 1
    assert out["target_first_touch_bar"] == 3


def test_same_candle_touch_is_ambiguous_not_ordered():
    out = evaluate_phase_timing(forecast(), bars([
        (1.0990, 1.1000), (1.0975, 1.1025), (1.0990, 1.1000)
    ]))
    assert out["first_touch_sequence"] == "AMBIGUOUS_SAME_OHLC_BAR"
    assert out["same_bar_intrabar_order"] == "UNRESOLVABLE_FROM_OHLC"


def test_neither_level_touched():
    out = evaluate_phase_timing(forecast(), bars([
        (1.0990, 1.1010), (1.0990, 1.1010), (1.0990, 1.1010)
    ]))
    assert out["first_touch_sequence"] == "NEITHER_LEVEL_TOUCHED"
    assert out["time_to_target_bars"] is None
    assert out["time_to_invalidation_bars"] is None


def test_requires_explicit_direction_and_valid_issue_geometry():
    with pytest.raises(ValueError, match="expected_path_direction"):
        validate_phase_levels(forecast(expected_path_direction=None))
    with pytest.raises(ValueError, match="expected direction"):
        validate_phase_levels(forecast(target_price=1.0990))
    with pytest.raises(ValueError, match="opposite"):
        validate_phase_levels(forecast(invalidation_price=1.1010))


def test_rejects_incomplete_horizon_and_lookahead():
    with pytest.raises(ValueError, match="horizon is not complete"):
        evaluate_phase_timing(forecast(), bars([(1.099, 1.100), (1.099, 1.100)]))
    early = bars([(1.099, 1.100), (1.099, 1.100), (1.099, 1.100)])
    early[0]["timestamp"] = "2026-12-19T07:59:00+00:00"
    with pytest.raises(ValueError, match="strictly after"):
        evaluate_phase_timing(forecast(), early)


def test_rejects_bad_ohlc_and_nonchronological_bars():
    bad = bars([(1.099, 1.100), (1.099, 1.100), (1.099, 1.100)])
    bad[0]["high"] = 1.0
    with pytest.raises(ValueError, match="inconsistent OHLC"):
        evaluate_phase_timing(forecast(), bad)
    unordered = bars([(1.099, 1.100), (1.099, 1.100), (1.099, 1.100)])
    unordered[2]["timestamp"] = unordered[1]["timestamp"]
    with pytest.raises(ValueError, match="chronological"):
        evaluate_phase_timing(forecast(), unordered)


def test_same_bar_later_touch_does_not_erase_known_first_touch():
    out = evaluate_phase_timing(forecast(), bars([
        (1.1005, 1.1022), (1.0975, 1.1025), (1.0990, 1.1010)
    ]))
    assert out["first_touch_sequence"] == "TARGET_FIRST"
    assert out["target_first_touch_bar"] == 1
    assert out["invalidation_first_touch_bar"] == 2
    assert out["same_bar_intrabar_order"] is None


def test_downward_forecast_target_and_invalidation_geometry():
    row = forecast(expected_path_direction="DOWN", target_price=1.0980,
                  invalidation_price=1.1020)
    validate_phase_levels(row)
    out = evaluate_phase_timing(row, bars([
        (1.1000, 1.1005), (1.0975, 1.0990), (1.1000, 1.1005)
    ]))
    assert out["first_touch_sequence"] == "TARGET_TOUCHED_NO_INVALIDATION"
    assert out["target_first_touch_bar"] == 2


def test_one_explicit_level_is_supported_and_extra_bars_are_outside_horizon():
    row = forecast(invalidation_price=None)
    candles = bars([(1.0990, 1.1005), (1.1005, 1.1022), (1.0975, 1.1030)])
    out = evaluate_phase_timing(row, candles)
    assert out["target_first_touch_bar"] == 2
    assert out["invalidation_first_touch_bar"] is None
    assert out["evaluated_through"] == candles[2]["timestamp"]


@pytest.mark.parametrize(("actual_bar", "label", "error"), [
    (1, "EARLY", -1),
    (2, "ON_TIME_WITHIN_TOLERANCE", 0),
    (3, "LATE", 1),
])
def test_expected_target_arrival_timing_error(actual_bar, label, error):
    row = forecast(expected_target_touch_bar=2)
    ranges = [(1.0990, 1.1005)] * 3
    ranges[actual_bar - 1] = (1.1005, 1.1022)
    out = evaluate_phase_timing(row, bars(ranges))
    assert out["target_timing_error_bars"] == error
    assert out["target_timing_label"] == label


def test_timing_tolerance_is_explicit_and_target_missing_is_not_scored():
    row = forecast(expected_target_touch_bar=2, timing_tolerance_bars=1)
    out = evaluate_phase_timing(row, bars([
        (1.0990, 1.1005), (1.0990, 1.1005), (1.1005, 1.1022)
    ]))
    assert out["target_timing_error_bars"] == 1
    assert out["target_timing_label"] == "ON_TIME_WITHIN_TOLERANCE"
    no_touch = evaluate_phase_timing(forecast(expected_target_touch_bar=2), bars([
        (1.0990, 1.1005), (1.0990, 1.1005), (1.0990, 1.1005)
    ]))
    assert no_touch["target_timing_error_bars"] is None
    assert no_touch["target_timing_label"] == "NOT_EVALUABLE_TARGET_NOT_TOUCHED"


@pytest.mark.parametrize("bad_bar", [0, -1, 4, True, 1.5])
def test_rejects_expected_target_bar_outside_horizon_or_non_integer(bad_bar):
    with pytest.raises(ValueError, match="within the forecast horizon"):
        validate_phase_levels(forecast(expected_target_touch_bar=bad_bar))


def test_rejects_negative_timing_tolerance_and_targetless_timing():
    with pytest.raises(ValueError, match="non-negative integer"):
        validate_phase_levels(forecast(timing_tolerance_bars=-1))
    with pytest.raises(ValueError, match="requires an explicit target_price"):
        validate_phase_levels(forecast(target_price=None, expected_target_touch_bar=2))
