"""Composite, fail-closed FX holiday and exchange-hours evidence provider.

Public/bank holidays are refreshed from Nager.Date (v3) and UK bank holidays
are cross-checked against the UK Government feed. Early closes and exchange
sessions are calculated from the pinned pandas-market-calendars definitions.
These exchange schedules are liquidity proxies, not a claim that OTC FX trades
only during stock-exchange hours.
"""
from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from importlib.metadata import version
from typing import Any, Callable
from zoneinfo import ZoneInfo

import httpx

from app.research.session_tool_routing import build_session_context

CACHE_TTL = timedelta(hours=6)
REQUEST_TIMEOUT_SECONDS = 5.0
NAGER_BASE = "https://date.nager.at/api/v3"
UK_BANK_HOLIDAYS_URL = "https://www.gov.uk/bank-holidays.json"

EUROZONE_COUNTRIES = (
    "AT", "BE", "BG", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR",
    "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PT", "SI", "SK",
)
CURRENCY_COUNTRIES = {
    "USD": ("US",),
    "GBP": ("GB",),
    "EUR": EUROZONE_COUNTRIES,
    "JPY": ("JP",),
    "AUD": ("AU",),
    "CHF": ("CH",),
}
COUNTRY_TIMEZONES = {
    "AT": "Europe/Vienna", "BE": "Europe/Brussels", "BG": "Europe/Sofia",
    "CY": "Asia/Nicosia", "DE": "Europe/Berlin", "EE": "Europe/Tallinn", "ES": "Europe/Madrid",
    "FI": "Europe/Helsinki", "FR": "Europe/Paris", "GR": "Europe/Athens",
    "HR": "Europe/Zagreb", "IE": "Europe/Dublin", "IT": "Europe/Rome",
    "LT": "Europe/Vilnius", "LU": "Europe/Luxembourg", "LV": "Europe/Riga",
    "MT": "Europe/Malta", "NL": "Europe/Amsterdam", "PT": "Europe/Lisbon",
    "SI": "Europe/Ljubljana", "SK": "Europe/Bratislava",
    "US": ("America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Anchorage", "Pacific/Honolulu"),
    "GB": "Europe/London", "JP": "Asia/Tokyo",
    "AU": ("Australia/Sydney", "Australia/Adelaide", "Australia/Perth", "Australia/Brisbane", "Australia/Darwin", "Australia/Hobart"),
    "CH": "Europe/Zurich",
}
CURRENCY_EXCHANGES = {
    "USD": ("NYSE", "CME_FX"),
    "GBP": ("LSE",),
    "EUR": ("EUREX",),
    "JPY": ("JPX",),
    "AUD": ("ASX",),
    "CHF": ("SIX",),
}
EXCHANGE_SESSIONS = {
    "NYSE": "US", "CME_FX": "US",
    "LSE": "EUROPE", "EUREX": "EUROPE", "SIX": "EUROPE",
    "JPX": "ASIA", "ASX": "ASIA",
}
SESSION_TIMEZONES = {
    "ASIA": "Asia/Tokyo",
    "EUROPE": "Europe/London",
    "US": "America/New_York",
}
SESSION_COUNTRIES = {
    "ASIA": {"JP", "AU"},
    "EUROPE": set(EUROZONE_COUNTRIES) | {"GB", "CH"},
    "US": {"US"},
}
FAMILY_HORIZON_DAYS = {
    "SCALP": 1,
    "SWING": 3,
    "MULTI_DAY": 7,
    "FUTURE_TURNING_POINT": 3,
}
SPREAD_LIMITS = {
    "EURUSD": {"SCALP": 0.00015, "SWING": 0.00025, "MULTI_DAY": 0.00030, "FUTURE_TURNING_POINT": 0.00020},
    "GBPUSD": {"SCALP": 0.00025, "SWING": 0.00035, "MULTI_DAY": 0.00045, "FUTURE_TURNING_POINT": 0.00030},
    "USDJPY": {"SCALP": 0.020, "SWING": 0.030, "MULTI_DAY": 0.040, "FUTURE_TURNING_POINT": 0.025},
    "AUDUSD": {"SCALP": 0.00020, "SWING": 0.00030, "MULTI_DAY": 0.00040, "FUTURE_TURNING_POINT": 0.00025},
    "USDCHF": {"SCALP": 0.00020, "SWING": 0.00030, "MULTI_DAY": 0.00040, "FUTURE_TURNING_POINT": 0.00025},
}

