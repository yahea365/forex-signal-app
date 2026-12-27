"""Free/keyless public data adapters for IMI.

GDELT news, Frankfurter reference FX rates, ECB reference rates, Eurostat macro
statistics, and Stooq CSV history. All results are explicitly source-labelled.
Reference rates and daily historical OHLC are not live broker quotes.
Provider availability, terms, and attribution are preserved; never use these
feeds alone to authorize orders or infer executable bid/ask prices.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
import os
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone, date, timedelta
from typing import Any
import httpx

from app.data.egress_policy import validate_https_provider_target


class FreeSourceUnavailable(RuntimeError):
    pass


class FreeSourceContractError(ValueError):
    pass


GDELT_HOST = "api.gdeltproject.org"
FRANKFURTER_HOST = "api.frankfurter.dev"
ECB_HOST = "data-api.ecb.europa.eu"
EUROSTAT_HOST = "ec.europa.eu"
STOOQ_HOST = "stooq.com"
FEDERAL_RESERVE_HOST = "www.federalreserve.gov"
ECB_PRESS_HOST = "www.ecb.europa.eu"
BANK_OF_ENGLAND_HOST = "www.bankofengland.co.uk"


def _xml_local_name(tag: str) -> str:
    return str(tag).rsplit("}", 1)[-1].lower()


def _xml_child_text(element: ET.Element, names: set[str]) -> str:
    for child in list(element):
        if _xml_local_name(child.tag) in names:
            if _xml_local_name(child.tag) == "link" and child.attrib.get("href"):
                return str(child.attrib["href"]).strip()
            return "".join(child.itertext()).strip()
    return ""


def fetch_official_macro_news(max_items: int = 50, *,
                              client: httpx.Client | None = None) -> dict[str, Any]:
    """Collect official central-bank press headlines as research-only context.

    Only headline, source, timestamp and original HTTPS link are retained;
    full article text is never copied. Each feed failure is isolated.
    """
    if not 1 <= max_items <= 150:
        raise ValueError("max_items must be 1..150")
    feeds = (
        ("federal_reserve", FEDERAL_RESERVE_HOST,
         f"https://{FEDERAL_RESERVE_HOST}/feeds/press_all.xml"),
        ("ecb_press", ECB_PRESS_HOST,
         f"https://{ECB_PRESS_HOST}/rss/press.html"),
        ("bank_of_england", BANK_OF_ENGLAND_HOST,
         f"https://{BANK_OF_ENGLAND_HOST}/rss/news"),
    )
    owned = client is None
    http = client or httpx.Client(timeout=12.0, follow_redirects=False)
    items: list[dict[str, Any]] = []
    feed_status: dict[str, dict[str, Any]] = {}
    try:
        for feed_id, host, feed_url in feeds:
            try:
                validate_https_provider_target(
                    f"https://{host}", (host,), label=f"Official macro RSS {feed_id}"
                )
                response = http.get(
                    feed_url,
                    headers={"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"},
                )
                response.raise_for_status()
                if len(response.content) > 2_000_000:
                    raise FreeSourceContractError("official RSS response exceeds 2 MB")
                root = ET.fromstring(response.content)
                entries = [
                    node for node in root.iter()
                    if _xml_local_name(node.tag) in {"item", "entry"}
                ]
                feed_items: list[dict[str, Any]] = []
                for entry in entries:
                    title = _xml_child_text(entry, {"title"})
                    link = _xml_child_text(entry, {"link"})
                    if not title or not link:
                        continue
                    article_url = urljoin(feed_url, link)
                    parsed = urlparse(article_url)
                    if parsed.scheme != "https" or parsed.hostname != host:
                        continue
                    published_at = _xml_child_text(
                        entry, {"pubdate", "published", "updated", "date"}
                    )
                    news_id = "OFFICIAL-" + hashlib.sha256(
                        (article_url + "|" + published_at).encode("utf-8")
                    ).hexdigest()[:24].upper()
                    feed_items.append({
                        "news_id": news_id,
                        "headline": title[:1000],
                        "url": article_url,
                        "source_domain": host,
                        "published_at": published_at[:100],
                        "provider_id": "OFFICIAL_CENTRAL_BANK_RSS",
                        "source_id": feed_id.upper(),
                        "operational_eligibility": "RESEARCH_CONTEXT_ONLY",
                    })
                    if len(feed_items) >= max_items:
                        break
                items.extend(feed_items)
                feed_status[feed_id] = {
                    "status": "AVAILABLE" if feed_items else "AVAILABLE_EMPTY",
                    "count": len(feed_items),
                }
            except Exception as exc:
                feed_status[feed_id] = {
                    "status": "UNAVAILABLE",
                    "error_type": type(exc).__name__,
                    "count": 0,
                }
        available_feeds = sum(
            1 for value in feed_status.values()
            if value.get("status") in {"AVAILABLE", "AVAILABLE_EMPTY"}
        )
        if available_feeds == 0:
            raise FreeSourceUnavailable("all official central-bank RSS feeds are unavailable")
        unique: dict[str, dict[str, Any]] = {}
        for item in items:
            unique.setdefault(item["url"], item)
        final_items = list(unique.values())[:max_items]
        return {
            "provider_id": "OFFICIAL_CENTRAL_BANK_RSS",
            "dataset_id": "CENTRAL_BANK_PRESS_HEADLINES",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "attribution": "Official public press feeds: Federal Reserve, European Central Bank, Bank of England.",
            "license_note": "Headlines and original links only; respect each publisher's terms. Research context only.",
            "content_type": "HEADLINES_AND_ORIGINAL_LINKS_ONLY",
            "operational_eligibility": "RESEARCH_CONTEXT_ONLY",
            "feed_status": feed_status,
            "items": final_items,
            "count": len(final_items),
        }
    finally:
        if owned:
            http.close()


def _http(client: httpx.Client | None):
    return client or httpx.Client(timeout=12.0, follow_redirects=False)


def _json(client: httpx.Client, url: str, host: str, params: dict[str, Any]):
    validate_https_provider_target(f"https://{host}", (host,), label=f"Free public data source {host}")
    try:
        r = client.get(url, params=params, headers={"Accept": "application/json"})
        r.raise_for_status()
        body = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise FreeSourceUnavailable(f"{host} request failed or returned invalid JSON") from exc
    return body


def fetch_gdelt_news(query: str = "forex OR currency OR central bank OR inflation",
                     maxrecords: int = 50, timespan: str = "24h",
                     *, client: httpx.Client | None = None) -> dict[str, Any]:
    """Free no-key GDELT DOC 2.0 article metadata and original URLs."""
    if not query.strip() or len(query) > 600:
        raise ValueError("news query must be 1..600 characters")
    if not 1 <= maxrecords <= 250:
        raise ValueError("maxrecords must be 1..250")
    if timespan not in {"1h", "3h", "6h", "12h", "24h", "48h", "7d", "30d"}:
        raise ValueError("unsupported GDELT timespan")
    http = _http(client)
    url = f"https://{GDELT_HOST}/api/v2/doc/doc"
    body = _json(http, url, GDELT_HOST, {
        "query": query, "mode": "ArtList", "format": "json",
        "maxrecords": maxrecords, "timespan": timespan, "sort": "datedesc",
    })
    if not isinstance(body, dict) or not isinstance(body.get("articles", []), list):
        raise FreeSourceContractError("GDELT response lacks article list")
    items = []
    for row in body.get("articles", []):
        if not isinstance(row, dict) or not row.get("url") or not row.get("title"):
            continue
        article_url = str(row["url"])
        published_at = str(row.get("seendate", ""))
        news_id = "GDELT-" + hashlib.sha256(
            (article_url + "|" + published_at).encode("utf-8")
        ).hexdigest()[:24].upper()
        items.append({
            "news_id": news_id,
            "headline": str(row.get("title", ""))[:1000],
            "url": article_url, "source_domain": str(row.get("domain", ""))[:300],
            "published_at": published_at,
            "language": str(row.get("language", ""))[:20],
            "source_country": str(row.get("sourcecountry", ""))[:20],
            "provider_id": "GDELT_DOC_2",
        })
    return {
        "provider_id": "GDELT_DOC_2", "dataset_id": f"GDELT:DOC:{timespan}",
        "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "attribution": "Data: The GDELT Project — https://www.gdeltproject.org/",
        "license_note": "GDELT states its released datasets are free for commercial use; cite/link GDELT. DOC API courtesy rate limit applies.",
        "items": items, "count": len(items), "content_type": "HEADLINES_AND_LINKS_ONLY",
        "operational_eligibility": "RESEARCH_CONTEXT_ONLY",
    }


def fetch_frankfurter_rates(base: str = "EUR", symbols: str = "USD,GBP,JPY",
                            start: date | None = None, end: date | None = None,
                            *, client: httpx.Client | None = None) -> dict[str, Any]:
    """Free no-key reference FX rates, usually daily/central-bank sourced."""
    base = base.upper().strip()
    symbols = ",".join(x.strip().upper() for x in symbols.split(",") if x.strip())
    if not base.isalpha() or len(base) != 3 or not symbols:
        raise ValueError("base and symbols must be ISO three-letter currency codes")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=14)
    if start > end:
        raise ValueError("start must not be after end")
    http = _http(client)
    url = f"https://{FRANKFURTER_HOST}/v2/rates"
    body = _json(http, url, FRANKFURTER_HOST, {
        "base": base, "quotes": symbols, "from": start.isoformat(), "to": end.isoformat(),
    })
    if not isinstance(body, list):
        raise FreeSourceContractError("Frankfurter response must be a list")
    items = []
    for row in body:
        if not isinstance(row, dict):
            continue
        try:
            dt = date.fromisoformat(str(row["date"]))
            rate = float(row["rate"])
            pair_base, quote = str(row["base"]), str(row["quote"])
        except (KeyError, ValueError, TypeError):
            continue
        if not math.isfinite(rate) or rate <= 0:
            continue
        items.append({"date": dt.isoformat(), "base": pair_base, "quote": quote,
                      "rate": rate, "provider_id": "FRANKFURTER_REFERENCE"})
    return {"provider_id": "FRANKFURTER_REFERENCE", "dataset_id": f"FRANKFURTER:{base}:{symbols}",
            "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "items": items, "count": len(items), "rate_type": "REFERENCE_NOT_EXECUTABLE",
            "operational_eligibility": "RESEARCH_CONTEXT_ONLY"}


def fetch_ecb_reference_rates(base: str = "USD", start: date | None = None,
                              end: date | None = None, *, client: httpx.Client | None = None):
    """ECB daily EUR-based reference rates via free public SDW API."""
    quote = base.upper().strip()
    if len(quote) != 3 or not quote.isalpha() or quote == "EUR":
        raise ValueError("ECB reference quote must be a non-EUR ISO currency code")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=30)
    if start > end:
        raise ValueError("start must not be after end")
    http = _http(client)
    url = f"https://{ECB_HOST}/service/data/EXR/D.{quote}.EUR.SP00.A"
    validate_https_provider_target(f"https://{ECB_HOST}", (ECB_HOST,), label="ECB reference exchange rates")
    try:
        response = http.get(url, params={"startPeriod": start.isoformat(), "endPeriod": end.isoformat(),
                                         "format": "csvdata"})
        response.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(response.text)))
    except (httpx.HTTPError, csv.Error) as exc:
        raise FreeSourceUnavailable("ECB reference rate request failed") from exc
    items = []
    for row in rows:
        try:
            value = float(row.get("OBS_VALUE", ""))
            dt = date.fromisoformat(row.get("TIME_PERIOD", ""))
        except (ValueError, TypeError):
            continue
        if math.isfinite(value) and value > 0:
            items.append({"date": dt.isoformat(), "base": "EUR", "quote": quote,
                          "rate": value, "provider_id": "ECB_EXR"})
    return {"provider_id": "ECB_EXR", "dataset_id": f"ECB:EXR:D.{quote}.EUR.SP00.A",
            "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "items": items, "count": len(items), "rate_type": "DAILY_REFERENCE_NOT_EXECUTABLE",
            "operational_eligibility": "RESEARCH_CONTEXT_ONLY"}


def fetch_stooq_daily_fx(symbol: str = "EURUSD", start: date | None = None,
                          end: date | None = None, *, client: httpx.Client | None = None):
    """Free-to-access Stooq daily CSV FX history; not a streaming or broker quote."""
    symbol = symbol.upper().strip()
    if symbol not in {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"}:
        raise ValueError("pair not in explicit Stooq FX allowlist")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=365)
    if start > end:
        raise ValueError("start must not be after end")
    http = _http(client)
    url = f"https://{STOOQ_HOST}/q/d/l/"
    validate_https_provider_target(f"https://{STOOQ_HOST}", (STOOQ_HOST,), label="Stooq historical FX CSV")
    try:
        response = http.get(url, params={"s": symbol.lower(), "d1": start.strftime("%Y%m%d"),
                                         "d2": end.strftime("%Y%m%d"), "i": "d"})
        response.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(response.text)))
    except (httpx.HTTPError, csv.Error) as exc:
        raise FreeSourceUnavailable("Stooq history request failed") from exc
    if not rows or "Date" not in rows[0]:
        raise FreeSourceContractError("Stooq returned no daily OHLC history")
    candles = []
    last = None
    for row in rows:
        try:
            dt = date.fromisoformat(row["Date"])
            o, h, l, c = [float(row[k]) for k in ("Open", "High", "Low", "Close")]
        except (KeyError, ValueError, TypeError):
            continue
        if not all(math.isfinite(x) and x > 0 for x in (o, h, l, c)):
            continue
        if h < max(o, c, l) or l > min(o, c, h):
            raise FreeSourceContractError("Stooq OHLC high/low bounds invalid")
        if last and dt <= last:
            raise FreeSourceContractError("Stooq dates are not strictly ascending")
        last = dt
        candles.append({"timestamp": datetime.combine(dt, datetime.min.time(), timezone.utc).isoformat(),
                        "open": o, "high": h, "low": l, "close": c})
    return {"provider_id": "STOOQ_FX_HISTORY", "dataset_id": f"STOOQ:{symbol}:D",
            "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol, "interval": "1day", "candles": candles, "count": len(candles),
            "data_type": "HISTORICAL_DAILY_OHLC_NOT_LIVE_TICK",
            "terms_note": "Free public CSV access; verify Stooq terms before storing, redistributing or commercial use. Source warns of possible errors and access continuity limits.",
            "operational_eligibility": "RESEARCH_ONLY_PENDING_TERMS_AND_DATA_QUALITY_REVIEW"}



def fetch_stooq_daily_index(symbol: str = "DXY", start: date | None = None,
                            end: date | None = None, *, client: httpx.Client | None = None):
    """Fetch a real daily index OHLC series from Stooq; no synthetic proxy/fallback."""
    symbol = symbol.upper().strip()
    if symbol not in {"DXY", "DX.F", "DX"}:
        raise ValueError("index not in explicit allowlist (DXY, DX.F, DX)")
    end = end or datetime.now(timezone.utc).date()
    start = start or end - timedelta(days=365)
    if start > end:
        raise ValueError("start must not be after end")
    http = _http(client)
    url = f"https://{STOOQ_HOST}/q/d/l/"
    validate_https_provider_target(f"https://{STOOQ_HOST}", (STOOQ_HOST,), label="Stooq historical index CSV")
    # Stooq ticker aliases differ by venue; query only the requested explicit alias.
    stooq_symbol = {"DXY": "dxy", "DX.F": "dx.f", "DX": "dx"}[symbol]
    try:
        response = http.get(url, params={"s": stooq_symbol, "d1": start.strftime("%Y%m%d"),
                                         "d2": end.strftime("%Y%m%d"), "i": "d"})
        response.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(response.text)))
    except (httpx.HTTPError, csv.Error) as exc:
        raise FreeSourceUnavailable("Stooq DXY/index history request failed") from exc
    if not rows or "Date" not in rows[0]:
        raise FreeSourceContractError("Stooq returned no daily OHLC index history")
    candles = []
    last = None
    for row in rows:
        try:
            dt = date.fromisoformat(row["Date"])
            o, h, l, c = [float(row[k]) for k in ("Open", "High", "Low", "Close")]
        except (KeyError, ValueError, TypeError):
            continue
        if not all(math.isfinite(x) and x > 0 for x in (o, h, l, c)):
            continue
        if h < max(o, c, l) or l > min(o, c, h):
            raise FreeSourceContractError("Index OHLC high/low bounds invalid")
        if last and dt <= last:
            raise FreeSourceContractError("Index dates are not strictly ascending")
        last = dt
        candles.append({"timestamp": datetime.combine(dt, datetime.min.time(), timezone.utc).isoformat(),
                        "open": o, "high": h, "low": l, "close": c})
    if not candles:
        raise FreeSourceUnavailable("Stooq did not return valid DXY/index candles; no proxy series used")
    return {"provider_id": "STOOQ_INDEX_HISTORY", "dataset_id": f"STOOQ:INDEX:{stooq_symbol}:D",
            "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "symbol": "DXY", "interval": "1day", "candles": candles, "count": len(candles),
            "data_type": "HISTORICAL_DAILY_INDEX_OHLC_NOT_LIVE_TICK",
            "terms_note": "Research/testing only. Verify provider access and data redistribution terms before public or commercial display.",
            "operational_eligibility": "RESEARCH_ONLY_PENDING_TERMS_AND_DATA_QUALITY_REVIEW"}

def fetch_eurostat_dataset(dataset_id: str, *, filters: dict[str, str] | None = None,
                           lang: str = "en", client: httpx.Client | None = None):
    """Free no-key Eurostat statistics API; returns compact JSON-stat indexed observations."""
    if not dataset_id or len(dataset_id) > 100 or not all(ch.isalnum() or ch in "_-" for ch in dataset_id):
        raise ValueError("invalid Eurostat dataset id")
    if lang not in {"en", "de", "fr"}:
        raise ValueError("Eurostat language must be en, de or fr")
    filters = filters or {}
    if len(filters) > 12 or any(not k.isalnum() or not v or len(v) > 100 for k, v in filters.items()):
        raise ValueError("Eurostat filters must be short dimension/value pairs")
    http = _http(client)
    url = f"https://{EUROSTAT_HOST}/api/dissemination/statistics/1.0/data/{dataset_id}"
    params = {"lang": lang, **filters}
    body = _json(http, url, EUROSTAT_HOST, params)
    if not isinstance(body, dict) or not isinstance(body.get("value"), list):
        raise FreeSourceContractError("Eurostat JSON-stat response lacks value array")
    dims = body.get("id")
    sizes = body.get("size")
    dimensions = body.get("dimension")
    if not isinstance(dims, list) or not isinstance(sizes, list) or not isinstance(dimensions, dict):
        raise FreeSourceContractError("Eurostat JSON-stat dimension contract invalid")
    values = body["value"]
    items = []
    for i, raw in enumerate(values):
        if raw is None:
            continue
        try:
            val = float(raw)
        except (ValueError, TypeError):
            continue
        if not math.isfinite(val):
            continue
        items.append({"flat_index": i, "value": val})
    return {"provider_id": "EUROSTAT_API", "dataset_id": f"EUROSTAT:{dataset_id}",
            "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "dimensions": dims, "dimension_sizes": sizes, "dimension_metadata": dimensions,
            "observations": items, "count": len(items),
            "update_note": "Eurostat datasets generally refresh twice daily; each dataset frequency varies.",
            "operational_eligibility": "MACRO_RESEARCH_CONTEXT_ONLY"}


def fetch_stooq_snapshot(symbol: str, timeframe: str, *,
                         env: dict[str, str] | None = None,
                         client: httpx.Client | None = None) -> dict[str, Any]:
    """Build IMI's provider snapshot contract from Stooq daily history only, with operator source attestation."""
    env = os.environ if env is None else env
    approved = {x.strip() for x in env.get("IMI_APPROVED_DATA_SOURCES", "").split(",") if x.strip()}
    if "STOOQ_FX_HISTORY" not in approved:
        raise FreeSourceUnavailable("STOOQ_FX_HISTORY is not in IMI_APPROVED_DATA_SOURCES")
    license_ref = env.get("IMI_PROVIDER_LICENSE_REF", "").strip()
    dataset_id = env.get("IMI_PROVIDER_DATASET_ID", "").strip()
    if not license_ref or not dataset_id:
        raise FreeSourceUnavailable("operator source terms/license reference and dataset ID are required")
    tf = timeframe.strip().upper()
    if tf != "D1":
        raise ValueError("Stooq adapter supplies daily candles only; intraday timeframes are unsupported")
    raw = fetch_stooq_daily_fx(symbol, client=client)
    candles = raw["candles"]
    if not candles:
        raise FreeSourceUnavailable("Stooq returned no candles for requested range")
    latest = candles[-1]["timestamp"]
    import hashlib
    snapshot_id = hashlib.sha256(
        f"STOOQ_FX_HISTORY|{dataset_id}|{symbol.upper()}|D1|{latest}".encode()
    ).hexdigest()
    return {
        "snapshot_id": snapshot_id, "symbol": symbol.upper(), "timeframe": "D1",
        "provider_id": "STOOQ_FX_HISTORY", "dataset_id": dataset_id,
        "license_reference": license_ref, "source_timestamp": latest, "candles": candles,
    }


