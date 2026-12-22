"""Concrete read-only market/news/economic API adapters for IMI.

These adapters normalize vendor responses but do not bypass the project's
license/provenance allowlists, scientific gates, or signal/order authority.
Credentials are read from environment only. They never synthesize or backfill
missing market prices. Vendor plan and redistribution rights must be verified
by the operator before production use.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone, date, timedelta
from typing import Any

import httpx
from app.data.egress_policy import validate_https_provider_target


class VendorNotConfigured(RuntimeError):
    pass


class VendorContractError(ValueError):
    pass


TWELVE_DATA_HOST = "api.twelvedata.com"
FINNHUB_HOST = "finnhub.io"
FRED_HOST = "api.stlouisfed.org"


def _client(client: httpx.Client | None) -> tuple[httpx.Client, bool]:
    return (client or httpx.Client(timeout=25.0, follow_redirects=False), client is None)


def _get_json(http: httpx.Client, url: str, *, host: str, params: dict[str, Any]) -> dict:
    validate_https_provider_target(url, (host,), label=f"Approved vendor {host}")
    try:
        response = http.get(url, params=params, headers={"Accept": "application/json"})
        response.raise_for_status()
        body = response.json()
    except httpx.HTTPStatusError as exc:
        raise VendorContractError(f"{host} returned HTTP {exc.response.status_code}") from exc
    except (httpx.RequestError, ValueError) as exc:
        raise VendorContractError(f"{host} request or JSON response failed") from exc
    if not isinstance(body, dict):
        raise VendorContractError(f"{host} response must be a JSON object")
    if body.get("status") == "error" or body.get("code") == "Error":
        raise VendorContractError(f"{host} provider error: {str(body.get('message', 'unknown'))[:300]}")
    return body


def fetch_twelvedata_fx_candles(
    symbol: str = "EUR/USD", interval: str = "5min", outputsize: int = 500,
    *, env: dict[str, str] | None = None, client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Twelve Data FX OHLC candles, returned as raw vendor-provenance research data."""
    env = os.environ if env is None else env
    key = env.get("IMI_TWELVEDATA_API_KEY", "").strip()
    if not key:
        raise VendorNotConfigured("IMI_TWELVEDATA_API_KEY is not set")
    if interval not in {"1min", "5min", "15min", "30min", "1h", "4h", "1day"}:
        raise ValueError("unsupported Twelve Data interval")
    if not 1 <= outputsize <= 5000:
        raise ValueError("outputsize must be 1..5000")
    symbol = symbol.strip().upper()
    if len(symbol.replace("/", "")) != 6 or "/" not in symbol:
        raise ValueError("symbol must be a six-letter FX pair like EUR/USD")
    http, owned = _client(client)
    url = f"https://{TWELVE_DATA_HOST}/time_series"
    try:
        body = _get_json(http, url, host=TWELVE_DATA_HOST, params={
            "symbol": symbol, "interval": interval, "outputsize": outputsize,
            "apikey": key, "format": "JSON", "timezone": "UTC",
        })
        values = body.get("values")
        meta = body.get("meta")
        if not isinstance(values, list) or not values or not isinstance(meta, dict):
            raise VendorContractError("Twelve Data response lacks meta or candle values")
        candles = []
        previous = None
        for row in reversed(values):
            if not isinstance(row, dict):
                raise VendorContractError("Twelve Data candle row must be an object")
            ts = str(row.get("datetime", "")).strip()
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                dt = dt.astimezone(timezone.utc)
                o, h, l, c = [float(row[k]) for k in ("open", "high", "low", "close")]
            except (TypeError, ValueError, KeyError) as exc:
                raise VendorContractError("Twelve Data candle has invalid time or OHLC") from exc
            if not all(map(lambda x: x > 0 and x < float("inf"), (o, h, l, c))):
                raise VendorContractError("Twelve Data candle OHLC must be finite and positive")
            if h < max(o, c, l) or l > min(o, c, h):
                raise VendorContractError("Twelve Data candle violates OHLC high/low bounds")
            if previous is not None and dt <= previous:
                raise VendorContractError("Twelve Data candle timestamps must be strictly ascending")
            previous = dt
            candles.append({"timestamp": dt.isoformat(), "open": o, "high": h, "low": l, "close": c})
        return {
            "provider_id": "TWELVE_DATA_FX",
            "dataset_id": f"TWELVEDATA:{symbol}:{interval}",
            "source_license_ref": "OPERATOR_MUST_VERIFY_VENDOR_PLAN_AND_TERMS",
            "source_url": str(body.get("meta", {}).get("exchange", "Twelve Data")),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol.replace("/", ""), "interval": interval,
            "instrument_type": "FX_OHLC_RESEARCH_FEED",
            "candles": candles, "count": len(candles),
            "operational_eligibility": "BLOCKED_PENDING_LICENSE_AND_SOURCE_ALLOWLIST",
        }
    finally:
        if owned:
            http.close()