_CACHE: dict[str, tuple[datetime, Any]] = {}
_CACHE_LOCK = threading.RLock()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("calendar provider requires timezone-aware time")
    return value.astimezone(timezone.utc)


def _cached(cache: dict[str, tuple[datetime, Any]], key: str, now: datetime) -> tuple[datetime, Any] | None:
    with _CACHE_LOCK:
        entry = cache.get(key)
    if not entry:
        return None
    fetched_at, payload = entry
    if now - fetched_at > CACHE_TTL or fetched_at > now + timedelta(seconds=60):
        return None
    return fetched_at, payload


def _fetch_json(url: str, http_get: Callable[..., Any]) -> Any:
    response = http_get(
        url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={"Accept": "application/json", "User-Agent": "IMI-Market-Calendar/1.0"},
    )
    response.raise_for_status()
    return response.json()


def _load_nager_country(
    country: str,
    now: datetime,
    http_get: Callable[..., Any],
    cache: dict[str, tuple[datetime, Any]],
) -> tuple[datetime, list[dict[str, Any]]]:
    key = f"NAGER_V3:{country}"
    cached = _cached(cache, key, now)
    if cached:
        return cached[0], cached[1]

    url = f"{NAGER_BASE}/NextPublicHolidays/{country}"
    payload = _fetch_json(url, http_get)
    if not isinstance(payload, list) or not payload:
        raise ValueError(f"Nager.Date returned no upcoming holiday coverage for {country}")

    normalized = []
    for item in payload:
        if not isinstance(item, dict) or str(item.get("countryCode", "")).upper() != country:
            raise ValueError(f"Nager.Date country identity mismatch for {country}")
        event_date = date.fromisoformat(str(item.get("date", "")))
        types = item.get("types")
        if not isinstance(types, list) or not all(isinstance(x, str) for x in types):
            raise ValueError(f"Nager.Date holiday type coverage missing for {country}")
        normalized.append({
            "date": event_date.isoformat(),
            "name": str(item.get("name") or item.get("localName") or "Unnamed holiday"),
            "types": [x for x in types if x in {"Public", "Bank"}],
            "global": bool(item.get("global", False)),
            "counties": item.get("counties") if isinstance(item.get("counties"), list) else [],
            "source": "NAGER_DATE_V3",
        })
    fetched_at = now
    with _CACHE_LOCK:
        cache[key] = (fetched_at, normalized)
    return fetched_at, normalized


def _load_uk_bank_holidays(
    now: datetime,
    http_get: Callable[..., Any],
    cache: dict[str, tuple[datetime, Any]],
) -> tuple[datetime, list[dict[str, Any]]]:
    key = "UK_GOV_BANK_HOLIDAYS"
    cached = _cached(cache, key, now)
    if cached:
        return cached[0], cached[1]
    payload = _fetch_json(UK_BANK_HOLIDAYS_URL, http_get)
    if not isinstance(payload, dict):
        raise ValueError("UK Government bank holiday feed is not an object")
    normalized = []
    for division in ("england-and-wales", "scotland", "northern-ireland"):
        block = payload.get(division)
        events = block.get("events") if isinstance(block, dict) else None
        if not isinstance(events, list) or not events:
            raise ValueError(f"UK Government bank holiday coverage missing: {division}")
        for event in events:
            if not isinstance(event, dict):
                raise ValueError(f"Invalid UK bank holiday record: {division}")
            normalized.append({
                "date": date.fromisoformat(str(event.get("date", ""))).isoformat(),
                "name": str(event.get("title") or "UK bank holiday"),
                "types": ["Bank"],
                "global": False,
                "counties": [division],
                "source": "UK_GOV_BANK_HOLIDAYS",
            })
    fetched_at = now
    with _CACHE_LOCK:
        cache[key] = (fetched_at, normalized)
    return fetched_at, normalized


