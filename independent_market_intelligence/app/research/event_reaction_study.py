"""Descriptive, cost-aware event reaction study; not a trading strategy or forecast."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from statistics import median
from typing import Any

from app.research.publication_evidence import publication_attestation_error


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


def study_event_reactions(
    candles: list[dict],
    events: list[dict],
    symbol: str,
    horizons_bars: list[int],
    cost_components_bps: dict,
    cost_source: str,
    timestamp_semantics: str = "BAR_CLOSE",
) -> dict:
    """Measure absolute/signed post-release movement from the last pre-event close.

    Candle timestamps must mean BAR_CLOSE. For each event, baseline is the last
    close strictly before publication; horizon 1 is the first close at/after
    publication. No price is interpolated and no missing bar is synthesized.
    Absolute movement minus explicit round-trip costs is a descriptive coverage
    statistic, not a directional strategy PnL.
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
        horizon_results = []
        for horizon in horizons:
            end_index = first_post_index + horizon - 1
            if end_index >= len(normalized):
                horizon_results.append({
                    "horizon_bars": horizon,
                    "status": "INSUFFICIENT_FUTURE_BARS",
                    "signed_move_bps": None,
                    "absolute_move_bps": None,
                    "absolute_move_after_cost_bps": None,
                    "movement_exceeds_cost": None,
                })
                continue
            final_close = normalized[end_index][1]
            signed_move = math.log(final_close / baseline) * 10000.0
            absolute_move = abs(signed_move)
            horizon_results.append({
                "horizon_bars": horizon,
                "status": "MEASURED",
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
            "currency": event.get("currency"),
            "actual_published_at": published.isoformat(),
            "publication_source_id": event.get("publication_source_id") or event.get("provider_id"),
            "baseline_close_at": normalized[baseline_index][0].isoformat(),
            "baseline_close": baseline,
            "first_post_release_close_at": normalized[first_post_index][0].isoformat(),
            "horizons": horizon_results,
        })

    summaries = []
    for horizon in horizons:
        measured = [row["horizons"][horizons.index(horizon)] for row in rows
                    if row["horizons"][horizons.index(horizon)]["status"] == "MEASURED"]
        moves = [item["absolute_move_bps"] for item in measured]
        summaries.append({
            "horizon_bars": horizon,
            "sample_size": len(measured),
            "median_absolute_move_bps": round(median(moves), 6) if moves else None,
            "mean_absolute_move_bps": round(sum(moves) / len(moves), 6) if moves else None,
            "fraction_absolute_move_exceeds_cost": (
                round(sum(item["movement_exceeds_cost"] for item in measured) / len(measured), 6)
                if measured else None
            ),
            "cost_bps": round(total_cost_bps, 6),
        })

    return {
        "study_type": "DESCRIPTIVE_POST_RELEASE_PRICE_REACTION",
        "symbol": symbol,
        "timestamp_semantics": "BAR_CLOSE",
        "baseline_policy": "LAST_CLOSE_STRICTLY_BEFORE_PUBLICATION",
        "horizon_policy": "FIRST_CLOSE_AT_OR_AFTER_PUBLICATION_THEN_N_BARS",
        "cost_model": {
            "components_bps": costs,
            "round_trip_total_bps": round(total_cost_bps, 6),
            "source": cost_source.strip(),
            "verification": "CALLER_SUPPLIED_NOT_INDEPENDENTLY_AUTHENTICATED",
        },
        "event_count_received": len(events),
        "event_count_measured": len(rows),
        "event_count_rejected_or_unmatched": rejected,
        "summaries": summaries,
        "events": rows,
        "interpretation_limits": [
            "DESCRIPTIVE_ASSOCIATION_ONLY_NOT_CAUSAL_ATTRIBUTION",
            "ABSOLUTE_MOVE_AFTER_COST_IS_NOT_DIRECTIONAL_STRATEGY_PNL",
            "NO_INTERPOLATION_OR_SYNTHETIC_CANDLES",
            "NO_CONFIDENCE_OR_SIGNIFICANCE_CLAIM",
            "EVENT_OVERLAP_AND_OTHER_SIMULTANEOUS_NEWS_MAY_CONFOUND_RESULTS",
            "COSTS_ARE_CALLER_SUPPLIED_AND_MAY_VARY_BY_HORIZON",
        ],
        "operational_promotion": "DISABLED",
        "specialist_injection": "DISABLED",
        "signal_delivery": "DISABLED",
        "trade_execution": "DISABLED",
    }
