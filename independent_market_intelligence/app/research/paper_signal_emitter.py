"""Deterministic, explicitly unvalidated paper-signal cards from verified snapshots.

This is a research UI output only: it never routes orders or claims calibrated
probability. Entry/SL/TP levels are mechanical ATR distances for paper tracking.
"""
from __future__ import annotations

import math
from typing import Any


FAMILY_HORIZONS = {
    "SCALP": "M5",
    "SWING": "H1",
    "MULTI_DAY": "D1",
    "FUTURE_TURNING_POINT": "M15",
}
MIN_DIAGNOSTIC_PRIORITY = 0.60


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float:
    if len(candles) < period + 1:
        raise ValueError("insufficient candles for ATR-based paper levels")
    ranges = []
    for index in range(len(candles) - period, len(candles)):
        candle = candles[index]
        previous_close = float(candles[index - 1]["close"])
        high, low = float(candle["high"]), float(candle["low"])
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    value = sum(ranges) / len(ranges)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("ATR must be finite and positive")
    return value


def emit_paper_signal(snapshot: Any, candidate: dict[str, Any], signal_store: Any) -> dict[str, Any]:
    """Create one idempotent paper card only for a directional, aligned candidate."""
    snapshot.validate(min_bars=120)
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    family = str(candidate.get("family", "")).upper()
    if family not in FAMILY_HORIZONS:
        raise ValueError("unknown paper-signal family")
    direction = str(candidate.get("candidate_direction", "WAIT")).upper()
    score = candidate.get("diagnostic_priority_score")
    features = candidate.get("features") if isinstance(candidate.get("features"), dict) else {}
    if direction not in {"BUY", "SELL"}:
        return {"status": "SKIPPED_NO_DIRECTIONAL_SETUP"}
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(float(score)):
        return {"status": "SKIPPED_INVALID_PRIORITY_SCORE"}
    if float(score) < MIN_DIAGNOSTIC_PRIORITY or features.get("momentum_alignment") is not True:
        return {"status": "SKIPPED_BELOW_EXPERIMENTAL_FILTER"}

    # Idempotency: the same verified snapshot can never create duplicate cards.
    for existing in signal_store.list(limit=500):
        if (existing.get("snapshot_id") == snapshot.snapshot_id
                and existing.get("family") == family
                and existing.get("symbol") == snapshot.symbol.upper()):
            return {"status": "ALREADY_EMITTED", "signal_id": existing.get("id")}

    candles = list(snapshot.candles)
    entry = float(candles[-1]["close"])
    if not math.isfinite(entry) or entry <= 0:
        raise ValueError("latest close must be finite and positive")
    atr = _atr(candles)
    risk = 1.5 * atr
    entry_buffer = 0.10 * atr
    if direction == "BUY":
        stop = entry - risk
        targets = [entry + risk * multiple for multiple in (1, 2, 3)]
    else:
        stop = entry + risk
        targets = [entry - risk * multiple for multiple in (1, 2, 3)]
    if stop <= 0 or any(price <= 0 or not math.isfinite(price) for price in targets):
        return {"status": "SKIPPED_INVALID_RISK_LEVELS"}

    item = signal_store.add({
        "family": family,
        "symbol": snapshot.symbol.upper(),
        "direction": direction,
        "reference_price": entry,
        "entry_low": max(1e-12, entry - entry_buffer),
        "entry_high": entry + entry_buffer,
        "stop_loss": stop,
        "targets": targets,
        "horizon": FAMILY_HORIZONS[family],
        "probability": None,
        "data_status": "VALID",
        "rationale": (
            "PAPER ONLY — UNVALIDATED EXPERIMENTAL MOMENTUM FILTER. "
            f"Diagnostic priority={float(score):.3f} (not probability). "
            f"Entry is the latest closed-bar close; SL=1.5x ATR(14), "
            "TP1/TP2/TP3=1R/2R/3R. Transaction costs are not configured "
            "or deducted; no calibrated win rate, OOS approval, or broker execution."
        ),
        "source": snapshot.source,
        "source_timestamp": snapshot.source_timestamp,
        "snapshot_id": snapshot.snapshot_id,
    })
    return {
        "status": "PAPER_SIGNAL_CREATED",
        "signal_id": item["id"],
        "classification": "UNVALIDATED_PAPER_ONLY",
        "broker_execution": "DISABLED",
    }
