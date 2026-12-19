"""Validation contract for source-attested economic-event publication timestamps.

This checks provenance completeness and chronology, not cryptographic authenticity.
"""
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


def _aware(value: Any):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def publication_attestation_error(row: dict, observed_at: str | None = None) -> str | None:
    published = _aware(row.get("actual_published_at"))
    if published is None:
        return "ACTUAL_PUBLICATION_TIMESTAMP_INVALID"
    provenance = row.get("publication_time_provenance")
    if not isinstance(provenance, dict):
        return "PUBLICATION_PROVENANCE_MISSING"
    provider = str(row.get("publication_source_id") or row.get("provider_id") or row.get("source") or "").strip().upper()
    evidence_id = str(row.get("publication_evidence_id") or row.get("evidence_id") or "").strip()
    if not provider or str(provenance.get("provider_id") or "").strip().upper() != provider:
        return "PUBLICATION_PROVENANCE_PROVIDER_MISMATCH"
    if not evidence_id or str(provenance.get("evidence_id") or "").strip() != evidence_id:
        return "PUBLICATION_PROVENANCE_EVENT_MISMATCH"
    source_url = str(provenance.get("source_url") or "").strip()
    parsed_url = urlparse(source_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        return "PUBLICATION_PROVENANCE_SOURCE_URL_INVALID"
    if not str(provenance.get("source_field") or "").strip():
        return "PUBLICATION_PROVENANCE_FIELD_MISSING"
    captured = _aware(provenance.get("captured_at"))
    if captured is None:
        return "PUBLICATION_PROVENANCE_CAPTURE_TIME_INVALID"
    if published > captured:
        return "PUBLICATION_TIMESTAMP_AFTER_PROVENANCE_CAPTURE"
    cutoff = _aware(observed_at) if observed_at else _aware(row.get("retrieved_at") or row.get("observed_at"))
    if cutoff is not None and captured > cutoff:
        return "PUBLICATION_PROVENANCE_CAPTURE_AFTER_OBSERVATION"
    return None


def has_source_attested_publication(row: dict, observed_at: str | None = None) -> bool:
    return publication_attestation_error(row, observed_at) is None
