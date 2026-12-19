"""Descriptive, cost-aware event reaction study; not a trading strategy or forecast."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any

from app.research.publication_evidence import publication_attestation_error
from app.research.clustered_inference import cluster_bootstrap_mean


def _timestamp(value: Any) -> datetime | None:
    if isinstance(value, (int, float)) and math.isfinite(value):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _finite_nonnegative(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(float(value)) or float(value) < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return float(value)


def _group_summaries(rows: list[dict], horizons: list[int], total_cost_bps: float) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        key = (str(row.get("event_family") or "UNKNOWN").upper(),
               str(row.get("currency") or "UNKNOWN").upper())
        groups.setdefault(key, []).append(row)
    result = []
    for (family, currency), members in sorted(groups.items()):
        for horizon in horizons:
            measured = [next(item for item in row["horizons"] if item["horizon_bars"] == horizon)
                        for row in members]
            measured = [item for item in measured if item["status"] == "MEASURED"]
            moves = [item["absolute_move_bps"] for item in measured]
            result.append({
                "event_family": family,
                "currency": currency,
                "horizon_bars": horizon,
                "sample_size": len(measured),
                "median_absolute_move_bps": round(median(moves), 6) if moves else None,
                "mean_absolute_move_bps": round(sum(moves) / len(moves), 6) if moves else None,
                "fraction_absolute_move_exceeds_cost": (
                    round(sum(item["movement_exceeds_cost"] for item in measured) / len(measured), 6)
                    if measured else None
                ),
                "cost_bps": round(total_cost_bps, 6),
                "independence_warning": "EVENTS_MAY_BE_CLUSTERED_OR_CONFOUNDED",
            })
    return result


def _mark_overlapping_windows(rows: list[dict], max_horizon: int) -> list[dict]:
    """Mark overlapping event windows; never treat overlapping rows as independent."""
    intervals = []
    for index, row in enumerate(rows):
        result = next((item for item in row["horizons"]
                       if item["horizon_bars"] == max_horizon and item["status"] == "MEASURED"), None)
        if result is None:
            continue
        start = _timestamp(row["actual_published_at"])
        end = _timestamp(result["end_close_at"])
        if start is not None and end is not None:
            intervals.append((index, start, end))
    overlaps: dict[int, set[int]] = {index: set() for index, _, _ in intervals}
    intervals.sort(key=lambda item: item[1])
    active: list[tuple[int, datetime, datetime]] = []
    for current in intervals:
        active = [item for item in active if item[2] >= current[1]]
        for other in active:
            overlaps[current[0]].add(other[0])
            overlaps[other[0]].add(current[0])
        active.append(current)
    for index, row in enumerate(rows):
        neighbors = sorted(overlaps.get(index, set()))
        row["overlapping_event_count"] = len(neighbors)
        row["overlapping_event_evidence_ids"] = [
            rows[other].get("evidence_id") for other in neighbors
        ]
        row["independent_observation"] = not bool(neighbors)
    return rows


def study_event_reactions(
    candles: list[dict],
    events: list[dict],
    symbol: str,
    horizons_bars: list[int],
    cost_components_bps: dict,
    cost_source: str,
    timestamp_semantics: str = "BAR_CLOSE",
    pre_event_lookback_bars: int = 0,
) -> dict:
    """Measure post-release moves, optional pre-release drift, and event overlap.

    Candle timestamps must mean BAR_CLOSE. Baseline is the last close strictly
    before publication; horizon 1 is the first close at/after publication.
    The optional pre-event measure compares the close N bars before baseline
    with baseline. It is an anticipation/drift diagnostic, not causal evidence.
    """
    if not isinstance(candles, list) or len(candles) < 2:
        raise ValueError("at least two candles are required")
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    symbol = str(symbol or "").strip().upper()
    if len(symbol) != 6 or not symbol.isalpha():
        raise ValueError("symbol must be a six-letter FX pair such as EURUSD")
    if timestamp_semantics != "BAR_CLOSE":
        raise ValueError("timestamp_semantics must be BAR_CLOSE; BAR_OPEN is not supported")
    if not isinstance(horizons_bars, list) or not horizons_bars or len(horizons_bars) > 12:
        raise ValueError("horizons_bars must contain 1 to 12 horizons")
    if any(type(h) is not int or not 1 <= h <= 500 for h in horizons_bars):
        raise ValueError("each horizon must be an integer from 1 to 500 bars")
    horizons = sorted(set(horizons_bars))
    if type(pre_event_lookback_bars) is not int or not 0 <= pre_event_lookback_bars <= 500:
        raise ValueError("pre_event_lookback_bars must be an integer from 0 to 500")
    required_costs = ("spread", "commission", "slippage", "swap")
    if not isinstance(cost_components_bps, dict) or set(cost_components_bps) != set(required_costs):
        raise ValueError("cost_components_bps must contain exactly spread, commission, slippage and swap")
    costs = {key: _finite_nonnegative(cost_components_bps[key], f"{key} cost") for key in required_costs}
    total_cost_bps = sum(costs.values())
    if not isinstance(cost_source, str) or not cost_source.strip():
        raise ValueError("cost_source is required; costs must not be inferred")

    normalized = []
    previous = None
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"candle {index} must be an object")
        stamp = _timestamp(candle.get("timestamp"))
        close = candle.get("close")
        if stamp is None:
            raise ValueError(f"candle {index} timestamp must be timezone-aware")
        if type(close) not in (int, float) or not math.isfinite(float(close)) or float(close) <= 0:
            raise ValueError(f"candle {index} close must be finite and positive")
        if previous is not None and stamp <= previous:
            raise ValueError("candle timestamps must be strictly increasing")
        previous = stamp
        normalized.append((stamp, float(close)))

    allowed_currencies = {symbol[:3], symbol[3:]}
    normalized_events = []
    seen_evidence = set()
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"event {index} must be an object")
        currency = str(event.get("currency") or "").strip().upper()
        if currency not in allowed_currencies:
            continue
        error = publication_attestation_error(event)
        if error:
            continue
        published = _timestamp(event.get("actual_published_at"))
        if published is None:
            continue
        evidence_id = str(event.get("publication_evidence_id") or event.get("evidence_id") or "").strip()
        if evidence_id and evidence_id in seen_evidence:
            continue
        if evidence_id:
            seen_evidence.add(evidence_id)
        normalized_events.append((event, published))
    normalized_events.sort(key=lambda pair: (pair[1], str(pair[0].get("evidence_id") or "")))

    rows = []
    rejected = len(events) - len(normalized_events)
    for event, published in normalized_events:
        before = [i for i, (stamp, _) in enumerate(normalized) if stamp < published]
        after = [i for i, (stamp, _) in enumerate(normalized) if stamp >= published]
        if not before or not after:
            rejected += 1
            continue
        baseline_index = before[-1]
        first_post_index = after[0]
        if first_post_index <= baseline_index:
            rejected += 1
            continue
        baseline = normalized[baseline_index][1]
        pre_event = None
        if pre_event_lookback_bars:
            pre_index = baseline_index - pre_event_lookback_bars
            if pre_index >= 0:
                pre_move = math.log(baseline / normalized[pre_index][1]) * 10000.0
                pre_event = {
                    "status": "MEASURED",
                    "lookback_bars": pre_event_lookback_bars,
                    "start_close_at": normalized[pre_index][0].isoformat(),
                    "end_close_at": normalized[baseline_index][0].isoformat(),
                    "signed_move_bps": round(pre_move, 6),
                    "absolute_move_bps": round(abs(pre_move), 6),
                }
            else:
                pre_event = {"status": "INSUFFICIENT_PRE_EVENT_BARS",
                             "lookback_bars": pre_event_lookback_bars}
        horizon_results = []
        for horizon in horizons:
            end_index = first_post_index + horizon - 1
            if end_index >= len(normalized):
                horizon_results.append({
                    "horizon_bars": horizon, "status": "INSUFFICIENT_FUTURE_BARS",
                    "signed_move_bps": None, "absolute_move_bps": None,
                    "absolute_move_after_cost_bps": None, "movement_exceeds_cost": None,
                })
                continue
            final_close = normalized[end_index][1]
            signed_move = math.log(final_close / baseline) * 10000.0
            absolute_move = abs(signed_move)
            horizon_results.append({
                "horizon_bars": horizon, "status": "MEASURED",
                "start_close_at": normalized[baseline_index][0].isoformat(),
                "end_close_at": normalized[end_index][0].isoformat(),
                "signed_move_bps": round(signed_move, 6),
                "absolute_move_bps": round(absolute_move, 6),
                "absolute_move_after_cost_bps": round(absolute_move - total_cost_bps, 6),
                "movement_exceeds_cost": absolute_move > total_cost_bps,
            })
        rows.append({
            "evidence_id": event.get("evidence_id"),
            "event_name": event.get("event_name"),
            "event_family": event.get("event_family"),
            "currency": currency,
            "actual_published_at": published.isoformat(),
            "publication_source_id": event.get("publication_source_id") or event.get("provider_id"),
            "baseline_close_at": normalized[baseline_index][0].isoformat(),
            "baseline_close": baseline,
            "first_post_release_close_at": normalized[first_post_index][0].isoformat(),
            "pre_event_drift": pre_event,
            "horizons": horizon_results,
        })

    summaries = []
    for horizon in horizons:
        measured = [next(item for item in row["horizons"] if item["horizon_bars"] == horizon)
                    for row in rows]
        measured = [item for item in measured if item["status"] == "MEASURED"]
        moves = [item["absolute_move_bps"] for item in measured]
        measured_rows = [
            (row, next(item for item in row["horizons"] if item["horizon_bars"] == horizon))
            for row in rows
            if next(item for item in row["horizons"] if item["horizon_bars"] == horizon)["status"] == "MEASURED"
        ]
        def clustered_interval(value_key: str) -> dict:
            observations = []
            for event_row, horizon_row in measured_rows:
                published_at = _timestamp(event_row["actual_published_at"])
                observations.append({
                    "cluster_id": published_at.date().isoformat(),
                    "value": horizon_row[value_key],
                })
            return cluster_bootstrap_mean(observations)
        summaries.append({
            "horizon_bars": horizon, "sample_size": len(measured),
            "median_absolute_move_bps": round(median(moves), 6) if moves else None,
            "mean_absolute_move_bps": round(sum(moves) / len(moves), 6) if moves else None,
            "fraction_absolute_move_exceeds_cost": (
                round(sum(item["movement_exceeds_cost"] for item in measured) / len(measured), 6)
                if measured else None
            ),
            "cluster_bootstrap_95pct_ci": {
                "signed_move_bps": clustered_interval("signed_move_bps"),
                "absolute_move_bps": clustered_interval("absolute_move_bps"),
                "absolute_move_after_cost_bps": clustered_interval("absolute_move_after_cost_bps"),
            },
            "cost_bps": round(total_cost_bps, 6),
        })
    _mark_overlapping_windows(rows, max(horizons))
    return {
        "study_type": "DESCRIPTIVE_POST_RELEASE_PRICE_REACTION",
        "symbol": symbol,
        "timestamp_semantics": "BAR_CLOSE",
        "baseline_policy": "LAST_CLOSE_STRICTLY_BEFORE_PUBLICATION",
        "horizon_policy": "FIRST_CLOSE_AT_OR_AFTER_PUBLICATION_THEN_N_BARS",
        "pre_event_policy": ("LAST_CLOSE_N_BARS_BEFORE_BASELINE" if pre_event_lookback_bars else "DISABLED"),
        "overlap_policy": "OVERLAPPING_MAX_HORIZON_WINDOWS_FLAGGED_NOT_ASSUMED_INDEPENDENT",
        "cost_model": {
            "components_bps": costs, "round_trip_total_bps": round(total_cost_bps, 6),
            "source": cost_source.strip(),
            "verification": "CALLER_SUPPLIED_NOT_INDEPENDENTLY_AUTHENTICATED",
        },
        "event_count_received": len(events),
        "event_count_measured": len(rows),
        "event_count_rejected_or_unmatched": rejected,
        "summaries": summaries,
        "grouped_summaries": _group_summaries(rows, horizons, total_cost_bps),
        "overlap_diagnostics": {
            "events_with_overlapping_windows": sum(1 for row in rows if row["overlapping_event_count"]),
            "events_without_detected_overlap": sum(1 for row in rows if not row["overlapping_event_count"]),
            "max_horizon_bars": max(horizons),
            "warning": "Overlapping observations are dependent; grouped summaries are descriptive only.",
        },
        "events": rows,
        "interpretation_limits": [
            "DESCRIPTIVE_ASSOCIATION_ONLY_NOT_CAUSAL_ATTRIBUTION",
            "ABSOLUTE_MOVE_AFTER_COST_IS_NOT_DIRECTIONAL_STRATEGY_PNL",
            "NO_INTERPOLATION_OR_SYNTHETIC_CANDLES",
            "CLUSTER_BOOTSTRAP_INTERVALS_REQUIRE_AT_LEAST_TEN_DISTINCT_UTC_DATES",
            "CLUSTER_BOOTSTRAP_INTERVALS_ARE_DESCRIPTIVE_AND_NOT_MULTIPLICITY_ADJUSTED",
            "EVENT_OVERLAP_AND_OTHER_SIMULTANEOUS_NEWS_MAY_CONFOUND_RESULTS",
            "COSTS_ARE_CALLER_SUPPLIED_AND_MAY_VARY_BY_HORIZON",
            "GROUPED_EVENT_COUNTS_ARE_NOT_INDEPENDENT_SAMPLE_COUNTS",
            "PRE_EVENT_DRIFT_IS_NOT_PROOF_OF_INFORMATION_LEAKAGE_OR_CAUSAL_ANTICIPATION",
        ],
        "operational_promotion": "DISABLED",
        "specialist_injection": "DISABLED",
        "signal_delivery": "DISABLED",
        "trade_execution": "DISABLED",
    }