def fetch_free_context_bundle(*, env: dict[str, str] | None = None,
                              client: httpx.Client | None = None) -> dict[str, Any]:
    """Collect free headline/reference-rate context once; isolate provider failures."""
    env = os.environ if env is None else env
    owned = client is None
    http = client or httpx.Client(timeout=8.0, follow_redirects=False)
    sources: dict[str, Any] = {}

    def capture(name: str, fn, **kwargs):
        try:
            result = fn(client=http, **kwargs)
            sources[name] = {"status": "AVAILABLE", "count": result.get("count", 0), "data": result}
        except Exception as exc:
            # Store only exception type/status, never credentials, request URLs, or provider body.
            sources[name] = {"status": "UNAVAILABLE", "error_type": type(exc).__name__}

    try:
        capture("gdelt_news", fetch_gdelt_news,
                query=env.get("IMI_FREE_NEWS_QUERY", "forex OR currency OR central bank OR inflation"),
                maxrecords=int(env.get("IMI_FREE_NEWS_MAXRECORDS", "50")),
                timespan=env.get("IMI_FREE_NEWS_TIMESPAN", "24h"))
        capture("official_macro_rss", fetch_official_macro_news,
                max_items=int(env.get("IMI_OFFICIAL_RSS_MAX_ITEMS", "50")))
        capture("frankfurter_fx_reference", fetch_frankfurter_rates,
                base=env.get("IMI_FREE_FX_BASE", "EUR"),
                symbols=env.get("IMI_FREE_FX_QUOTES", "USD,GBP,JPY"))
        capture("ecb_fx_reference", fetch_ecb_reference_rates,
                base=env.get("IMI_FREE_ECB_QUOTE", "USD"))
        dataset_id = env.get("IMI_FREE_EUROSTAT_DATASET", "").strip()
        if dataset_id:
            raw_filters = env.get("IMI_FREE_EUROSTAT_FILTERS", "").strip()
            filters = {}
            if raw_filters:
                for part in raw_filters.split(","):
                    if "=" not in part:
                        sources["eurostat_macro"] = {"status": "CONFIGURATION_ERROR", "error_type": "ValueError"}
                        return {
                            "bundle_id": "IMI_FREE_PUBLIC_CONTEXT_V1",
                            "retrieved_at": datetime.now(timezone.utc).isoformat(),
                            "sources": sources, "decision_authority": "CONTEXT_ONLY_NO_SIGNAL_VOTE_NO_ORDER",
                        }
                    key, value = part.split("=", 1)
                    filters[key.strip()] = value.strip()
            capture("eurostat_macro", fetch_eurostat_dataset, dataset_id=dataset_id, filters=filters)
        available = sum(1 for item in sources.values() if item.get("status") == "AVAILABLE")
        return {
            "bundle_id": "IMI_FREE_PUBLIC_CONTEXT_V1",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "sources": sources, "available_source_count": available,
            "decision_authority": "CONTEXT_ONLY_NO_SIGNAL_VOTE_NO_ORDER",
        }
    finally:
        if owned:
            http.close()


