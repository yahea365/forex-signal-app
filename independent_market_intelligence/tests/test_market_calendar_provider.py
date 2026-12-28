from datetime import datetime, timedelta, timezone

from app.data.market_calendar_provider import (
    CURRENCY_COUNTRIES,
    CURRENCY_EXCHANGES,
    fetch_market_calendar_evidence,
)


NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


class Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self.payload


def make_fetcher(*, holiday_country=None, holiday_date=None, fail_country=None, fail_uk=False):
    def get(url, **kwargs):
        if "gov.uk" in url:
            if fail_uk:
                return Response({}, status=503)
            events = [
                {"title": "Christmas Day", "date": "2026-12-25"},
                {"title": "Boxing Day substitute", "date": "2026-12-28"},
            ]
            return Response({
                "england-and-wales": {"events": events},
                "scotland": {"events": events},
                "northern-ireland": {"events": events},
            })
        country = url.rsplit("/", 1)[-1]
        if country == fail_country:
            return Response([], status=503)
        event_date = holiday_date or "2027-01-01"
        rows = [{
            "date": event_date,
            "localName": "Test New Year",
            "name": "Test New Year",
            "countryCode": country,
            "types": ["Public", "Bank"],
            "global": True,
            "counties": None,
        }]
        if country == holiday_country:
            rows.append({
                "date": NOW.date().isoformat(),
                "localName": "Test local holiday",
                "name": "Test local holiday",
                "countryCode": country,
                "types": ["Public"],
                "global": True,
                "counties": None,
            })
        return Response(rows)
    return get


def exchange_checker(exchanges, start_date, end_date):
    return {
        "covered_exchanges": list(exchanges),
        "closed_today": [],
        "early_close_dates": [],
    }


def quote():
    return {
        "freshness": "FRESH",
        "age_seconds": 2,
        "bid": 1.0800,
        "ask": 1.0801,
    }


def test_composite_calendar_covers_all_required_countries_and_exchanges():
    result = fetch_market_calendar_evidence(
        "EURUSD", "SCALP", quote(), now=NOW,
        http_get=make_fetcher(), exchange_calendar_checker=exchange_checker, cache={},
    )
    assert result is not None
    assert result["coverage_status"] == "COMPLETE"
    assert set(result["required_countries"]) == set(CURRENCY_COUNTRIES["EUR"]) | {"US"}
    assert set(result["covered_countries"]) == set(result["required_countries"])
    assert set(result["required_exchange_calendars"]) == set(CURRENCY_EXCHANGES["EUR"]) | set(CURRENCY_EXCHANGES["USD"])
    assert set(result["covered_exchange_calendars"]) == set(result["required_exchange_calendars"])
    assert result["pair_status"]["EURUSD"]["market_status"] == "OPEN"
    assert result["pair_status"]["EURUSD"]["holiday_status"] == "NONE"
    assert result["pair_status"]["EURUSD"]["spread_status"] == "NORMAL"
    assert result["session_context"]["holiday_calendar_status"] == "VERIFIED_VERSIONED_CALENDAR"
    assert result["session_context"]["holiday_calendar_version"] == result["calendar_version"]
    assert isinstance(result["session_context"]["active_sessions"], list)


def test_public_or_bank_holiday_in_any_pair_jurisdiction_is_flagged():
    result = fetch_market_calendar_evidence(
        "EURUSD", "SCALP", quote(), now=NOW,
        http_get=make_fetcher(holiday_country="DE"), exchange_calendar_checker=exchange_checker, cache={},
    )
    assert result is not None
    assert result["pair_status"]["EURUSD"]["holiday_status"] == "CURRENT_PUBLIC_OR_BANK_HOLIDAY"
    assert result["pair_status"]["EURUSD"]["liquidity_status"] == "REDUCED"


def test_uk_gov_bank_holiday_feed_is_required_for_gbp_pairs():
    result = fetch_market_calendar_evidence(
        "GBPUSD", "SWING", quote(), now=NOW,
        http_get=make_fetcher(fail_uk=True), exchange_calendar_checker=exchange_checker, cache={},
    )
    assert result is None


def test_missing_country_feed_fails_closed():
    result = fetch_market_calendar_evidence(
        "EURUSD", "SCALP", quote(), now=NOW,
        http_get=make_fetcher(fail_country="DE"), exchange_calendar_checker=exchange_checker, cache={},
    )
    assert result is None


