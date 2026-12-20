"""Multi-dimensional candle imaging for research diagnostics (not a signal generator)."""
from __future__ import annotations

import math
from typing import Any


def _ema(values: list[float], period: int) -> float:
    alpha = 2.0 / (period + 1.0)
    result = values[0]
    for value in values[1:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def scan_market_snapshot(snapshot: Any) -> dict[str, Any]:
    """Extract auditable OHLCV, trend, momentum, volatility and structure diagnostics."""
    snapshot.validate()
    candles = list(snapshot.candles)
    if len(candles) < 30:
        raise ValueError("market imaging requires at least 30 candles")
    highs = [float(c["high"]) for c in candles]
    lows = [float(c["low"]) for c in candles]
    opens = [float(c["open"]) for c in candles]
    closes = [float(c["close"]) for c in candles]
    if any(not math.isfinite(x) or x <= 0 for seq in (highs, lows, opens, closes) for x in seq):
        raise ValueError("OHLC values must be finite and positive")

    last = candles[-1]
    close = closes[-1]
    candle_range = highs[-1] - lows[-1]
    body = abs(close - opens[-1])
    upper_wick = highs[-1] - max(opens[-1], close)
    lower_wick = min(opens[-1], close) - lows[-1]
    true_ranges = []
    for i in range(1, len(candles)):
        true_ranges.append(max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        ))
    atr14 = sum(true_ranges[-14:]) / min(14, len(true_ranges))
    returns = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
    recent_returns = returns[-20:]
    mean_return = sum(recent_returns) / len(recent_returns)
    realized_vol = math.sqrt(sum((x - mean_return) ** 2 for x in recent_returns) / max(1, len(recent_returns) - 1))
    net_move = closes[-1] - closes[-21]
    path_move = sum(abs(closes[i] - closes[i - 1]) for i in range(len(closes) - 20, len(closes)))
    efficiency = abs(net_move) / path_move if path_move else 0.0
    momentum = {
        str(window): round((close / closes[-window - 1] - 1.0) * 10000.0, 4)
        for window in (5, 10, 20, 30)
        if len(closes) > window
    }
    ema_fast = _ema(closes[-min(60, len(closes)):], min(12, len(closes)))
    ema_slow = _ema(closes[-min(120, len(closes)):], min(26, len(closes)))
    lookback_high = max(highs[-30:])
    lookback_low = min(lows[-30:])
    prior_high = max(highs[-31:-1])
    prior_low = min(lows[-31:-1])
    volume_values = [c.get("volume") for c in candles]
    volume_valid = all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) >= 0
        for v in volume_values
    )
    volume_summary = None
    if volume_valid:
        volumes = [float(v) for v in volume_values]
        baseline = sum(volumes[-21:-1]) / 20
        volume_summary = {
            "latest": volumes[-1],
            "mean_previous_20": round(baseline, 6),
            "relative_to_previous_20": round(volumes[-1] / baseline, 6) if baseline > 0 else None,
        }

    return {
        "scanner_id": "IMI-CANDLE-IMAGING-001",
        "status": "COMPLETED",
        "scope": "OHLCV_CANDLE_DIAGNOSTICS",
        "snapshot_id": snapshot.snapshot_id,
        "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe,
        "bars_scanned": len(candles),
        "source": snapshot.source,
        "source_timestamp": snapshot.source_timestamp,
        "candle_anatomy": {
            "body_to_range": round(body / candle_range, 6) if candle_range else 0.0,
            "upper_wick_to_range": round(upper_wick / candle_range, 6) if candle_range else 0.0,
            "lower_wick_to_range": round(lower_wick / candle_range, 6) if candle_range else 0.0,
            "close_location_in_range": round((close - lows[-1]) / candle_range, 6) if candle_range else 0.5,
            "range_bps": round(candle_range / close * 10000.0, 4),
        },
        "trend_and_momentum": {
            "ema_12": round(ema_fast, 8),
            "ema_26": round(ema_slow, 8),
            "ema_alignment": "BULLISH" if ema_fast > ema_slow else "BEARISH" if ema_fast < ema_slow else "FLAT",
            "momentum_bps_by_window": momentum,
            "trend_efficiency_ratio_20": round(efficiency, 6),
        },
        "volatility_and_range": {
            "atr14": round(atr14, 8),
            "atr14_bps": round(atr14 / close * 10000.0, 4),
            "realized_volatility_20_returns": round(realized_vol, 8),
            "range_30_high": round(lookback_high, 8),
            "range_30_low": round(lookback_low, 8),
            "breakout_above_prior_30_high": bool(close > prior_high),
            "breakdown_below_prior_30_low": bool(close < prior_low),
        },
        "volume": {"available": volume_valid, "diagnostics": volume_summary},
        "data_coverage": {
            "ohlc": "VALIDATED",
            "volume": "AVAILABLE" if volume_valid else "NOT_PROVIDED_OR_INVALID",
            "cross_timeframe": "NOT_SCANNED_SINGLE_SNAPSHOT_ONLY",
            "indices_and_macro": "NOT_SCANNED_NO_VERIFIED_FEED_IN_SNAPSHOT",
            "order_book_and_tick_microstructure": "NOT_SCANNED_NO_VERIFIED_FEED",
        },
        "interpretation": "DIAGNOSTIC_FEATURES_ONLY_NOT_DIRECTIONAL_PROBABILITY_OR_TRADE_SIGNAL",
        "signal_emission": "DISABLED",
    }
