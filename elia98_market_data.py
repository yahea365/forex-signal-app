"""Read-only market feed shared with the ELIA QUANT provider family.

Live EURUSD/GBPUSD quotes and DXY/calendar context come from the same
keyless BiQuote endpoints used by ELIA QUANT. Closed FX candles are built
from Dukascopy's public historical tick files (no JForex account required).
No ELIA QUANT endpoint, credential, database, or setting is accessed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
import lzma
import math
import struct
import time
import uuid

import httpx

BIQUOTE = "https://biquote.io/api"
DUKASCOPY = "https://datafeed.dukascopy.com/datafeed"
SYMBOLS = ("EURUSD", "GBPUSD")
FRAMES = {"M5": 300_000, "M15": 900_000, "H1": 3_600_000,
          "H4": 14_400_000, "D1": 86_400_000, "W1": 604_800_000}
TICK_RECORD = struct.Struct(">IIIff")
DAY_MS = 86_400_000
POINT = 100_000


class MarketDataError(RuntimeError):
    """Raised when a market snapshot cannot be safely interpreted."""


def _timestamp(value: Any) -> int | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        stamp = int(value)
        if stamp <= 0:
            return None
        return stamp * 1000 if stamp < 100_000_000_000 else stamp
    if isinstance(value, str):
        raw = value.strip()
        if raw.isdigit():
            return _timestamp(int(raw))
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return None
            return int(parsed.timestamp() * 1000)
        except ValueError:
            return None
    return None


def _valid_ohlc(row: Any, *, duration_ms: int, now_ms: int) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    try:
        stamp = _timestamp(row.get("ts", row.get("timestamp")))
        opened, high, low, close = (float(row[k]) for k in ("open", "high", "low", "close"))
    except (TypeError, ValueError, KeyError, OverflowError):
        return None
    if (stamp <= 0 or stamp + duration_ms > now_ms
            or not all(math.isfinite(x) and x > 0 for x in (opened, high, low, close))
            or not (0 < low <= min(opened, close) <= max(opened, close) <= high)):
        return None
    return {"ts": stamp, "open": opened, "high": high, "low": low,
            "close": close, "complete": True}


class EliaQuantSharedFeed:
    """BiQuote live top-of-book + Dukascopy historical tick data."""

    def __init__(self, client: Any | None = None, *, max_quote_age_ms: int = 10_000,
                 history_days: int = 14, timeout_seconds: float = 8.0):
        self.http = client or httpx.Client(timeout=timeout_seconds, follow_redirects=True)
        self.owns_http = client is None
        self.max_quote_age_ms = max_quote_age_ms
        self.history_days = max(7, min(int(history_days), 45))
        self.timeout_seconds = timeout_seconds
        self.last_report: dict[str, Any] = {}

    def _json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self.http.get(url, params=params, headers={"Accept": "application/json"},
                                 timeout=self.timeout_seconds)
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict):
            raise MarketDataError("Provider response must be a JSON object.")
        return body

    def _quote(self, symbol: str, now_ms: int) -> dict[str, Any]:
        payload = self._json(f"{BIQUOTE}/{symbol}", {"allowStale": "false"})
        stamp = _timestamp(payload.get("timestamp") or payload.get("lastQuoteAt"))
        try:
            bid, ask = float(payload.get("bid")), float(payload.get("ask"))
        except (TypeError, ValueError, OverflowError) as exc:
            raise MarketDataError(f"{symbol} Bid/Ask is invalid.") from exc
        source = str(payload.get("source") or "").strip()
        age = None if stamp is None else now_ms - stamp
        if (stamp is None or age is None or age < -1_000 or age > self.max_quote_age_ms
                or not math.isfinite(bid) or not math.isfinite(ask)
                or bid <= 0 or ask <= bid or payload.get("stale") is True
                or str(payload.get("marketState") or "").lower() != "open" or not source):
            raise MarketDataError(f"{symbol} quote is stale, closed, unattributed, or invalid.")
        pip = 0.01 if symbol.endswith("JPY") else 0.0001
        return {"bid": bid, "ask": ask, "mid": (bid + ask) / 2,
                "spread": ask - bid, "spread_pips": round((ask - bid) / pip, 3),
                "timestamp_ms": stamp, "age_ms": max(0, age),
                "provider": "BiQuote", "source": source, "market_state": "open"}

    @staticmethod
    def _decode_ticks(payload: bytes, day_start_ms: int) -> list[tuple[int, float]]:
        if not payload:
            return []
        raw = lzma.decompress(payload)
        if len(raw) % TICK_RECORD.size:
            raise ValueError("Invalid Dukascopy BI5 tick record length.")
        ticks = []
        for offset in range(0, len(raw), TICK_RECORD.size):
            elapsed_ms, ask, bid, _ask_volume, _bid_volume = TICK_RECORD.unpack_from(raw, offset)
            if ask <= 0 or bid <= 0 or ask < bid:
                continue
            ticks.append((day_start_ms + elapsed_ms, (ask + bid) / (2.0 * POINT)))
        return ticks

    def _history(self, symbol: str, now_ms: int) -> dict[str, list[dict[str, Any]]]:
        end_day = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).date()
        start_day = end_day - timedelta(days=self.history_days)
        buckets: dict[str, dict[int, list[float]]] = {frame: {} for frame in FRAMES}
        downloaded_days = 0
        errors = []
        day = start_day
        while day <= end_day:
            dt = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
            day_start = int(dt.timestamp() * 1000)
            url = f"{DUKASCOPY}/{symbol}/{day.year}/{day.month - 1:02d}/{day.day:02d}_ticks.bi5"
            try:
                response = self.http.get(url, timeout=self.timeout_seconds)
                if response.status_code in (404, 410):
                    day += timedelta(days=1)
                    continue
                response.raise_for_status()
                ticks = self._decode_ticks(response.content, day_start)
                if ticks:
                    downloaded_days += 1
                for stamp, price in ticks:
                    if stamp <= 0 or stamp > now_ms or not math.isfinite(price) or price <= 0:
                        continue
                    utc_day = stamp // DAY_MS * DAY_MS
                    weekday = datetime.fromtimestamp(stamp / 1000, tz=timezone.utc).weekday()
                    for frame, width in FRAMES.items():
                        bucket = (utc_day - weekday * DAY_MS) if frame == "W1" else (stamp // width) * width
                        if bucket + width > now_ms:
                            continue
                        current = buckets[frame].get(bucket)
                        if current is None:
                            buckets[frame][bucket] = [price, price, price, price]
                        else:
                            current[1] = max(current[1], price)
                            current[2] = min(current[2], price)
                            current[3] = price
            except (httpx.HTTPError, lzma.LZMAError, ValueError, struct.error) as exc:
                errors.append(type(exc).__name__)
            day += timedelta(days=1)

        result: dict[str, list[dict[str, Any]]] = {}
        for frame, frame_buckets in buckets.items():
            width = FRAMES[frame]
            rows = [{"ts": stamp, "open": values[0], "high": values[1],
                     "low": values[2], "close": values[3], "complete": True}
                    for stamp, values in sorted(frame_buckets.items())
                    if stamp + width <= now_ms]
            result[frame] = rows[-1200:] if frame == "M5" else rows[-500:]
        self.last_report.setdefault("history", {})[symbol] = {
            "source": "Dukascopy public real-tick midpoint",
            "downloaded_days": downloaded_days,
            "counts": {frame: len(rows) for frame, rows in result.items()},
            "errors": errors[-5:],
        }
        return result

    def _dxy(self, now_ms: int) -> dict[str, Any]:
        history = self._json(f"{BIQUOTE}/DXY/ohlc", {"interval": "1h", "limit": 300})
        raw = history.get("bars") or history.get("candles") or history.get("data") or []
        bars = []
        for row in raw if isinstance(raw, list) else []:
            clean = _valid_ohlc(row, duration_ms=3_600_000, now_ms=now_ms)
            if clean:
                bars.append(clean)
        bars.sort(key=lambda x: x["ts"])
        tick = self._json(f"{BIQUOTE}/DXY", {"allowStale": "false"})
        stamp = _timestamp(tick.get("timestamp"))
        try:
            value = float(tick.get("mid"))
        except (TypeError, ValueError, OverflowError):
            value = 0.0
        source = str(tick.get("source") or "").strip()
        fresh = (stamp is not None and 0 <= now_ms - stamp <= 120_000
                 and value > 0 and math.isfinite(value) and source
                 and tick.get("stale") is not True
                 and str(tick.get("marketState") or "").lower() == "open")
        return {"state": "FRESH" if fresh else "HISTORY_ONLY" if bars else "UNAVAILABLE",
                "value": value if fresh else (bars[-1]["close"] if bars else None),
                "timestamp_ms": stamp if fresh else (bars[-1]["ts"] if bars else None),
                "source": "BiQuote:" + source if fresh else "BiQuote historical H1",
                "history_bars": len(bars), "bars": bars[-300:],
                "history_only": not fresh}

    def _news(self, now_ms: int) -> dict[str, Any]:
        today = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).date()
        start = (today - timedelta(days=1)).isoformat()
        end = (today + timedelta(days=7)).isoformat()
        params = {"countries": "US,EU,GB,DE,FR,IT,ES,IE,NL,BE,AT,PT,GR,FI",
                  "importance": "low", "from": start, "to": end, "limit": 500}
        errors = []
        rows: list[Any] = []
        for url, query in ((f"{BIQUOTE}/calendar", params),
                           (f"{BIQUOTE}/calendar/upcoming", {"countries": params["countries"],
                            "importance": "low", "limit": 500})):
            try:
                response = self.http.get(url, params=query,
                    headers={"Accept": "application/json"}, timeout=self.timeout_seconds)
                response.raise_for_status()
                body = response.json()
                if isinstance(body, list):
                    rows.extend(body)
                else:
                    errors.append("INVALID_RESPONSE")
            except (httpx.HTTPError, ValueError):
                errors.append("REQUEST_FAILED")
        events = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            currency = str(row.get("currency") or "").upper()
            country = str(row.get("countryCode") or row.get("country") or "").upper()
            if currency not in {"USD", "EUR", "GBP"}:
                currency = ("USD" if country == "US" else "GBP" if country == "GB"
                            else "EUR" if country in {"EU", "EMU", "EA", "EZ", "DE", "FR", "IT", "ES",
                                "IE", "NL", "BE", "AT", "PT", "GR", "FI", "LU", "CY", "MT",
                                "SI", "SK", "EE", "LV", "LT"} else "")
            impact = str(row.get("importance") or row.get("impact") or "").lower()
            if currency not in {"USD", "EUR", "GBP"} or impact not in {"high", "medium", "low"}:
                continue
            raw_time = row.get("time") or row.get("date")
            mode = str(row.get("timeMode") or row.get("time_mode") or "unknown").lower()
            events.append({"id": str(row.get("id") or row.get("eventId") or ""),
                "name": str(row.get("name") or row.get("title") or "Economic release")[:180],
                "currency": currency, "impact": impact, "time": raw_time,
                "time_mode": mode, "timestamp_ms": _timestamp(raw_time) if mode == "exact" else None,
                "actual": row.get("actual"), "forecast": row.get("forecast"),
                "previous": row.get("previous"), "source": "BiQuote calendar"})
        unique = {(e["id"] or f'{e["currency"]}:{e["name"]}:{e["time"]}'): e for e in events}
        result_events = list(unique.values())
        result_events.sort(key=lambda e: (e.get("timestamp_ms") or 0, e["name"]))
        complete = bool(result_events) and not errors
        return {"state": "AVAILABLE" if complete else "PARTIAL" if result_events else "UNAVAILABLE",
                "source": "BiQuote Economic Calendar", "events": result_events,
                "coverage_complete": complete, "checked_at_ms": now_ms,
                "errors": errors, "advisory_only": True}

    def fetch_snapshot(self, *, now_ms: int | None = None) -> dict[str, Any]:
        now = int(time.time() * 1000) if now_ms is None else int(now_ms)
        self.last_report = {"quotes": {}, "history": {}}
        quotes: dict[str, Any] = {}
        bars: dict[str, Any] = {}
        for symbol in SYMBOLS:
            try:
                quotes[symbol] = self._quote(symbol, now)
                self.last_report["quotes"][symbol] = {"state": "FRESH",
                    "age_ms": quotes[symbol]["age_ms"], "source": quotes[symbol]["source"]}
            except (MarketDataError, httpx.HTTPError, ValueError, TypeError) as exc:
                self.last_report["quotes"][symbol] = {"state": "UNAVAILABLE",
                    "reason": type(exc).__name__}
            try:
                bars[symbol] = self._history(symbol, now)
            except Exception as exc:
                bars[symbol] = {frame: [] for frame in FRAMES}
                self.last_report["history"][symbol] = {"state": "UNAVAILABLE",
                    "reason": type(exc).__name__}

        try:
            dxy = self._dxy(now)
        except Exception as exc:
            dxy = {"state": "UNAVAILABLE", "value": None, "bars": [],
                   "reason": type(exc).__name__}
        try:
            news = self._news(now)
        except Exception as exc:
            news = {"state": "UNAVAILABLE", "events": [], "coverage_complete": False,
                    "reason": type(exc).__name__, "advisory_only": True}

        readiness = {}
        for symbol in SYMBOLS:
            counts = {frame: len((bars.get(symbol) or {}).get(frame) or []) for frame in FRAMES}
            quote_ready = symbol in quotes
            readiness[symbol] = {"quote_ready": quote_ready, "spread_pips":
                quotes[symbol]["spread_pips"] if quote_ready else None,
                "timeframes": {frame: {"bars": count,
                    "ready": count >= (20 if frame in {"M5", "M15", "H1", "H4"} else 5)}
                    for frame, count in counts.items()}}
        valid = all(readiness[s]["quote_ready"] for s in SYMBOLS)
        return {"state": "READY" if valid else "WAIT",
            "provider": "elia-quant-shared-feed", "provider_sources": {
                "quotes": "BiQuote", "candles": "Dukascopy public tick history",
                "dxy": "BiQuote", "news": "BiQuote Economic Calendar"},
            "snapshot_id": uuid.uuid4().hex, "created_at_ms": now,
            "quotes": quotes, "bars": bars, "dxy": dxy, "news": news,
            "readiness": readiness, "data_valid": valid,
            "execution_enabled": False, "broker_orders_enabled": False,
            "report": self.last_report}

    def close(self) -> None:
        if self.owns_http:
            self.http.close()
