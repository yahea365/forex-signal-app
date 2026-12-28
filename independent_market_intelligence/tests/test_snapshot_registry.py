from datetime import datetime, timezone, timedelta
import pytest
from app.data.snapshot_registry import SnapshotRegistry, SnapshotConflict

def payload(snapshot_id="snapshot-001", n=120):
    start=datetime(2026,1,1,tzinfo=timezone.utc); candles=[]; price=1.1
    for i in range(n):
        close=price*1.0001
        candles.append({"timestamp":(start+timedelta(minutes=5*i)).isoformat(),
            "open":price,"high":close*1.0001,"low":price*0.9999,"close":close})
        price=close
    return {"snapshot_id":snapshot_id,"symbol":"eurusd","timeframe":"m5",
        "source":"independent-provider","source_timestamp":"2026-12-19T10:00:00Z","candles":candles}

def test_snapshot_is_persisted_and_checksum_verified(tmp_path):
    registry=SnapshotRegistry(str(tmp_path/"snapshots.db"))
    saved=registry.save(payload())
    loaded=registry.get("snapshot-001")
    assert saved["status"]=="STORED"
    assert loaded["checksum_sha256"]==saved["checksum_sha256"]
    assert len(loaded["candles"])==120
    assert registry.list()[0]["snapshot_id"]=="snapshot-001"

def test_identical_snapshot_is_idempotent(tmp_path):
    registry=SnapshotRegistry(str(tmp_path/"snapshots.db"))
    first=registry.save(payload()); second=registry.save(payload())
    assert first["checksum_sha256"]==second["checksum_sha256"]
    assert second["status"]=="ALREADY_STORED"

def test_snapshot_id_cannot_be_overwritten(tmp_path):
    registry=SnapshotRegistry(str(tmp_path/"snapshots.db")); registry.save(payload())
    changed=payload(); changed["candles"][0]["close"]*=1.001
    changed["candles"][0]["high"]=max(changed["candles"][0]["high"],changed["candles"][0]["close"]*1.0001)
    with pytest.raises(SnapshotConflict): registry.save(changed)

def test_snapshot_rejects_naive_source_timestamp(tmp_path):
    data=payload(); data["source_timestamp"]="2026-12-19T10:00:00"
    with pytest.raises(ValueError): SnapshotRegistry(str(tmp_path/"snapshots.db")).save(data)

def test_snapshot_rejects_non_monotonic_candles(tmp_path):
    data=payload(); data["candles"][10]["timestamp"]=data["candles"][0]["timestamp"]
    with pytest.raises(ValueError): SnapshotRegistry(str(tmp_path/"snapshots.db")).save(data)

def test_snapshot_rejects_non_finite_ohlc(tmp_path):
    data=payload(); data["candles"][0]["close"]=float("nan")
    with pytest.raises(ValueError): SnapshotRegistry(str(tmp_path/"snapshots.db")).save(data)


def test_snapshot_rejects_source_timestamp_before_latest_candle(tmp_path):
    data=payload()
    data["source_timestamp"]="2026-01-01T00:05:00Z"
    with pytest.raises(ValueError,match="cannot precede"):
        SnapshotRegistry(str(tmp_path/"snapshots.db")).save(data)


def test_snapshot_persists_license_and_provider_dataset_provenance(tmp_path):
    data=payload()
    data["source_license_ref"]="contract-2026-001"
    data["provider_dataset_id"]="eurusd-m5-history-v3"
    registry=SnapshotRegistry(str(tmp_path/"snapshots.db"))
    registry.save(data)
    loaded=registry.get(data["snapshot_id"])
    assert loaded["source_license_ref"]=="contract-2026-001"
    assert loaded["provider_dataset_id"]=="eurusd-m5-history-v3"


def test_snapshot_ledger_rejects_update_and_delete(tmp_path):
    import sqlite3
    registry = SnapshotRegistry(str(tmp_path / "immutable.db"))
    registry.save(payload())
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE market_snapshots SET source='tampered' WHERE snapshot_id='snapshot-001'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM market_snapshots WHERE snapshot_id='snapshot-001'")


