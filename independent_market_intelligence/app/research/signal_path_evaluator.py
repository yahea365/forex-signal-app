"""Deterministic OHLC path evaluator for signal entry, stop and target touches.

This module reports level touches only. It never estimates fills or net P/L.
Intrabar ordering is unresolved when both stop and target are inside one bar.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any


def _time(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _canonical_digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def evaluate_signal_path(signal: dict[str, Any], bars: list[dict[str, Any]],
                         *, as_of: str | None = None) -> dict[str, Any]:
    """Evaluate post-creation OHLC bars for entry, SL and TP touches."""
    if not isinstance(signal, dict) or not isinstance(bars, list):
        raise ValueError("signal object and bars list are required")
    direction = str(signal.get("direction", "")).upper()
    if direction not in {"BUY", "SELL"}:
        raise ValueError("only BUY and SELL signals have a directional path")
    created = _time(signal.get("created_at"), "created_at")
    cutoff = _time(as_of, "as_of") if as_of else datetime.now(timezone.utc)
    expiry = _time(signal["expires_at"], "expires_at") if signal.get("expires_at") else None
    if expiry and expiry <= created:
        raise ValueError("expires_at must be later than created_at")

    low_entry = signal.get("entry_low")
    high_entry = signal.get("entry_high")
    if low_entry is None and high_entry is None:
        point = _number(signal.get("reference_price"), "reference_price")
        entry_low = entry_high = point
    elif low_entry is None or high_entry is None:
        raise ValueError("entry_low and entry_high must be supplied together")
    else:
        entry_low = _number(low_entry, "entry_low")
        entry_high = _number(high_entry, "entry_high")
    if entry_low > entry_high:
        raise ValueError("entry_low cannot exceed entry_high")

    stop = _number(signal.get("stop_loss"), "stop_loss")
    raw_targets = signal.get("targets")
    if not isinstance(raw_targets, list) or not raw_targets:
        raise ValueError("at least one numeric target is required")
    targets = [_number(item, f"targets[{i}]") for i, item in enumerate(raw_targets)]
    if direction == "BUY":
        if stop >= entry_low or any(target <= entry_high for target in targets):
            raise ValueError("BUY stop/target geometry conflicts with the entry zone")
        targets = sorted(set(targets))
    else:
        if stop <= entry_high or any(target >= entry_low for target in targets):
            raise ValueError("SELL stop/target geometry conflicts with the entry zone")
        targets = sorted(set(targets), reverse=True)

    normalized = []
    previous = None
    for index, bar in enumerate(bars):
        if not isinstance(bar, dict):
            raise ValueError(f"bar {index} must be an object")
        stamp = _time(bar.get("timestamp"), f"bar[{index}].timestamp")
        if previous is not None and stamp <= previous:
            raise ValueError("bars must be strictly chronological without duplicate timestamps")
        previous = stamp
        o = _number(bar.get("open"), f"bar[{index}].open")
        h = _number(bar.get("high"), f"bar[{index}].high")
        l = _number(bar.get("low"), f"bar[{index}].low")
        c = _number(bar.get("close"), f"bar[{index}].close")
        if l > min(o, c) or h < max(o, c) or l > h:
            raise ValueError(f"bar {index} has inconsistent OHLC geometry")
        if created < stamp <= cutoff and (expiry is None or stamp <= expiry):
            normalized.append({"timestamp": stamp.isoformat(), "open": o, "high": h, "low": l, "close": c})

    digest = _canonical_digest(normalized)
    if not normalized:
        status = "EXPIRED_UNRESOLVED" if expiry and cutoff >= expiry else "NO_POST_SIGNAL_BARS"
        return {"status": status, "bars_reviewed": 0, "bar_path_sha256": digest,
                "level_touch": None, "fill_or_net_return": "NOT_ESTIMATED"}

    entered = False
    entry_time = None
    for bar in normalized:
        touches_entry = bar["low"] <= entry_high and bar["high"] >= entry_low
        if not entered:
            if not touches_entry:
                continue
            entry_time = bar["timestamp"]
            stop_touch = bar["low"] <= stop if direction == "BUY" else bar["high"] >= stop
            target_hits = [target for target in targets
                           if (bar["high"] >= target if direction == "BUY" else bar["low"] <= target)]
            if stop_touch or target_hits:
                return {"status": "AMBIGUOUS_ENTRY_AND_EXIT_SAME_BAR",
                        "entry_timestamp": entry_time, "bars_reviewed": len(normalized),
                        "bar_path_sha256": digest, "level_touch": None,
                        "fill_or_net_return": "NOT_ESTIMATED"}
            entered = True
            continue

        stop_touch = bar["low"] <= stop if direction == "BUY" else bar["high"] >= stop
        target_hits = [target for target in targets
                       if (bar["high"] >= target if direction == "BUY" else bar["low"] <= target)]
        if stop_touch and target_hits:
            return {"status": "AMBIGUOUS_INTRABAR_UNRESOLVED",
                    "entry_timestamp": entry_time, "ambiguous_timestamp": bar["timestamp"],
                    "bars_reviewed": len(normalized), "bar_path_sha256": digest,
                    "level_touch": {"stop_loss": stop, "targets": target_hits},
                    "fill_or_net_return": "NOT_ESTIMATED"}
        if stop_touch:
            gap = (bar["open"] < stop if direction == "BUY" else bar["open"] > stop)
            return {"status": "HIT_SL", "entry_timestamp": entry_time,
                    "touch_timestamp": bar["timestamp"], "touched_level": stop,
                    "gap_through_level": gap, "bars_reviewed": len(normalized),
                    "bar_path_sha256": digest, "fill_or_net_return": "NOT_ESTIMATED"}
        if target_hits:
            nearest = min(target_hits) if direction == "BUY" else max(target_hits)
            gap = (bar["open"] > nearest if direction == "BUY" else bar["open"] < nearest)
            return {"status": "HIT_TP", "entry_timestamp": entry_time,
                    "touch_timestamp": bar["timestamp"], "first_target_touched": nearest,
                    "all_targets_touched_in_bar": target_hits, "gap_through_level": gap,
                    "bars_reviewed": len(normalized), "bar_path_sha256": digest,
                    "fill_or_net_return": "NOT_ESTIMATED"}

    if not entered:
        status = "EXPIRED_NOT_ENTERED" if expiry and cutoff >= expiry else "NOT_ENTERED"
    else:
        status = "EXPIRED_UNRESOLVED" if expiry and cutoff >= expiry else "PENDING"
    return {"status": status, "entry_timestamp": entry_time,
            "bars_reviewed": len(normalized), "bar_path_sha256": digest,
            "level_touch": None, "fill_or_net_return": "NOT_ESTIMATED"}
