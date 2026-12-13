"""Strict ELIA 98 market-data contract for an authenticated Dukascopy JForex bridge.

The official JForex API is authenticated and Java-based. This module deliberately
does not pretend that an anonymous public HTTP endpoint is a live quote feed.
A separately operated bridge must expose the documented JSON contract below.
"""
from __future__ import annotations

import os
import time
from typing import Any

import httpx


class MarketDataError(RuntimeError):
    pass


class DukascopyJForexBridge:
    def __init__(self, base_url: str | None = None, token: str | None = None,
                 max_age_ms: int = 10_000, timeout_seconds: float = 5.0):
        self.base_url = (base_url if base_url is not None else os.getenv("FX_DUKASCOPY_BRIDGE_URL", "")).strip().rstrip("/")
        self.token = token if token is not None else os.getenv("FX_DUKASCOPY_BRIDGE_TOKEN", "")
        self.max_age_ms = max_age_ms
        self.timeout_seconds = timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.token)

    def fetch_snapshot(self) -> dict[str, Any]:
        if not self.configured:
            raise MarketDataError("Dukascopy JForex bridge URL/token are not configured.")
        if not self.base_url.startswith("https://"):
            raise MarketDataError("Dukascopy bridge must use HTTPS.")
        try:
            response = httpx.get(
                self.base_url + "/v1/market/snapshot",
                headers={"Authorization": "Bearer " + self.token, "Accept": "application/json"},
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MarketDataError("Dukascopy bridge request failed.") from exc
        return self.validate_snapshot(payload, max_age_ms=self.max_age_ms)

    @staticmethod
    def validate_snapshot(payload: Any, *, now_ms: int | None = None,
                          max_age_ms: int = 10_000) -> dict[str, Any]:
        now = int(time.time() * 1000) if now_ms is None else int(now_ms)
        if not isinstance(payload, dict) or payload.get("provider") != "dukascopy-jforex":
            raise MarketDataError("Unexpected provider identity.")
        snapshot_id = payload.get("snapshot_id")
        received = payload.get("received_at_ms")
        quotes = payload.get("quotes")
        if not isinstance(snapshot_id, str) or not snapshot_id.strip():
            raise MarketDataError("snapshot_id is missing.")
        if not isinstance(received, int) or received > now + 1_000 or now - received > max_age_ms:
            raise MarketDataError("Snapshot receive timestamp is invalid or stale.")
        if not isinstance(quotes, dict):
            raise MarketDataError("quotes object is missing.")
        normalized = {}
        for symbol in ("EURUSD", "GBPUSD"):
            quote = quotes.get(symbol)
            if not isinstance(quote, dict):
                raise MarketDataError(f"{symbol} quote is missing.")
            bid, ask, stamp = quote.get("bid"), quote.get("ask"), quote.get("timestamp_ms")
            if not isinstance(bid, (int, float)) or not isinstance(ask, (int, float)):
                raise MarketDataError(f"{symbol} bid/ask is invalid.")
            if bid <= 0 or ask < bid:
                raise MarketDataError(f"{symbol} bid/ask relationship is invalid.")
            if not isinstance(stamp, int) or stamp > now + 1_000 or now - stamp > max_age_ms:
                raise MarketDataError(f"{symbol} quote timestamp is stale or invalid.")
            spread = ask - bid
            normalized[symbol] = {
                "bid": float(bid), "ask": float(ask), "spread": float(spread),
                "timestamp_ms": stamp,
            }
        return {
            "provider": "dukascopy-jforex",
            "snapshot_id": snapshot_id,
            "as_of_ms": min(q["timestamp_ms"] for q in normalized.values()),
            "received_at_ms": received,
            "quotes": normalized,
            "data_valid": True,
        }
