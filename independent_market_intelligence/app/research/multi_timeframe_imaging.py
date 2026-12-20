"""As-of-safe multi-timeframe market imaging; context is diagnostic, never a vote."""
from __future__ import annotations

from datetime import datetime
from typing import Any


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("snapshot timestamp must be timezone-aware")
    return parsed


def _describe(snapshot: Any) -> dict[str, Any]:
    closes = [float(item["close"]) for item in snapshot.candles]
    if len(closes) < 30:
        raise ValueError("at least 30 candles are required per timeframe")
    def change(window: int) -> float | None:
        if len(closes) <= window:
            return None
        return (closes[-1] / closes[-window - 1] - 1.0) * 10000.0
    fast = sum(closes[-min(12, len(closes)):]) / min(12, len(closes))
    slow = sum(closes[-min(26, len(closes)):]) / min(26, len(closes))
    return {
        "timeframe": snapshot.timeframe.upper(),
        "snapshot_id": snapshot.snapshot_id,
        "source": snapshot.source,
        "source_timestamp": snapshot.source_timestamp,
        "bars": len(closes),
        "last_close": closes[-1],
        "ema_proxy_alignment": "BULLISH" if fast > slow else "BEARISH" if fast < slow else "FLAT",
        "momentum_bps": {str(n): change(n) for n in (5, 20, 60) if change(n) is not None},
    }


def scan_timeframe_stack(primary: Any, context_snapshots: list[Any] | None = None,
                         expected_timeframes: list[str] | None = None) -> dict[str, Any]:
    """Validate symbol, unique timeframe and point-in-time ordering across snapshots."""
    primary.validate()
    primary_asof = _timestamp(primary.source_timestamp)
    entries = [_describe(primary)]
    rejected, seen = [], {primary.timeframe.upper()}
    for snapshot in context_snapshots or []:
        try:
            snapshot.validate()
            timeframe = snapshot.timeframe.upper()
            if snapshot.symbol != primary.symbol:
                raise ValueError("cross-symbol snapshot is not valid timeframe context")
            if timeframe in seen:
                raise ValueError("duplicate timeframe snapshot")
            if _timestamp(snapshot.source_timestamp) > primary_asof:
                raise ValueError("context snapshot is newer than primary as-of time")
            entry = _describe(snapshot)
            entries.append(entry)
            seen.add(timeframe)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            rejected.append({
                "snapshot_id": getattr(snapshot, "snapshot_id", None),
                "reason": str(exc)[:300],
            })
    expected = {str(item).upper() for item in (expected_timeframes or [])}
    missing = sorted(expected - seen)
    entries.sort(key=lambda item: item["timeframe"])
    directions = {item["timeframe"]: item["ema_proxy_alignment"] for item in entries}
    directional = [value for value in directions.values() if value in {"BULLISH", "BEARISH"}]
    consensus = (
        "BULLISH" if directional and all(value == "BULLISH" for value in directional)
        else "BEARISH" if directional and all(value == "BEARISH" for value in directional)
        else "MIXED" if directional else "UNRESOLVED"
    )
    return {
        "scanner_id": "IMI-MULTI-TIMEFRAME-001",
        "status": "COMPLETED" if not rejected and not missing else "PARTIAL",
        "symbol": primary.symbol,
        "primary_timeframe": primary.timeframe.upper(),
        "as_of": primary.source_timestamp,
        "timeframes": entries,
        "timeframe_count": len(entries),
        "directional_context": consensus,
        "missing_context_timeframes": missing,
        "rejected_context_snapshots": rejected,
        "interpretation": "Descriptive multi-timeframe context; agreement is not a calibrated probability or signal vote.",
        "future_data_used": False,
        "signal_emission": "DISABLED",
        "production_promotion": "FORBIDDEN",
    }