def test_missing_exchange_calendar_fails_closed():
    def incomplete_checker(exchanges, start_date, end_date):
        return {"covered_exchanges": list(exchanges[:-1]), "closed_today": [], "early_close_dates": []}

    result = fetch_market_calendar_evidence(
        "EURUSD", "SCALP", quote(), now=NOW,
        http_get=make_fetcher(), exchange_calendar_checker=incomplete_checker, cache={},
    )
    assert result is None


def test_early_close_in_horizon_reduces_liquidity():
    def early_checker(exchanges, start_date, end_date):
        return {
            "covered_exchanges": list(exchanges),
            "closed_today": [],
            "early_close_dates": [{"exchange": exchanges[0], "date": (start_date + timedelta(days=1)).isoformat()}],
        }

    result = fetch_market_calendar_evidence(
        "EURUSD", "SWING", quote(), now=NOW,
        http_get=make_fetcher(), exchange_calendar_checker=early_checker, cache={},
    )
    assert result is not None
    assert result["pair_status"]["EURUSD"]["hours_status"] == "EARLY_CLOSE"
    assert result["pair_status"]["EURUSD"]["liquidity_status"] == "REDUCED"


def test_stale_country_cache_is_refreshed_not_used():
    cache = {
        f"NAGER_V3:{country}": (NOW - timedelta(hours=8), [])
        for country in set(CURRENCY_COUNTRIES["EUR"]) | {"US"}
    }
    result = fetch_market_calendar_evidence(
        "EURUSD", "SCALP", quote(), now=NOW,
        http_get=make_fetcher(), exchange_calendar_checker=exchange_checker, cache=cache,
    )
    assert result is not None
    assert all(value[0] == NOW for key, value in cache.items() if key.startswith("NAGER_V3:"))


def test_missing_or_stale_quote_blocks_spread_status():
    result = fetch_market_calendar_evidence(
        "EURUSD", "SCALP", {"freshness": "STALE"}, now=NOW,
        http_get=make_fetcher(), exchange_calendar_checker=exchange_checker, cache={},
    )
    assert result is not None
    assert result["pair_status"]["EURUSD"]["spread_status"] == "UNKNOWN"
    assert result["pair_status"]["EURUSD"]["liquidity_status"] == "REDUCED"



def test_pinned_exchange_calendar_package_supports_all_required_market_calendars():
    import pandas_market_calendars as mcal

    for exchange in ("NYSE", "CME_FX", "LSE", "EUREX", "JPX", "ASX", "SIX"):
        calendar = mcal.get_calendar(exchange)
        schedule = calendar.schedule(
            start_date="2026-12-28",
            end_date="2026-12-31",
        )
        early = calendar.early_closes(schedule)
        assert hasattr(schedule, "index")
        assert hasattr(early, "index")


def test_australia_and_swiss_holiday_coverage_is_available_for_currency_pairs():
    for symbol in ("AUDUSD", "USDCHF"):
        result = fetch_market_calendar_evidence(
            symbol, "SCALP",
            {"freshness": "FRESH", "age_seconds": 1, "bid": 1.0, "ask": 1.0001},
            now=NOW,
            http_get=make_fetcher(),
            exchange_calendar_checker=exchange_checker,
            cache={},
        )
        assert result is not None
        assert set(result["covered_currencies"]) == {symbol[:3], symbol[3:]}
        assert result["coverage_status"] == "COMPLETE"


def test_uk_bank_holiday_divisions_are_deduplicated_with_all_regions_preserved():
    result = fetch_market_calendar_evidence(
        "GBPUSD", "SCALP", quote(), now=NOW,
        http_get=make_fetcher(), exchange_calendar_checker=exchange_checker, cache={},
    )
    assert result is not None
    hits = [
        item for item in result["pair_status"]["GBPUSD"]["holiday_hits"]
        if item["source"] == "UK_GOV_BANK_HOLIDAYS" and item["date"] == "2026-12-28"
    ]
    assert len(hits) == 1
    assert set(hits[0]["counties"]) == {
        "england-and-wales", "scotland", "northern-ireland"
    }


def test_provider_supports_each_of_the_four_signal_family_horizons():
    expected = {
        "SCALP": 1,
        "SWING": 3,
        "MULTI_DAY": 7,
        "FUTURE_TURNING_POINT": 3,
    }
    for family, horizon_days in expected.items():
        result = fetch_market_calendar_evidence(
            "EURUSD", family, quote(), now=NOW,
            http_get=make_fetcher(),
            exchange_calendar_checker=exchange_checker,
            cache={},
        )
        assert result is not None
        assert result["horizon_days"] == horizon_days
        assert result["session_context"]["holiday_calendar_status"] == "VERIFIED_VERSIONED_CALENDAR"
