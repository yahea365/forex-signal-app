from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.research.turning_point_engine import detect_turning_point_candidates


def _snapshot(side="BUY", confirmed=True, far=False):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    base = 1.1000
    for i in range(60):
        close = base
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close,
            "high": close + 0.0002,
            "low": close - 0.0002,
            "close": close,
        })
    pivot_index = 52
    if side == "BUY":
        # Keep the confirmed reversal close within the engine's declared
        # 1.5-ATR proximity bound; the prior fixture accidentally described
        # a bounce just outside the 1.5-ATR bound from the floor.
        candles[pivot_index]["low"] = base - 0.000205
        candles[pivot_index]["open"] = base - 0.0001
        candles[pivot_index]["close"] = base - 0.0001
        candles[pivot_index]["high"] = base + 0.0001
        candles[53]["low"] = base - 0.00015
        candles[54]["low"] = base - 0.00010
        candles[55]["low"] = base - 0.00005
        candles[56]["low"] = base - 0.00002
        candles[57]["low"] = base - 0.00001
        candles[58]["high"] = base + 0.00015
        candles[58]["close"] = base + 0.00005
        candles[59]["open"] = base + 0.00005
        candles[59]["high"] = base + 0.00035
        candles[59]["low"] = base - 0.00005
        candles[59]["close"] = base + (0.00005 if not confirmed else 0.00030)
        if far:
            candles[59]["close"] = base + 0.0010
            candles[59]["high"] = max(candles[59]["high"], candles[59]["close"])
    else:
        candles[pivot_index]["high"] = base + 0.000205
        candles[pivot_index]["open"] = base + 0.0001
        candles[pivot_index]["close"] = base + 0.0001
        candles[pivot_index]["low"] = base - 0.0001
        candles[53]["high"] = base + 0.00015
        candles[54]["high"] = base + 0.00010
        candles[55]["high"] = base + 0.00005
        candles[56]["high"] = base + 0.00002
        candles[57]["high"] = base + 0.00001
        candles[58]["low"] = base - 0.00015
        candles[58]["close"] = base - 0.00005
        candles[59]["open"] = base - 0.00005
        candles[59]["low"] = base - 0.00035
        candles[59]["high"] = base + 0.00005
        candles[59]["close"] = base - (0.00005 if not confirmed else 0.00030)
        if far:
            candles[59]["close"] = base - 0.0010
            candles[59]["low"] = min(candles[59]["low"], candles[59]["close"])
    return SimpleNamespace(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="licensed-provider", source_timestamp=candles[-1]["timestamp"],
        snapshot_id="turning-point-test", validate=lambda: None,
    )


def test_confirmed_floor_produces_buy_research_candidate():
    result = detect_turning_point_candidates(_snapshot("BUY"))
    assert result["status"] == "CANDIDATES_FOUND"
    candidate = result["candidates"][0]
    assert candidate["direction"] == "BUY"
    assert candidate["turning_point_location"] == "FLOOR"
    assert candidate["location_confirmation"] is True
    assert candidate["reversal_confirmation"] is True
    assert candidate["probability"] is None
    assert candidate["signal_emission"] == "DISABLED"


def test_confirmed_ceiling_produces_sell_research_candidate():
    result = detect_turning_point_candidates(_snapshot("SELL"))
    assert result["status"] == "CANDIDATES_FOUND"
    candidate = result["candidates"][0]
    assert candidate["direction"] == "SELL"
    assert candidate["turning_point_location"] == "CEILING"


def test_unconfirmed_reversal_is_not_promoted_to_candidate():
    result = detect_turning_point_candidates(_snapshot("BUY", confirmed=False))
    assert result["status"] == "NO_CONFIRMED_TURNING_POINT"
    assert result["candidates"] == []


def test_overextended_price_is_not_called_near_the_floor():
    result = detect_turning_point_candidates(_snapshot("BUY", far=True))
    assert result["status"] == "NO_CONFIRMED_TURNING_POINT"


def test_invalid_parameter_and_ohlc_are_rejected():
    with pytest.raises(ValueError, match="pivot_left"):
        detect_turning_point_candidates(_snapshot(), pivot_left=0)
    snapshot = _snapshot()
    bad = list(snapshot.candles)
    bad[-1] = {**bad[-1], "low": bad[-1]["high"] + 1}
    invalid = SimpleNamespace(**{**snapshot.__dict__, "candles": tuple(bad)})
    with pytest.raises(ValueError, match="invalid OHLC"):
        detect_turning_point_candidates(invalid)
