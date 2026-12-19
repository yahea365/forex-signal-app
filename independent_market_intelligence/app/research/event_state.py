"""Point-in-time event state derived from source-attributed economic calendar records.

This module deliberately does not infer a release timestamp from the scheduled
calendar time, retrieval time, or the mere presence of an actual value.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.research.publication_evidence import publication_attestation_error


RELEVANT_IMPACTS = {"HIGH", "MEDIUM"}


def _parse_aware(value: Any, label: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{label} must be timezone-aware ISO-8601") from exc
    else:
        raise ValueError(f"{label} must be timezone-aware ISO-8601")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware ISO-8601")
    return parsed.astimezone(timezone.utc)


def _nonnegative_seconds(value: Any, label: str) -> int:
    if type(value) is not int or value < 0 or value > 7 * 86400:
        raise ValueError(f"{label} must be an integer from 0 to 604800")
    return value


def _currencies(symbol: str) -> set[str]:
    normalized = str(symbol or "").strip().upper()
    if len(normalized) != 6 or not normalized.isalpha():
        raise ValueError("symbol must be a six-letter FX pair such as EURUSD")
    return {normalized[:3], normalized[3:]}


def derive_event_state(
    *,
    symbol: str,
    as_of_timestamp: str | datetime,
    calendar_records: list[dict],
    calendar_source: str,
    calendar_retrieved_at: str | datetime,
    pre_event_window_seconds: int = 900,
    release_window_seconds: int = 300,
    post_release_window_seconds: int = 1800,
) -> dict:
    """Derive event state using only evidence knowable at the market snapshot time.

    scheduled_at (or legacy event_timestamp) is the expected event time.
    actual_published_at is the only accepted proof of actual publication.
    The caller must pass the market snapshot's own as-of timestamp.
    """
    as_of = _parse_aware(as_of_timestamp, "as_of_timestamp")
    retrieved_at = _parse_aware(calendar_retrieved_at, "calendar_retrieved_at")
    source = str(calendar_source or "").strip()
    if not source:
        raise ValueError("calendar_source is required")
    if not isinstance(calendar_records, list):
        raise ValueError("calendar_records must be a list")
    pre_window = _nonnegative_seconds(pre_event_window_seconds, "pre_event_window_seconds")
    release_window = _nonnegative_seconds(release_window_seconds, "release_window_seconds")
    post_window = _nonnegative_seconds(post_release_window_seconds, "post_release_window_seconds")
    currencies = _currencies(symbol)

    if retrieved_at > as_of:
        return {
            "state": "UNKNOWN",
            "symbol": symbol.upper(),
            "as_of_timestamp": as_of.isoformat(),
            "calendar_source": source,
            "calendar_retrieved_at": retrieved_at.isoformat(),
            "reason": "CALENDAR_RETRIEVED_AFTER_MARKET_SNAPSHOT_LOOKAHEAD_BLOCKED",
            "events": [],
            "news_tool_policy": "BLOCKED",
            "normal_market_tool_policy": "BLOCKED",
            "operational_promotion": "DISABLED",
        }

    candidates = []
    uncertain = []
    for index, row in enumerate(calendar_records):
        if not isinstance(row, dict):
            uncertain.append(f"RECORD_{index}_NOT_OBJECT")
            continue
        currency = str(row.get("currency") or "").strip().upper()
        if currency not in currencies:
            continue
        impact = str(row.get("impact") or "").strip().upper()
        if impact == "LOW":
            continue
        if impact not in RELEVANT_IMPACTS:
            uncertain.append(f"RECORD_{index}_IMPACT_UNKNOWN")
            continue
        row_source = str(row.get("provider_id") or row.get("source") or "").strip()
        if not row_source:
            uncertain.append(f"RECORD_{index}_SOURCE_MISSING")
            continue
        if row_source.upper() != source.upper():
            uncertain.append(f"RECORD_{index}_SOURCE_MISMATCH")
            continue
        scheduled_value = row.get("scheduled_at") or row.get("event_timestamp")
        try:
            scheduled_at = _parse_aware(scheduled_value, f"calendar_records[{index}].scheduled_at")
        except ValueError:
            uncertain.append(f"RECORD_{index}_SCHEDULED_TIME_INVALID")
            continue

        published_at = None
        published_value = row.get("actual_published_at")
        if published_value not in (None, ""):
            provenance_error = publication_attestation_error(
                row, str(row.get("retrieved_at") or retrieved_at.isoformat())
            )
            if provenance_error:
                uncertain.append(f"RECORD_{index}_{provenance_error}")
                continue
            try:
                published_at = _parse_aware(published_value, f"calendar_records[{index}].actual_published_at")
            except ValueError:
                uncertain.append(f"RECORD_{index}_PUBLISHED_TIME_INVALID")
                continue
            if published_at > as_of:
                uncertain.append(f"RECORD_{index}_PUBLISHED_AFTER_SNAPSHOT_LOOKAHEAD")
                continue

        seconds_to_schedule = (scheduled_at - as_of).total_seconds()
        item_state = "OUTSIDE_WINDOW"
        if published_at is not None:
            age = (as_of - published_at).total_seconds()
            if 0 <= age <= post_window:
                item_state = "POST_RELEASE"
        elif -release_window <= seconds_to_schedule <= release_window:
            item_state = "RELEASE_WINDOW"
        elif 0 < seconds_to_schedule <= pre_window:
            item_state = "PRE_EVENT"
        elif -post_window <= seconds_to_schedule < -release_window:
            item_state = "RELEASE_TIME_UNVERIFIED"

        candidates.append({
            "evidence_id": str(row.get("evidence_id") or row.get("revision_id") or f"EVENT_{index}"),
            "event_name": str(row.get("event_name") or "UNKNOWN"),
            "currency": currency,
            "impact": impact,
            "scheduled_at": scheduled_at.isoformat(),
            "actual_published_at": published_at.isoformat() if published_at else None,
            "state": item_state,
            "actual_value_present": row.get("actual") not in (None, ""),
            "source": row_source,
        })

    active = [item for item in candidates if item["state"] in {
        "PRE_EVENT", "RELEASE_WINDOW", "POST_RELEASE", "RELEASE_TIME_UNVERIFIED"
    }]
    if uncertain:
        state = "UNKNOWN"
    elif any(item["state"] == "RELEASE_WINDOW" for item in active):
        state = "RELEASE_WINDOW"
    elif any(item["state"] == "POST_RELEASE" for item in active):
        state = "POST_RELEASE"
    elif any(item["state"] == "PRE_EVENT" for item in active):
        state = "PRE_EVENT"
    elif any(item["state"] == "RELEASE_TIME_UNVERIFIED" for item in active):
        state = "UNKNOWN"
    else:
        state = "NORMAL"

    confirmed_release = any(item["state"] == "POST_RELEASE" for item in active)
    event_window = any(item["state"] in {"PRE_EVENT", "RELEASE_WINDOW"} for item in active)
    if state == "UNKNOWN":
        news_policy = normal_policy = "BLOCKED"
    elif confirmed_release:
        news_policy, normal_policy = "RELEASE_RESEARCH_ONLY", "CONTEXT_ONLY"
    elif event_window:
        news_policy, normal_policy = "CALENDAR_CONTEXT_ONLY", "CONTEXT_ONLY"
    else:
        news_policy, normal_policy = "BLOCKED", "ALLOWED"

    return {
        "state": state,
        "symbol": symbol.upper(),
        "as_of_timestamp": as_of.isoformat(),
        "calendar_source": source,
        "calendar_retrieved_at": retrieved_at.isoformat(),
        "relevant_event_count": len(candidates),
        "active_event_count": len(active),
        "events": candidates,
        "uncertainty_reasons": uncertain,
        "news_tool_policy": news_policy,
        "normal_market_tool_policy": normal_policy,
        "event_timing_policy": "SCHEDULED_TIME_NEVER_SUBSTITUTES_FOR_ACTUAL_PUBLICATION_TIME",
        "lookahead_policy": "CALENDAR_RETRIEVAL_MUST_NOT_POSTDATE_MARKET_SNAPSHOT",
        "operational_promotion": "DISABLED",
        "signal_delivery": "DISABLED",
        "trade_execution": "DISABLED",
    }
