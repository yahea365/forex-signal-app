import pytest
from datetime import datetime, timezone, timedelta
from app.data.snapshot_registry import SnapshotRegistry
from app.research.temporal_contract import (
    validate_temporal_feature, validate_feature_manifest, snapshot_feature_manifest,
)

HASH = "a" * 64

def _valid_snapshot(snapshot_id="snapshot-1", start="2026-01-01T00:00:00Z"):
    start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
    candles = []
    price = 1.1
    for index in range(120):
        ts = start_dt + timedelta(minutes=5 * index)
        close = price + 0.00001
        candles.append({"timestamp": ts.isoformat(), "open": price,
                        "high": close + 0.0001, "low": price - 0.0001,
                        "close": close})
        price = close
    payload = {
        "snapshot_id": snapshot_id, "symbol": "EURUSD", "timeframe": "M5",
        "source": "test-provider", "source_timestamp": (start_dt + timedelta(minutes=5*120)).isoformat(),
        "source_license_ref": "test-license", "provider_dataset_id": "test-dataset",
        "candles": candles,
    }
    normalized, digest, _ = SnapshotRegistry.normalize_and_validate(payload)
    return {**normalized, "checksum_sha256": digest}

BASE = {
    "feature_name": "close_m5", "source_id": "snapshot-1",
    "source_sha256": HASH, "event_time": "2026-01-01T10:00:00Z",
    "available_at": "2026-01-01T10:05:00Z",
    "revision_available_at": "2026-01-01T10:05:00Z",
}


def test_observed_feature_must_be_available_before_decision():
    result = validate_temporal_feature(BASE, "2026-01-01T10:06:00Z")
    assert result["temporal_status"] == "AVAILABLE_AS_OF_DECISION"


def test_feature_arriving_after_decision_is_rejected():
    with pytest.raises(ValueError, match="not available"):
        validate_temporal_feature(BASE, "2026-01-01T10:04:00Z")


def test_late_revision_is_rejected_even_when_original_value_was_available():
    feature = {**BASE, "revision_available_at": "2026-01-01T10:08:00Z"}
    with pytest.raises(ValueError, match="revision was not available"):
        validate_temporal_feature(feature, "2026-01-01T10:06:00Z")


def test_future_event_is_allowed_only_when_it_was_known_in_advance():
    feature = {**BASE, "event_time": "2026-01-01T12:00:00Z",
               "feature_kind": "KNOWN_FUTURE_EVENT"}
    assert validate_temporal_feature(feature, "2026-01-01T10:06:00Z")["feature_kind"] == "KNOWN_FUTURE_EVENT"
    with pytest.raises(ValueError, match="event_time after"):
        validate_temporal_feature({**feature, "feature_kind": "OBSERVED"},
                                  "2026-01-01T10:06:00Z")


def test_feature_manifest_rejects_duplicate_names_and_invalid_hashes():
    with pytest.raises(ValueError, match="duplicate"):
        validate_feature_manifest([BASE, BASE], "2026-01-01T10:06:00Z")
    with pytest.raises(ValueError, match="SHA-256"):
        validate_temporal_feature({**BASE, "source_sha256": "bad"},
                                  "2026-01-01T10:06:00Z")


def test_snapshot_feature_manifest_uses_snapshot_hash_and_availability():
    snapshot = _valid_snapshot()
    manifest = validate_feature_manifest(snapshot_feature_manifest(snapshot),
                                         "2026-01-01T11:00:00Z")
    assert manifest["status"] == "TEMPORAL_ORDER_VALIDATED"
    assert manifest["features"][0]["source_sha256"] == snapshot["checksum_sha256"]
    assert manifest["features"][0]["source_integrity_status"] == "SNAPSHOT_REGISTRY_CHECKSUM_VERIFIED"


def test_snapshot_manifest_normalizes_epoch_candle_timestamps():
    snapshot = _valid_snapshot("epoch-snapshot")
    snapshot["candles"][-1]["timestamp"] = 1767261300
    # Rebuild a registry-consistent snapshot after changing the candle timestamp.
    normalized, digest, _ = SnapshotRegistry.normalize_and_validate(snapshot)
    snapshot = {**normalized, "checksum_sha256": digest}
    manifest = snapshot_feature_manifest(snapshot)
    assert manifest[0]["event_time"].endswith("+00:00")
    assert validate_feature_manifest(manifest, "2026-01-01T11:00:00Z")["status"] == "TEMPORAL_ORDER_VALIDATED"


def test_snapshot_manifest_rejects_a_forged_checksum():
    snapshot = _valid_snapshot("tampered-snapshot")
    snapshot["checksum_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="checksum does not match"):
        snapshot_feature_manifest(snapshot)


def test_market_snapshot_rejects_source_timestamp_beyond_future_tolerance():
    from datetime import datetime, timedelta, timezone
    import pytest
    from app.data.contracts import MarketSnapshot

    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    snapshot = MarketSnapshot(
        symbol="EURUSD", timeframe="M5", candles=tuple({
            "timestamp": f"2026-12-26T{i:02d}:00:00+00:00",
            "open": 1.1, "high": 1.2, "low": 1.0, "close": 1.1,
        } for i in range(30)),
        source="TEST", source_timestamp=(now + timedelta(seconds=121)).isoformat(),
        snapshot_id="future-source-test", status="VALID",
    )
    with pytest.raises(ValueError, match="too far in the future"):
        snapshot.validate(now=now)
