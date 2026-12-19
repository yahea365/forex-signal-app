from datetime import datetime, timedelta
import pytest
from app.research.phase_timing_store import PhaseTimingStore


def forecast(**changes):
    record = {
        "forecast_id": "timing-001", "issued_at": "2026-12-19T08:00:00+00:00",
        "symbol": "EURUSD", "family": "SWING", "session": "LONDON",
        "anchor_price": 1.1000, "expected_path_direction": "UP",
        "target_price": 1.1020, "invalidation_price": 1.0980, "horizon_bars": 2,
    }
    record.update(changes)
    return record


def bars():
    start = datetime.fromisoformat("2026-12-19T08:05:00+00:00")
    return [
        {"timestamp": (start + timedelta(minutes=5*i)).isoformat(),
         "open": 1.1000, "high": 1.1025 if i else 1.1010,
         "low": 1.0990, "close": 1.1010}
        for i in range(2)
    ]


def test_forecast_is_immutable_and_idempotent(tmp_path):
    store = PhaseTimingStore(str(tmp_path / "ledger.sqlite"))
    assert store.add_forecast(forecast())["inserted"]
    assert store.add_forecast(forecast())["duplicate_ignored"]
    with pytest.raises(ValueError, match="different immutable"):
        store.add_forecast(forecast(target_price=1.1030))


def test_evaluation_persists_and_repeat_returns_same_result(tmp_path):
    store = PhaseTimingStore(str(tmp_path / "ledger.sqlite"))
    store.add_forecast(forecast())
    first = store.evaluate("timing-001", bars())
    second = store.evaluate("timing-001", bars())
    assert first["inserted"]
    assert second["already_evaluated"]
    assert first["outcome"] == second["outcome"]
    assert len(store.list_outcomes()) == 1


def test_unknown_forecast_and_incomplete_horizon_fail_closed(tmp_path):
    store = PhaseTimingStore(str(tmp_path / "ledger.sqlite"))
    with pytest.raises(ValueError, match="unknown forecast"):
        store.evaluate("missing", bars())
    store.add_forecast(forecast())
    with pytest.raises(ValueError, match="horizon is not complete"):
        store.evaluate("timing-001", bars()[:1])