def test_snapshot_read_detects_tampering_even_if_trigger_is_bypassed(tmp_path):
    import json
    import sqlite3
    registry = SnapshotRegistry(str(tmp_path / "tamper.db"))
    registry.save(payload())
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER market_snapshots_no_update")
        row = db.execute("SELECT payload_json FROM market_snapshots WHERE snapshot_id='snapshot-001'").fetchone()
        changed = json.loads(row[0])
        changed["source"] = "tampered-provider"
        db.execute("UPDATE market_snapshots SET payload_json=? WHERE snapshot_id='snapshot-001'",
                   (json.dumps(changed, sort_keys=True, separators=(",", ":"), ensure_ascii=False),))
    with pytest.raises(RuntimeError, match="checksum verification"):
        registry.get("snapshot-001")


def test_snapshot_read_rejects_schema_invalid_payload_even_if_checksum_is_recomputed(tmp_path):
    import hashlib
    import json
    import sqlite3
    registry = SnapshotRegistry(str(tmp_path / "schema-tamper.db"))
    registry.save(payload())
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER market_snapshots_no_update")
        row = db.execute("SELECT payload_json FROM market_snapshots WHERE snapshot_id='snapshot-001'").fetchone()
        changed = json.loads(row[0])
        changed["candles"][0]["high"] = 0.1
        encoded = json.dumps(changed,sort_keys=True,separators=(",",":"),
                             ensure_ascii=False,allow_nan=False)
        checksum = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        db.execute("UPDATE market_snapshots SET payload_json=?,checksum_sha256=? WHERE snapshot_id='snapshot-001'",
                   (encoded,checksum))
    with pytest.raises(RuntimeError,match="schema or JSON integrity"):
        registry.get("snapshot-001")


def test_snapshot_read_checks_indexed_metadata_against_payload(tmp_path):
    import sqlite3
    registry = SnapshotRegistry(str(tmp_path / "index-tamper.db"))
    registry.save(payload())
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER market_snapshots_no_update")
        db.execute("UPDATE market_snapshots SET symbol='GBPUSD' WHERE snapshot_id='snapshot-001'")
    with pytest.raises(RuntimeError,match="indexed metadata or checksum"):
        registry.get("snapshot-001")


def test_snapshot_list_revalidates_payload_and_indexed_metadata(tmp_path):
    import sqlite3
    registry = SnapshotRegistry(str(tmp_path / "list-tamper.db"))
    registry.save(payload())
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER market_snapshots_no_update")
        db.execute("UPDATE market_snapshots SET source='tampered-provider' WHERE snapshot_id='snapshot-001'")
    with pytest.raises(RuntimeError, match="indexed metadata or checksum"):
        registry.list()


def test_snapshot_list_rejects_invalid_limit(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "list-limit.db"))
    for value in (True, 0, 501, "10"):
        with pytest.raises(ValueError, match="limit"):
            registry.list(value)



def test_research_mirror_is_opt_in_and_redis_cache_is_safe(monkeypatch):
    import sys
    from types import SimpleNamespace
    from app.core import research_mirror

    monkeypatch.delenv("IMI_POSTGRES_SHADOW_MIRROR_ENABLED", raising=False)
    monkeypatch.delenv("IMI_REDIS_CACHE_ENABLED", raising=False)
    assert research_mirror.append_event("TEST", "event-1", {"ok": True})["status"] == "DISABLED"
    assert research_mirror.set_cached_json("imi:test", {"ok": True}) is False
    assert research_mirror.get_cached_json("imi:test") is None

    store = {}
    class FakeRedis:
        @classmethod
        def from_url(cls, *args, **kwargs):
            return cls()
        def setex(self, key, ttl, value):
            store[key] = value
        def get(self, key):
            return store.get(key)
        def delete(self, key):
            store.pop(key, None)
    monkeypatch.setitem(sys.modules, "redis", SimpleNamespace(Redis=FakeRedis))
    monkeypatch.setenv("IMI_REDIS_CACHE_ENABLED", "true")
    monkeypatch.setenv("IMI_REDIS_URL", "redis://localhost:6379/0")
    research_mirror._redis_client.cache_clear()
    assert research_mirror.set_cached_json("imi:test", {"ok": True}, ttl_seconds=10) is True
    assert research_mirror.get_cached_json("imi:test") == {"ok": True}
    research_mirror.delete_cached_json("imi:test")
    assert research_mirror.get_cached_json("imi:test") is None
    research_mirror._redis_client.cache_clear()
