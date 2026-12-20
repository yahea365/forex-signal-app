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
