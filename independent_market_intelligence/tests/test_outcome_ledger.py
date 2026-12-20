from datetime import datetime, timezone, timedelta
import sqlite3
import pytest

from app.research.outcome_ledger import (
    OutcomeLedger, OutcomeLedgerConflict, resolve_fixed_horizon_outcome,
)


def candidate():
    return {
        "candidate_id": "cand-001",
        "family": "SCALP",
        "symbol": "EURUSD",
        "timeframe": "M5",
        "decision_time": "2026-01-01T00:10:00Z",
        "horizon_bars": 2,
        "prediction": {"direction": "BUY", "predicted_return_bps": 4.0},
        "cost_model_bps": {
            "spread_bps": 1.0, "commission_bps": 0.5,
            "slippage_bps": 0.5, "swap_bps": 0.0,
        },
    }


def outcome_snapshot():
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    rows = []
    prices = [1.1000, 1.1001, 1.1002, 1.1003, 1.1004, 1.1005]
    for i, price in enumerate(prices):
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": price, "high": price + 0.0002,
            "low": price - 0.0002, "close": price + 0.0001,
        })
    return {
        "snapshot_id": "later-snapshot", "symbol": "EURUSD", "timeframe": "M5",
        "source_timestamp": "2026-01-01T00:30:00Z",
        "checksum_sha256": "a" * 64, "candles": rows,
    }


def test_ledger_append_and_hash_chain_verify(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    saved = ledger.append("CANDIDATE_REGISTERED", "cand-001", candidate())
    assert saved["status"] == "RECORDED"
    assert ledger.get_candidate("cand-001")["payload"] == candidate()
    assert ledger.verify()["valid"] is True
    assert ledger.verify()["checked"] == 1


def test_ledger_is_idempotent_for_exact_duplicate_and_rejects_mutation(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    first = ledger.append("CANDIDATE_REGISTERED", "cand-001", candidate())
    second = ledger.append("CANDIDATE_REGISTERED", "cand-001", candidate())
    assert second["status"] == "ALREADY_RECORDED"
    assert second["entry_hash"] == first["entry_hash"]
    changed = candidate()
    changed["prediction"] = {"direction": "SELL"}
    with pytest.raises(OutcomeLedgerConflict):
        ledger.append("CANDIDATE_REGISTERED", "cand-001", changed)


def test_ledger_sqlite_prevents_update_and_delete(tmp_path):
    path = str(tmp_path / "outcomes.sqlite3")
    ledger = OutcomeLedger(path)
    ledger.append("CANDIDATE_REGISTERED", "cand-001", candidate())
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE outcome_events SET payload_json='{}' WHERE seq=1")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM outcome_events WHERE seq=1")
    assert ledger.verify()["valid"] is True


def test_ledger_detects_hash_tampering_when_triggers_are_bypassed(tmp_path):
    path = str(tmp_path / "outcomes.sqlite3")
    ledger = OutcomeLedger(path)
    ledger.append("CANDIDATE_REGISTERED", "cand-001", candidate())
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER outcome_events_no_update")
        db.execute("UPDATE outcome_events SET payload_json='{}' WHERE seq=1")
    result = ledger.verify()
    assert result["valid"] is False
    assert result["broken_at_seq"] == 1


def test_resolve_fixed_horizon_uses_only_bars_after_decision():
    result = resolve_fixed_horizon_outcome(candidate(), outcome_snapshot())
    assert result["entry_timestamp"] == "2026-01-01T00:15:00+00:00"
    assert result["exit_timestamp"] == "2026-01-01T00:20:00+00:00"
    assert result["horizon_bars"] == 2
    assert result["gross_return_bps"] > 0
    assert result["net_return_bps"] == pytest.approx(result["gross_return_bps"] - 2.0)
    assert result["direction_correct"] is True


def test_outcome_rejects_snapshot_with_wrong_instrument():
    data = outcome_snapshot()
    data["symbol"] = "GBPUSD"
    with pytest.raises(ValueError, match="does not match"):
        resolve_fixed_horizon_outcome(candidate(), data)


def test_outcome_rejects_unelapsed_horizon():
    data = outcome_snapshot()
    data["candles"] = data["candles"][:4]
    data["source_timestamp"] = "2026-01-01T00:30:00Z"
    with pytest.raises(ValueError, match="horizon has not elapsed"):
        resolve_fixed_horizon_outcome(candidate(), data)


def test_abstention_is_retained_without_fabricated_strategy_return():
    data = candidate()
    data["prediction"] = {"direction": "ABSTAIN"}
    result = resolve_fixed_horizon_outcome(data, outcome_snapshot())
    assert result["status"] == "ABSTENTION_OUTCOME_RECORDED"
    assert result["market_return_bps"] is not None
    assert result["gross_return_bps"] is None
    assert result["net_return_bps"] is None
    assert result["direction_correct"] is None


def test_outcome_requires_timezone_aware_decision_time():
    data = candidate()
    data["decision_time"] = "2026-01-01T00:10:00"
    with pytest.raises(ValueError, match="timezone-aware"):
        resolve_fixed_horizon_outcome(data, outcome_snapshot())


def test_append_fails_closed_after_ledger_tampering(tmp_path):
    path = str(tmp_path / "outcomes.sqlite3")
    ledger = OutcomeLedger(path)
    ledger.append("CANDIDATE_REGISTERED", "cand-001", candidate())
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER outcome_events_no_update")
        db.execute("UPDATE outcome_events SET payload_json='{}' WHERE seq=1")
    with pytest.raises(RuntimeError, match="integrity verification failed"):
        ledger.append("CANDIDATE_REGISTERED", "cand-002", {
            **candidate(), "candidate_id": "cand-002"
        })


def test_candidate_outcome_event_query_returns_only_ordered_pairs(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "ordered-pairs.sqlite3"))
    ledger.append("OUTCOME_RESOLVED", "orphan", {
        "candidate_id": "orphan", "status": "RESOLVED",
        "exit_timestamp": "2026-01-01T00:01:00Z",
    })
    ledger.append("CANDIDATE_REGISTERED", "orphan", {
        "candidate_id": "orphan", "family": "SCALP",
    })
    ledger.append("CANDIDATE_REGISTERED", "valid-pair", {
        "candidate_id": "valid-pair", "family": "SCALP",
    })
    ledger.append("OUTCOME_RESOLVED", "valid-pair", {
        "candidate_id": "valid-pair", "status": "RESOLVED",
        "exit_timestamp": "2026-01-01T00:01:00Z",
    })
    events = ledger.candidate_outcome_events()
    assert [event["candidate_id"] for event in events] == ["valid-pair", "valid-pair"]
    assert [event["event_type"] for event in events] == [
        "CANDIDATE_REGISTERED", "OUTCOME_RESOLVED"
    ]
