"""Confirmed floor/ceiling reversal diagnostics for the independent research lab.

This module detects provisional, OHLC-confirmed turning-point research candidates.
It is not a predictive model, does not emit trade signals, and has no daily quota.
All thresholds are explicit research parameters requiring preregistered OOS validation.
"""
from __future__ import annotations

import math
from typing import Any

ENGINE_VERSION = "imi-turning-point-diagnostic-v1"


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return result


def _atr(candles: list[dict[str, Any]], period: int) -> float:
    if len(candles) < period + 1:
        raise ValueError("insufficient candles for ATR")
    ranges = []
    for previous, current in zip(candles[-period - 1:-1], candles[-period:]):
        high = _number(current.get("high"), "high")
        low = _number(current.get("low"), "low")
        previous_close = _number(previous.get("close"), "previous_close")
        if high < low:
            raise ValueError("invalid OHLC range")
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    value = sum(ranges) / period
    if not math.isfinite(value) or value <= 0:
        raise ValueError("ATR is unavailable")
    return value


def _confirmed_pivots(
    candles: list[dict[str, Any]], *, side: str, left: int, right: int,
    lookback: int,
) -> list[int]:
    key = "low" if side == "FLOOR" else "high"
    start = max(left, len(candles) - lookback)
    stop = len(candles) - right
    pivots = []
    for index in range(start, stop):
        value = _number(candles[index].get(key), key)
        neighborhood = [
            _number(candles[j].get(key), key)
            for j in range(index - left, index + right + 1)
        ]
        if side == "FLOOR":
            is_pivot = value == min(neighborhood) and any(x > value for x in neighborhood)
        else:
            is_pivot = value == max(neighborhood) and any(x < value for x in neighborhood)
        if is_pivot:
            pivots.append(index)
    return pivots


def detect_turning_point_candidates(
    snapshot: Any, *, pivot_left: int = 3, pivot_right: int = 2,
    confirmation_bars: int = 2, lookback: int = 48,
    atr_period: int = 14, max_distance_atr: float = 1.5,
    reversal_buffer_atr: float = 0.20,
) -> dict[str, Any]:
    """Detect BUY-near-floor / SELL-near-ceiling candidates with later confirmation.

    The pivot is only considered after the right-side candles exist. The latest
    completed candle must then confirm reversal. Values are research heuristics,
    not calibrated thresholds or a win-rate estimate.
    """
    for name, value, minimum, maximum in (
        ("pivot_left", pivot_left, 1, 20),
        ("pivot_right", pivot_right, 1, 10),
        ("confirmation_bars", confirmation_bars, 1, 10),
        ("lookback", lookback, 10, 500),
        ("atr_period", atr_period, 5, 100),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")
    for name, value in (("max_distance_atr", max_distance_atr),
                        ("reversal_buffer_atr", reversal_buffer_atr)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")

    snapshot.validate()
    candles = list(snapshot.candles)
    minimum_bars = max(30, atr_period + 1, pivot_left + pivot_right + confirmation_bars + 5)
    if len(candles) < minimum_bars:
        raise ValueError(f"at least {minimum_bars} candles are required")
    for index, candle in enumerate(candles):
        o = _number(candle.get("open"), f"candles[{index}].open")
        h = _number(candle.get("high"), f"candles[{index}].high")
        low = _number(candle.get("low"), f"candles[{index}].low")
        c = _number(candle.get("close"), f"candles[{index}].close")
        if h < max(o, c, low) or low > min(o, c):
            raise ValueError(f"candles[{index}] has invalid OHLC geometry")

    atr = _atr(candles, atr_period)
    last, previous = candles[-1], candles[-2]
    close = _number(last["close"], "last.close")
    previous_close = _number(previous["close"], "previous.close")
    confirmation_slice = candles[-confirmation_bars - 1:-1]
    confirmation_high = max(_number(item["high"], "confirmation.high") for item in confirmation_slice)
    confirmation_low = min(_number(item["low"], "confirmation.low") for item in confirmation_slice)
    candidates = []

    for side, direction in (("FLOOR", "BUY"), ("CEILING", "SELL")):
        pivots = _confirmed_pivots(
            candles, side=side, left=pivot_left, right=pivot_right, lookback=lookback,
        )
        for pivot_index in reversed(pivots):
            pivot = candles[pivot_index]
            pivot_price = _number(pivot["low" if side == "FLOOR" else "high"], "pivot_price")
            distance = (close - pivot_price) if side == "FLOOR" else (pivot_price - close)
            if distance < 0 or distance > float(max_distance_atr) * atr:
                continue
            if side == "FLOOR":
                confirmed = (
                    close > confirmation_high
                    and close > previous_close
                    and close >= pivot_price + float(reversal_buffer_atr) * atr
                )
                zone = [pivot_price, pivot_price + float(reversal_buffer_atr) * atr]
            else:
                confirmed = (
                    close < confirmation_low
                    and close < previous_close
                    and close <= pivot_price - float(reversal_buffer_atr) * atr
                )
                zone = [pivot_price - float(reversal_buffer_atr) * atr, pivot_price]
            if not confirmed:
                continue
            candidates.append({
                "family": "FUTURE_TURNING_POINT",
                "direction": direction,
                "turning_point_location": side,
                "status": "CONFIRMED_RESEARCH_CANDIDATE",
                "location_confirmation": True,
                "reversal_confirmation": True,
                "pivot": {
                    "timestamp": pivot.get("timestamp"),
                    "index": pivot_index,
                    "price": pivot_price,
                    "zone_low": zone[0],
                    "zone_high": zone[1],
                },
                "confirmation": {
                    "timestamp": last.get("timestamp"),
                    "close": close,
                    "close_beyond_previous_extreme": True,
                    "close_directionally_confirmed": True,
                },
                "distance_from_pivot_atr": round(distance / atr, 6),
                "research_parameters": {
                    "pivot_left": pivot_left, "pivot_right": pivot_right,
                    "confirmation_bars": confirmation_bars, "lookback": lookback,
                    "atr_period": atr_period, "max_distance_atr": float(max_distance_atr),
                    "reversal_buffer_atr": float(reversal_buffer_atr),
                    "validation_status": "UNVALIDATED_RESEARCH_HEURISTICS",
                },
                "probability": None,
                "win_rate_claim": None,
                "signal_emission": "DISABLED",
            })
            break

    candidates.sort(key=lambda item: (item["distance_from_pivot_atr"], item["direction"]))
    return {
        "engine_version": ENGINE_VERSION,
        "mode": "FLOOR_CEILING_REVERSAL_RESEARCH_DIAGNOSTIC",
        "snapshot": {
            "snapshot_id": snapshot.snapshot_id,
            "symbol": snapshot.symbol,
            "timeframe": snapshot.timeframe,
            "source": snapshot.source,
            "source_timestamp": snapshot.source_timestamp,
        },
        "atr": atr,
        "candidates": candidates,
        "status": "CANDIDATES_FOUND" if candidates else "NO_CONFIRMED_TURNING_POINT",
        "daily_quota": None,
        "limitations": [
            "A confirmed local pivot and candle reversal are not proof of a durable market turn.",
            "Thresholds require preregistered, cost-aware, chronological OOS validation.",
            "This diagnostic does not estimate probability, calibrated win rate, entry execution, or position size.",
            "No candidate is emitted as a trading signal.",
        ],
        "signal_emission": "DISABLED",
        "production_execution": "DISABLED",
    }
