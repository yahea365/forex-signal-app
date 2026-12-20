"""Timestamp-safe economic-news context adapter; no news source is fabricated.

Provider records must carry their own event identity, timestamp, impact,
currency and provenance. This module validates and contextualizes records only.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _utc(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("event timestamp must be ISO-8601 text")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("event timestamp must include timezone")
    return parsed.astimezone(timezone.utc)


def validate_news_feed(events: list[dict[str, Any]], snapshot_timestamp: str,
                       feed_complete: bool, provider_id: str | None,
                       dataset_id: str | None, licence_reference: str | None) -> dict[str, Any]:
    snapshot = _utc(snapshot_timestamp)
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    provenance_ok = all(isinstance(x, str) and x.strip()
                        for x in (provider_id, dataset_id, licence_reference))
    clean, errors = [], []
    seen = set()
    for i, event in enumerate(events):
        if not isinstance(event, dict):
            errors.append(f"event_{i}_not_object")
            continue
        required = ("event_id", "timestamp", "currency", "impact", "title")
        if any(not isinstance(event.get(k), str) or not event[k].strip() for k in required):
            errors.append(f"event_{i}_missing_required_fields")
            continue
        try:
            event_time = _utc(event["timestamp"])
        except ValueError:
            errors.append(f"event_{i}_invalid_timestamp")
            continue
        if event["event_id"] in seen:
            errors.append(f"event_{i}_duplicate_id")
            continue
        seen.add(event["event_id"])
        if event_time > snapshot:
            errors.append(f"event_{i}_future_lookahead")
            continue
        impact = event["impact"].upper()
        currency = event["currency"].upper()
        if impact not in {"HIGH", "MEDIUM", "LOW"}:
            errors.append(f"event_{i}_invalid_impact")
            continue
        if currency not in {"USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD", "CNY", "ALL"}:
            errors.append(f"event_{i}_invalid_currency")
            continue
        clean.append({**event, "impact": impact, "currency": currency,
                      "event_timestamp_utc": event_time.isoformat(),
                      "minutes_since_release": (snapshot-event_time).total_seconds()/60})
    if not events:
        errors.append("empty_feed_cannot_prove_calendar_coverage")
    if feed_complete is not True:
        errors.append("feed_completeness_must_be_explicit_boolean_true")
    valid = feed_complete is True and provenance_ok and not errors
    return {
        "feed_status": "VALID_ASOF_COMPLETE" if valid else "INCOMPLETE_OR_INVALID",
        "feed_complete_attested": feed_complete is True,
        "provenance_fields_present": provenance_ok,
        "valid_events": clean,
        "errors": errors,
        "high_impact_events": [x for x in clean if x["impact"] == "HIGH"],
        "news_is_decision_context_only": True,
        "signal_voting": "FORBIDDEN",
        "source_authenticity": "OPERATOR_ATTESTED_NOT_VENDOR_SIGNATURE_VERIFIED",
    }


def high_impact_release_window(events: list[dict[str, Any]], now_timestamp: str,
                               pre_minutes: int = 30, post_minutes: int = 30) -> dict[str, Any]:
    now = _utc(now_timestamp)
    if pre_minutes < 0 or post_minutes < 0:
        raise ValueError("window lengths must be non-negative")
    active = []
    for event in events:
        event_time = _utc(event["timestamp"])
        impact = str(event.get("impact", "")).upper()
        if impact != "HIGH":
            continue
        delta = (event_time-now).total_seconds()/60
        if -post_minutes <= delta <= pre_minutes:
            active.append({**event, "minutes_to_release": delta,
                           "window_state": "PRE_RELEASE" if delta >= 0 else "POST_RELEASE"})
    return {"high_impact_window_active": bool(active), "events": active,
            "news_context_only": True, "execution_block": "REQUIRES_FAMILY_POLICY_AND_VERIFIED_FEED"}
