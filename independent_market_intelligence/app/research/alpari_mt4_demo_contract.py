"""Fail-closed Alpari MT4 Demo order-intent contract.

This module does not connect to MT4 or send orders. It validates a terminal
attestation and prepares an immutable, demo-only intent for a separately
implemented and reviewed EA bridge.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from typing import Any


class DemoExecutionBlocked(ValueError):
    """Raised when demo execution evidence or policy is incomplete."""


def _timestamp(value: str, field: str) -> datetime:
    if not isinstance(value, str):
        raise DemoExecutionBlocked(f"{field} must be timezone-aware ISO-8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DemoExecutionBlocked(f"{field} must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DemoExecutionBlocked(f"{field} must be timezone-aware ISO-8601")
    return parsed.astimezone(timezone.utc)


def _finite_positive(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DemoExecutionBlocked(f"{field} must be a finite positive number")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise DemoExecutionBlocked(f"{field} must be a finite positive number")
    return number


def verify_demo_account_evidence(
    evidence: dict[str, Any],
    *,
    now: datetime,
    max_age_seconds: int = 60,
) -> dict[str, Any]:
    """Validate terminal-reported account identity; never infer Demo from a label."""
    if not isinstance(evidence, dict):
        raise DemoExecutionBlocked("MT4 terminal account evidence is required")
    if evidence.get("broker") != "ALPARI" or evidence.get("platform") != "MT4":
        raise DemoExecutionBlocked("only an explicitly identified Alpari MT4 account is supported")
    if evidence.get("trade_mode") != "DEMO" or evidence.get("is_demo") is not True:
        raise DemoExecutionBlocked("account is not positively identified as DEMO")
    if evidence.get("evidence_source") != "MT4_TERMINAL":
        raise DemoExecutionBlocked("account mode must be reported by the MT4 terminal")
    server = evidence.get("server")
    if not isinstance(server, str) or not server.strip():
        raise DemoExecutionBlocked("MT4 server identity is missing")
    fingerprint = evidence.get("account_fingerprint")
    if not isinstance(fingerprint, str) or not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        raise DemoExecutionBlocked("account fingerprint must be a SHA-256 digest")
    observed_at = _timestamp(evidence.get("observed_at"), "observed_at")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise DemoExecutionBlocked("trusted current time must be timezone-aware")
    age = (now.astimezone(timezone.utc) - observed_at).total_seconds()
    if age < 0 or age > max_age_seconds:
        raise DemoExecutionBlocked("MT4 account evidence is stale or from the future")
    return {
        "broker": "ALPARI",
        "platform": "MT4",
        "trade_mode": "DEMO",
        "server": server.strip(),
        "account_fingerprint": fingerprint,
        "observed_at": observed_at.isoformat(),
        "evidence_age_seconds": age,
        "verification_status": "TERMINAL_REPORTED_DEMO_NOT_BROKER_SIGNED",
    }


def build_demo_order_intent(
    *,
    evidence: dict[str, Any],
    policy: dict[str, Any],
    symbol: str,
    direction: str,
    volume_lots: float,
    entry_price: float,
    stop_loss: float,
    take_profit: float,
    quote_timestamp: str,
    spread_points: float,
    idempotency_key: str,
    now: datetime,
) -> dict[str, Any]:
    """Prepare a constrained Demo-only order intent; no transport or OrderSend."""
    account = verify_demo_account_evidence(evidence, now=now)
    if not isinstance(policy, dict):
        raise DemoExecutionBlocked("explicit demo execution policy is required")

    symbols = policy.get("allowed_symbols")
    if not isinstance(symbols, list) or not symbols:
        raise DemoExecutionBlocked("demo symbol allowlist is empty")
    normalized_symbols = {item.strip().upper() for item in symbols if isinstance(item, str) and item.strip()}
    normalized_symbol = symbol.strip().upper() if isinstance(symbol, str) else ""
    if not normalized_symbol or normalized_symbol not in normalized_symbols:
        raise DemoExecutionBlocked("symbol is not on the demo allowlist")

    if direction not in {"BUY", "SELL"}:
        raise DemoExecutionBlocked("direction must be BUY or SELL")
    volume = _finite_positive(volume_lots, "volume_lots")
    minimum = _finite_positive(policy.get("min_volume_lots"), "min_volume_lots")
    maximum = _finite_positive(policy.get("max_volume_lots"), "max_volume_lots")
    step = _finite_positive(policy.get("volume_step_lots"), "volume_step_lots")
    if minimum > maximum or volume < minimum or volume > maximum:
        raise DemoExecutionBlocked("volume is outside the configured broker limits")
    steps = (volume - minimum) / step
    if not math.isclose(steps, round(steps), rel_tol=0.0, abs_tol=1e-8):
        raise DemoExecutionBlocked("volume does not match the configured lot step")

    entry = _finite_positive(entry_price, "entry_price")
    stop = _finite_positive(stop_loss, "stop_loss")
    target = _finite_positive(take_profit, "take_profit")
    if direction == "BUY" and not (stop < entry < target):
        raise DemoExecutionBlocked("BUY requires stop_loss < entry_price < take_profit")
    if direction == "SELL" and not (target < entry < stop):
        raise DemoExecutionBlocked("SELL requires take_profit < entry_price < stop_loss")

    quote_time = _timestamp(quote_timestamp, "quote_timestamp")
    now_utc = now.astimezone(timezone.utc)
    quote_age = (now_utc - quote_time).total_seconds()
    max_quote_age = policy.get("max_quote_age_seconds")
    if isinstance(max_quote_age, bool) or not isinstance(max_quote_age, int) or max_quote_age < 1:
        raise DemoExecutionBlocked("max_quote_age_seconds must be explicitly configured")
    if quote_age < 0 or quote_age > max_quote_age:
        raise DemoExecutionBlocked("market quote is stale or from the future")

    spread = _finite_positive(spread_points, "spread_points")
    max_spread = _finite_positive(policy.get("max_spread_points"), "max_spread_points")
    if spread > max_spread:
        raise DemoExecutionBlocked("spread exceeds the configured maximum")

    risk_cap = policy.get("max_risk_percent")
    risk = policy.get("requested_risk_percent")
    for value, label in ((risk_cap, "max_risk_percent"), (risk, "requested_risk_percent")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) <= 0:
            raise DemoExecutionBlocked(f"{label} must be explicitly configured as a positive finite number")
    if float(risk) > float(risk_cap):
        raise DemoExecutionBlocked("requested risk exceeds the configured demo risk cap")

    if not isinstance(idempotency_key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{12,128}", idempotency_key):
        raise DemoExecutionBlocked("a unique idempotency key of 12-128 safe characters is required")

    intent = {
        "contract": "IMI-ALPARI-MT4-DEMO-ORDER-INTENT-V1",
        "broker": "ALPARI",
        "platform": "MT4",
        "account_mode": "DEMO",
        "account_fingerprint": account["account_fingerprint"],
        "server": account["server"],
        "symbol": normalized_symbol,
        "direction": direction,
        "volume_lots": volume,
        "entry_price": entry,
        "stop_loss": stop,
        "take_profit": target,
        "quote_timestamp": quote_time.isoformat(),
        "quote_age_seconds": quote_age,
        "spread_points": spread,
        "requested_risk_percent": float(risk),
        "idempotency_key": idempotency_key,
        "execution_status": "PREPARED_NOT_SENT",
        "transport_status": "NOT_CONNECTED",
        "live_routing": "FORBIDDEN",
        "broker_order_id": None,
    }
    canonical = json.dumps(intent, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    intent["intent_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return intent