def fetch_finnhub_forex_news(
    *, start: date | None = None, end: date | None = None,
    env: dict[str, str] | None = None, client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Finnhub forex news headlines with timestamps and URL provenance."""
    env = os.environ if env is None else env
    key = env.get("IMI_FINNHUB_API_KEY", "").strip()
    if not key:
        raise VendorNotConfigured("IMI_FINNHUB_API_KEY is not set")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=7)
    if start > end:
        raise ValueError("news start must not be after end")
    http, owned = _client(client)
    url = f"https://{FINNHUB_HOST}/api/v1/news"
    try:
        validate_https_provider_target(url, (FINNHUB_HOST,), label="Finnhub news")
        try:
            response = http.get(url, params={"category": "forex", "from": start.isoformat(),
                                             "to": end.isoformat(), "token": key})
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise VendorContractError("Finnhub news request or response failed") from exc
        if not isinstance(body, list):
            raise VendorContractError("Finnhub news response must be a list")
        items = []
        for item in body:
            if not isinstance(item, dict) or not item.get("headline") or not item.get("url"):
                continue
            try:
                timestamp = datetime.fromtimestamp(int(item["datetime"]), timezone.utc).isoformat()
            except (TypeError, ValueError, OverflowError, KeyError):
                continue
            items.append({
                "headline": str(item["headline"])[:1000], "summary": str(item.get("summary", ""))[:4000],
                "source": str(item.get("source", ""))[:200], "url": str(item["url"]),
                "published_at": timestamp, "category": str(item.get("category", "forex")),
                "provider_id": "FINNHUB_FOREX_NEWS",
            })
        return {"provider_id": "FINNHUB_FOREX_NEWS", "dataset_id": f"FINNHUB:NEWS:{start}:{end}",
                "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "items": items, "count": len(items),
                "operational_eligibility": "RESEARCH_CONTEXT_ONLY_PENDING_LICENSE_REVIEW"}
    finally:
        if owned:
            http.close()


def fetch_finnhub_economic_calendar(
    *, start: date | None = None, end: date | None = None,
    env: dict[str, str] | None = None, client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Finnhub macro calendar; events are raw context, not an automatic trade veto."""
    env = os.environ if env is None else env
    key = env.get("IMI_FINNHUB_API_KEY", "").strip()
    if not key:
        raise VendorNotConfigured("IMI_FINNHUB_API_KEY is not set")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=1)
    if start > end:
        raise ValueError("calendar start must not be after end")
    http, owned = _client(client)
    url = f"https://{FINNHUB_HOST}/api/v1/calendar/economic"
    try:
        body = _get_json(http, url, host=FINNHUB_HOST,
                         params={"from": start.isoformat(), "to": end.isoformat(), "token": key})
        calendar = body.get("economicCalendar")
        if not isinstance(calendar, list):
            raise VendorContractError("Finnhub calendar response lacks economicCalendar list")
        items = []
        for event in calendar:
            if not isinstance(event, dict) or not event.get("event"):
                continue
            items.append({
                "event": str(event.get("event", ""))[:500], "country": str(event.get("country", ""))[:100],
                "country_code": str(event.get("country", ""))[:20], "currency": None, "impact": event.get("impact"),
                "actual": event.get("actual"), "estimate": event.get("estimate"),
                "prev": event.get("prev"), "unit": event.get("unit"),
                "time": event.get("time"), "source": "FINNHUB_ECONOMIC_CALENDAR",
            })
        return {"provider_id": "FINNHUB_ECONOMIC_CALENDAR",
                "dataset_id": f"FINNHUB:ECONOMIC:{start}:{end}", "source_url": url,
                "retrieved_at": datetime.now(timezone.utc).isoformat(), "items": items,
                "count": len(items), "operational_eligibility": "RESEARCH_CONTEXT_ONLY_PENDING_LICENSE_REVIEW"}
    finally:
        if owned:
            http.close()