def _exchange_calendar_flags(
    exchanges: tuple[str, ...],
    start_date: date,
    end_date: date,
    calendar_module: Any = None,
) -> dict[str, Any]:
    if calendar_module is None:
        import pandas_market_calendars as calendar_module

    covered = []
    closed_today = []
    early_close_dates = []
    for exchange in exchanges:
        calendar = calendar_module.get_calendar(exchange)
        schedule = calendar.schedule(
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
        )
        covered.append(exchange)
        scheduled_dates = {stamp.date() for stamp in schedule.index}
        if start_date not in scheduled_dates:
            closed_today.append(exchange)
        early = calendar.early_closes(schedule)
        for stamp in early.index:
            event_day = stamp.date()
            if start_date <= event_day <= end_date:
                early_close_dates.append({"exchange": exchange, "date": event_day.isoformat()})
    return {
        "covered_exchanges": covered,
        "closed_today": closed_today,
        "early_close_dates": sorted(early_close_dates, key=lambda x: (x["date"], x["exchange"])),
    }


def _forex_market_status(now: datetime) -> str:
    new_york = now.astimezone(ZoneInfo("America/New_York"))
    weekday, hour = new_york.weekday(), new_york.hour
    if weekday == 5 or (weekday == 6 and hour < 17) or (weekday == 4 and hour >= 17):
        return "CLOSED"
    return "OPEN"


def _spread_status(symbol: str, family: str, quote: Any) -> str:
    if not isinstance(quote, dict) or quote.get("freshness") != "FRESH":
        return "UNKNOWN"
    age = quote.get("age_seconds", quote.get("quote_age_seconds"))
    if isinstance(age, bool) or not isinstance(age, (int, float)) or not 0 <= float(age) <= 180:
        return "UNKNOWN"
    bid, ask = quote.get("bid"), quote.get("ask")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in (bid, ask)):
        return "UNKNOWN"
    bid, ask = float(bid), float(ask)
    if bid <= 0 or ask < bid:
        return "UNKNOWN"
    limit = SPREAD_LIMITS.get(symbol, {}).get(family)
    if limit is None:
        return "UNKNOWN"
    return "NORMAL" if ask - bid <= limit else "ABNORMAL"


