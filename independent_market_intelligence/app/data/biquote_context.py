"""BiQuote financial-news and economic-calendar adapters with strict source contracts.

These are informational/research feeds. Events and headlines are not trading signals,
and an unavailable feed never falls back to invented or stale content.
"""
from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.data.egress_policy import validate_https_provider_target

BIQUOTE_HOST = "biquote.io"
BIQUOTE_BASE = f"https://{BIQUOTE_HOST}"


class BiQuoteContextUnavailable(RuntimeError):
    """The upstream public context service could not provide a valid response."""


class BiQuoteContextContractError(ValueError):
    """The upstream payload failed validation."""


def _utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise BiQuoteContextContractError(f"{label} is missing")
    try:
        stamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise BiQuoteContextContractError(f"{label} is not valid ISO-8601") from exc
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise BiQuoteContextContractError(f"{label} must include a timezone")
    return stamp.astimezone(timezone.utc)


def _request_json(path: str, params: dict[str, Any], client: httpx.Client | None):
    validate_https_provider_target(BIQUOTE_BASE, (BIQUOTE_HOST,), label="BiQuote market context")
    owned = client is None
    http = client or httpx.Client(timeout=15.0, follow_redirects=False)
    try:
        try:
            response = http.get(
                f"{BIQUOTE_BASE}{path}",
                params=params,
                headers={"Accept": "application/json", "Cache-Control": "no-cache"},
            )
            if response.status_code == 429:
                retry = response.headers.get("Retry-After", "unknown")
                raise BiQuoteContextUnavailable(f"BiQuote rate limit; Retry-After={retry}")
            response.raise_for_status()
            return response.json()
        except BiQuoteContextUnavailable:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise BiQuoteContextUnavailable("BiQuote market-context request failed or returned invalid JSON") from exc
    finally:
        if owned:
            http.close()


