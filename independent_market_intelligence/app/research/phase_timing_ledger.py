"""Research-only timing labels for explicitly forecast target/invalidation levels.

This module evaluates when a price path first touches levels that were known at
forecast issue time. OHLC candles cannot resolve intrabar ordering when both
levels are crossed in the same bar, so that case is labeled ambiguous.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any


def _aware(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be timezone-aware ISO-8601 text")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be timezone-aware ISO-8601 text") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamp must include timezone offset")
    return dt


def validate_phase_levels(record: dict) -> dict:
    """Validate issue-time geometry; levels are optional and must be explicit."""
    if not isinstance(record, dict):
        raise ValueError("forecast record must be an object")
    issued = _aware(record.get("issued_at"))
    anchor = record.get("anchor_price")
    if isinstance(anchor, bool) or not isinstance(anchor, (int, float)) or anchor <= 0:
        raise ValueError("anchor_price must be positive")
    direction = str(record.get("expected_path_direction") or "").upper()
    if direction not in {"UP", "DOWN"}:
        raise ValueError("phase timing requires expected_path_direction UP or DOWN")
    target = record.get("target_price")
    invalidation = record.get("invalidation_price")
    if target is None and invalidation is None:
        raise ValueError("at least one explicit target_price or invalidation_price is required")
    for name, value in (("target_price", target), ("invalidation_price", invalidation)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
            raise ValueError(f"{name} must be positive")
    if target is not None:
        if (direction == "UP" and target <= anchor) or (direction == "DOWN" and target >= anchor):
            raise ValueError("target_price must lie in the expected direction from anchor")
    if invalidation is not None:
        if (direction == "UP" and invalidation >= anchor) or (direction == "DOWN" and invalidation <= anchor):
            raise ValueError("invalidation_price must lie opposite the expected direction from anchor")
    horizon = record.get("horizon_bars")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon_bars must be a positive integer")
    expected_target_bar = record.get("expected_target_touch_bar")
    if expected_target_bar is not None and (
        isinstance(expected_target_bar, bool) or not isinstance(expected_target_bar, int)
        or expected_target_bar < 1 or expected_target_bar > horizon
    ):
        raise ValueError("expected_target_touch_bar must be an integer within the forecast horizon")
    tolerance = record.get("timing_tolerance_bars", 0)
    if isinstance(tolerance, bool) or not isinstance(tolerance, int) or tolerance < 0:
        raise ValueError("timing_tolerance_bars must be a non-negative integer")
    if expected_target_bar is not None and target is None:
        raise ValueError("expected_target_touch_bar requires an explicit target_price")
    return {"issued_at": issued, "anchor_price": float(anchor), "direction": direction,
            "target_price": float(target) if target is not None else None,
            "invalidation_price": float(invalidation) if invalidation is not None else None,
            "horizon_bars": horizon, "expected_target_touch_bar": expected_target_bar,
            "timing_tolerance_bars": tolerance}


def evaluate_phase_timing(record: dict, future_candles: list[dict]) -> dict:
    """Find first touches in completed future OHLC bars; never infer intrabar order."""
    snap = validate_phase_levels(record)
    if not isinstance(future_candles, list) or len(future_candles) < snap["horizon_bars"]:
        raise ValueError("forecast horizon is not complete")
    bars = future_candles[:snap["horizon_bars"]]
    timestamps = []
    for i, candle in enumerate(bars):
        if not isinstance(candle, dict):
            raise ValueError(f"candle {i} must be an object")
        vals = {}
        for key in ("open", "high", "low", "close"):
            value = candle.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"candle {i}: invalid {key}")
            vals[key] = float(value)
        if vals["high"] < max(vals.values()) or vals["low"] > min(vals.values()):
            raise ValueError(f"candle {i}: inconsistent OHLC")
        ts = _aware(candle.get("timestamp"))
        if ts <= snap["issued_at"]:
            raise ValueError("outcome candles must be strictly after forecast issue time")
        if timestamps and ts <= timestamps[-1]:
            raise ValueError("outcome candles must be strictly chronological")
        timestamps.append(ts)

    target_idx = invalid_idx = None
    target_time = invalid_time = None
    ambiguous_idx = None
    for i, candle in enumerate(bars):
        hit_target = snap["target_price"] is not None and candle["low"] <= snap["target_price"] <= candle["high"]
        hit_invalid = snap["invalidation_price"] is not None and candle["low"] <= snap["invalidation_price"] <= candle["high"]
        if hit_target and hit_invalid:
            # OHLC cannot order two first touches in this bar. If one level
            # was touched in an earlier bar, however, the overall first-touch
            # sequence is already known and must not be relabeled ambiguous.
            if target_idx is None and invalid_idx is None:
                ambiguous_idx = i
                target_idx, target_time = i + 1, timestamps[i].isoformat()
                invalid_idx, invalid_time = i + 1, timestamps[i].isoformat()
            else:
                if target_idx is None:
                    target_idx, target_time = i + 1, timestamps[i].isoformat()
                if invalid_idx is None:
                    invalid_idx, invalid_time = i + 1, timestamps[i].isoformat()
            break
        if hit_target and target_idx is None:
            target_idx, target_time = i + 1, timestamps[i].isoformat()
        if hit_invalid and invalid_idx is None:
            invalid_idx, invalid_time = i + 1, timestamps[i].isoformat()
        if target_idx is not None and invalid_idx is not None:
            break

    expected_bar = snap["expected_target_touch_bar"]
    timing_error = target_idx - expected_bar if target_idx is not None and expected_bar is not None else None
    if timing_error is None:
        timing_label = "NOT_EVALUABLE_TARGET_NOT_TOUCHED" if expected_bar is not None else "NOT_REQUESTED"
    elif abs(timing_error) <= snap["timing_tolerance_bars"]:
        timing_label = "ON_TIME_WITHIN_TOLERANCE"
    elif timing_error < 0:
        timing_label = "EARLY"
    else:
        timing_label = "LATE"

    if ambiguous_idx is not None:
        sequence = "AMBIGUOUS_SAME_OHLC_BAR"
    elif target_idx is not None and invalid_idx is not None:
        sequence = "TARGET_FIRST" if target_idx < invalid_idx else "INVALIDATION_FIRST"
    elif target_idx is not None:
        sequence = "TARGET_TOUCHED_NO_INVALIDATION"
    elif invalid_idx is not None:
        sequence = "INVALIDATION_TOUCHED_NO_TARGET"
    else:
        sequence = "NEITHER_LEVEL_TOUCHED"
    return {
        "forecast_id": str(record.get("forecast_id", "")),
        "symbol": str(record.get("symbol", "")).upper(),
        "family": str(record.get("family", "")).upper(),
        "session": str(record.get("session", "")).upper(),
        "issued_at": snap["issued_at"].isoformat(),
        "evaluated_through": timestamps[-1].isoformat(),
        "horizon_bars": snap["horizon_bars"],
        "target_price_at_issue": snap["target_price"],
        "invalidation_price_at_issue": snap["invalidation_price"],
        "target_first_touch_bar": target_idx,
        "target_first_touch_at": target_time,
        "invalidation_first_touch_bar": invalid_idx,
        "invalidation_first_touch_at": invalid_time,
        "first_touch_sequence": sequence,
        "same_bar_intrabar_order": "UNRESOLVABLE_FROM_OHLC" if ambiguous_idx is not None else None,
        "time_to_target_bars": target_idx,
        "time_to_invalidation_bars": invalid_idx,
        "expected_target_touch_bar_at_issue": expected_bar,
        "timing_tolerance_bars_at_issue": snap["timing_tolerance_bars"],
        "target_timing_error_bars": timing_error,
        "target_timing_label": timing_label,
        "status": "DESCRIPTIVE_PATH_TIMING_LABEL",
        "probabilities": None,
        "operational_update": "DISABLED",
        "limitations": ["Levels must be explicitly supplied and frozen at issue time.",
                        "OHLC does not reveal the order of target and invalidation within one candle.",
                        "A touch label is not a trade outcome or profitability claim."],
    }
