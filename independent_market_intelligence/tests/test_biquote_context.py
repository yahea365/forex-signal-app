from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from app.data.biquote_context import (
    BiQuoteContextContractError,
    fetch_biquote_economic_calendar,
    fetch_biquote_market_news,
)


def _client(payload, status_code: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=payload, request=request)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_calendar_keeps_unpublished_values_null_and_records_provenance():
    payload = [{
        "id": "a:900001",
        "eventId": "a:840",
        "time": "2026-12-29T13:30:00Z",
        "countryCode": "US",
        "currency": "USD",
        "name": "Nonfarm Payrolls",
        "importance": "high",
        "type": "indicator",
        "actual": None,
        "forecast": None,
        "previous": 147000,
        "timeMode": "exact",
        "sourceUrl": "https://www.bls.gov/",
        "source": "biquote",
    }]
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    with _client(payload) as client:
        result = fetch_biquote_economic_calendar(
            limit=10, countries="US,EU", importance="high", client=client, now=now,
        )
    event = result["items"][0]
    assert event["actual"] is None
    assert event["forecast"] is None
    assert event["previous"] == 147000
    assert event["event_id"] == "a:840"
    assert event["timestamp"] == "2026-12-29T13:30:00+00:00"
    assert event["retrieved_at"] == now.isoformat()
    assert result["provider_id"] == "BIQUOTE_PUBLIC_ECONOMIC_CALENDAR"
    assert result["data_status"] == "UPSTREAM_SCHEMA_VALIDATED_NOT_INDEPENDENTLY_AUDITED"


@pytest.mark.parametrize("event_time", ["2026-12-29T13:30:00", "not-a-date"])
def test_calendar_rejects_missing_timezone_or_invalid_event_time(event_time):
    payload = [{
        "id": "a:1", "eventId": "a:2", "time": event_time, "countryCode": "US",
        "currency": "USD", "name": "CPI", "importance": "high", "type": "indicator",
    }]
    with _client(payload) as client, pytest.raises(BiQuoteContextContractError):
        fetch_biquote_economic_calendar(client=client)


def test_news_has_stable_id_and_verified_timestamp():
    published = "2026-12-25T10:00:00Z"
    payload = [{
        "title": "Central bank policy outlook",
        "description": "A market news item.",
        "url": "https://news.example.com/article/1",
        "publisher": "Example Finance",
        "publishedDate": published,
        "language": "en",
        "country": "US",
    }]
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    with _client(payload) as client:
        first = fetch_biquote_market_news(client=client, now=now)
    with _client(payload) as client:
        second = fetch_biquote_market_news(client=client, now=now)
    article = first["items"][0]
    assert article["news_id"] == second["items"][0]["news_id"]
    assert article["published_at"] == "2026-12-25T10:00:00+00:00"
    assert article["retrieved_at"] == now.isoformat()
    assert article["publisher"] == "Example Finance"


def test_news_rejects_non_https_article_urls():
    payload = [{
        "title": "Unsafe link", "url": "http://news.example.com/x",
        "publisher": "Example", "publishedDate": "2026-12-25T10:00:00Z",
    }]
    with _client(payload) as client, pytest.raises(BiQuoteContextContractError):
        fetch_biquote_market_news(client=client)


@pytest.mark.parametrize("importance", ["critical", "urgent", ""])
def test_calendar_importance_input_is_constrained(importance):
    with pytest.raises(ValueError):
        fetch_biquote_economic_calendar(importance=importance)
