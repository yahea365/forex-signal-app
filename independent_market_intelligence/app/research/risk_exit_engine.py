"""Research-only stop/target geometry specialist.

The planner proposes structurally invalidating exits with volatility-aware bounds.
It does not size positions, emit orders, or claim empirically optimal parameters.
"""
from __future__ import annotations

from math import isfinite
from typing import Any

ENGINE_ID = "RISK-EXIT-ENGINE-001"
FAMILY_ATR_BOUNDS = {
    # These are conservative research search bounds, not calibrated constants.
    "SCALP": (0.8, 2.2),
    "SWING": (1.0, 3.0),
    "MULTI_DAY": (1.2, 4.0),
    "FUTURE_TURNING_POINT": (1.0, 3.0),
}


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    ranges = []
    for previous, current in zip(candles[-period-1:-1], candles[-period:]):
        try:
            high, low = float(current["high"]), float(current["low"])
            previous_close = float(previous["close"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        if not all(isfinite(x) and x > 0 for x in (high, low, previous_close)) or high < low:
            return None
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    value = sum(ranges) / len(ranges)
    return value if value > 0 and isfinite(value) else None


def build_risk_exit_plan(
    *, family: str, direction: str, entry_price: float,
    candles: list[dict[str, Any]], min_reward_risk: float = 1.5,
    max_reward_risk: float = 3.0, structure_lookback: int = 15,
) -> dict[str, Any]:
    """Return a descriptive plan; insufficient or invalid structure fails closed.

    The default lookback is deliberately at least 15 because the validation below
    rejects shorter structural windows. Keeping the public default and validator
    aligned prevents valid calls from being mislabeled UNAVAILABLE.
    """
    base = {
        "engine_id": ENGINE_ID, "status": "UNAVAILABLE",
        "mode": "RESEARCH_ONLY_NO_ORDER_OR_POSITION_SIZING",
        "family": family, "direction": direction,
        "stop_loss": None, "take_profit": None,
        "risk_distance": None, "reward_risk": None,
        "position_sizing": "DISABLED_UNTIL_PIP_VALUE_AND_ACCOUNT_CURRENCY_ARE_VERIFIED",
        "parameters": {
            "atr_period": 14, "structure_lookback": structure_lookback,
            "invalidation_buffer_atr": 0.15,
            "family_atr_floor": FAMILY_ATR_BOUNDS.get(family, (None, None))[0],
            "family_atr_cap": FAMILY_ATR_BOUNDS.get(family, (None, None))[1],
            "minimum_reward_risk": min_reward_risk,
            "maximum_reward_risk": max_reward_risk,
            "status": "UNVALIDATED_RESEARCH_PARAMETERS_REQUIRE_PREREGISTERED_OOS_TESTS",
        },
    }
    if family not in FAMILY_ATR_BOUNDS or direction not in {"BUY", "SELL"}:
        return {**base, "reason": "UNSUPPORTED_FAMILY_OR_DIRECTION"}
    if (
        isinstance(structure_lookback, bool)
        or not isinstance(structure_lookback, int)
        or structure_lookback < 15
        or isinstance(min_reward_risk, bool)
        or isinstance(max_reward_risk, bool)
    ):
        return {**base, "reason": "INVALID_RISK_PARAMETER_TYPES_OR_BOUNDS"}
    try:
        minimum_rr, maximum_rr = float(min_reward_risk), float(max_reward_risk)
        entry = float(entry_price)
        if (
            not isfinite(minimum_rr) or not isfinite(maximum_rr)
            or minimum_rr <= 0 or maximum_rr < minimum_rr
            or not isfinite(entry) or entry <= 0
            or not isinstance(candles, list)
            or len(candles) < max(15, structure_lookback)
        ):
            raise ValueError
        for candle in candles[-structure_lookback:]:
            high, low, close = float(candle["high"]), float(candle["low"]), float(candle["close"])
            if not all(isfinite(x) and x > 0 for x in (high, low, close)) or high < low:
                raise ValueError
        atr = _atr(candles)
        if atr is None:
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError):
        return {**base, "reason": "INSUFFICIENT_OR_INVALID_OHLCV_OR_RISK_PARAMETERS"}

    recent = candles[-structure_lookback:]
    highs = [float(item["high"]) for item in recent]
    lows = [float(item["low"]) for item in recent]
    buffer = 0.15 * atr
    floor_atr, cap_atr = FAMILY_ATR_BOUNDS[family]

    if direction == "BUY":
        invalidation = min(lows) - buffer
        structural_distance = entry - invalidation
        stop_distance = max(structural_distance, floor_atr * atr)
        target_levels = [value for value in highs if value > entry]
        target_level = min(target_levels) if target_levels else None
        sign = 1.0
    else:
        invalidation = max(highs) + buffer
        structural_distance = invalidation - entry
        stop_distance = max(structural_distance, floor_atr * atr)
        target_levels = [value for value in lows if value < entry]
        target_level = max(target_levels) if target_levels else None
        sign = -1.0

    if structural_distance <= 0 or stop_distance > cap_atr * atr:
        return {**base, "status": "NO_VALID_RISK_GEOMETRY",
                "reason": "STRUCTURAL_INVALIDATION_OUTSIDE_FAMILY_VOLATILITY_BOUND",
                "atr": atr, "structural_invalidation": invalidation,
                "atr_bounds": {"floor": floor_atr, "cap": cap_atr}}

    if target_level is None:
        return {**base, "status": "NO_VALID_RISK_GEOMETRY",
                "reason": "NO_OBSERVED_OPPOSING_STRUCTURE_FOR_TARGET",
                "atr": atr, "structural_invalidation": invalidation}

    target_distance = abs(target_level - entry)
    raw_rr = target_distance / stop_distance
    if raw_rr < minimum_rr:
        return {**base, "status": "NO_VALID_RISK_GEOMETRY",
                "reason": "NEAREST_STRUCTURE_DOES_NOT_SUPPORT_MINIMUM_REWARD_RISK",
                "atr": atr, "structural_invalidation": invalidation,
                "observed_structure_reward_risk": raw_rr}

    planned_reward = min(target_distance, maximum_rr * stop_distance)
    stop = entry - sign * stop_distance
    target = entry + sign * planned_reward
    return {
        **base, "status": "RESEARCH_PLAN_AVAILABLE",
        "reason": "VOLATILITY_BOUNDED_STRUCTURAL_INVALIDATION_AND_OPPOSING_STRUCTURE",
        "entry_price": entry, "atr": atr, "atr_multiple": stop_distance / atr,
        "structural_invalidation": invalidation,
        "stop_loss": stop, "take_profit": target,
        "risk_distance": stop_distance,
        "reward_distance": planned_reward,
        "reward_risk": planned_reward / stop_distance,
        "caveats": [
            "OHLC swing extremes are provisional structure proxies, not confirmed pivots.",
            "Spread, commission, slippage, swap, gaps and event jumps are not included in this geometry.",
            "No pip-value conversion or position size is produced.",
        ],
    }
