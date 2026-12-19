from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from app.data.contracts import MarketSnapshot
from app.data.providers.base import MarketDataProvider, EconomicCalendarProvider, NewsProvider, MacroRatesProvider, MicrostructureProvider


class ProviderNotConfigured(RuntimeError):
    pass


class ProviderRequestError(RuntimeError):
    pass


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("provider timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def _aware_range(start: datetime, end: datetime, maximum_days: int, label: str):
    for name, value in (("start", start), ("end", end)):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{label} {name} must be timezone-aware")
    start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    if start_utc >= end_utc or (end_utc-start_utc).total_seconds() > maximum_days*86400:
        raise ValueError(f"{label} range must be positive and no longer than {maximum_days} days")
    return start_utc, end_utc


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
        if max_age_seconds is not None and (type(max_age_seconds) is not int or not 1 <= max_age_seconds <= 604800):
            raise ValueError("max_age_seconds must be between 1 and 604800")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 1 and 60")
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
                    if not (volume >= 0 and volume < float("inf")):
                        raise ValueError("invalid volume")
                    candle["volume"] = volume
                candles.append(candle)
            except (KeyError, TypeError, ValueError) as exc:
                raise ProviderRequestError(f"invalid provider candle at index {index}: {exc}") from exc
        observed_at = _parse_provider_time(candles[-1]["timestamp"])
        clock_value = self.clock()
        if not isinstance(clock_value, datetime) or clock_value.tzinfo is None or clock_value.utcoffset() is None:
            raise ValueError("provider clock must return a timezone-aware datetime")
        now = clock_value.astimezone(timezone.utc)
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
        start_utc, end_utc = _aware_range(start, end, 31, "calendar")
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
                # Finnhub returns calendar wall times in UTC when the offset is omitted.
                try:
                    event_time = datetime.strptime(str(row["time"]), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
            if event_time < start_utc or event_time > end_utc:
                continue
            actual = row.get("actual")
            estimate = row.get("estimate")
            previous = row.get("prev")
            result.append({
                "evidence_id": f"finnhub-calendar-{row.get('id') or hashlib.sha256(json.dumps(row,sort_keys=True,default=str).encode()).hexdigest()[:20]}",
                "evidence_type": "ECONOMIC_EVENT",
                "provider_id": self.PROVIDER_ID,
                "provider_version": "v1",
                "revision_id": str(row.get("id") or row.get("time")),
                "observed_at": retrieved,
                "scheduled_at": _utc_iso(event_time),
                "retrieved_at": retrieved,
                "actual_published_at": None,
                "timestamp_semantics": "SCHEDULED_EVENT_TIME_NOT_ACTUAL_PUBLICATION_TIME",
                "license_status": "UNKNOWN",
                "license_reference": "",
                "event_state": "SCHEDULED_TIME_ONLY",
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



class FREDMacroRatesProvider(MacroRatesProvider):
    """FRED adapter driven by an explicit operator-supplied currency-to-series map."""

    PROVIDER_ID = "FRED_MACRO_RATES"

    def __init__(self, api_key: str | None = None, series_map: dict | None = None,
                 http_get: Callable = _default_http_get, timeout_seconds: int = 12,
                 clock: Callable = lambda: datetime.now(timezone.utc)):
        self.api_key = (api_key if api_key is not None else os.getenv("FRED_API_KEY", "")).strip()
        raw_map = series_map
        if raw_map is None:
            raw = os.getenv("IMI_MACRO_SERIES_MAP", "{}")
            try:
                raw_map = json.loads(raw)
            except json.JSONDecodeError:
                raw_map = {}
        self.series_map = raw_map if isinstance(raw_map, dict) else {}
        self.http_get = http_get
        self.timeout_seconds = timeout_seconds
        self.clock = clock

    @property
    def configured(self):
        return bool(self.api_key and self.series_map)

    def status(self):
        return {
            "provider_id": self.PROVIDER_ID,
            "configured": self.configured,
            "mapped_currencies": sorted(self.series_map),
            "connection_test": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
            "status": "CONFIGURED_NOT_CONNECTED" if self.configured else "NOT_CONFIGURED",
        }

    def policy_rates(self, currencies: list[str], start: datetime, end: datetime) -> list[dict]:
        if not self.api_key:
            raise ProviderNotConfigured("FRED_API_KEY is not configured")
        if not isinstance(self.series_map, dict) or not self.series_map:
            raise ProviderNotConfigured("IMI_MACRO_SERIES_MAP has no explicit currency-to-series mapping")
        start_utc, end_utc = _aware_range(start, end, 3660, "macro observation")
        retrieved = _utc_iso(self.clock())
        result = []
        for raw_currency in dict.fromkeys(str(item).strip().upper() for item in currencies):
            currency = str(raw_currency).strip().upper()
            config = self.series_map.get(currency)
            if not isinstance(config, dict):
                continue
            series_id = str(config.get("series_id") or "").strip().upper()
            unit = str(config.get("unit") or "").strip()
            metric = str(config.get("metric") or "").strip()
            if not series_id or not unit or not metric:
                raise ValueError(f"{currency} series mapping requires series_id, unit and metric")
            params = urlencode({
                "series_id": series_id,
                "api_key": self.api_key,
                "file_type": "json",
                "observation_start": start_utc.date().isoformat(),
                "observation_end": end_utc.date().isoformat(),
                "sort_order": "asc",
            })
            payload = self.http_get(
                f"https://api.stlouisfed.org/fred/series/observations?{params}",
                timeout=self.timeout_seconds)
            observations = payload.get("observations") if isinstance(payload, dict) else None
            if not isinstance(observations, list):
                raise ProviderRequestError(f"FRED returned no observations list for {currency}")
            for row in observations:
                if not isinstance(row, dict) or row.get("value") in (None, ".", ""):
                    continue
                try:
                    value = float(row["value"])
                    if not (value == value and abs(value) != float("inf")):
                        raise ValueError("non-finite value")
                    observed = datetime.strptime(str(row["date"]), "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    if observed < start_utc or observed > end_utc:
                        continue
                except (TypeError, ValueError, KeyError) as exc:
                    raise ProviderRequestError(f"invalid FRED observation for {currency}") from exc
                result.append({
                    "evidence_id": f"fred-{series_id}-{row['date']}",
                    "evidence_type": "MACRO_RATES",
                    "provider_id": self.PROVIDER_ID,
                    "provider_version": "v1",
                    "revision_id": str(row.get("realtime_start") or row["date"]),
                    "observed_at": _utc_iso(observed),
                    "retrieved_at": retrieved,
                    "license_status": "UNKNOWN",
                    "license_reference": "",
                    "event_state": "RELEASED",
                    "timestamp_semantics": "OBSERVATION_DATE_NOT_RELEASE_TIMESTAMP",
                    "currency": currency,
                    "series_id": series_id,
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "source": self.PROVIDER_ID,
                })
        return result


class BrokerQuoteHttpProvider(MicrostructureProvider):
    """Operator-configured broker quote endpoint adapter; no broker is assumed."""

    PROVIDER_ID = "CONFIGURED_BROKER_QUOTE_HTTP"

    def __init__(self, endpoint: str | None = None, token: str | None = None,
                 http_get: Callable = _default_http_get, timeout_seconds: int = 8,
                 max_age_seconds: int = 15,
                 clock: Callable = lambda: datetime.now(timezone.utc)):
        self.endpoint = (endpoint if endpoint is not None else os.getenv("IMI_BROKER_QUOTE_URL", "")).strip()
        self.token = (token if token is not None else os.getenv("IMI_BROKER_QUOTE_TOKEN", "")).strip()
        self.http_get = http_get
        self.timeout_seconds = timeout_seconds
        self.max_age_seconds = max_age_seconds
        self.clock = clock

    @property
    def configured(self):
        return bool(self.endpoint and self.token)

    def status(self):
        return {
            "provider_id": self.PROVIDER_ID,
            "configured": self.configured,
            "credential_present": bool(self.token),
            "connection_test": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
            "status": "CONFIGURED_NOT_CONNECTED" if self.configured else "NOT_CONFIGURED",
        }

    def quote(self, symbol: str) -> dict | None:
        if not self.configured:
            raise ProviderNotConfigured("IMI_BROKER_QUOTE_URL and IMI_BROKER_QUOTE_TOKEN are required")
        parsed_endpoint = urlparse(self.endpoint)
        if parsed_endpoint.scheme != "https" or not parsed_endpoint.hostname or parsed_endpoint.username or parsed_endpoint.password:
            raise ProviderRequestError("broker quote endpoint must be an HTTPS URL without embedded credentials")
        if type(self.max_age_seconds) is not int or not 1 <= self.max_age_seconds <= 60:
            raise ProviderRequestError("broker quote freshness limit must be between 1 and 60 seconds")
        symbol = str(symbol).strip().upper()
        if symbol not in {"EURUSD", "GBPUSD", "USDJPY"}:
            raise ValueError("unsupported microstructure symbol")
        separator = "&" if "?" in self.endpoint else "?"
        url = self.endpoint + separator + urlencode({"symbol": symbol})
        payload = self.http_get(url, headers={"Authorization": f"Bearer {self.token}"},
                                timeout=self.timeout_seconds)
        if not isinstance(payload, dict):
            raise ProviderRequestError("broker quote endpoint must return a JSON object")
        try:
            bid = _finite_quote_number(payload.get("bid"), "bid")
            ask = _finite_quote_number(payload.get("ask"), "ask")
            observed = _parse_provider_time(payload.get("timestamp"))
        except ValueError as exc:
            raise ProviderRequestError(str(exc)) from exc
        if ask < bid:
            raise ProviderRequestError("ask must be greater than or equal to bid")
        clock_value = self.clock()
        if not isinstance(clock_value, datetime) or clock_value.tzinfo is None or clock_value.utcoffset() is None:
            raise ValueError("provider clock must return a timezone-aware datetime")
        now = clock_value.astimezone(timezone.utc)
        age = (now-observed).total_seconds()
        if age < -2 or age > self.max_age_seconds:
            raise ProviderRequestError("broker quote is stale or future-dated")
        mid = (bid+ask)/2
        record = {
            "evidence_id": f"quote-{symbol}-{payload.get('sequence') or observed.isoformat()}",
            "evidence_type": "MICROSTRUCTURE",
            "provider_id": self.PROVIDER_ID,
            "provider_version": str(payload.get("provider_version") or "operator-endpoint-v1"),
            "revision_id": str(payload.get("sequence") or observed.isoformat()),
            "observed_at": _utc_iso(observed),
            "retrieved_at": _utc_iso(now),
            "license_status": "UNKNOWN",
            "license_reference": "",
            "event_state": "RELEASED",
            "symbol": symbol,
            "venue": str(payload.get("venue") or "UNKNOWN"),
            "bid": bid, "ask": ask, "mid": mid,
            "spread": ask-bid,
            "spread_bps": (ask-bid)/mid*10000 if mid else 0.0,
            "source": self.PROVIDER_ID,
            "order_flow_imbalance": None,
        }
        imbalance = payload.get("order_flow_imbalance")
        if imbalance is not None:
            if isinstance(imbalance,bool) or not isinstance(imbalance,(int,float)) or not -1<=float(imbalance)<=1:
                raise ProviderRequestError("order_flow_imbalance must be between -1 and 1")
            record["order_flow_imbalance"] = float(imbalance)
        return record


def _finite_quote_number(value, name):
    if isinstance(value,bool) or not isinstance(value,(int,float,str)):
        raise ValueError(f"{name} must be a positive number")
    try:
        number=float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive number") from exc
    if not (number>0 and number<float("inf")):
        raise ValueError(f"{name} must be finite and positive")
    return number


class OfficialReleaseFeedProvider:
    """Read official agency RSS/Atom publication timestamps without inferring release times.

    Feed timestamps are source-reported publication metadata, not cryptographic proof.
    Accepted hosts are limited to official BLS, Federal Reserve, BEA, ECB and ONS domains.
    ONS item families are classified per title; unknown titles are excluded from matching.
    """
    PROVIDER_PREFIX = "OFFICIAL_RELEASE_FEED"
    ALLOWED_HOSTS = ("bls.gov", "federalreserve.gov", "bea.gov", "ecb.europa.eu", "ons.gov.uk")

    DEFAULT_FEEDS = {
        "BLS_CPI": {
            "url": "https://www.bls.gov/feed/cpi.rss",
            "currency": "USD", "event_family": "CPI",
        },
        "BLS_EMPLOYMENT": {
            "url": "https://www.bls.gov/feed/empsit.rss",
            "currency": "USD", "event_family": "EMPLOYMENT",
        },
        "BLS_PPI": {
            "url": "https://www.bls.gov/feed/ppi.rss",
            "currency": "USD", "event_family": "PPI",
        },
        "FED_MONETARY": {
            "url": "https://www.federalreserve.gov/feeds/press_monetary.xml",
            "currency": "USD", "event_family": "FED_MONETARY",
        },
        "BEA_RELEASES": {
            "url": "https://apps.bea.gov/rss/rss.xml",
            "currency": "USD", "event_family": "CLASSIFY_FROM_TITLE",
        },
        "ECB_PRESS": {
            "url": "https://www.ecb.europa.eu/rss/press.html",
            "currency": "EUR", "event_family": "CLASSIFY_FROM_TITLE",
        },
        "ONS_RELEASES": {
            "url": "https://www.ons.gov.uk/releasecalendar?rss&highlight=true&limit=10&page=1&release-type=type-published&sort=date-newest",
            "currency": "GBP", "event_family": "CLASSIFY_FROM_TITLE",
        },
    }

    def __init__(self, feeds: dict | None = None,
                 http_get: Callable | None = None,
                 timeout_seconds: int = 12,
                 clock: Callable = lambda: datetime.now(timezone.utc)):
        self.feeds = feeds if feeds is not None else self.DEFAULT_FEEDS
        self.http_get = http_get or self._default_text_get
        self.timeout_seconds = timeout_seconds
        self.clock = clock
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 1 and 60")
        if not isinstance(self.feeds, dict):
            raise ValueError("feeds must be a mapping")
        for feed_id, config in self.feeds.items():
            if not isinstance(config, dict):
                raise ValueError(f"feed {feed_id} configuration must be an object")
            self._validate_feed_url(config.get("url", ""))
            currency = str(config.get("currency") or "").strip().upper()
            family = str(config.get("event_family") or "").strip().upper()
            if len(currency) != 3 or not currency.isalpha() or not family:
                raise ValueError(f"feed {feed_id} requires currency and event_family")

    @classmethod
    def _validate_feed_url(cls, value: str) -> str:
        parsed = urlparse(str(value or "").strip())
        host = (parsed.hostname or "").lower()
        allowed = any(host == domain or host.endswith("." + domain)
                      for domain in cls.ALLOWED_HOSTS)
        if parsed.scheme != "https" or not allowed or parsed.username or parsed.password:
            raise ValueError("official release feed must use an allowlisted HTTPS agency host")
        return parsed.geturl()

    @staticmethod
    def _default_text_get(url: str, headers: dict | None = None, timeout: int = 12) -> str:
        request = Request(url, headers={
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
            "User-Agent": "IndependentMarketIntelligence/0.1 (+official-release-feed-reader)",
            **(headers or {}),
        })
        try:
            with urlopen(request, timeout=timeout) as response:
                if response.status < 200 or response.status >= 300:
                    raise ProviderRequestError(f"official feed returned HTTP {response.status}")
                raw = response.read(2_000_001)
        except HTTPError as exc:
            raise ProviderRequestError(f"official feed returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ProviderRequestError("official release feed request failed or timed out") from exc
        if len(raw) > 2_000_000:
            raise ProviderRequestError("official release feed exceeded the 2 MB safety limit")
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ProviderRequestError("official release feed is not valid UTF-8") from exc

    @staticmethod
    def _local_name(tag: str) -> str:
        return str(tag).rsplit("}", 1)[-1].split(":")[-1].lower()

    @classmethod
    def _child_text(cls, node, names: set[str]) -> str:
        for child in list(node):
            if cls._local_name(child.tag) in names and child.text:
                return child.text.strip()
        return ""

    @staticmethod
    def _publication_time(value: str) -> datetime:
        from email.utils import parsedate_to_datetime
        raw = str(value or "").strip()
        if not raw:
            raise ValueError("feed item has no publication timestamp")
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed = parsedate_to_datetime(raw)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("feed publication timestamp is invalid") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("feed publication timestamp has no timezone")
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _ons_event_family(title: str) -> str | None:
        normalized = re.sub(r"[^A-Z0-9]+", " ", str(title or "").upper()).strip()
        rules = (
            (r"\b(CONSUMER PRICE INFLATION|CONSUMER PRICES INDEX|CONSUMER PRICE INDEX|CPIH|CPI)\b", "CPI"),
            (r"\b(LABOUR MARKET|LABOR MARKET|EMPLOYMENT|UNEMPLOYMENT|VACANCIES|EARNINGS AND WORKING HOURS|PAY AS YOU EARN)\b", "EMPLOYMENT"),
            (r"\b(GROSS DOMESTIC PRODUCT|GDP)\b", "BEA_RELEASE"),
            (r"\b(PRODUCER PRICE INFLATION|PRODUCER PRICE INDEX|PPI)\b", "PPI"),
            (r"\b(RETAIL SALES)\b", "RETAIL_SALES"),
        )
        for pattern, family in rules:
            if re.search(pattern, normalized):
                return family
        return None

    @classmethod
    def _classified_event_family(cls, feed_id: str, title: str) -> str | None:
        feed = str(feed_id or "").strip().upper()
        normalized = re.sub(r"[^A-Z0-9]+", " ", str(title or "").upper()).strip()
        if feed == "ONS_RELEASES":
            return cls._ons_event_family(title)
        if feed == "BEA_RELEASES":
            # The BEA feed contains many unrelated releases. Only GDP items
            # can be considered for a GDP calendar-event join.
            return "BEA_RELEASE" if re.search(
                r"\\b(GDP|GROSS DOMESTIC PRODUCT)\\b", normalized
            ) else None
        if feed == "ECB_PRESS":
            # Do not label every ECB press item as a monetary-policy event.
            return "ECB_MONETARY" if re.search(
                r"\\b(MONETARY POLICY|INTEREST RATE DECISION|INTEREST RATES|KEY ECB INTEREST RATES)\\b",
                normalized,
            ) else None
        return None

    def status(self) -> dict:
        return {
            "provider_id": self.PROVIDER_PREFIX,
            "configured_feeds": sorted(self.feeds),
            "currency_coverage": sorted({str(config.get("currency", "")).upper() for config in self.feeds.values()}),
            "connection_test": "NOT_PERFORMED",
            "timestamp_semantics": "OFFICIAL_FEED_PUBLISHED_OR_PUBDATE_ONLY",
            "cryptographic_authentication": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
        }

    def fetch_releases(self, start: datetime, end: datetime) -> list[dict]:
        start_utc, end_utc = _aware_range(start, end, 366, "official release")
        results = []
        for feed_id, config in sorted(self.feeds.items()):
            if not isinstance(config, dict):
                raise ValueError(f"feed {feed_id} configuration must be an object")
            feed_url = self._validate_feed_url(config.get("url", ""))
            currency = str(config.get("currency") or "").strip().upper()
            family = str(config.get("event_family") or "").strip().upper()
            if len(currency) != 3 or not currency.isalpha() or not family:
                raise ValueError(f"feed {feed_id} requires currency and event_family")
            provider_id = f"{self.PROVIDER_PREFIX}:{str(feed_id).strip().upper()}"
            try:
                retrieved_at = _utc_iso(self.clock())
            except (TypeError, AttributeError) as exc:
                raise ValueError("official feed clock must return a timezone-aware datetime") from exc
            xml_text = self.http_get(feed_url, timeout=self.timeout_seconds)
            if isinstance(xml_text, bytes):
                try:
                    xml_text = xml_text.decode("utf-8-sig")
                except UnicodeDecodeError as exc:
                    raise ProviderRequestError("official release feed is not valid UTF-8") from exc
            if not isinstance(xml_text, str) or len(xml_text.encode("utf-8")) > 2_000_000:
                raise ProviderRequestError("official release feed response is invalid or too large")
            if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
                raise ProviderRequestError("DTD and entity declarations are forbidden in release feeds")
            try:
                root = ET.fromstring(xml_text)
            except ET.ParseError as exc:
                raise ProviderRequestError("official release feed contains invalid XML") from exc
            items = [node for node in root.iter()
                     if self._local_name(node.tag) in {"item", "entry"}]
            if len(items) > 1000:
                raise ProviderRequestError("official release feed exceeded the 1000-item safety limit")
            for item in items:
                title = self._child_text(item, {"title"})
                link = ""
                for child in list(item):
                    if self._local_name(child.tag) == "link":
                        link = str(child.attrib.get("href") or child.text or "").strip()
                        if link:
                            break
                guid = self._child_text(item, {"guid", "id"})
                published_field = ""
                published_raw = ""
                for child in list(item):
                    name = self._local_name(child.tag)
                    if name in {"pubdate", "published"} and child.text:
                        published_field, published_raw = name, child.text.strip()
                        break
                if not title or not published_raw:
                    continue
                item_family = self._classified_event_family(feed_id, title) if family == "CLASSIFY_FROM_TITLE" else family
                if not item_family:
                    continue
                try:
                    published_at = self._publication_time(published_raw)
                except ValueError:
                    continue
                if published_at < start_utc or published_at > end_utc:
                    continue
                identity = guid or link or f"{title}|{published_at.isoformat()}"
                digest = hashlib.sha256(
                    f"{provider_id}|{identity}".encode("utf-8")
                ).hexdigest()
                safe_link = ""
                if link:
                    try:
                        safe_link = self._validate_feed_url(link)
                    except ValueError:
                        safe_link = ""
                evidence_id = f"official-release-{digest[:32]}"
                results.append({
                    "evidence_id": evidence_id,
                    "event_id": evidence_id,
                    "revision_id": hashlib.sha256(
                        f"{identity}|{published_at.isoformat()}".encode("utf-8")
                    ).hexdigest()[:24],
                    "provider_id": provider_id,
                    "source": provider_id,
                    "evidence_type": "OFFICIAL_AGENCY_RELEASE",
                    "event_name": title,
                    "event_family": item_family,
                    "currency": currency,
                    "country": "US" if currency == "USD" else ("GB" if currency == "GBP" else "UNKNOWN"),
                    "impact": "UNKNOWN",
                    "scheduled_at": None,
                    "actual_published_at": _utc_iso(published_at),
                    "observed_at": retrieved_at,
                    "retrieved_at": retrieved_at,
                    "publication_source_id": provider_id,
                    "publication_evidence_id": evidence_id,
                    "publication_time_provenance": {
                        "provider_id": provider_id,
                        "evidence_id": evidence_id,
                        "source_url": feed_url,
                        "source_field": published_field,
                        "captured_at": retrieved_at,
                        "source_item_url": safe_link or None,
                        "timestamp_semantics": "OFFICIAL_AGENCY_FEED_REPORTED_PUBLICATION_TIME",
                    },
                    "timestamp_semantics": "OFFICIAL_FEED_PUBLICATION_TIMESTAMP",
                    "event_state": "SOURCE_ATTESTED_PUBLICATION",
                    "license_status": "UNKNOWN",
                    "license_reference": "",
                    "source_item_url": safe_link or None,
                })
        return sorted(results, key=lambda row: (
            row["actual_published_at"], row["provider_id"], row["evidence_id"]
        ))
