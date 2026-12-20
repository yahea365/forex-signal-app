from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

from app.data.snapshot_registry import SnapshotRegistry

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed


def validate_temporal_feature(feature: dict[str, Any], decision_time: str) -> dict[str, Any]:
    """Validate point-in-time availability; future event dates are allowed only if known in advance."""
    if not isinstance(feature, dict):
        raise ValueError("temporal feature must be an object")
    name = feature.get("feature_name")
    source_id = feature.get("source_id")
    digest = feature.get("source_sha256")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("feature_name is required")
    if not isinstance(source_id, str) or not source_id.strip():
        raise ValueError("source_id is required")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise ValueError("source_sha256 must be a lowercase SHA-256 digest")
    decision = _timestamp(decision_time, "decision_time")
    available = _timestamp(feature.get("available_at"), "available_at")
    event = _timestamp(feature.get("event_time"), "event_time")
    revision_value = feature.get("revision_available_at", feature.get("available_at"))
    revision = _timestamp(revision_value, "revision_available_at")
    if available > decision:
        raise ValueError(f"feature {name} was not available at decision_time")
    if revision > decision:
        raise ValueError(f"feature {name} revision was not available at decision_time")
    if revision < available:
        raise ValueError(f"feature {name} revision timestamp precedes initial availability")
    kind = str(feature.get("feature_kind", "OBSERVED")).upper()
    if kind not in {"OBSERVED", "KNOWN_FUTURE_EVENT"}:
        raise ValueError("feature_kind must be OBSERVED or KNOWN_FUTURE_EVENT")
    if kind == "OBSERVED" and event > decision:
        raise ValueError(f"observed feature {name} has an event_time after decision_time")
    return {
        "feature_name": name,
        "source_id": source_id,
        "source_sha256": digest,
        "event_time": event.isoformat(),
        "available_at": available.isoformat(),
        "revision_available_at": revision.isoformat(),
        "feature_kind": kind,
        "temporal_status": "AVAILABLE_AS_OF_DECISION",
        "source_integrity_status": (
            "SNAPSHOT_REGISTRY_CHECKSUM_VERIFIED" if name == "SNAPSHOT_OHLC"
            else "HASH_FORMAT_ONLY_NOT_CONTENT_VERIFIED"
        ),
    }


def validate_feature_manifest(features: list[dict[str, Any]], decision_time: str) -> dict[str, Any]:
    if not isinstance(features, list) or not features or len(features) > 1000:
        raise ValueError("feature_provenance must contain between 1 and 1000 records")
    validated = []
    names = set()
    for feature in features:
        item = validate_temporal_feature(feature, decision_time)
        if item["feature_name"] in names:
            raise ValueError("feature_provenance contains duplicate feature_name")
        names.add(item["feature_name"])
        validated.append(item)
    return {
        "features": validated,
        "feature_count": len(validated),
        "status": "TEMPORAL_ORDER_VALIDATED",
        "source_integrity_status": (
            "SNAPSHOT_CHECKSUM_VERIFIED_ALL_FEATURE_HASHES_VERIFIED"
            if all(item["source_integrity_status"] == "SNAPSHOT_REGISTRY_CHECKSUM_VERIFIED"
                   for item in validated)
            else "SNAPSHOT_CHECKSUM_VERIFIED_OTHER_FEATURE_HASHES_UNVERIFIED"
        ),
        "decision_time": _timestamp(decision_time, "decision_time").isoformat(),
    }


def snapshot_feature_manifest(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Build a minimal auditable OHLC feature provenance record from an immutable snapshot."""
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    try:
        normalized, calculated_digest, _ = SnapshotRegistry.normalize_and_validate(snapshot)
    except (TypeError, ValueError) as exc:
        raise ValueError("snapshot failed registry validation: " + str(exc)) from exc
    if calculated_digest != snapshot.get("checksum_sha256"):
        raise ValueError("snapshot checksum does not match its canonical stored payload")
    candles = normalized["candles"]
    last = candles[-1]
    event_time = last.get("timestamp")
    if isinstance(event_time, (int, float)) and not isinstance(event_time, bool):
        if not math.isfinite(float(event_time)):
            raise ValueError("snapshot candle timestamp must be finite")
        event_time = datetime.fromtimestamp(float(event_time), timezone.utc).isoformat()
    source_timestamp = normalized.get("source_timestamp")
    snapshot_id = normalized.get("snapshot_id")
    digest = calculated_digest
    if not snapshot_id or not digest:
        raise ValueError("snapshot identity or checksum is missing")
    return [{
        "feature_name": "SNAPSHOT_OHLC",
        "source_id": str(snapshot_id),
        "source_sha256": str(digest),
        "event_time": event_time,
        "available_at": source_timestamp,
        "revision_available_at": source_timestamp,
        "feature_kind": "OBSERVED",
    }]
