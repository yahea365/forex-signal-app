"""Family-specific forecast durations normalized to the supplied candle timeframe.

The horizon is a duration target, not a fixed bar count. Coarse timeframes are
flagged when one bar necessarily exceeds the requested family horizon.
"""
from __future__ import annotations

TIMEFRAME_SECONDS = {
    "M1": 60, "M5": 300, "M15": 900, "M30": 1800,
    "H1": 3600, "H4": 14400, "D1": 86400,
}
FAMILY_TARGET_SECONDS = {
    "SCALP": 15 * 60,
    "SWING": 4 * 60 * 60,
    "MULTI_DAY": 48 * 60 * 60,
    "FUTURE_TURNING_POINT": 60 * 60,
}


def build_family_horizons(timeframe: str) -> dict:
    """Return family duration targets and their exact integer-bar representation."""
    normalized = str(timeframe).strip().upper()
    if normalized not in TIMEFRAME_SECONDS:
        raise ValueError("unsupported timeframe; use M1, M5, M15, M30, H1, H4 or D1")
    bar_seconds = TIMEFRAME_SECONDS[normalized]
    result = {}
    for family, target_seconds in FAMILY_TARGET_SECONDS.items():
        bars = max(1, (target_seconds + bar_seconds - 1) // bar_seconds)
        effective = bars * bar_seconds
        result[family] = {
            "target_seconds": target_seconds,
            "horizon_bars": bars,
            "effective_horizon_seconds": effective,
            "resolution_limited": effective > target_seconds,
        }
    return result