def fetch_biquote_economic_calendar(
    *,
    limit: int = 100,
    countries: str | None = "US,DE,FR,IT,ES,NL,GB,JP,CA,AU,CH",
    importance: str | None = "medium",
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Fetch upcoming macro releases; null actual/forecast values remain null."""
    if isinstance(limit, bool) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    if importance is None:
        selected_importance = None
    else:
        selected_importance = str(importance).strip().lower()
        if selected_importance not in {"low", "medium", "high"}:
            raise ValueError("importance must be low, medium, high or omitted")
    selected_countries = None
    if countries:
        values = [part.strip().upper() for part in countries.split(",") if part.strip()]
        if not values or len(values) > 54 or any(len(x) != 2 or not x.isalpha() for x in values):
            raise ValueError("countries must be comma-separated ISO alpha-2 codes")
        selected_countries = ",".join(dict.fromkeys(values))

    params: dict[str, Any] = {"limit": limit}
    if selected_countries:
        params["countries"] = selected_countries
    if selected_importance:
        params["importance"] = selected_importance
    payload = _request_json("/api/calendar/upcoming", params, client)
    if not isinstance(payload, list):
        raise BiQuoteContextContractError("BiQuote calendar response must be an array")

    retrieved = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    items = []
    for raw in payload:
        if not isinstance(raw, dict):
            raise BiQuoteContextContractError("BiQuote calendar row must be an object")
        required = ("id", "eventId", "time", "countryCode", "currency", "name", "importance", "type")
        if any(not isinstance(raw.get(key), str) or not raw[key].strip() for key in required):
            raise BiQuoteContextContractError("BiQuote calendar row is missing required identity fields")
        event_time = _utc(raw["time"], "calendar event time")
        if raw["importance"].lower() not in {"low", "medium", "high"}:
            raise BiQuoteContextContractError("BiQuote calendar importance is invalid")
        if raw["type"].lower() not in {"event", "indicator", "holiday"}:
            raise BiQuoteContextContractError("BiQuote calendar type is invalid")
        time_mode = str(raw.get("timeMode") or "tentative").lower()
        if time_mode not in {"exact", "date", "notime", "tentative"}:
            time_mode = "tentative"
        items.append({
            **raw,
            "event_row_id": raw["id"],
            "event_id": raw["eventId"],
            "timestamp": event_time.isoformat(),
            "time_mode": time_mode,
            "provider_id": "BIQUOTE_PUBLIC_ECONOMIC_CALENDAR",
            "source_url": str(raw.get("sourceUrl") or ""),
            "retrieved_at": retrieved.isoformat(),
        })

    items.sort(key=lambda item: item["timestamp"])
    return {
        "provider_id": "BIQUOTE_PUBLIC_ECONOMIC_CALENDAR",
        "provider_url": f"{BIQUOTE_BASE}/docs/",
        "dataset_id": "BIQUOTE:CALENDAR:UPCOMING",
        "retrieved_at": retrieved.isoformat(),
        "count": len(items),
        "items": items,
        "coverage_note": "Provider aggregates multiple upstream calendars; completeness and revisions are not independently certified.",
        "data_status": "UPSTREAM_SCHEMA_VALIDATED_NOT_INDEPENDENTLY_AUDITED",
    }


def fetch_biquote_market_news(
    *,
    symbol: str | None = None,
    language: str = "en",
    country: str = "US",
    max_results: int = 30,
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Fetch financial headlines and preserve publisher, URL and published time."""
    if isinstance(max_results, bool) or not 1 <= max_results <= 50:
        raise ValueError("max_results must be between 1 and 50")
    selected_language = language.strip().lower()
    selected_country = country.strip().upper()
    if not selected_language or len(selected_language) not in {2, 3} or not selected_language.isalpha():
        raise ValueError("language must be a 2-3 letter language code")
    if len(selected_country) != 2 or not selected_country.isalpha():
        raise ValueError("country must be an ISO alpha-2 code")
    selected_symbol = (symbol or "").strip().upper() or None
    if selected_symbol and (len(selected_symbol) > 16 or not selected_symbol.replace(".", "").isalnum()):
        raise ValueError("symbol contains unsupported characters")

    params: dict[str, Any] = {
        "language": selected_language,
        "country": selected_country,
        "maxResults": max_results,
    }
    if selected_symbol:
        params["symbol"] = selected_symbol
    payload = _request_json("/api/news/market", params, client)
    if not isinstance(payload, list):
        raise BiQuoteContextContractError("BiQuote market-news response must be an array")

    retrieved = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    items = []
    for raw in payload:
        if not isinstance(raw, dict):
            raise BiQuoteContextContractError("BiQuote news row must be an object")
        title = raw.get("title")
        publisher = raw.get("publisher")
        url = raw.get("url")
        if not all(isinstance(value, str) and value.strip() for value in (title, publisher, url)):
            raise BiQuoteContextContractError("BiQuote news row is missing title, publisher or URL")
        parsed_url = urlsplit(url)
        if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username or parsed_url.password:
            raise BiQuoteContextContractError("BiQuote news URL must be a valid HTTPS link")
        published = _utc(raw.get("publishedDate"), "news publishedDate")
        identity = hashlib.sha256(
            (url.strip() + "|" + publisher.strip() + "|" + published.isoformat()).encode("utf-8")
        ).hexdigest()
        items.append({
            "news_id": f"BIQUOTE-NEWS-{identity[:24]}",
            "title": title.strip()[:500],
            "description": str(raw.get("description") or "")[:3000],
            "url": url.strip(),
            "publisher": publisher.strip()[:160],
            "published_at": published.isoformat(),
            "language": str(raw.get("language") or selected_language),
            "country": str(raw.get("country") or selected_country),
            "category": raw.get("category"),
            "image_url": raw.get("imageUrl"),
            "provider_id": "BIQUOTE_PUBLIC_MARKET_NEWS",
            "retrieved_at": retrieved.isoformat(),
        })
    items.sort(key=lambda item: item["published_at"], reverse=True)
    return {
        "provider_id": "BIQUOTE_PUBLIC_MARKET_NEWS",
        "provider_url": f"{BIQUOTE_BASE}/docs/",
        "retrieved_at": retrieved.isoformat(),
        "count": len(items),
        "items": items,
        "data_status": "UPSTREAM_SCHEMA_VALIDATED_NOT_INDEPENDENTLY_AUDITED",
    }
