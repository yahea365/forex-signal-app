from datetime import datetime, timedelta, timezone

from app.data.contracts import MarketSnapshot
from app.research.paper_signal_emitter import emit_paper_signal
from app.signals import SignalStore


def make_snapshot():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    candles = []
    price = 1.10
    for index in range(140):
        close = price + 0.0002
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": price,
            "high": close + 0.0001,
            "low": price - 0.0001,
            "close": close,
        })
        price = close
    return MarketSnapshot(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="licensed-test-provider",
        source_timestamp=candles[-1]["timestamp"],
        snapshot_id="snapshot-paper-001",
    )


def candidate(direction="BUY", score=0.8, aligned=True):
    return {
        "family": "SCALP",
        "candidate_direction": direction,
        "diagnostic_priority_score": score,
        "features": {"momentum_alignment": aligned},
    }


def test_emits_directional_unvalidated_paper_signal_with_atr_levels(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    result = emit_paper_signal(make_snapshot(), candidate(), store)
    assert result["status"] == "PAPER_SIGNAL_CREATED"
    signal = store.get(result["signal_id"])
    assert signal["status"] == "ACTIVE"
    assert signal["data_status"] == "VALID"
    assert signal["direction"] == "BUY"
    assert signal["probability"] is None
    assert len(signal["targets"]) == 3
    assert signal["stop_loss"] < signal["reference_price"] < signal["targets"][0]
    assert "UNVALIDATED" in signal["rationale"]
    assert signal["snapshot_id"] == "snapshot-paper-001"


def test_paper_signal_emission_skips_wait_low_score_and_unaligned(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    snapshot = make_snapshot()
    assert emit_paper_signal(snapshot, candidate("WAIT"), store)["status"] == "SKIPPED_NO_DIRECTIONAL_SETUP"
    assert emit_paper_signal(snapshot, candidate(score=0.2), store)["status"] == "SKIPPED_BELOW_EXPERIMENTAL_FILTER"
    assert emit_paper_signal(snapshot, candidate(aligned=False), store)["status"] == "SKIPPED_BELOW_EXPERIMENTAL_FILTER"
    assert store.list() == []


def test_paper_signal_emission_is_idempotent_for_snapshot_family_pair(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    snapshot = make_snapshot()
    first = emit_paper_signal(snapshot, candidate(), store)
    second = emit_paper_signal(snapshot, candidate(), store)
    assert first["status"] == "PAPER_SIGNAL_CREATED"
    assert second["status"] == "ALREADY_EMITTED"
    assert len(store.list()) == 1


def test_sell_signal_levels_are_below_entry_for_targets(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    result = emit_paper_signal(make_snapshot(), candidate("SELL"), store)
    signal = store.get(result["signal_id"])
    assert signal["targets"][0] < signal["reference_price"] < signal["stop_loss"]
