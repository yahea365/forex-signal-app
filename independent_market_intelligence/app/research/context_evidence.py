"""Validated immutable news/macro context evidence boundary.

This module accepts externally collected provider payloads but does not fetch,
invent, interpret or trade on them. It is intentionally fail-closed and
provider-neutral; connection and licence verification remain operator duties.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from typing import Any

CONTRACT_VERSION = "imi-context-evidence-v1"
IMPACTS = {"LOW", "MEDIUM", "HIGH"}
CURRENCIES = {"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"}
MACRO_TYPES = {"RATE", "CPI", "INFLATION", "GDP", "EMPLOYMENT", "PMI", "RETAIL_SALES", "TRADE_BALANCE"}


def canonical_sha256(value: dict[str, Any]) -> str:
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("evidence must be canonical finite JSON") from exc
    return hashlib.sha256(raw).hexdigest()


def _utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be timezone-aware ISO-8601")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} is not valid ISO-8601") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{label} must include timezone")
    return dt.astimezone(timezone.utc)


def validate_context_evidence(
    envelope: dict[str, Any], approved_sources: set[str], *, now: datetime | None = None,
    max_age_seconds: int = 7 * 86400,
) -> dict[str, Any]:
    """Validate a hashed news or macro evidence package; no truth/forecast claim.

    Envelope keys: kind, provider_id, source_license_ref, dataset_id,
    observed_at, payload, payload_sha256. News payload is a list of event
    objects; macro payload is a list of released observation objects.
    """
    if not isinstance(envelope, dict):
        raise ValueError("context evidence envelope must be an object")
    kind = envelope.get("kind")
    if kind not in {"NEWS", "MACRO"}:
        raise ValueError("kind must be NEWS or MACRO")
    provider = envelope.get("provider_id")
    approved = {x.strip().casefold() for x in approved_sources if isinstance(x, str)}
    if not isinstance(provider, str) or provider.strip().casefold() not in approved:
        raise ValueError("provider is not operator-approved")
    for field in ("source_license_ref", "dataset_id"):
        if not isinstance(envelope.get(field), str) or not envelope[field].strip():
            raise ValueError(f"{field} is required")
    observed_at = _utc(envelope.get("observed_at"), "observed_at")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    age = (now.astimezone(timezone.utc) - observed_at).total_seconds()
    if age < -300:
        raise ValueError("observed_at is unexpectedly in the future")
    if age > max_age_seconds:
        raise ValueError("context evidence is stale")
    payload = envelope.get("payload")
    if not isinstance(payload, list) or not payload:
        raise ValueError("payload must be a non-empty list")
    ids: set[str] = set()
    for i, item in enumerate(payload):
        if not isinstance(item, dict):
            raise ValueError(f"payload[{i}] must be an object")
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip() or item_id in ids:
            raise ValueError("each payload item needs a unique non-empty id")
        ids.add(item_id)
        if kind == "NEWS":
            if item.get("impact") not in IMPACTS:
                raise ValueError(f"news item {item_id} has invalid impact")
            currencies = item.get("currencies")
            if not isinstance(currencies, list) or not currencies or any(c not in CURRENCIES for c in currencies):
                raise ValueError(f"news item {item_id} needs valid currency codes")
            _utc(item.get("event_at"), f"news item {item_id} event_at")
            if not isinstance(item.get("title"), str) or not item["title"].strip():
                raise ValueError(f"news item {item_id} needs a title")
            if not isinstance(item.get("released"), bool):
                raise ValueError(f"news item {item_id} needs released boolean")
        else:
            if item.get("metric") not in MACRO_TYPES or item.get("currency") not in CURRENCIES:
                raise ValueError(f"macro item {item_id} has invalid metric or currency")
            _utc(item.get("released_at"), f"macro item {item_id} released_at")
            for field in ("actual", "consensus", "previous"):
                value = item.get(field)
                if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                    raise ValueError(f"macro item {item_id} {field} must be finite numeric or null")
    digest = canonical_sha256(payload)
    if envelope.get("payload_sha256") != digest:
        raise ValueError("payload_sha256 does not match canonical payload")
    return {
        "contract_version": CONTRACT_VERSION,
        "kind": kind,
        "provider_id": provider,
        "dataset_id": envelope["dataset_id"],
        "source_license_ref": envelope["source_license_ref"],
        "observed_at": observed_at.isoformat(),
        "item_count": len(payload),
        "payload_sha256": digest,
        "evidence_sha256": canonical_sha256({
            "contract_version": CONTRACT_VERSION,
            "kind": kind,
            "provider_id": provider,
            "dataset_id": envelope["dataset_id"],
            "source_license_ref": envelope["source_license_ref"],
            "observed_at": observed_at.isoformat(),
            "payload_sha256": digest,
        }),
        "validated": True,
        "interpretation": "PROVIDER_DATA_ONLY_NOT_A_FORECAST_OR_SIGNAL",
        "promotion": "FORBIDDEN",
    }
