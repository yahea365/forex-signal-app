from datetime import datetime, timezone

import httpx
import pytest

from app.data import biquote_live


def _quote(symbol="EURUSD", **overrides):
    payload = {
        "symbol": symbol, "description": "Euro vs US Dollar",
        "bid": 1.08000, "ask": 1.08010, "mid": 1.08005,
        "timestamp": "2026-12-23T09:00:00Z", "marketState": "open",
        "stale": False, "quoteAgeSeconds": 2, "source": "ScoreCM.com",
    }
    payload.update(overrides)
    return payload


def _client(payload):
    def handler(request):
        symbol = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json=payload(symbol))
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_biquote_fresh_quote_is_visible_but_not_signal_eligible(monkeypatch):
    monkeypatch.setattr(biquote_live, "validate_https_provider_target", lambda *a, **k: None)
    client = _client(lambda symbol: _quote(symbol))
    result = biquote_live.fetch_biquote_live_quotes(
        symbols=("EURUSD",), client=client,
        now=datetime(2026, 12, 23, 9, 0, 10, tzinfo=timezone.utc),
    )
    quote = result["quotes"][0]
    assert result["status"] == "LIVE_QUOTES_AVAILABLE"
    assert quote["freshness"] == "FRESH"
    assert quote["bid"] == 1.08
    assert quote["ask"] == 1.0801
    assert quote["signal_eligible"] is False
    assert result["trading_eligibility"] == "DISABLED"


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"stale": True}, "STALE"),
        ({"marketState": "closed"}, "CLOSED"),
        ({"quoteAgeSeconds": 600}, "STALE"),
    ],
)
def test_biquote_stale_or_closed_quote_never_becomes_fresh(monkeypatch, overrides, expected):
    monkeypatch.setattr(biquote_live, "validate_https_provider_target", lambda *a, **k: None)
    client = _client(lambda symbol: _quote(symbol, **overrides))
    result = biquote_live.fetch_biquote_live_quotes(
        symbols=("EURUSD",), client=client,
        now=datetime(2026, 12, 23, 9, 0, 10, tzinfo=timezone.utc),
    )
    assert result["quotes"][0]["freshness"] == expected
    assert result["quotes"][0]["signal_eligible"] is False


def test_biquote_invalid_bid_ask_is_rejected(monkeypatch):
    monkeypatch.setattr(biquote_live, "validate_https_provider_target", lambda *a, **k: None)
    client = _client(lambda symbol: _quote(symbol, bid=1.081, ask=1.080, mid=1.0805))
    with pytest.raises(biquote_live.BiQuoteUnavailable):
        biquote_live.fetch_biquote_live_quotes(symbols=("EURUSD",), client=client)


def test_biquote_symbol_allowlist_is_enforced():
    with pytest.raises(ValueError):
        biquote_live.fetch_biquote_live_quotes(symbols=("EURUSD", "EURGBP"))


def test_biquote_timestamp_beyond_future_skew_is_rejected(monkeypatch):
    monkeypatch.setattr(biquote_live, "validate_https_provider_target", lambda *a, **k: None)
    now = datetime(2026, 12, 23, 9, 0, 10, tzinfo=timezone.utc)
    future = (now.replace(second=10) + __import__("datetime").timedelta(seconds=121)).isoformat()
    client = _client(lambda symbol: _quote(symbol, timestamp=future))
    with pytest.raises(biquote_live.BiQuoteUnavailable):
        biquote_live.fetch_biquote_live_quotes(
            symbols=("EURUSD",), client=client, now=now,
        )


def test_biquote_small_future_clock_skew_is_explicit_and_bounded(monkeypatch):
    monkeypatch.setattr(biquote_live, "validate_https_provider_target", lambda *a, **k: None)
    now = datetime(2026, 12, 23, 9, 0, 10, tzinfo=timezone.utc)
    future = (now + __import__("datetime").timedelta(seconds=60)).isoformat()
    client = _client(lambda symbol: _quote(symbol, timestamp=future))
    result = biquote_live.fetch_biquote_live_quotes(
        symbols=("EURUSD",), client=client, now=now,
    )
    quote = result["quotes"][0]
    assert quote["freshness"] == "FRESH"
    assert quote["quote_age_seconds"] == 2
    assert quote["clock_skew_seconds"] == 60