def fetch_market_calendar_evidence(
    symbol: str,
    family: str,
    live_quote: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
    http_get: Callable[..., Any] | None = None,
    exchange_calendar_checker: Callable[[tuple[str, ...], date, date], dict[str, Any]] | None = None,
    cache: dict[str, tuple[datetime, Any]] | None = None,
) -> dict[str, Any] | None:
    """Return fresh pair-specific evidence, or None when any required source fails."""
    pair = str(symbol or "").strip().upper()
    horizon = str(family or "").strip().upper()
    if len(pair) != 6 or not pair.isalpha() or horizon not in FAMILY_HORIZON_DAYS:
        return None
    base, quote = pair[:3], pair[3:]
    if base not in CURRENCY_COUNTRIES or quote not in CURRENCY_COUNTRIES:
        return None

    try:
        current = _utc(now or datetime.now(timezone.utc))
        horizon_end = current + timedelta(days=FAMILY_HORIZON_DAYS[horizon])
        http_get = http_get or httpx.get
        cache = _CACHE if cache is None else cache
        countries = tuple(sorted(set(CURRENCY_COUNTRIES[base]) | set(CURRENCY_COUNTRIES[quote])))
        exchanges = tuple(sorted(set(CURRENCY_EXCHANGES[base]) | set(CURRENCY_EXCHANGES[quote])))

        country_results: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        with ThreadPoolExecutor(max_workers=min(12, len(countries))) as pool:
            futures = {
                pool.submit(_load_nager_country, country, current, http_get, cache): country
                for country in countries
            }
            for future in as_completed(futures):
                country = futures[future]
                country_results[country] = future.result()

        sources = [
            {"id": f"NAGER_DATE_V3:{country}", "url": f"{NAGER_BASE}/NextPublicHolidays/{country}", "trust": "COMMUNITY_AGGREGATOR"}
            for country in countries
        ]
        if "GB" in countries:
            uk_fetched_at, uk_events = _load_uk_bank_holidays(current, http_get, cache)
            country_results["GB"] = (
                min(country_results["GB"][0], uk_fetched_at),
                country_results["GB"][1] + uk_events,
            )
            sources.append({"id": "UK_GOV_BANK_HOLIDAYS", "url": UK_BANK_HOLIDAYS_URL, "trust": "OFFICIAL_GOVERNMENT"})

        if exchange_calendar_checker is None:
            exchange_flags = _exchange_calendar_flags(exchanges, current.date(), horizon_end.date())
        else:
            exchange_flags = exchange_calendar_checker(exchanges, current.date(), horizon_end.date())
        covered_exchanges = exchange_flags.get("covered_exchanges", [])
        if not isinstance(covered_exchanges, list) or not set(exchanges).issubset(set(covered_exchanges)):
            return None

        holiday_hits = []
        current_holiday = False
        upcoming_holiday = False
        for country, (_, events) in country_results.items():
            zones = COUNTRY_TIMEZONES[country]
            zones = (zones,) if isinstance(zones, str) else tuple(zones)
            local_ranges = [
                (
                    current.astimezone(ZoneInfo(zone_name)).date(),
                    horizon_end.astimezone(ZoneInfo(zone_name)).date(),
                )
                for zone_name in zones
            ]
            for event in events:
                if not set(event.get("types", [])).intersection({"Public", "Bank"}):
                    continue
                event_day = date.fromisoformat(event["date"])
                matching_ranges = [
                    (local_start, local_end)
                    for local_start, local_end in local_ranges
                    if local_start <= event_day <= local_end
                ]
                if matching_ranges:
                    holiday_hits.append({
                        "country": country,
                        "date": event_day.isoformat(),
                        "name": event["name"],
                        "types": event["types"],
                        "global": event["global"],
                        "counties": event["counties"],
                        "source": event["source"],
                    })
                    if any(event_day == local_start for local_start, _ in matching_ranges):
                        current_holiday = True
                    elif any(event_day > local_start for local_start, _ in matching_ranges):
                        upcoming_holiday = True

        deduplicated_holidays: dict[tuple[Any, ...], dict[str, Any]] = {}
        for hit in holiday_hits:
            identity = (
                hit["country"], hit["date"], hit["name"],
                tuple(sorted(hit["types"])), hit["source"],
            )
            if identity not in deduplicated_holidays:
                deduplicated_holidays[identity] = dict(hit)
            else:
                merged_counties = set(deduplicated_holidays[identity].get("counties") or [])
                merged_counties.update(hit.get("counties") or [])
                deduplicated_holidays[identity]["counties"] = sorted(merged_counties)
        holiday_hits = list(deduplicated_holidays.values())

        closed_today = exchange_flags.get("closed_today", [])
        early_dates = exchange_flags.get("early_close_dates", [])
        if not isinstance(closed_today, list) or not isinstance(early_dates, list):
            return None
        market_status = _forex_market_status(current)
        if market_status != "OPEN":
            hours_status = "CLOSED"
        elif closed_today:
            hours_status = "CLOSED"
        elif early_dates:
            hours_status = "EARLY_CLOSE"
        else:
            hours_status = "NORMAL"

        holiday_status = (
            "CURRENT_PUBLIC_OR_BANK_HOLIDAY" if current_holiday
            else "UPCOMING_PUBLIC_OR_BANK_HOLIDAY" if upcoming_holiday
            else "NONE"
        )
        spread_status = _spread_status(pair, horizon, live_quote)
        liquidity_status = (
            "REDUCED" if holiday_hits or closed_today or early_dates or spread_status != "NORMAL"
            else "NORMAL"
        )

        session_days: dict[str, dict[str, str]] = {
            "ASIA": {}, "EUROPE": {}, "US": {},
        }
        for hit in holiday_hits:
            country_zones = COUNTRY_TIMEZONES[hit["country"]]
            country_zones = (country_zones,) if isinstance(country_zones, str) else tuple(country_zones)
            is_current_local_date = any(
                hit["date"] == current.astimezone(ZoneInfo(zone_name)).date().isoformat()
                for zone_name in country_zones
            )
            if is_current_local_date:
                for session_id, relevant_countries in SESSION_COUNTRIES.items():
                    if hit["country"] in relevant_countries:
                        session_days[session_id][hit["date"]] = "CLOSED"
        for exchange in closed_today:
            session_id = EXCHANGE_SESSIONS.get(exchange)
            if session_id:
                local_date = current.astimezone(ZoneInfo(SESSION_TIMEZONES[session_id])).date().isoformat()
                session_days[session_id][local_date] = "CLOSED"
        for early in early_dates:
            session_id = EXCHANGE_SESSIONS.get(early.get("exchange"))
            if session_id and early.get("date") == current.astimezone(
                ZoneInfo(SESSION_TIMEZONES[session_id])
            ).date().isoformat():
                # No exact early-close time is inferred; close the session
                # conservatively rather than inventing a trading cutoff.
                session_days[session_id][early["date"]] = "CLOSED"
        retrieved_at = min(entry[0] for entry in country_results.values())
        valid_until = min(entry[0] + CACHE_TTL for entry in country_results.values())
        if "GB" in countries:
            valid_until = min(valid_until, country_results["GB"][0] + CACHE_TTL)
        if valid_until <= current:
            return None

        calendar_pkg_version = version("pandas-market-calendars")
        calendar_version = f"NAGER_DATE_V3+PANDAS_MARKET_CALENDARS_{calendar_pkg_version}"
        session_context = build_session_context(
            current.isoformat(),
            holiday_calendar={"version": calendar_version, "days": session_days},
        )
        source_id_seed = {
            "countries": countries,
            "exchanges": exchanges,
            "calendar_version": calendar_version,
            "retrieved_at": retrieved_at.isoformat(),
        }
        source_id = "IMI-CALENDAR-" + hashlib.sha256(
            json.dumps(source_id_seed, sort_keys=True).encode("utf-8")
        ).hexdigest()[:20].upper()
        return {
            "provider_id": "IMI_COMPOSITE_HOLIDAY_EXCHANGE_CALENDAR",
            "source_id": source_id,
            "source_url": f"{NAGER_BASE}/NextPublicHolidays/{countries[0]}",
            "calendar_version": calendar_version,
            "timezone": "UTC",
            "retrieved_at": retrieved_at.isoformat(),
            "valid_until": valid_until.isoformat(),
            "coverage_status": "COMPLETE",
            "covered_currencies": [base, quote],
            "required_countries": list(countries),
            "covered_countries": sorted(country_results),
            "required_exchange_calendars": list(exchanges),
            "covered_exchange_calendars": sorted(covered_exchanges),
            "source_timezones": {
                country: (
                    [COUNTRY_TIMEZONES[country]]
                    if isinstance(COUNTRY_TIMEZONES[country], str)
                    else list(COUNTRY_TIMEZONES[country])
                )
                for country in countries
            },
            "sources": sources + [{
                "id": f"PANDAS_MARKET_CALENDARS:{calendar_pkg_version}",
                "trust": "VERSIONED_PACKAGE_RULES",
            }],
            "source_refresh_ttl_seconds": int(CACHE_TTL.total_seconds()),
            "source_update_policy": {
                "nager_date": "Retrieved every 6 hours; upstream revision timestamp is not exposed by the v3 response.",
                "uk_government": "Official bank-holiday JSON retrieved every 6 hours.",
                "exchange_calendars": "Versioned package rules; keep the pinned package current through dependency maintenance.",
            },
            "spread_policy": "CONSERVATIVE_INITIAL_LIMITS_NOT_EMPIRICALLY_CALIBRATED",
            "horizon_days": FAMILY_HORIZON_DAYS[horizon],
            "session_context": session_context,
            "pair_status": {
                pair: {
                    "market_status": market_status,
                    "hours_status": hours_status,
                    "holiday_status": holiday_status,
                    "liquidity_status": liquidity_status,
                    "spread_status": spread_status,
                    "holiday_hits": sorted(holiday_hits, key=lambda x: (x["date"], x["country"])),
                    "exchange_closed_today": sorted(closed_today),
                    "exchange_early_closes": sorted(early_dates, key=lambda x: (x["date"], x["exchange"])),
                }
            },
        }
    except Exception as exc:
        # A missing country, unsupported exchange calendar, API error, malformed
        # response, missing dependency or timezone issue is unknown, never OPEN.
        import logging
        logging.getLogger(__name__).warning(
            "market calendar evidence unavailable for %s/%s: %s: %s",
            pair, horizon, type(exc).__name__, exc,
        )
        return None
