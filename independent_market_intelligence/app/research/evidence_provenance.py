from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Iterable


ALLOWED_TYPES = {"MARKET_DATA", "ECONOMIC_EVENT", "NEWS", "MICROSTRUCTURE", "MACRO_RATES"}
LICENSE_STATES = {"LICENSED", "OPEN", "PUBLIC_DOMAIN", "RESTRICTED", "UNKNOWN"}


def _aware_datetime(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def verify_evidence_batch(
    records: Iterable[dict],
    *,
    max_age_seconds: int = 900,
    now: datetime | None = None,
    allowed_provider_ids: set[str] | None = None,
) -> dict:
    """Preflight evidence metadata without claiming source authenticity or legal clearance."""
    if type(max_age_seconds) is not int or not 1 <= max_age_seconds <= 604800:
        raise ValueError("max_age_seconds must be between 1 and 604800")
    if not isinstance(records, (list, tuple)) or not 1 <= len(records) <= 500:
        raise ValueError("records must contain between 1 and 500 evidence records")
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    allowlist = {str(item).strip() for item in (allowed_provider_ids or set()) if str(item).strip()}
    seen: set[str] = set()
    results = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            results.append({"index": index, "status": "REJECTED_INVALID_RECORD",
                            "research_eligible": False, "reasons": ["record must be an object"]})
            continue
        evidence_id = str(record.get("evidence_id") or "").strip()
        reasons: list[str] = []
        if not evidence_id:
            reasons.append("evidence_id is required")
        elif evidence_id in seen:
            reasons.append("duplicate evidence_id in submitted batch")
        else:
            seen.add(evidence_id)

        evidence_type = str(record.get("evidence_type") or "").strip().upper()
        provider_id = str(record.get("provider_id") or "").strip()
        provider_version = str(record.get("provider_version") or "").strip()
        revision_id = str(record.get("revision_id") or "").strip()
        license_state = str(record.get("license_status") or "UNKNOWN").strip().upper()
        license_reference = str(record.get("license_reference") or "").strip()
        if evidence_type not in ALLOWED_TYPES:
            reasons.append("evidence_type must be MARKET_DATA, ECONOMIC_EVENT, NEWS, MICROSTRUCTURE or MACRO_RATES")
        for field, value in (("provider_id", provider_id), ("provider_version", provider_version),
                             ("revision_id", revision_id)):
            if not value:
                reasons.append(f"{field} is required")
        if license_state not in LICENSE_STATES:
            reasons.append("license_status is invalid")
        if license_state in {"LICENSED", "OPEN", "PUBLIC_DOMAIN"} and not license_reference:
            reasons.append("license_reference is required for a claimed usable license")

        observed = retrieved = None
        try:
            observed = _aware_datetime(record.get("observed_at"), "observed_at")
            retrieved = _aware_datetime(record.get("retrieved_at"), "retrieved_at")
        except ValueError as exc:
            reasons.append(str(exc))
        if observed and retrieved:
            if retrieved > now_utc.replace(microsecond=0) + __import__("datetime").timedelta(seconds=60):
                reasons.append("retrieved_at is future-dated")
            if observed > retrieved + __import__("datetime").timedelta(seconds=60):
                reasons.append("observed_at is later than retrieved_at")
            age = (now_utc - observed).total_seconds()
            if age < -60:
                reasons.append("observed_at is future-dated")
            elif age > max_age_seconds:
                reasons.append("evidence is stale for the configured freshness limit")

        if evidence_type in {"NEWS", "ECONOMIC_EVENT"}:
            event_state = str(record.get("event_state") or "").strip().upper()
            if event_state and event_state not in {"RELEASED", "UPDATED", "CANCELLED", "SCHEDULED"}:
                reasons.append("event_state is not recognized")
            if event_state == "SCHEDULED":
                reasons.append("scheduled events are not released evidence")

        try:
            canonical = json.dumps(record, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False, allow_nan=False)
            digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        except (TypeError, ValueError):
            digest = None
            reasons.append("record must be finite JSON-compatible data")

        if reasons:
            status = "REJECTED"
        elif license_state in {"RESTRICTED", "UNKNOWN"}:
            status = "METADATA_COMPLETE_LICENSE_REVIEW_REQUIRED"
        else:
            status = "METADATA_COMPLETE_PENDING_SOURCE_AUTHENTICATION"

        results.append({
            "index": index,
            "evidence_id": evidence_id or None,
            "evidence_type": evidence_type or None,
            "provider_id": provider_id or None,
            "provider_allowlist_match": bool(provider_id and provider_id in allowlist),
            "provider_authentication": "NOT_PERFORMED",
            "license_claim": license_state,
            "license_verification": "NOT_PERFORMED",
            "revision_id": revision_id or None,
            "checksum_sha256": digest,
            "status": status,
            "research_eligible": False,
            "reasons": reasons,
        })

    return {
        "mode": "EVIDENCE_PROVENANCE_PREFLIGHT_ONLY",
        "submitted": len(results),
        "rejected": sum(item["status"] == "REJECTED" for item in results),
        "metadata_complete": sum(item["status"].startswith("METADATA_COMPLETE") for item in results),
        "records": results,
        "policy": {
            "provider_authentication": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
            "research_eligibility": "DISABLED_PENDING_TRUSTED_PROVIDER_ADAPTER_AND_LICENSE_REVIEW",
            "specialist_injection": "DISABLED",
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        },
    }
