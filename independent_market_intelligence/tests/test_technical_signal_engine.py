from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

import pytest

from app.research.technical_signal_engine import build_technical_signal


def make_snapshot(direction="BUY"):
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    candles = []
    p = 1.1
    for i in range(130):
        close = p + (0.0001 if direction == "BUY" else -0.0001)
        candles.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": p, "high": max(p, close)+0.0002,
            "low": min(p, close)-0.0002, "close": close,
        })
        p = close
    snap = SimpleNamespace(symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="provider-live", source_timestamp=candles[-1]["timestamp"], snapshot_id="test-snap")
    snap.validate = lambda min_bars=120: None
    return snap


def test_generates_directional_signal_from_real_ohlc_with_three_targets():
    signal = build_technical_signal(make_snapshot(), {
        "family": "SCALP", "candidate_direction": "BUY"
    }, generated_at=datetime(2026, 12, 23, tzinfo=timezone.utc))
    assert signal["status"] == "TECHNICAL_SIGNAL_CANDIDATE"
    assert signal["direction"] == "BUY"
    assert signal["entry"] > signal["stop_loss"]
    assert signal["take_profits"][0] < signal["take_profits"][1] < signal["take_profits"][2]
    assert signal["win_probability"] is None
    assert signal["broker_execution"] == "DISABLED"


def test_wait_does_not_create_a_signal():
    assert build_technical_signal(make_snapshot(), {"family": "SWING", "candidate_direction": "WAIT"}) is None


def test_rejects_unknown_family():
    with pytest.raises(ValueError):
        build_technical_signal(make_snapshot(), {"family": "UNKNOWN", "candidate_direction": "BUY"})


def test_sell_signal_levels_are_correctly_oriented():
    signal = build_technical_signal(make_snapshot("SELL"), {
        "family": "MULTI_DAY", "candidate_direction": "SELL"
    })
    assert signal["entry"] < signal["stop_loss"]
    assert signal["take_profits"][0] > signal["take_profits"][1] > signal["take_profits"][2]
