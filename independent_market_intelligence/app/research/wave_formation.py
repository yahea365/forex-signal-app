"""Causal OHLC wave anatomy diagnostics; descriptive research only."""
from __future__ import annotations

import math
from datetime import datetime
from statistics import mean, pstdev
from typing import Any


def _finite_positive(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{label} must be finite and positive")
    return result


def analyze_wave_formation(snapshot: dict, *, window: int = 20) -> dict:
    """Describe wave origin, sustaining force, phase, exhaustion and reversal evidence.

    Uses only candles present in the immutable snapshot. It emits no price target,
    probability, forecast, trading signal, or claim of a confirmed wave.
    """
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    if isinstance(window, bool) or not isinstance(window, int) or not 10 <= window <= 100:
        raise ValueError("window must be an integer in [10, 100]")
    candles = snapshot.get("candles")
    if not isinstance(candles, list) or len(candles) < max(60, window * 3):
        raise ValueError("at least 60 candles are required for wave anatomy")

    closes: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    volumes: list[float] = []
    volume_complete = True
    previous_timestamp = None
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"candle {index} must be an object")
        timestamp = candle.get("timestamp")
        if isinstance(timestamp, bool):
            raise ValueError(f"candle {index} requires a timestamp")
        if isinstance(timestamp, (int, float)) and math.isfinite(timestamp):
            timestamp_order = float(timestamp)
        elif isinstance(timestamp, str):
            try:
                parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    raise ValueError()
                timestamp_order = parsed.timestamp()
            except ValueError as exc:
                raise ValueError(f"candle {index} timestamp must be timezone-aware ISO-8601") from exc
        else:
            raise ValueError(f"candle {index} requires a timestamp")
        if previous_timestamp is not None and timestamp_order <= previous_timestamp:
            raise ValueError("candle timestamps must be strictly increasing")
        previous_timestamp = timestamp_order
        opening = _finite_positive(candle.get("open"), f"candle {index} open")
        high = _finite_positive(candle.get("high"), f"candle {index} high")
        low = _finite_positive(candle.get("low"), f"candle {index} low")
        close = _finite_positive(candle.get("close"), f"candle {index} close")
        if high < max(opening, close, low) or low > min(opening, close, high):
            raise ValueError(f"candle {index} has invalid OHLC geometry")
        closes.append(close)
        highs.append(high)
        lows.append(low)
        volume = candle.get("volume")
        if volume is None:
            volume_complete = False
        elif isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume) or volume < 0:
            raise ValueError(f"candle {index} volume must be finite and non-negative")
        else:
            volumes.append(float(volume))

    returns = [(closes[i] / closes[i - 1]) - 1.0 for i in range(1, len(closes))]
    recent = returns[-window:]
    prior = returns[-2 * window:-window]
    recent_drift = sum(recent)
    prior_drift = sum(prior)
    recent_abs = sum(abs(value) for value in recent)
    prior_abs = sum(abs(value) for value in prior)
    recent_efficiency = abs(recent_drift) / recent_abs if recent_abs else 0.0
    prior_efficiency = abs(prior_drift) / prior_abs if prior_abs else 0.0
    recent_vol = pstdev(recent)
    prior_vol = pstdev(prior)
    volatility_ratio = recent_vol / prior_vol if prior_vol > 0 else None
    direction = "UP" if recent_drift > 0 else "DOWN" if recent_drift < 0 else "FLAT"
    prior_direction = "UP" if prior_drift > 0 else "DOWN" if prior_drift < 0 else "FLAT"
    directional_consistency = (
        sum(1 for value in recent if value * recent_drift > 0) / window
        if recent_drift else 0.0
    )

    recent_origin_index = max(
        range(len(recent)),
        key=lambda index: abs(recent[index]) / max(recent_vol, 1e-12),
    )
    origin_candle_index = len(candles) - window + recent_origin_index
    origin_timestamp = candles[origin_candle_index].get("timestamp")

    prior_high = max(highs[-2 * window:-window])
    prior_low = min(lows[-2 * window:-window])
    latest_close = closes[-1]
    bullish_break = latest_close > prior_high
    bearish_break = latest_close < prior_low
    bullish_reversal_break = bullish_break and prior_direction == "DOWN"
    bearish_reversal_break = bearish_break and prior_direction == "UP"
    continuation_break = (bullish_break and prior_direction == "UP") or (bearish_break and prior_direction == "DOWN")
    retracement_ratio = (
        abs(recent_drift) / abs(prior_drift) if prior_drift else None
    )

    volume_ratio = None
    if volume_complete and len(volumes) == len(candles):
        prior_volume = mean(volumes[-2 * window:-window])
        recent_volume = mean(volumes[-window:])
        volume_ratio = recent_volume / prior_volume if prior_volume > 0 else None

    opposing_move = (
        prior_direction in {"UP", "DOWN"}
        and direction in {"UP", "DOWN"}
        and prior_direction != direction
    )
    if bullish_reversal_break or bearish_reversal_break:
        phase = "REVERSAL_BREAKOUT_WATCH"
    elif continuation_break:
        phase = "CONTINUATION_BREAKOUT_WATCH"
    elif opposing_move and retracement_ratio is not None and retracement_ratio >= 0.65:
        phase = "DEEP_COUNTER_WAVE_WATCH"
    elif opposing_move:
        phase = "CORRECTION_WATCH"
    elif recent_efficiency >= 0.55 and directional_consistency >= 0.65:
        phase = "DIRECTIONAL_IMPULSE_CANDIDATE"
    elif volatility_ratio is not None and volatility_ratio >= 1.5 and recent_efficiency < prior_efficiency:
        phase = "EXHAUSTION_WATCH"
    else:
        phase = "UNRESOLVED_STRUCTURE"

    sustaining_force = (
        "PERSISTENT_DIRECTIONAL_MOVEMENT"
        if directional_consistency >= 0.65 and recent_efficiency >= 0.45
        else "MIXED_OR_WEAK_DIRECTIONAL_PRESSURE"
    )
    if volume_ratio is not None:
        volume_context = (
            "VOLUME_EXPANSION" if volume_ratio >= 1.2
            else "VOLUME_CONTRACTION" if volume_ratio <= 0.8
            else "VOLUME_NEAR_BASELINE"
        )
    else:
        volume_context = "VOLUME_NOT_AVAILABLE"

    return {
        "contract_version": "imi-wave-anatomy-v1",
        "snapshot_id": snapshot.get("snapshot_id"),
        "symbol": snapshot.get("symbol"),
        "timeframe": snapshot.get("timeframe"),
        "as_of": snapshot.get("source_timestamp"),
        "observed": {
            "bars_used": len(candles),
            "window_bars": window,
            "latest_close": latest_close,
            "recent_direction": direction,
            "preceding_direction": prior_direction,
            "recent_net_move_fraction": recent_drift,
            "preceding_net_move_fraction": prior_drift,
            "recent_directional_efficiency": recent_efficiency,
            "preceding_directional_efficiency": prior_efficiency,
            "recent_directional_consistency": directional_consistency,
            "recent_volatility": recent_vol,
            "preceding_volatility": prior_vol,
            "volatility_expansion_ratio": volatility_ratio,
            "retracement_ratio": retracement_ratio,
            "breaks_preceding_swing_high": bullish_break,
            "breaks_preceding_swing_low": bearish_break,
            "volume_ratio": volume_ratio,
            "volume_context": volume_context,
        },
        "inference": {
            "phase": phase,
            "wave_origin_candidate_timestamp": origin_timestamp,
            "sustaining_force": sustaining_force,
            "stopping_force_evidence": (
                ["COUNTER_DIRECTIONAL_MOVE", "VOLATILITY_EXPANSION"]
                if opposing_move and volatility_ratio is not None and volatility_ratio >= 1.5
                else ["COUNTER_DIRECTIONAL_MOVE"] if opposing_move
                else ["DIRECTIONAL_EFFICIENCY_DECAY"]
                if recent_efficiency < prior_efficiency
                else []
            ),
            "reversal_evidence": (
                ["BREAK_OF_PRECEDING_SWING_HIGH"] if bullish_reversal_break else
                ["BREAK_OF_PRECEDING_SWING_LOW"] if bearish_reversal_break else []
            ),
        },
        "epistemic_status": {
            "observations_are_not_forecasts": True,
            "phase_is_a_heuristic_candidate_not_a_confirmed_wave": True,
            "no_calibrated_probability_or_price_target": True,
            "future_data_used": False,
        },
        "research_only": True,
        "signal_emission": "DISABLED",
        "production_promotion": "FORBIDDEN",
    }
