"""Price-structure trade setup generation from a validated, timestamped market snapshot.

This creates actionable technical plans (entry/SL/TP levels), not a claim of
statistical edge. It fails closed on malformed or insufficient real OHLC data.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

ALLOWED_FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}


def _num(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return result


def build_technical_signal(snapshot: Any, discovery: dict[str, Any], *, generated_at: datetime | None = None) -> dict[str, Any] | None:
    """Return a real-price technical setup only for a directional candidate.

    No synthetic candles, forecast probability, guaranteed win rate, broker
    execution or auto-trading is involved. Direction is a transparent momentum
    diagnostic; ATR levels are risk geometry, not a validated strategy edge.
    """
    snapshot.validate(min_bars=120)
    family = str(discovery.get("family", "")).upper()
    direction = str(discovery.get("candidate_direction", "WAIT")).upper()
    if family not in ALLOWED_FAMILIES:
        raise ValueError("unknown IMI signal family")
    if direction not in {"BUY", "SELL"}:
        return None
    candles = list(snapshot.candles)
    rows = candles[-15:]
    highs = [_num(row["high"], "high") for row in rows]
    lows = [_num(row["low"], "low") for row in rows]
    closes = [_num(row["close"], "close") for row in rows]
    previous = [_num(row["close"], "previous close") for row in candles[-16:-1]]
    if any(v <= 0 for v in highs + lows + closes + previous):
        raise ValueError("OHLC prices must be positive")
    if any(low > high for low, high in zip(lows, highs)):
        raise ValueError("candle low cannot exceed high")
    true_ranges = []
    for i, row in enumerate(rows):
        high, low = highs[i], lows[i]
        prev_close = previous[i] if i < len(previous) else closes[i]
        true_ranges.append(max(high-low, abs(high-prev_close), abs(low-prev_close)))
    atr = sum(true_ranges[-14:]) / min(14, len(true_ranges))
    entry = closes[-1]
    if not math.isfinite(atr) or atr <= 0:
        return None
    risk = atr * 1.5
    if direction == "BUY":
        stop = entry - risk
        targets = [entry + risk * multiple for multiple in (1, 2, 3)]
        invalidation = "price closes below stop-loss"
    else:
        stop = entry + risk
        targets = [entry - risk * multiple for multiple in (1, 2, 3)]
        invalidation = "price closes above stop-loss"
    if stop <= 0 or any(t <= 0 for t in targets):
        return None
    stamp = generated_at or datetime.now(timezone.utc)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    return {
        "signal_id": f"{snapshot.snapshot_id}:{family}:{direction}",
        "status": "TECHNICAL_SIGNAL_CANDIDATE",
        "signal_kind": "RULE_BASED_PRICE_STRUCTURE_SETUP",
        "symbol": snapshot.symbol,
        "family": family,
        "timeframe": snapshot.timeframe,
        "direction": direction,
        "generated_at": stamp.astimezone(timezone.utc).isoformat(),
        "entry": round(entry, 8),
        "stop_loss": round(stop, 8),
        "take_profits": [round(t, 8) for t in targets],
        "risk_distance": round(risk, 8),
        "risk_reward": [1.0, 2.0, 3.0],
        "atr_14": round(atr, 8),
        "snapshot_id": snapshot.snapshot_id,
        "source": snapshot.source,
        "source_timestamp": snapshot.source_timestamp,
        "invalidation_rule": invalidation,
        "evaluation": "UNVALIDATED_FORWARD_PERFORMANCE",
        "win_probability": None,
        "broker_execution": "DISABLED",
        "auto_trading": "DISABLED",
        "limitations": [
            "Technical setup derived from actual validated OHLC snapshot.",
            "No independent out-of-sample profitability or calibrated win-rate claim.",
            "Spread, commission, slippage and swap must be included in evaluation.",
            "A candidate is not a guaranteed profitable trade; confirm source quality and current market conditions.",
        ],
    }
