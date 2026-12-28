"""Create auditable actionable signal cards from verified OHLC, fresh quotes and calendar clearance.

These are real-market-data technical setups, but their predictive edge is unvalidated.
They are not broker orders, execution instructions, or claims of calibrated win rate.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from app.research.market_calendar_gate import evaluate_market_calendar_gate

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
LIVE_PROVIDER = "BIQUOTE_PUBLIC_MT5_FEED"
TOOL_ID = "imi-live-technical-v1"


def _positive(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"{label} must be finite and positive")
    return result


def emit_live_data_signal(
    snapshot: Any,
    technical_signal: dict[str, Any],
    signal_store: Any,
    *,
    calendar_evidence: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Persist one actionable card only after fresh pair-specific calendar clearance."""
    snapshot.validate(min_bars=120)
    if not isinstance(technical_signal, dict):
        raise ValueError("technical_signal must be an object")

    family = str(technical_signal.get("family", "")).upper()
    direction = str(technical_signal.get("direction", "")).upper()
    symbol = str(technical_signal.get("symbol", "")).upper()
    if family not in FAMILIES or direction not in {"BUY", "SELL"}:
        raise ValueError("technical signal family/direction is invalid")
    if symbol != str(snapshot.symbol).upper():
        raise ValueError("technical signal symbol does not match verified snapshot")
    if technical_signal.get("snapshot_id") != snapshot.snapshot_id:
        raise ValueError("technical signal snapshot identity mismatch")

    calendar_gate = evaluate_market_calendar_gate(
        calendar_evidence, symbol=symbol, family=family, now=now
    )
    if not calendar_gate["approved"]:
        return {
            "status": "SKIPPED_MARKET_CALENDAR_GATE",
            "calendar_gate": calendar_gate,
            "broker_execution": "DISABLED",
        }

    quote = technical_signal.get("live_quote")
    if not isinstance(quote, dict):
        return {"status": "SKIPPED_NO_LIVE_QUOTE", "calendar_gate": calendar_gate}
    if quote.get("provider_id") != LIVE_PROVIDER or quote.get("freshness") != "FRESH":
        return {"status": "SKIPPED_LIVE_QUOTE_NOT_ELIGIBLE", "calendar_gate": calendar_gate}
    quote_time = quote.get("timestamp")
    if not isinstance(quote_time, str):
        raise ValueError("live quote timestamp is required")
    parsed = datetime.fromisoformat(quote_time.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("live quote timestamp must be timezone-aware")
    age = quote.get("age_seconds")
    if isinstance(age, bool) or not isinstance(age, (int, float)) or not math.isfinite(float(age)) or not 0 <= float(age) <= 180:
        return {"status": "SKIPPED_LIVE_QUOTE_STALE", "calendar_gate": calendar_gate}

    bid, ask = _positive(quote.get("bid"), "bid"), _positive(quote.get("ask"), "ask")
    if bid > ask:
        raise ValueError("live bid cannot exceed ask")
    expected_side = "ASK" if direction == "BUY" else "BID"
    if quote.get("entry_side") != expected_side:
        raise ValueError("entry side must use ask for BUY and bid for SELL")
    entry = ask if direction == "BUY" else bid
    if not math.isclose(_positive(technical_signal.get("entry"), "entry"), entry, rel_tol=0, abs_tol=1e-8):
        raise ValueError("technical entry is not anchored to the current executable quote side")

    stop = _positive(technical_signal.get("stop_loss"), "stop_loss")
    targets = technical_signal.get("take_profits")
    if not isinstance(targets, list) or len(targets) != 3:
        raise ValueError("exactly three take-profit levels are required")
    targets = [_positive(value, "take_profit") for value in targets]
    risk = _positive(technical_signal.get("risk_distance"), "risk_distance")
    if direction == "BUY":
        if not stop < entry < targets[0] < targets[1] < targets[2]:
            raise ValueError("BUY levels must satisfy SL < entry < TP1 < TP2 < TP3")
    else:
        if not targets[2] < targets[1] < targets[0] < entry < stop:
            raise ValueError("SELL levels must satisfy TP3 < TP2 < TP1 < entry < SL")
    spread = ask - bid
    if spread > risk * 0.10:
        return {"status": "SKIPPED_SPREAD_TOO_WIDE", "calendar_gate": calendar_gate}

    # Idempotency is scoped to the exact immutable market snapshot/family/pair.
    for existing in signal_store.list(limit=500):
        if (existing.get("snapshot_id") == snapshot.snapshot_id
                and existing.get("family") == family
                and existing.get("symbol") == symbol
                and existing.get("tool_id") == TOOL_ID):
            return {
                "status": "ALREADY_EMITTED",
                "signal_id": existing.get("id"),
                "calendar_gate": calendar_gate,
            }

    atr = _positive(technical_signal.get("atr_14"), "atr_14")
    buffer = atr * 0.10
    created = signal_store.add({
        "family": family,
        "symbol": symbol,
        "direction": direction,
        "reference_price": entry,
        "entry_low": max(1e-12, entry - buffer),
        "entry_high": entry + buffer,
        "stop_loss": stop,
        "targets": targets,
        "horizon": str(technical_signal.get("timeframe") or snapshot.timeframe),
        "probability": None,
        "data_status": "VALID",
        "rationale": (
            "LIVE MARKET DATA · UNVALIDATED STRATEGY EDGE. "
            f"Entry anchored to current BiQuote {expected_side}; bid={bid:.8f}, ask={ask:.8f}, "
            f"spread={spread:.8f}, quote_age={float(age):.1f}s. "
            f"ATR(14)={atr:.8f}; risk distance={risk:.8f}; targets are 1R/2R/3R. "
            f"Market calendar gate PASS ({calendar_gate['calendar_version']}, "
            f"source={calendar_gate['source_id']}, timezone={calendar_gate['timezone']}). "
            "No calibrated win probability or independent forward profitability claim. "
            "All-in transaction-cost and out-of-sample validation remain required. "
            "Broker execution and auto-trading are disabled."
        ),
        "source": str(snapshot.source),
        "source_timestamp": str(snapshot.source_timestamp),
        "snapshot_id": str(snapshot.snapshot_id),
        "tool_id": TOOL_ID,
        "calendar_gate_status": calendar_gate["status"],
        "calendar_version": calendar_gate["calendar_version"],
        "calendar_source_id": calendar_gate["source_id"],
        "calendar_retrieved_at": calendar_gate["retrieved_at"],
        "calendar_timezone": calendar_gate["timezone"],
    })
    return {
        "status": "LIVE_DATA_SIGNAL_CARD_CREATED",
        "signal_id": created["id"],
        "classification": "REAL_MARKET_DATA_UNVALIDATED_STRATEGY",
        "market_data_provider": LIVE_PROVIDER,
        "quote_timestamp": parsed.astimezone(timezone.utc).isoformat(),
        "calendar_gate": calendar_gate,
        "broker_execution": "DISABLED",
        "auto_trading": "DISABLED",
    }
