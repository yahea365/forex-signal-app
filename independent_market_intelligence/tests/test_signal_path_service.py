from datetime import datetime, timedelta, timezone

import pytest

from app.data.snapshot_registry import SnapshotRegistry
from app.research.signal_path_service import evaluate_stored_signal_against_snapshot


def _snapshot(snapshot_id, stamp, candles):
    return {
        "snapshot_id": snapshot_id,
        "symbol": "EURUSD",
        "timeframe": "M5",
        "source": "APPROVED_PROVIDER_A",
        "source_timestamp": stamp,
        "source_license_ref": "LICENSE-REF-001",
        "provider_dataset_id": "FX-M5-EURUSD-V1",
        "candles": candles,
    }


def _bar(ts, o, h, l, c):
    return {"timestamp": ts, "open": o, "high": h, "low": l, "close": c}


def _bars(start, first_entry=False):
    base = datetime.fromisoformat(start.replace("Z", "+00:00"))
    rows = []
    for i in range(120):
        ts = (base + timedelta(minutes=5 * i)).isoformat()
        if first_entry and i == 0:
            rows.append(_bar(ts, 1.1005, 1.1010, 1.1000, 1.1007))
        elif first_entry and i == 1:
            rows.append(_bar(ts, 1.1020, 1.1032, 1.1018, 1.1030))
        else:
            rows.append(_bar(ts, 1.1020, 1.1025, 1.1015, 1.1020))
    return rows


def _signal(original):
    return {
        "id": "signal-001",
        "created_at": "2025-01-01T10:00:00+00:00",
        "family": "SCALP",
        "symbol": "EURUSD",
        "direction": "BUY",
        "reference_price": 1.1005,
        "entry_low": 1.1000,
        "entry_high": 1.1010,
        "stop_loss": 1.0980,
        "targets": [1.1030, 1.1050],
        "horizon": "M5",
        "data_status": "VALID",
        "source": "APPROVED_PROVIDER_A",
        "source_timestamp": original["source_timestamp"],
        "snapshot_id": original["snapshot_id"],
    }


def test_path_service_uses_only_same_source_immutable_later_snapshot(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    original = _snapshot("original-001", "2025-01-01T09:55:00Z", _bars("2025-01-01T00:00:00Z"))
    later = _snapshot("later-001", "2025-01-01T20:00:00Z", _bars("2025-01-01T10:05:00Z", first_entry=True))
    registry.save(original)
    registry.save(later)
    result = evaluate_stored_signal_against_snapshot(_signal(original), "later-001", registry)
    assert result["status"] == "HIT_TP"
    assert result["status_mutated"] is False
    assert result["fill_or_net_return"] == "NOT_ESTIMATED"
    assert result["outcome_snapshot_sha256"]


def test_path_service_rejects_different_provider_dataset(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    original = _snapshot("original-001", "2025-01-01T09:55:00Z", _bars("2025-01-01T00:00:00Z"))
    later = _snapshot("later-001", "2025-01-01T20:00:00Z", _bars("2025-01-01T10:05:00Z", first_entry=True))
    later["provider_dataset_id"] = "OTHER-DATASET"
    registry.save(original)
    registry.save(later)
    with pytest.raises(ValueError, match="provider dataset"):
        evaluate_stored_signal_against_snapshot(_signal(original), "later-001", registry)


def test_path_service_rejects_unlicensed_snapshot(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    original = _snapshot("original-001", "2025-01-01T09:55:00Z", _bars("2025-01-01T00:00:00Z"))
    original["source_license_ref"] = ""
    registry.save(original)
    later = _snapshot("later-001", "2025-01-01T20:00:00Z", _bars("2025-01-01T10:05:00Z", first_entry=True))
    registry.save(later)
    with pytest.raises(ValueError, match="license"):
        evaluate_stored_signal_against_snapshot(_signal(original), "later-001", registry)


def test_path_service_rejects_outcome_snapshot_not_after_signal(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    original = _snapshot("original-001", "2025-01-01T09:55:00Z", _bars("2025-01-01T00:00:00Z"))
    later = _snapshot("later-001", "2025-01-01T09:59:00Z", _bars("2025-01-01T00:00:00Z"))
    registry.save(original)
    registry.save(later)
    with pytest.raises(ValueError, match="strictly later"):
        evaluate_stored_signal_against_snapshot(_signal(original), "later-001", registry)