def fetch_fred_observations(
    series_id: str, *, start: date | None = None, end: date | None = None,
    env: dict[str, str] | None = None, client: httpx.Client | None = None,
) -> dict[str, Any]:
    """FRED macro series observations (daily reference/context, never intraday FX prices)."""
    env = os.environ if env is None else env
    key = env.get("IMI_FRED_API_KEY", "").strip()
    if not key:
        raise VendorNotConfigured("IMI_FRED_API_KEY is not set")
    if not series_id or len(series_id) > 80 or not series_id.replace("_", "").isalnum():
        raise ValueError("invalid FRED series id")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=365)
    if start > end:
        raise ValueError("FRED start must not be after end")
    http, owned = _client(client)
    url = f"https://{FRED_HOST}/fred/series/observations"
    try:
        body = _get_json(http, url, host=FRED_HOST, params={
            "series_id": series_id, "api_key": key, "file_type": "json",
            "observation_start": start.isoformat(), "observation_end": end.isoformat(),
        })
        observations = body.get("observations")
        if not isinstance(observations, list):
            raise VendorContractError("FRED response lacks observations list")
        items = []
        for row in observations:
            if not isinstance(row, dict):
                continue
            period, raw = row.get("date"), row.get("value")
            try:
                value = float(raw)
                date.fromisoformat(str(period))
            except (TypeError, ValueError):
                continue
            if value == -999999:
                continue
            items.append({"date": period, "value": value, "realtime_start": row.get("realtime_start"),
                         "realtime_end": row.get("realtime_end")})
        return {"provider_id": "FRED_MACRO", "dataset_id": f"FRED:{series_id}",
                "series_id": series_id, "source_url": url,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "frequency": "VENDOR_SERIES_FREQUENCY", "items": items, "count": len(items),
                "instrument_type": "MACROECONOMIC_CONTEXT_ONLY",
                "operational_eligibility": "RESEARCH_CONTEXT_ONLY_PENDING_LICENSE_REVIEW"}
    finally:
        if owned:
            http.close()


def fetch_twelvedata_snapshot(symbol: str, timeframe: str, *,
                              env: dict[str, str] | None = None,
                              client: httpx.Client | None = None) -> dict[str, Any]:
    """Adapt Twelve Data candles to IMI's strict snapshot contract; allowlist still applies."""
    env = os.environ if env is None else env
    provider_id = "TWELVE_DATA_FX"
    approved = {x.strip() for x in env.get("IMI_APPROVED_DATA_SOURCES", "").split(",") if x.strip()}
    if provider_id not in approved:
        raise VendorNotConfigured("TWELVE_DATA_FX is not in IMI_APPROVED_DATA_SOURCES")
    license_ref = env.get("IMI_PROVIDER_LICENSE_REF", "").strip()
    dataset_id = env.get("IMI_PROVIDER_DATASET_ID", "").strip()
    if not license_ref or not dataset_id:
        raise VendorNotConfigured("operator license reference and dataset ID are required")
    interval_map = {"M1":"1min", "M5":"5min", "M15":"15min", "M30":"30min",
                    "H1":"1h", "H4":"4h", "D1":"1day"}
    tf = timeframe.strip().upper()
    if tf not in interval_map:
        raise ValueError("unsupported IMI timeframe for Twelve Data")
    raw = fetch_twelvedata_fx_candles(
        symbol=symbol[:3] + "/" + symbol[3:], interval=interval_map[tf],
        outputsize=500, env=env, client=client)
    candles = raw["candles"]
    latest = candles[-1]["timestamp"]
    import hashlib
    snapshot_id = hashlib.sha256(
        f"{provider_id}|{dataset_id}|{symbol.upper()}|{tf}|{latest}".encode()
    ).hexdigest()
    return {
        "snapshot_id": snapshot_id, "symbol": symbol.upper(), "timeframe": tf,
        "source": provider_id, "source_timestamp": latest,
        "source_license_ref": license_ref, "provider_dataset_id": dataset_id,
        "candles": candles,
    }
