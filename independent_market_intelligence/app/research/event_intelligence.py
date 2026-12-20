"""Point-in-time event intelligence for pre-release research.

This module accepts only event-calendar facts published by the as-of time and
historical outcomes already observable by that time. It returns empirical
analog diagnostics, never a calibrated probability or a trading signal.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from statistics import median
from typing import Any


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field} must be finite")
    return result


def _wilson(successes: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n <= 0:
        return [0.0, 1.0]
    p = successes / n
    d = 1 + z*z/n
    center = (p + z*z/(2*n))/d
    radius = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return [max(0.0, center-radius), min(1.0, center+radius)]


def validate_event_calendar(events: list[dict[str, Any]], as_of: str,
                            provider_id: str | None, dataset_id: str | None,
                            licence_reference: str | None,
                            feed_complete: bool) -> dict[str, Any]:
    cutoff = _utc(as_of, "as_of")
    provenance = all(isinstance(x, str) and x.strip()
                     for x in (provider_id, dataset_id, licence_reference))
    clean, errors, seen = [], [], set()
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    for i, item in enumerate(events):
        if not isinstance(item, dict):
            errors.append(f"event_{i}_not_object")
            continue
        required = ("event_id", "event_type", "scheduled_at", "published_at",
                    "currency", "impact", "title")
        if any(not isinstance(item.get(k), str) or not item[k].strip() for k in required):
            errors.append(f"event_{i}_missing_required_fields")
            continue
        try:
            published = _utc(item["published_at"], f"event_{i}.published_at")
            scheduled = _utc(item["scheduled_at"], f"event_{i}.scheduled_at")
        except ValueError:
            errors.append(f"event_{i}_invalid_timestamp")
            continue
        if published > cutoff:
            errors.append(f"event_{i}_lookahead_publication")
            continue
        if item["event_id"] in seen:
            errors.append(f"event_{i}_duplicate_id")
            continue
        seen.add(item["event_id"])
        impact = item["impact"].upper()
        currency = item["currency"].upper()
        if impact not in {"HIGH", "MEDIUM", "LOW"}:
            errors.append(f"event_{i}_invalid_impact")
            continue
        if currency not in {"USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD", "CNY", "ALL"}:
            errors.append(f"event_{i}_invalid_currency")
            continue
        clean.append({
            **item, "impact": impact, "currency": currency,
            "published_at_utc": published.isoformat(),
            "scheduled_at_utc": scheduled.isoformat(),
            "minutes_to_release": (scheduled-cutoff).total_seconds()/60,
        })
    valid = feed_complete is True and provenance and not errors
    return {
        "status": "VALID_POINT_IN_TIME_EVENT_CALENDAR" if valid else "INCOMPLETE_OR_INVALID",
        "as_of": cutoff.isoformat(),
        "provider_id": provider_id if provenance else None,
        "dataset_id": dataset_id if provenance else None,
        "licence_reference": licence_reference if provenance else None,
        "feed_complete": feed_complete is True,
        "events": clean,
        "high_impact_events": [x for x in clean if x["impact"] == "HIGH"],
        "errors": errors,
        "future_scheduled_events_are_allowed": True,
        "publication_lookahead_is_forbidden": True,
        "source_authenticity": "OPERATOR_ATTESTED_NOT_VENDOR_SIGNATURE_VERIFIED",
        "signal_voting": "FORBIDDEN",
    }


def evaluate_pre_release_analogs(current_event: dict[str, Any],
                                 historical_events: list[dict[str, Any]],
                                 as_of: str, top_k: int = 100) -> dict[str, Any]:
    """Nearest historical analog diagnostics using only outcomes known by as_of."""
    cutoff = _utc(as_of, "as_of")
    if not isinstance(top_k, int) or isinstance(top_k, bool) or not 10 <= top_k <= 500:
        raise ValueError("top_k must be an integer from 10 to 500")
    if not isinstance(current_event, dict) or not isinstance(historical_events, list):
        raise ValueError("current_event and historical_events have invalid types")
    event_type = current_event.get("event_type")
    currency = current_event.get("currency")
    if not isinstance(event_type, str) or not event_type.strip():
        raise ValueError("current event_type is required")
    if not isinstance(currency, str) or not currency.strip():
        raise ValueError("current currency is required")
    current_published = _utc(current_event.get("published_at"), "current_event.published_at")
    current_scheduled = _utc(current_event.get("scheduled_at"), "current_event.scheduled_at")
    if current_published > cutoff:
        raise ValueError("current event was not published by the as-of time")
    if current_scheduled <= cutoff:
        raise ValueError("pre-release evaluation requires a future scheduled event")
    current_features = current_event.get("feature_vector")
    if not isinstance(current_features, dict) or not current_features:
        raise ValueError("current event requires a non-empty pre-release feature_vector")
    dimensions = sorted(current_features)
    forbidden_tokens = ("actual", "realized", "outcome", "post_release", "after_release")
    if any(any(token in str(key).casefold() for token in forbidden_tokens) for key in dimensions):
        raise ValueError("pre-release feature names must not contain post-release or realized outcome fields")
    current_values = {k: _number(current_features[k], f"current feature {k}") for k in dimensions}
    candidates = []
    rejected = {"future_publication": 0, "future_outcome": 0, "future_event": 0,
                "incompatible_features": 0, "invalid_records": 0}
    for row in historical_events:
        try:
            if not isinstance(row, dict):
                raise ValueError("record")
            if str(row.get("event_type", "")).casefold() != event_type.casefold():
                continue
            if str(row.get("currency", "")).upper() != currency.upper():
                continue
            published = _utc(row.get("published_at"), "historical.published_at")
            scheduled = _utc(row.get("scheduled_at"), "historical.scheduled_at")
            outcome_observed = _utc(row.get("outcome_observed_at"), "historical.outcome_observed_at")
            if published > cutoff:
                rejected["future_publication"] += 1
                continue
            if outcome_observed > cutoff:
                rejected["future_outcome"] += 1
                continue
            if scheduled >= current_scheduled:
                rejected["future_event"] += 1
                continue
            features = row.get("feature_vector")
            if not isinstance(features, dict) or sorted(features) != dimensions:
                rejected["incompatible_features"] += 1
                continue
            values = {k: _number(features[k], f"historical feature {k}") for k in dimensions}
            gross = _number(row.get("realized_move_bps"), "realized_move_bps")
            costs = {key: _number(row.get(key, 0.0), key) for key in
                     ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")}
            if any(value < 0 for value in costs.values()):
                raise ValueError("negative transaction cost")
            cluster = row.get("date_cluster")
            if not isinstance(cluster, str) or not cluster.strip():
                raise ValueError("missing date_cluster")
            candidates.append({
                "features": values, "net_move_bps": gross-sum(costs.values()),
                "date_cluster": cluster.strip(), "event_id": row.get("event_id"),
            })
        except (ValueError, TypeError, KeyError):
            rejected["invalid_records"] += 1
    if not candidates:
        return {
            "status": "NO_ELIGIBLE_HISTORICAL_ANALOGS",
            "analog_count": 0, "estimated_probability": None,
            "calibration": "NOT_CALIBRATED", "signal_emission": "DISABLED",
            "rejected_record_counts": rejected,
        }
    scales = {}
    for key in dimensions:
        values = [item["features"][key] for item in candidates]
        center = median(values)
        mad = median([abs(value-center) for value in values])
        scales[key] = max(1.4826*mad, 1e-9)
    for item in candidates:
        item["distance"] = math.sqrt(sum(
            ((item["features"][key]-current_values[key])/scales[key])**2
            for key in dimensions
        )/len(dimensions))
    candidates.sort(key=lambda x: (x["distance"], str(x.get("event_id") or "")))
    selected = candidates[:top_k]
    net = [item["net_move_bps"] for item in selected]
    positive = sum(value > 0 for value in net)
    negative = sum(value < 0 for value in net)
    flat = len(net)-positive-negative
    clusters = len({item["date_cluster"] for item in selected})
    expectancy = sum(net)/len(net)
    enough = len(net) >= 30 and clusters >= 10
    return {
        "status": "DESCRIPTIVE_PRE_RELEASE_ANALOGS" if enough else "INSUFFICIENT_ANALOG_EVIDENCE",
        "event_type": event_type, "currency": currency.upper(),
        "analog_count": len(net), "independent_date_clusters": clusters,
        "positive_net_move_fraction": positive/len(net),
        "positive_net_move_fraction_wilson_95_ci": _wilson(positive, len(net)),
        "negative_net_move_fraction": negative/len(net),
        "flat_count": flat,
        "mean_net_move_bps": expectancy,
        "all_in_costs_reconciled": True,
        "nearest_analog_distance_median": median([item["distance"] for item in selected]),
        "rejected_record_counts": rejected,
        "estimated_probability": None,
        "calibration": "NOT_CALIBRATED",
        "interpretation": "Historical nearest-analog frequencies are descriptive research evidence, not a calibrated probability or a forecast guarantee.",
        "pre_release_only_features": True,
        "future_outcomes_used": False,
        "signal_emission": "DISABLED",
        "promotion": "FORBIDDEN_PENDING_PREREGISTERED_OOS_AND_INDEPENDENT_CALIBRATION",
    }
