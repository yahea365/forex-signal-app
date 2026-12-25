from datetime import datetime, timedelta, timezone

import pytest

from app.data.contracts import MarketSnapshot
from app.research.live_signal_emitter import emit_live_data_signal
from app.signals import SignalStore


def make_snapshot():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    candles = []
    price = 1.10
    for index in range(140):
        close = price + 0.0002
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": price, "high": close + 0.0001,
            "low": price - 0.0001, "close": close,
        })
        price = close
    return MarketSnapshot(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="BIQUOTE_PUBLIC_OHLC",
        source_timestamp=candles[-1]["timestamp"],
        snapshot_id="live-snapshot-001",
    )


def make_plan(direction="BUY"):
    entry = 1.12
    risk = 0.0015
    sign = 1 if direction == "BUY" else -1
    return {
        "family": "SCALP", "symbol": "EURUSD", "direction": direction,
        "snapshot_id": "live-snapshot-001", "timeframe": "M5",
        "entry": entry, "stop_loss": entry - sign * risk,
        "take_profits": [entry + sign * risk * n for n in (1, 2, 3)],
        "risk_distance": risk, "atr_14": 0.001,
        "live_quote": {
            "provider_id": "BIQUOTE_PUBLIC_MT5_FEED",
            "bid": 1.1199, "ask": 1.12,
            "timestamp": "2026-12-24T12:00:00+00:00",
            "age_seconds": 2.0, "freshness": "FRESH",
            "entry_side": "ASK" if direction == "BUY" else "BID",
        },
    }


def test_emits_live_quote_anchored_signal_card(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    result = emit_live_data_signal(make_snapshot(), make_plan(), store)
    assert result["status"] == "LIVE_DATA_SIGNAL_CARD_CREATED"
    signal = store.get(result["signal_id"])
    assert signal["direction"] == "BUY"
    assert signal["reference_price"] == 1.12
    assert signal["probability"] is None
    assert signal["data_status"] == "VALID"
    assert signal["tool_id"] == "imi-live-technical-v1"
    assert "UNVALIDATED STRATEGY EDGE" in signal["rationale"]


def test_sell_signal_uses_bid_and_correct_level_geometry(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    plan = make_plan("SELL")
    plan["entry"] = plan["live_quote"]["bid"]
    plan["stop_loss"] = plan["entry"] + 0.0015
    plan["take_profits"] = [plan["entry"] - 0.0015 * n for n in (1, 2, 3)]
    result = emit_live_data_signal(make_snapshot(), plan, store)
    assert result["status"] == "LIVE_DATA_SIGNAL_CARD_CREATED"
    signal = store.get(result["signal_id"])
    assert signal["reference_price"] == plan["live_quote"]["bid"]
    assert signal["targets"][0] > signal["targets"][1] > signal["targets"][2]


def test_stale_quote_never_emits_signal(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    plan = make_plan()
    plan["live_quote"]["age_seconds"] = 181
    assert emit_live_data_signal(make_snapshot(), plan, store)["status"] == "SKIPPED_LIVE_QUOTE_STALE"
    assert store.list() == []


def test_emission_is_idempotent_for_snapshot_family_pair(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    snapshot = make_snapshot()
    plan = make_plan()
    first = emit_live_data_signal(snapshot, plan, store)
    second = emit_live_data_signal(snapshot, plan, store)
    assert first["status"] == "LIVE_DATA_SIGNAL_CARD_CREATED"
    assert second["status"] == "ALREADY_EMITTED"
    assert len(store.list()) == 1


def test_mismatched_entry_side_is_rejected(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    plan = make_plan()
    plan["live_quote"]["entry_side"] = "BID"
    with pytest.raises(ValueError, match="entry side"):
        emit_live_data_signal(make_snapshot(), plan, store)
