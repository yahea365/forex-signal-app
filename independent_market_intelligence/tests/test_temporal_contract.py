import pytest
from app.research.temporal_contract import (
    validate_temporal_feature, validate_feature_manifest, snapshot_feature_manifest,
)

HASH = "a" * 64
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
    snapshot = {
        "snapshot_id": "snapshot-1", "checksum_sha256": HASH,
        "source_timestamp": "2026-01-01T10:05:00Z",
        "candles": [{"timestamp": "2026-01-01T10:00:00Z"}],
    }
    manifest = validate_feature_manifest(snapshot_feature_manifest(snapshot),
                                         "2026-01-01T10:06:00Z")
    assert manifest["status"] == "TEMPORAL_ORDER_VALIDATED"
    assert manifest["features"][0]["source_sha256"] == HASH
    assert manifest["features"][0]["source_integrity_status"] == "SNAPSHOT_REGISTRY_CHECKSUM_VERIFIED"


def test_snapshot_manifest_normalizes_epoch_candle_timestamps():
    snapshot = {
        "snapshot_id": "epoch-snapshot", "checksum_sha256": HASH,
        "source_timestamp": "2026-01-01T10:05:00Z",
        "candles": [{"timestamp": 1767261600}],
    }
    manifest = snapshot_feature_manifest(snapshot)
    assert manifest[0]["event_time"].endswith("+00:00")
    assert validate_feature_manifest(manifest, "2026-01-01T10:06:00Z")["status"] == "TEMPORAL_ORDER_VALIDATED"
