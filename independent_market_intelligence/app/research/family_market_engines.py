"""Four differentiated family engines for candidate consistency and pivot detection.

These engines use only validated OHLC snapshots and explicitly identify unavailable
tick/order-book, macro and cross-asset inputs. They may gate a family candidate or
supply a confirmed turning-point research candidate; they never publish, approve,
or execute a trade. Chief approval remains mandatory.
"""
from __future__ import annotations

import math
from typing import Any

from app.research.turning_point_engine import detect_turning_point_candidates

ENGINE_VERSIONS = {
    "SCALP": "imi-scalp-candle-microstructure-proxy-v1",
    "SWING": "imi-swing-structure-pullback-v1",
    "MULTI_DAY": "imi-multiday-drift-volatility-regime-v1",
    "FUTURE_TURNING_POINT": "imi-turning-point-confirmed-pivot-v1",
}


def _series(snapshot: Any, minimum: int) -> tuple[list[dict], list[float]]:
    snapshot.validate(min_bars=minimum)
    candles = list(snapshot.candles)
    closes = []
    for index, candle in enumerate(candles):
        values = {key: float(candle[key]) for key in ("open", "high", "low", "close")}
        if not all(math.isfinite(value) and value > 0 for value in values.values()):
            raise ValueError(f"invalid OHLC value at candle {index}")
        if values["high"] < max(values["open"], values["close"], values["low"]):
            raise ValueError(f"invalid candle high at candle {index}")
        if values["low"] > min(values["open"], values["close"]):
            raise ValueError(f"invalid candle low at candle {index}")
        closes.append(values["close"])
    return candles, closes


def _true_ranges(candles: list[dict]) -> list[float]:
    result = []
    for previous, current in zip(candles[:-1], candles[1:]):
        high, low = float(current["high"]), float(current["low"])
        previous_close = float(previous["close"])
        result.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return result


def _scalp(snapshot: Any) -> dict:
    candles, closes = _series(snapshot, 40)
    recent = candles[-12:]
    ranges = [float(row["high"]) - float(row["low"]) for row in recent]
    if any(value <= 0 for value in ranges):
        raise ValueError("SCALP requires positive candle ranges")
    lower_pressure = sum(
        (min(float(row["open"]), float(row["close"])) - float(row["low"])) / (float(row["high"]) - float(row["low"]))
        for row in recent
    ) / len(recent)
    upper_pressure = sum(
        (float(row["high"]) - max(float(row["open"]), float(row["close"]))) / (float(row["high"]) - float(row["low"]))
        for row in recent
    ) / len(recent)
    momentum = closes[-1] / closes[-6] - 1.0
    ranges_all = [float(row["high"]) - float(row["low"]) for row in candles]
    compression_ratio = (sum(ranges_all[-5:]) / 5) / (sum(ranges_all[-25:-5]) / 20)
    if momentum > 0 and lower_pressure > upper_pressure:
        bias = "BUY"
    elif momentum < 0 and upper_pressure > lower_pressure:
        bias = "SELL"
    else:
        bias = "WAIT"
    return {
        "family": "SCALP", "engine_version": ENGINE_VERSIONS["SCALP"],
        "diagnostic_bias": bias, "short_momentum_5_bar": round(momentum, 8),
        "lower_wick_pressure": round(lower_pressure, 6),
        "upper_wick_pressure": round(upper_pressure, 6),
        "range_expansion_ratio": round(compression_ratio, 6),
        "microstructure_status": "UNAVAILABLE_NO_TICK_BID_ASK_OR_ORDER_BOOK",
        "data_requirements_missing": ["bid_ask_spread", "tick_direction", "order_book_depth", "trade_volume"],
        "interpretation": "OHLC candle-pressure proxy only; not true order flow, liquidity or adverse-selection measurement.",
    }


