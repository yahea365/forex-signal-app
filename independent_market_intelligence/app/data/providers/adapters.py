from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.data.contracts import MarketSnapshot
from app.data.providers.base import MarketDataProvider, EconomicCalendarProvider, NewsProvider


class ProviderNotConfigured(RuntimeError):
    pass


class ProviderRequestError(RuntimeError):
    pass


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("provider timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _parse_provider_time(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("provider timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("provider timestamp is not ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("provider timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _default_http_get(url: str, headers: dict | None = None, timeout: int = 12) -> dict:
    request = Request(url, headers={"Accept": "application/json", **(headers or {})})
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status < 200 or response.status >= 300:
                raise ProviderRequestError(f"provider returned HTTP {response.status}")
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise ProviderRequestError(f"provider returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderRequestError("provider request failed or timed out") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderRequestError("provider returned invalid JSON") from exc
    if not isinstance(payload, dict) and not isinstance(payload, list):
        raise ProviderRequestError("provider returned an unsupported JSON payload")
    return payload


class TwelveDataFxProvider(MarketDataProvider):
    """Twelve Data FX candle adapter. Requires a user-provided API key."""

    PROVIDER_ID = "TWELVEDATA_FX"
    BASE_URL = "https://api.twelvedata.com/time_series"
    SYMBOLS = {"EURUSD": "EUR/USD", "GBPUSD": "GBP/USD", "USDJPY": "USD/JPY"}
    INTERVALS = {
        "M1": "1min", "M5": "5min", "M15": "15min", "M30": "30min",
        "H1": "1h", "H4": "4h", "D1": "1day",
    }
    FRESHNESS_SECONDS = {"M1": 180, "M5": 900, "M15": 1800, "M30": 3600,
                         "H1": 7200, "H4": 21600, "D1": 172800}

    def __init__(self, api_key: str | None = None,
                 http_get: Callable = _default_http_get,
                 max_age_seconds: int | None = None, timeout_seconds: int = 12,
                 clock: Callable = lambda: datetime.now(timezone.utc)):
        self.api_key = (api_key if api_key is not None else os.getenv("TWELVEDATA_API_KEY", "")).strip()
        self.http_get = http_get
        self.max_age_seconds = max_age_seconds
        self.timeout_seconds = timeout_seconds
        self.clock = clock

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def status(self) -> dict:
        return {
            "provider_id": self.PROVIDER_ID,
            "configured": self.configured,
            "credential_present": self.configured,
            "connection_test": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
            "status": "CONFIGURED_NOT_CONNECTED" if self.configured else "NOT_CONFIGURED",
        }

    def latest(self, symbol: str, timeframe: str, outputsize: int = 5000) -> MarketSnapshot | None:
        if not self.configured:
            raise ProviderNotConfigured("TWELVEDATA_API_KEY is not configured")
        symbol = str(symbol).strip().upper()
        timeframe = str(timeframe).strip().upper()
        if symbol not in self.SYMBOLS:
            raise ValueError("Twelve Data adapter supports EURUSD, GBPUSD and USDJPY only")
        if timeframe not in self.INTERVALS:
            raise ValueError("Unsupported timeframe; use M1, M5, M15, M30, H1, H4 or D1")
        if type(outputsize) is not int or not 120 <= outputsize <= 5000:
            raise ValueError("outputsize must be between 120 and 5000")
        params = urlencode({
            "symbol": self.SYMBOLS[symbol],
            "interval": self.INTERVALS[timeframe],
            "outputsize": outputsize,
            "order": "ASC",
            "timezone": "UTC",
            "apikey": self.api_key,
        })
        payload = self.http_get(f"{self.BASE_URL}?{params}", timeout=self.timeout_seconds)
        if not isinstance(payload, dict) or payload.get("status") == "error" or "values" not in payload:
            message = payload.get("message", "provider response did not contain candle values") if isinstance(payload, dict) else "invalid provider response"
            raise ProviderRequestError(str(message)[:240])
        raw_values = payload["values"]
        if not isinstance(raw_values, list) or len(raw_values) < 120:
            raise ProviderRequestError("provider returned fewer than 120 candles")
        candles = []
        previous = None
        for index, row in enumerate(raw_values):
            if not isinstance(row, dict):
                raise ProviderRequestError(f"invalid candle row {index}")
            try:
                raw_stamp = row.get("datetime")
                try:
                    stamp = _parse_provider_time(raw_stamp)
                except ValueError:
                    # The request explicitly asks Twelve Data for timezone=UTC;
                    # its intraday response omits the offset, so interpret that
                    # provider-defined wall time as UTC rather than local time.
                    if isinstance(raw_stamp, str):
                        stamp = datetime.strptime(raw_stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                    else:
                        raise
                values = {}
                for key in ("open", "high", "low", "close"):
                    value = float(row[key])
                    if not (value > 0 and value < float("inf")):
                        raise ValueError(f"invalid {key}")
                    values[key] = value
                if values["high"] < max(values["open"], values["close"], values["low"]):
                    raise ValueError("invalid high")
                if values["low"] > min(values["open"], values["close"], values["high"]):
                    raise ValueError("invalid low")
                if previous is not None and stamp <= previous:
                    raise ValueError("timestamps are not strictly increasing")
                previous = stamp
                candle = {"timestamp": _utc_iso(stamp), **values}
                if row.get("volume") not in (None, ""):
                    volume = float(row["volume"])
                    if volume < 0 or volume == float("inf"):
                        raise ValueError("invalid volume")
                    candle["volume"] = volume
                candles.append(candle)
            except (KeyError, TypeError, ValueError) as exc:
                raise ProviderRequestError(f"invalid provider candle at index {index}: {exc}") from exc
        observed_at = _parse_provider_time(candles[-1]["timestamp"])
        now = self.clock().astimezone(timezone.utc)
        age = (now - observed_at).total_seconds()
        if age < -60:
            raise ProviderRequestError("provider returned a future-dated latest candle")
        freshness_limit = (self.max_age_seconds if self.max_age_seconds is not None
                           else self.FRESHNESS_SECONDS[timeframe])
        if age > freshness_limit:
            raise ProviderRequestError("latest provider candle is stale")
        snapshot_payload = {
            "provider": self.PROVIDER_ID, "symbol": symbol, "timeframe": timeframe,
            "source_timestamp": candles[-1]["timestamp"], "candles": candles,
        }
        digest = hashlib.sha256(json.dumps(snapshot_payload, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        snapshot = MarketSnapshot(
            symbol=symbol, timeframe=timeframe, candles=tuple(candles),
            source=self.PROVIDER_ID, source_timestamp=candles[-1]["timestamp"],
            snapshot_id=f"td-{digest[:32]}", status="VALID",
        )
        snapshot.validate(min_bars=120)
        return snapshot


class FinnhubCalendarNewsProvider(EconomicCalendarProvider, NewsProvider):
    """Finnhub economic-calendar and news adapter; all provider/license claims remain unverified."""

    PROVIDER_ID = "FINNHUB"

    def __init__(self, api_key: str | None = None,
                 http_get: Callable = _default_http_get,
                 timeout_seconds: int = 12,
                 clock: Callable = lambda: datetime.now(timezone.utc)):
        self.api_key = (api_key if api_key is not None else os.getenv("FINNHUB_API_KEY", "")).strip()
        self.http_get = http_get
        self.timeout_seconds = timeout_seconds
        self.clock = clock

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def status(self) -> dict:
        return {
            "provider_id": self.PROVIDER_ID,
            "configured": self.configured,
            "credential_present": self.configured,
            "connection_test": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
            "status": "CONFIGURED_NOT_CONNECTED" if self.configured else "NOT_CONFIGURED",
        }

    def _get(self, path: str, params: dict) -> object:
        if not self.configured:
            raise ProviderNotConfigured("FINNHUB_API_KEY is not configured")
        query = urlencode({**params, "token": self.api_key})
        return self.http_get(f"https://finnhub.io/api/v1/{path}?{query}",
                             timeout=self.timeout_seconds)

    def economic_calendar(self, start: datetime, end: datetime) -> list[dict]:
        start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        if start_utc >= end_utc or (end_utc - start_utc).days > 31:
            raise ValueError("calendar range must be positive and no longer than 31 days")
        payload = self._get("calendar/economic", {
            "from": start_utc.date().isoformat(), "to": end_utc.date().isoformat()
        })
        rows = payload.get("economicCalendar") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise ProviderRequestError("Finnhub calendar response is missing economicCalendar")
        retrieved = _utc_iso(self.clock())
        result = []
        for index, row in enumerate(rows):
            if not isinstance(row, dict) or not row.get("time"):
                continue
            try:
                event_time = _parse_provider_time(str(row["time"]))
            except ValueError:
                continue
            if event_time < start_utc or event_time > end_utc:
                continue
            actual = row.get("actual")
            estimate = row.get("estimate")
            previous = row.get("prev")
            released = event_time <= self.clock().astimezone(timezone.utc) and actual not in (None, "")
            result.append({
                "evidence_id": f"finnhub-calendar-{row.get('id') or hashlib.sha256(json.dumps(row,sort_keys=True,default=str).encode()).hexdigest()[:20]}",
                "evidence_type": "ECONOMIC_EVENT",
                "provider_id": self.PROVIDER_ID,
                "provider_version": "v1",
                "revision_id": str(row.get("id") or row.get("time")),
                "observed_at": _utc_iso(event_time),
                "retrieved_at": retrieved,
                "license_status": "UNKNOWN",
                "license_reference": "",
                "event_state": "RELEASED" if released else "SCHEDULED",
                "event_name": str(row.get("event") or "UNKNOWN"),
                "country": str(row.get("country") or "UNKNOWN"),
                "currency": str(row.get("currency") or row.get("country") or "UNKNOWN"),
                "impact": str(row.get("impact") or "UNKNOWN").upper(),
                "actual": actual, "forecast": estimate, "previous": previous,
                "unit": row.get("unit"),
                "source": self.PROVIDER_ID,
            })
        return result

    def news(self, category: str = "forex") -> list[dict]:
        payload = self._get("news", {"category": category})
        if not isinstance(payload, list):
            raise ProviderRequestError("Finnhub news response must be a list")
        retrieved = _utc_iso(self.clock())
        result = []
        for row in payload:
            if not isinstance(row, dict) or not isinstance(row.get("datetime"), (int, float)):
                continue
            published = datetime.fromtimestamp(row["datetime"], timezone.utc)
            result.append({
                "evidence_id": f"finnhub-news-{row.get('id') or hashlib.sha256(str(row).encode()).hexdigest()[:20]}",
                "evidence_type": "NEWS",
                "provider_id": self.PROVIDER_ID,
                "provider_version": "v1",
                "revision_id": str(row.get("id") or row.get("datetime")),
                "observed_at": _utc_iso(published),
                "retrieved_at": retrieved,
                "license_status": "UNKNOWN",
                "license_reference": "",
                "event_state": "RELEASED",
                "headline": str(row.get("headline") or ""),
                "summary": str(row.get("summary") or ""),
                "category": str(row.get("category") or category),
                "related": str(row.get("related") or ""),
                "url": str(row.get("url") or ""),
                "source": str(row.get("source") or self.PROVIDER_ID),
                "impact": "UNKNOWN",
            })
        return result