YAHOO_HOST = "query1.finance.yahoo.com"
YAHOO_FX_SYMBOLS = {
    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
    "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X", "USDCHF": "USDCHF=X",
    "NZDUSD": "NZDUSD=X",
}


def fetch_yahoo_daily_history(symbol: str = "EURUSD", timeframe: str = "D1", *, client: httpx.Client | None = None):
    """Fetch actual Yahoo Finance intraday/daily OHLC for approved FX pairs or ICE DXY ticker.

    Yahoo's chart endpoint is an unofficial public research interface; this result
    is explicitly non-executable and must not be redistributed/commercialized
    without independently verified data rights.
    """
    symbol = symbol.upper().strip()
    ticker = YAHOO_FX_SYMBOLS.get(symbol) if symbol in YAHOO_FX_SYMBOLS else ("DX-Y.NYB" if symbol == "DXY" else None)
    if not ticker:
        raise ValueError("symbol not in explicit Yahoo FX/DXY allowlist")
    timeframe = timeframe.upper().strip()
    intervals = {"M5": ("5d", "5m"), "M15": ("60d", "15m"), "H1": ("730d", "1h"), "D1": ("1y", "1d")}
    if timeframe not in intervals:
        raise ValueError("timeframe must be one of M5, M15, H1, D1")
    history_range, interval = intervals[timeframe]
    http = _http(client)
    origin = f"https://{YAHOO_HOST}"
    validate_https_provider_target(origin, (YAHOO_HOST,), label="Yahoo Finance public research history")
    url = f"{origin}/v8/finance/chart/{ticker}"
    try:
        response = http.get(url, params={"range": history_range, "interval": interval, "events": "history"},
                            headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 IMI research client"})
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise FreeSourceUnavailable("Yahoo Finance history request failed") from exc
    chart = body.get("chart") if isinstance(body, dict) else None
    results = chart.get("result") if isinstance(chart, dict) else None
    if not isinstance(chart, dict) or chart.get("error") or not isinstance(results, list) or not results:
        raise FreeSourceUnavailable("Yahoo Finance returned no chart series for requested ticker")
    result = results[0]
    timestamps = result.get("timestamp") or []
    quote = (((result.get("indicators") or {}).get("quote") or [{}])[0])
    candles = []
    invalid_ohlc_rows = 0
    last = None
    for i, stamp in enumerate(timestamps):
        try:
            dt = datetime.fromtimestamp(int(stamp), timezone.utc)
            values = [quote[k][i] for k in ("open", "high", "low", "close")]
            o, h, l, c = [float(v) for v in values]
        except (IndexError, KeyError, TypeError, ValueError, OverflowError):
            continue
        if not all(math.isfinite(x) and x > 0 for x in (o, h, l, c)):
            continue
        if h < max(o, c, l) or l > min(o, c, h):
            invalid_ohlc_rows += 1
            continue
        if last and dt <= last:
            raise FreeSourceContractError("Yahoo chart timestamps are not strictly ascending")
        last = dt
        candles.append({"timestamp": dt.isoformat(), "open": o, "high": h, "low": l, "close": c})
    if not candles:
        raise FreeSourceUnavailable("Yahoo Finance did not return valid OHLC candles")
    allowed_invalid = max(2, int(len(timestamps) * 0.02))
    if invalid_ohlc_rows > allowed_invalid:
        raise FreeSourceContractError(f"Yahoo OHLC bounds invalid in {invalid_ohlc_rows}/{len(timestamps)} rows; exceeds 2% quality threshold")
    return {"provider_id": "YAHOO_FINANCE_CHART_PUBLIC_RESEARCH", "dataset_id": f"YAHOO:{ticker}:{interval}:{history_range}",
            "source_url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol, "ticker": ticker, "interval": timeframe, "candles": candles,
            "count": len(candles), "invalid_ohlc_rows_excluded": invalid_ohlc_rows,
            "data_quality_status": "VALIDATED_WITH_EXCLUSIONS" if invalid_ohlc_rows else "VALIDATED",
            "data_type": "HISTORICAL_OHLC_NOT_LIVE_TICK",
            "terms_note": "Yahoo Finance public chart endpoint is unofficial and personal/research-use only; no redistribution or commercial display rights are asserted.",
            "operational_eligibility": "RESEARCH_ONLY_NO_EXECUTION_OR_REDISTRIBUTION"}