def _swing(snapshot: Any) -> dict:
    candles, closes = _series(snapshot, 60)
    sma10 = sum(closes[-10:]) / 10
    sma30 = sum(closes[-30:]) / 30
    sma50 = sum(closes[-50:]) / 50
    prior_sma10 = sum(closes[-20:-10]) / 10
    prior_highs = [float(row["high"]) for row in candles[-30:-15]]
    recent_highs = [float(row["high"]) for row in candles[-15:]]
    prior_lows = [float(row["low"]) for row in candles[-30:-15]]
    recent_lows = [float(row["low"]) for row in candles[-15:]]
    higher_high = max(recent_highs) > max(prior_highs)
    higher_low = min(recent_lows) > min(prior_lows)
    lower_high = max(recent_highs) < max(prior_highs)
    lower_low = min(recent_lows) < min(prior_lows)
    ranges = _true_ranges(candles)
    atr = sum(ranges[-14:]) / 14
    pullback_atr = abs(closes[-1] - sma10) / atr if atr > 0 else None
    if closes[-1] > sma10 > sma30 > sma50 and higher_high and higher_low:
        bias = "BUY"
        structure = "HIGHER_HIGH_HIGHER_LOW_UPTREND"
    elif closes[-1] < sma10 < sma30 < sma50 and lower_high and lower_low:
        bias = "SELL"
        structure = "LOWER_HIGH_LOWER_LOW_DOWNTREND"
    else:
        bias = "WAIT"
        structure = "MIXED_OR_TRANSITIONAL_STRUCTURE"
    return {
        "family": "SWING", "engine_version": ENGINE_VERSIONS["SWING"],
        "diagnostic_bias": bias, "structure_state": structure,
        "sma10": round(sma10, 8), "sma30": round(sma30, 8), "sma50": round(sma50, 8),
        "short_trend_slope": round((sma10 / prior_sma10) - 1.0, 8),
        "higher_high": higher_high, "higher_low": higher_low,
        "lower_high": lower_high, "lower_low": lower_low,
        "pullback_distance_atr": round(pullback_atr, 6) if pullback_atr is not None else None,
        "interpretation": "Multi-window trend, swing structure and pullback diagnostic; not a validated strategy.",
    }


def _multi_day(snapshot: Any) -> dict:
    _, closes = _series(snapshot, 120)
    returns = [closes[index] / closes[index - 1] - 1.0 for index in range(1, len(closes))]
    recent = returns[-20:]
    reference = returns[-80:-20]
    drift_60 = closes[-1] / closes[-61] - 1.0
    path_length = sum(abs(value) for value in returns[-60:])
    efficiency = abs(drift_60) / path_length if path_length > 0 else 0.0
    recent_vol = math.sqrt(sum(value * value for value in recent) / len(recent))
    reference_vol = math.sqrt(sum(value * value for value in reference) / len(reference))
    volatility_ratio = recent_vol / reference_vol if reference_vol > 0 else None
    if drift_60 > 0 and efficiency >= 0.25 and volatility_ratio is not None and volatility_ratio <= 2.5:
        bias = "BUY"
    elif drift_60 < 0 and efficiency >= 0.25 and volatility_ratio is not None and volatility_ratio <= 2.5:
        bias = "SELL"
    else:
        bias = "WAIT"
    return {
        "family": "MULTI_DAY", "engine_version": ENGINE_VERSIONS["MULTI_DAY"],
        "diagnostic_bias": bias, "drift_60_bar": round(drift_60, 8),
        "trend_efficiency_60_bar": round(efficiency, 6),
        "realized_volatility_20_bar": round(recent_vol, 8),
        "volatility_regime_ratio": round(volatility_ratio, 6) if volatility_ratio is not None else None,
        "macro_context_status": "UNAVAILABLE_NO_RATES_INFLATION_OR_CROSS_ASSET_INPUTS",
        "data_requirements_missing": ["central_bank_rates", "macro_surprises", "DXY_or_cross_asset_context", "carry_and_swap"],
        "interpretation": "Longer-horizon drift and volatility-regime diagnostic; macro confirmation is absent.",
    }


def _turning_point(snapshot: Any) -> dict:
    result = detect_turning_point_candidates(snapshot)
    candidates = result.get("candidates", [])
    return {
        "family": "FUTURE_TURNING_POINT",
        "engine_version": ENGINE_VERSIONS["FUTURE_TURNING_POINT"],
        "diagnostic_bias": candidates[0]["direction"] if candidates else "WAIT",
        "turning_point_diagnostic": result,
        "probability": None,
        "win_rate_claim": None,
        "interpretation": "Confirmed local pivot and reversal diagnostic only; not a durable-turn forecast.",
    }


_FAMILY_ENGINES = {
    "SCALP": _scalp,
    "SWING": _swing,
    "MULTI_DAY": _multi_day,
    "FUTURE_TURNING_POINT": _turning_point,
}


def run_family_engine(snapshot: Any, family: str) -> dict:
    key = str(family).strip().upper()
    if key not in _FAMILY_ENGINES:
        raise ValueError("unsupported IMI family engine")
    result = _FAMILY_ENGINES[key](snapshot)
    return {
        **result,
        "diagnostic_only": True,
        "signal_voting": "FORBIDDEN",
        "signal_emission": "DISABLED",
        "signal_role": "FAMILY_SPECIFIC_CANDIDATE_GATE_OR_CONFIRMED_PIVOT_RESEARCH",
        "standalone_signal_authority": "FORBIDDEN",
        "publication": "PENDING_MANAGER_AND_CHIEF_APPROVAL",
        "execution": "PAPER_ONLY_AFTER_APPROVAL",
        "trading": "DISABLED",
        "broker_execution": "DISABLED",
    }
