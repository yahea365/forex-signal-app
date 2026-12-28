"""Fail-closed market-calendar evidence gate for actionable IMI signals.

A holiday/event feed is not assumed complete merely because it returned HTTP 200.
The signal publisher requires an explicit, fresh, pair-scoped calendar attestation
covering both currencies and normal market hours. Unknown, stale, partial,
holiday, early-close, reduced-liquidity, or unavailable states block publication.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
DEFAULT_MAX_AGE_SECONDS = 24 * 60 * 60


def _aware_datetime(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include a timezone")
    return parsed.astimezone(timezone.utc)


def evaluate_market_calendar_gate(
    evidence: Any,
    *,
    symbol: str,
    family: str,
    now: datetime | None = None,
    max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS,
) -> dict[str, Any]:
    """Validate a source-backed calendar attestation for one pair and family.

    The attestation schema is deliberately strict. A caller cannot turn an
    unknown holiday state into OPEN by omitting fields or using truthy values.
    """
    pair = str(symbol or "").strip().upper()
    horizon = str(family or "").strip().upper()
    reasons: list[str] = []
    if len(pair) != 6 or not pair.isalpha():
        reasons.append("INVALID_CURRENCY_PAIR")
    if horizon not in FAMILIES:
        reasons.append("INVALID_SIGNAL_FAMILY")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 1:
        reasons.append("INVALID_MAX_AGE_POLICY")
    if not isinstance(evidence, dict):
        reasons.append("CALENDAR_EVIDENCE_MISSING")
        return {
            "status": "BLOCKED",
            "approved": False,
            "symbol": pair,
            "family": horizon,
            "reasons": reasons,
            "policy": "FAIL_CLOSED",
        }

    required_text = ("provider_id", "source_id", "calendar_version", "timezone")
    for key in required_text:
        if not isinstance(evidence.get(key), str) or not evidence[key].strip():
            reasons.append(f"MISSING_{key.upper()}")

    source_url = evidence.get("source_url")
    if not isinstance(source_url, str) or not source_url.strip():
        reasons.append("MISSING_SOURCE_URL")
    else:
        parsed_url = urlsplit(source_url)
        if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username or parsed_url.password:
            reasons.append("INVALID_SOURCE_URL")

    zone = None
    timezone_name = evidence.get("timezone")
    if isinstance(timezone_name, str) and timezone_name:
        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            reasons.append("INVALID_CALENDAR_TIMEZONE")

    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None or reference.utcoffset() is None:
        reasons.append("REFERENCE_TIME_MUST_BE_AWARE")
        reference = reference.replace(tzinfo=timezone.utc)
    reference_utc = reference.astimezone(timezone.utc)

    retrieved_at = None
    try:
        retrieved_at = _aware_datetime(evidence.get("retrieved_at"), "retrieved_at")
        age = (reference_utc - retrieved_at).total_seconds()
        if age < -60:
            reasons.append("CALENDAR_TIMESTAMP_IN_FUTURE")
        elif isinstance(max_age_seconds, int) and max_age_seconds > 0 and age > max_age_seconds:
            reasons.append("CALENDAR_DATA_STALE")
    except ValueError:
        reasons.append("INVALID_RETRIEVED_AT")

    valid_until = None
    try:
        valid_until = _aware_datetime(evidence.get("valid_until"), "valid_until")
        if valid_until <= reference_utc:
            reasons.append("CALENDAR_ATTESTATION_EXPIRED")
    except ValueError:
        reasons.append("MISSING_OR_INVALID_VALID_UNTIL")

    if evidence.get("coverage_status") != "COMPLETE":
        reasons.append("CALENDAR_COVERAGE_NOT_VERIFIED")
    required_countries = evidence.get("required_countries")
    covered_countries = evidence.get("covered_countries")
    if (
        not isinstance(required_countries, list)
        or not required_countries
        or not isinstance(covered_countries, list)
        or not set(required_countries).issubset(set(covered_countries))
    ):
        reasons.append("COUNTRY_COVERAGE_INCOMPLETE")
    required_exchanges = evidence.get("required_exchange_calendars")
    covered_exchanges = evidence.get("covered_exchange_calendars")
    if (
        not isinstance(required_exchanges, list)
        or not required_exchanges
        or not isinstance(covered_exchanges, list)
        or not set(required_exchanges).issubset(set(covered_exchanges))
    ):
        reasons.append("EXCHANGE_CALENDAR_COVERAGE_INCOMPLETE")
    base, quote = pair[:3], pair[3:]
    covered = evidence.get("covered_currencies")
    if not isinstance(covered, list) or not {base, quote}.issubset(
        {str(item).upper() for item in covered if isinstance(item, str)}
    ):
        reasons.append("PAIR_CURRENCY_COVERAGE_INCOMPLETE")

    session_context = evidence.get("session_context")
    session_warnings: list[str] = []
    if (
        not isinstance(session_context, dict)
        or session_context.get("holiday_calendar_status") != "VERIFIED_VERSIONED_CALENDAR"
        or not session_context.get("holiday_calendar_version")
        or not isinstance(session_context.get("active_sessions"), list)
    ):
        reasons.append("SESSION_CALENDAR_NOT_VERIFIED")
    elif not session_context.get("active_sessions"):
        if horizon == "SCALP":
            reasons.append("NO_ACTIVE_MARKET_SESSION")
        else:
            session_warnings.append("OFF_SESSION_REDUCED_CONFIDENCE")

    pair_statuses = evidence.get("pair_status")
    pair_record = pair_statuses.get(pair) if isinstance(pair_statuses, dict) else None
    if not isinstance(pair_record, dict):
        reasons.append("PAIR_MARKET_STATUS_MISSING")
    else:
        if pair_record.get("market_status") != "OPEN":
            reasons.append("MARKET_NOT_CONFIRMED_OPEN")
        if pair_record.get("hours_status") != "NORMAL":
            reasons.append("NON_STANDARD_MARKET_HOURS")
        if pair_record.get("holiday_status") != "NONE":
            reasons.append("HOLIDAY_STATUS_NOT_CLEAR")
        if pair_record.get("liquidity_status") != "NORMAL":
            reasons.append("LIQUIDITY_NOT_NORMAL")
        if pair_record.get("spread_status") != "NORMAL":
            reasons.append("SPREAD_STATUS_NOT_NORMAL")

    if not reasons:
        return {
            "status": "PASS",
            "approved": True,
            "symbol": pair,
            "family": horizon,
            "provider_id": evidence["provider_id"],
            "source_id": evidence["source_id"],
            "source_url": source_url,
            "calendar_version": evidence["calendar_version"],
            "retrieved_at": retrieved_at.isoformat(),
            "valid_until": valid_until.isoformat(),
            "timezone": timezone_name,
            "age_seconds": round((reference_utc - retrieved_at).total_seconds(), 3),
            "pair_status": dict(pair_record),
            "session_context": dict(session_context),
            "warnings": session_warnings,
            "policy": "FAIL_CLOSED",
        }

    return {
        "status": "BLOCKED",
        "approved": False,
        "symbol": pair,
        "family": horizon,
        "provider_id": evidence.get("provider_id") if isinstance(evidence.get("provider_id"), str) else None,
        "calendar_version": evidence.get("calendar_version") if isinstance(evidence.get("calendar_version"), str) else None,
        "reasons": reasons,
        "warnings": session_warnings,
        "session_context": dict(session_context) if isinstance(session_context, dict) else None,
        "policy": "FAIL_CLOSED",
    }
