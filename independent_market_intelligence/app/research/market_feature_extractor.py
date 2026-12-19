"""Point-in-time FX feature extraction from validated OHLC candles.

Only information available at or before each candle close is used. DXY and spread
features remain unavailable unless supplied by timestamp-aligned independent data;
they are never synthesized from the traded pair's OHLC.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
from statistics import median, pstdev
from zoneinfo import ZoneInfo


_TIMEFRAME_SECONDS = {"M1":60,"M5":300,"M15":900,"M30":1800,"H1":3600,"H4":14400,"D1":86400}

_ALLOWED_FEATURES = {
    "EMA_ALIGNMENT", "MOMENTUM_Z", "ATR_PCT", "RSI", "RANGE_COMPRESSION",
    "WICK_REJECTION", "SESSION_VOLATILITY_PERCENTILE", "DXY_RETURN_Z", "SPREAD_BPS",
}


def _timestamp(value, name):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be timezone-aware ISO-8601")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be timezone-aware ISO-8601") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware ISO-8601")
    return dt.astimezone(timezone.utc)


def _validate_candles(candles, name, minimum=30):
    if not isinstance(candles, list) or len(candles) < minimum:
        raise ValueError(f"{name} must contain at least {minimum} candles")
    result = []
    previous = None
    for i, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"{name}[{i}] must be an object")
        ts = _timestamp(candle.get("timestamp"), f"{name}[{i}].timestamp")
        if previous is not None and ts <= previous:
            raise ValueError(f"{name} timestamps must be strictly increasing")
        previous = ts
        values = {}
        for key in ("open", "high", "low", "close"):
            value = candle.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)) or value <= 0:
                raise ValueError(f"{name}[{i}].{key} must be finite and positive")
            values[key] = float(value)
        if values["high"] < max(values["open"], values["close"], values["low"]):
            raise ValueError(f"{name}[{i}] has invalid high")
        if values["low"] > min(values["open"], values["close"], values["high"]):
            raise ValueError(f"{name}[{i}] has invalid low")
        if "spread_bps" in candle:
            spread = candle["spread_bps"]
            if isinstance(spread, bool) or not isinstance(spread, (int, float)) or not isfinite(float(spread)) or spread < 0:
                raise ValueError(f"{name}[{i}] has invalid spread_bps")
            values["spread_bps"] = float(spread)
        result.append((ts, values))
    return result


def market_session(timestamp: str) -> str:
    """Classify a candle close using DST-aware local London/New York/Tokyo clocks."""
    dt = _timestamp(timestamp, "timestamp")
    if dt.weekday() >= 5:
        return "ROLLOVER_OR_QUIET"
    london = dt.astimezone(ZoneInfo("Europe/London"))
    new_york = dt.astimezone(ZoneInfo("America/New_York"))
    tokyo = dt.astimezone(ZoneInfo("Asia/Tokyo"))
    lon_open = 8 <= london.hour < 17
    ny_open = 8 <= new_york.hour < 17
    tokyo_open = 9 <= tokyo.hour < 18
    if lon_open and ny_open:
        return "LONDON_NEW_YORK_OVERLAP"
    if lon_open:
        return "LONDON"
    if ny_open:
        return "NEW_YORK"
    if tokyo_open:
        return "ASIA"
    return "ROLLOVER_OR_QUIET"


def _true_ranges(rows):
    ranges = []
    for i, (_, candle) in enumerate(rows):
        if i == 0:
            ranges.append(candle["high"] - candle["low"])
        else:
            previous_close = rows[i - 1][1]["close"]
            ranges.append(max(candle["high"] - candle["low"],
                              abs(candle["high"] - previous_close),
                              abs(candle["low"] - previous_close)))
    return ranges


def _rsi(closes, period=14):
    changes = [closes[i] - closes[i - 1] for i in range(len(closes) - period, len(closes))]
    gains = sum(max(x, 0.0) for x in changes) / period
    losses = sum(max(-x, 0.0) for x in changes) / period
    if gains == 0 and losses == 0:
        return 50.0
    if losses == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + gains / losses)


def _zscore(value, history):
    if len(history) < 20:
        return None
    deviation = pstdev(history)
    if deviation <= 1e-15:
        return None
    return (value - sum(history) / len(history)) / deviation


def _apply_timestamp_semantics(rows, timeframe, semantics, name):
    if semantics not in {"BAR_OPEN", "BAR_CLOSE"}:
        raise ValueError("timestamp_semantics must be BAR_OPEN or BAR_CLOSE")
    if semantics == "BAR_CLOSE":
        return rows
    key = str(timeframe or "").upper()
    if key not in _TIMEFRAME_SECONDS:
        raise ValueError("BAR_OPEN timestamps require a supported timeframe")
    duration = timedelta(seconds=_TIMEFRAME_SECONDS[key])
    return [(ts + duration, candle) for ts, candle in rows]


def build_feature_timeline(candles: list[dict], dxy_candles: list[dict] | None = None,
                           spread_by_timestamp: dict | None = None,
                           timeframe: str | None = None,
                           timestamp_semantics: str = "BAR_CLOSE") -> list[dict]:
    """Return one point-in-time feature snapshot per candle; missing external data is None.

    BAR_OPEN timestamps are shifted to their candle close using the declared timeframe.
    """
    rows = _apply_timestamp_semantics(
        _validate_candles(candles, "candles", minimum=30), timeframe, timestamp_semantics, "candles"
    )
    dxy_map = {}
    if dxy_candles is not None:
        dxy_rows = _apply_timestamp_semantics(
            _validate_candles(dxy_candles, "dxy_candles", minimum=30), timeframe, timestamp_semantics, "dxy_candles"
        )
        dxy_map = {ts: candle["close"] for ts, candle in dxy_rows}
    spreads = spread_by_timestamp or {}
    if not isinstance(spreads, dict):
        raise ValueError("spread_by_timestamp must be a timestamp-to-bps object")
    spread_map = {}
    for key, raw in spreads.items():
        ts = _timestamp(key, "spread timestamp")
        value = raw.get("spread_bps") if isinstance(raw, dict) else raw
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)) or value < 0:
            raise ValueError("spread values must be finite non-negative basis points")
        spread_map[ts] = float(value)

    closes = [c["close"] for _, c in rows]
    ranges = _true_ranges(rows)
    dxy_closes = [dxy_map.get(ts) for ts, _ in rows]
    dxy_returns = []
    for i in range(len(rows)):
        if i >= 5 and all(x is not None for x in dxy_closes[i - 5:i + 1]):
            dxy_returns.append((dxy_closes[i] / dxy_closes[i - 5]) - 1.0)
        else:
            dxy_returns.append(None)

    timeline = []
    atr_history = []
    ema12_value = closes[0]
    ema26_value = closes[0]
    alpha12 = 2.0 / 13.0
    alpha26 = 2.0 / 27.0
    for i, (ts, candle) in enumerate(rows):
        if i:
            ema12_value = alpha12 * closes[i] + (1.0 - alpha12) * ema12_value
            ema26_value = alpha26 * closes[i] + (1.0 - alpha26) * ema26_value
        atr_values = ranges[max(0, i - 13):i + 1]
        atr = sum(atr_values) / len(atr_values)
        atr_pct = atr / candle["close"]
        atr_history.append(atr_pct)
        ema_alignment = None
        momentum_z = None
        rsi = None
        if i >= 25:
            ema_alignment = (ema12_value - ema26_value) / max(atr, 1e-15)
        if i >= 25:
            rolling_returns = [
                (closes[k] / closes[k - 5]) - 1.0
                for k in range(max(5, i - 49), i + 1)
            ]
            current_return = rolling_returns[-1]
            momentum_z = _zscore(current_return, rolling_returns[:-1])
        if i >= 14:
            rsi = _rsi(closes[i - 14:i + 1], 14)

        candle_range = candle["high"] - candle["low"]
        if candle_range > 0:
            upper_wick = candle["high"] - max(candle["open"], candle["close"])
            lower_wick = min(candle["open"], candle["close"]) - candle["low"]
            wick_rejection = (lower_wick - upper_wick) / candle_range
        else:
            wick_rejection = None
        recent_ranges = [rows[k][1]["high"] - rows[k][1]["low"]
                         for k in range(max(0, i - 19), i + 1)]
        range_compression = (candle_range / median(recent_ranges)) if median(recent_ranges) > 0 else None
        vol_percentile = None
        if len(atr_history) >= 20:
            window = atr_history[max(0, i - 99):i + 1]
            vol_percentile = sum(x <= atr_pct for x in window) / len(window)
        dxy_z = None
        if dxy_returns[i] is not None:
            history = [x for x in dxy_returns[max(0, i - 50):i] if x is not None]
            dxy_z = _zscore(dxy_returns[i], history)
        spread = spread_map.get(ts)
        if spread is None and "spread_bps" in candle:
            raw = candle["spread_bps"]
            if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not isfinite(float(raw)) or raw < 0:
                raise ValueError(f"invalid spread_bps at candle {i}")
            spread = float(raw)
        features = {
            "EMA_ALIGNMENT": ema_alignment,
            "MOMENTUM_Z": momentum_z,
            "ATR_PCT": atr_pct,
            "RSI": rsi,
            "RANGE_COMPRESSION": range_compression,
            "WICK_REJECTION": wick_rejection,
            "SESSION_VOLATILITY_PERCENTILE": vol_percentile,
            "DXY_RETURN_Z": dxy_z,
            "SPREAD_BPS": spread,
        }
        assert set(features) == _ALLOWED_FEATURES
        timeline.append({
            "timestamp": ts.isoformat(),
            "session": market_session(ts.isoformat()),
            "features": features,
            "feature_availability": {key: value is not None for key, value in features.items()},
            "lookahead": False,
        })
    return timeline
