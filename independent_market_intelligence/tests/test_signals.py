import pytest
from app.signals import SignalStore

def test_directional_signal_requires_valid_data_and_provenance(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    item={"family":"SCALP","symbol":"EURUSD","direction":"BUY","data_status":"VALID"}
    with pytest.raises(ValueError):store.add(item)
    item.update(source="approved-feed",source_timestamp="2026-12-19T10:00:00Z",snapshot_id="snap-001")
    assert store.add(item)["status"]=="ACTIVE"

def test_wait_signal_is_recorded_without_fabricated_price(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    item=store.add({"family":"SWING","symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA"})
    assert item["status"]=="WAIT" and item["reference_price"] is None

def test_four_families_are_separate(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
        store.add({"family":family,"symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA"})
    assert len(store.list())==4


def test_signal_persists_segment_and_tool_identifiers(tmp_path):
    store = SignalStore(str(tmp_path / "segments.db"))
    item = store.add({
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY",
        "data_status": "VALID", "source": "approved-feed",
        "source_timestamp": "2026-12-19T10:00:00Z", "snapshot_id": "snap-segment-1",
        "session": "london", "regime": "trending",
        "event_context": "pre_release", "event_type": "CPI",
        "tool_id": "cpi-surprise-v1",
    })
    assert item["session"] == "LONDON"
    assert item["regime"] == "TRENDING"
    assert item["event_context"] == "PRE_RELEASE"
    assert item["event_type"] == "CPI"
    assert item["tool_id"] == "cpi-surprise-v1"


def test_signal_rejects_invalid_segment_identifiers(tmp_path):
    store = SignalStore(str(tmp_path / "invalid-segments.db"))
    with pytest.raises(ValueError, match="invalid session"):
        store.add({"family": "SCALP", "symbol": "EURUSD", "direction": "WAIT",
                   "data_status": "NO_DATA", "session": "TOKYO_OPEN"})
    with pytest.raises(ValueError, match="event_type"):
        store.add({"family": "SCALP", "symbol": "EURUSD", "direction": "WAIT",
                   "data_status": "NO_DATA", "event_type": ""})


def test_legacy_signal_database_migrates_segment_columns(tmp_path):
    import sqlite3
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE signals(
            id TEXT PRIMARY KEY, created_at TEXT NOT NULL, family TEXT NOT NULL,
            symbol TEXT NOT NULL, direction TEXT NOT NULL, reference_price REAL,
            entry_low REAL, entry_high REAL, stop_loss REAL, targets TEXT NOT NULL,
            horizon TEXT NOT NULL, probability REAL, data_status TEXT NOT NULL,
            rationale TEXT NOT NULL, status TEXT NOT NULL, outcome_note TEXT NOT NULL,
            source TEXT, source_timestamp TEXT, snapshot_id TEXT)""")
    store = SignalStore(str(path))
    item = store.add({"family": "SWING", "symbol": "EURUSD", "direction": "WAIT",
                      "data_status": "NO_DATA"})
    assert item["session"] is None
    assert item["event_type"] is None
