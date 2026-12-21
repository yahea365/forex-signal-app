"""Read-only, provenance-checked evaluation of a stored signal against a later snapshot."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.research.signal_path_evaluator import evaluate_signal_path


def evaluate_stored_signal_against_snapshot(signal: dict[str, Any], outcome_snapshot_id: str,
                                            snapshot_registry: Any) -> dict[str, Any]:
    """Evaluate touch-only outcomes using immutable same-source snapshots.

    This function never mutates signal status, estimates fills, or computes net P/L.
    """
    if not isinstance(signal, dict):
        raise ValueError("stored signal is required")
    if signal.get("direction") not in {"BUY", "SELL"}:
        raise ValueError("only directional BUY/SELL signals can be path-evaluated")
    if signal.get("data_status") != "VALID":
        raise ValueError("signal data_status must be VALID")
    original_id = signal.get("snapshot_id")
    if not original_id or original_id == outcome_snapshot_id:
        raise ValueError("a distinct post-signal snapshot is required")

    original = snapshot_registry.get(original_id)
    if original is None:
        raise ValueError("original signal snapshot is missing from the immutable snapshot registry")
    later = snapshot_registry.get(outcome_snapshot_id)
    if later is None:
        raise ValueError("outcome snapshot is missing from the immutable snapshot registry")

    for label, snapshot in (("original", original), ("outcome", later)):
        if snapshot.get("symbol") != str(signal.get("symbol", "")).upper():
            raise ValueError(f"{label} snapshot symbol does not match signal")
        if snapshot.get("timeframe") != str(signal.get("horizon", "")).upper():
            raise ValueError(f"{label} snapshot timeframe does not match signal")
        if snapshot.get("source") != signal.get("source"):
            raise ValueError(f"{label} snapshot source does not match signal provenance")

    try:
        original_source_time = datetime.fromisoformat(
            str(original.get("source_timestamp")).replace("Z", "+00:00")
        )
        signal_source_time = datetime.fromisoformat(
            str(signal.get("source_timestamp")).replace("Z", "+00:00")
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("signal and original snapshot source_timestamp must be valid ISO-8601") from exc
    if (original_source_time.tzinfo is None or original_source_time.utcoffset() is None
            or signal_source_time.tzinfo is None or signal_source_time.utcoffset() is None
            or original_source_time.astimezone(timezone.utc) != signal_source_time.astimezone(timezone.utc)):
        raise ValueError("signal source_timestamp does not match its original snapshot")
    if not original.get("source_license_ref") or not original.get("provider_dataset_id"):
        raise ValueError("original snapshot lacks approved license and provider dataset provenance")
    if (later.get("source_license_ref") != original.get("source_license_ref")
            or not later.get("source_license_ref")):
        raise ValueError("outcome snapshot license differs from original signal snapshot")
    if (later.get("provider_dataset_id") != original.get("provider_dataset_id")
            or not later.get("provider_dataset_id")):
        raise ValueError("outcome snapshot provider dataset differs from original signal snapshot")

    created = datetime.fromisoformat(str(signal["created_at"]).replace("Z", "+00:00"))
    later_time = datetime.fromisoformat(str(later["source_timestamp"]).replace("Z", "+00:00"))
    if created.tzinfo is None or created.utcoffset() is None or later_time.tzinfo is None or later_time.utcoffset() is None:
        raise ValueError("signal and snapshot timestamps must be timezone-aware")
    if later_time <= created:
        raise ValueError("outcome snapshot must be strictly later than signal creation")
    if later_time > datetime.now(timezone.utc):
        raise ValueError("outcome snapshot timestamp cannot be in the future")

    result = evaluate_signal_path(
        signal,
        later.get("candles", []),
        as_of=later["source_timestamp"],
    )
    return {
        **result,
        "signal_id": signal.get("id"),
        "signal_snapshot_id": original_id,
        "signal_snapshot_sha256": original.get("checksum_sha256"),
        "outcome_snapshot_id": outcome_snapshot_id,
        "outcome_snapshot_sha256": later.get("checksum_sha256"),
        "source": later.get("source"),
        "source_license_ref": later.get("source_license_ref"),
        "provider_dataset_id": later.get("provider_dataset_id"),
        "status_mutated": False,
        "fill_or_net_return": "NOT_ESTIMATED",
    }
