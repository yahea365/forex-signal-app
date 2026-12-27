"""Read-only live FX/index quotes from BiQuote's public, keyless API.

Quotes are indicative MT5-feed data, not exchange-official prices or broker fills.
This adapter never creates fallback prices and marks stale/closed quotes explicitly.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import httpx

from app.data.egress_policy import validate_https_provider_target

BIQUOTE_HOST = "biquote.io"
BIQUOTE_BASE = f"https://{BIQUOTE_HOST}"
LIVE_SYMBOLS = ("EURUSD", "GBPUSD", "USDJPY", "DXY")


class BiQuoteUnavailable(RuntimeError):
    pass


class BiQuoteContractError(ValueError):
    pass


def _utc_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise BiQuoteContractError("BiQuote timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BiQuoteContractError("BiQuote timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise BiQuoteContractError("BiQuote timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def fetch_biquote_live_quotes(
    symbols: tuple[str, ...] = LIVE_SYMBOLS,
    *,
    client: httpx.Client | None = None,
    now: datetime | None = None,
    max_fresh_seconds: int = 180,
    max_future_skew_seconds: int = 120,
) -> dict[str, Any]:
    """Fetch allowlisted live quotes; stale/closed values remain visible but ineligible."""
    requested = tuple(dict.fromkeys(str(s).upper().strip() for s in symbols))
    if not requested or any(s not in LIVE_SYMBOLS for s in requested):
        raise ValueError("symbols must be selected from EURUSD, GBPUSD, USDJPY, DXY")
    if isinstance(max_fresh_seconds, bool) or not 1 <= max_fresh_seconds <= 900:
        raise ValueError("max_fresh_seconds must be between 1 and 900")
    if isinstance(max_future_skew_seconds, bool) or not 0 <= max_future_skew_seconds <= 300:
        raise ValueError("max_future_skew_seconds must be between 0 and 300")

    owned = client is None
    http = client or httpx.Client(timeout=12.0, follow_redirects=False)
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    validate_https_provider_target(BIQUOTE_BASE, (BIQUOTE_HOST,), label="BiQuote live market data")
    quotes: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    try:
        for symbol in requested:
            url = f"{BIQUOTE_BASE}/api/{symbol}"
            try:
                response = http.get(url, params={"allowStale": "true"},
                                    headers={"Accept": "application/json"})
                if response.status_code == 429:
                    raise BiQuoteUnavailable("provider_rate_limited")
                response.raise_for_status()
                raw = response.json()
                if not isinstance(raw, dict) or str(raw.get("symbol", "")).upper() != symbol:
                    raise BiQuoteContractError("quote symbol/JSON contract mismatch")
                bid, ask, mid = (float(raw.get(k)) for k in ("bid", "ask", "mid"))
                if not all(math.isfinite(v) and v > 0 for v in (bid, ask, mid)) or bid > ask:
                    raise BiQuoteContractError("invalid bid/ask/mid values")
                stamp = _utc_timestamp(raw.get("timestamp"))
                raw_age = (current - stamp).total_seconds()
                if raw_age < -max_future_skew_seconds:
                    raise BiQuoteContractError("quote timestamp is too far in the future")
                age = max(0.0, raw_age)
                reported_age = raw.get("quoteAgeSeconds")
                if reported_age is not None:
                    try:
                        reported_age_value = float(reported_age)
                        if not math.isfinite(reported_age_value) or reported_age_value < 0:
                            raise ValueError("quoteAgeSeconds must be finite and non-negative")
                        age = max(age, reported_age_value)
                    except (TypeError, ValueError):
                        raise BiQuoteContractError("invalid quoteAgeSeconds")
                market_state = str(raw.get("marketState", "unknown")).strip().lower()
                provider_stale = raw.get("stale") is True
                fresh = not provider_stale and age <= max_fresh_seconds and market_state == "open"
                quotes.append({
                    "symbol": symbol, "description": str(raw.get("description", symbol)),
                    "bid": bid, "ask": ask, "mid": mid, "spread": ask - bid,
                    "timestamp": stamp.isoformat(), "quote_age_seconds": round(age, 2),
                    "clock_skew_seconds": round(max(0.0, -raw_age), 2),
                    "market_state": market_state, "provider_stale": provider_stale,
                    "freshness": "FRESH" if fresh else ("CLOSED" if market_state == "closed" else "STALE"),
                    "signal_eligible": False,
                    "upstream_source": str(raw.get("source", "BiQuote MT5 feed"))[:120],
                    "source_url": url,
                })
            except BiQuoteContractError as exc:
                failures.append({"symbol": symbol, "error": str(exc)})
            except (httpx.HTTPError, ValueError, TypeError, BiQuoteUnavailable) as exc:
                failures.append({"symbol": symbol, "error": type(exc).__name__})
        if not quotes:
            raise BiQuoteUnavailable("BiQuote returned no valid quote for the requested symbols")
    finally:
        if owned:
            http.close()

    fresh_count = sum(q["freshness"] == "FRESH" for q in quotes)
    return {
        "provider_id": "BIQUOTE_PUBLIC_MT5_FEED",
        "provider_url": BIQUOTE_BASE,
        "retrieved_at": current.isoformat(),
        "quote_count": len(quotes),
        "fresh_count": fresh_count,
        "status": "LIVE_QUOTES_AVAILABLE" if fresh_count else "NO_FRESH_QUOTES",
        "data_type": "INDICATIVE_BID_ASK_MID_NOT_EXCHANGE_OFFICIAL",
        "trading_eligibility": "DISABLED",
        "signal_eligibility": "RESEARCH_ONLY_NOT_APPROVED",
        "rate_limit_note": "Anonymous REST quota is documented by provider; honour HTTP 429 and Retry-After.",
        "quotes": quotes,
        "failures": failures,
    }
