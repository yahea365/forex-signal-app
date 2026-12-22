from datetime import date
import httpx
import pytest

from app.data.vendor_adapters import (
    VendorNotConfigured, VendorContractError, fetch_twelvedata_fx_candles,
    fetch_finnhub_forex_news, fetch_finnhub_economic_calendar, fetch_fred_observations,
)


def client_for(payload, *, status=200):
    def handler(request):
        return httpx.Response(status, json=payload, request=request)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_twelvedata_normalizes_ascending_candles_and_marks_license_pending():
    c = client_for({"meta":{"symbol":"EUR/USD","exchange":"FX"},
                    "values":[
                        {"datetime":"2026-01-02 00:05:00","open":"1.2","high":"1.3","low":"1.1","close":"1.25"},
                        {"datetime":"2026-01-02 00:00:00","open":"1.1","high":"1.2","low":"1.0","close":"1.15"},
                    ]})
    result = fetch_twelvedata_fx_candles(env={"IMI_TWELVEDATA_API_KEY":"test"}, client=c)
    assert result["provider_id"] == "TWELVE_DATA_FX"
    assert result["candles"][0]["timestamp"] < result["candles"][1]["timestamp"]
    assert result["operational_eligibility"].startswith("BLOCKED")
    c.close()


def test_twelvedata_rejects_bad_ohlc():
    c = client_for({"meta":{"symbol":"EUR/USD"},
                    "values":[{"datetime":"2026-01-02 00:00:00","open":"1.1","high":"1.0","low":"1.0","close":"1.1"}]})
    with pytest.raises(VendorContractError):
        fetch_twelvedata_fx_candles(env={"IMI_TWELVEDATA_API_KEY":"test"}, client=c)
    c.close()


def test_missing_vendor_key_fails_closed():
    with pytest.raises(VendorNotConfigured):
        fetch_finnhub_forex_news(env={})


def test_finnhub_news_keeps_timestamp_and_source_url():
    c = client_for([{"headline":"CPI update","summary":"Summary","source":"wire",
                     "url":"https://news.example/item","datetime":1767312000}])
    result = fetch_finnhub_forex_news(start=date(2026,1,1), end=date(2026,1,2),
                                      env={"IMI_FINNHUB_API_KEY":"test"}, client=c)
    assert result["count"] == 1
    assert result["items"][0]["published_at"].endswith("+00:00")
    assert result["items"][0]["url"] == "https://news.example/item"
    c.close()


def test_finnhub_calendar_does_not_claim_verified_signal_authority():
    c = client_for({"economicCalendar":[{"event":"CPI","country":"US","impact":"high","time":"2026-01-02T13:30:00Z"}]})
    result = fetch_finnhub_economic_calendar(start=date(2026,1,1), end=date(2026,1,2),
                                             env={"IMI_FINNHUB_API_KEY":"test"}, client=c)
    assert result["count"] == 1
    assert "RESEARCH_CONTEXT_ONLY" in result["operational_eligibility"]
    c.close()


def test_fred_filters_vendor_missing_observations():
    c = client_for({"observations":[{"date":"2026-01-01","value":"3.5"},
                                    {"date":"2026-01-02","value":"."},
                                    {"date":"2026-01-03","value":"-999999"}]})
    result = fetch_fred_observations("FEDFUNDS", env={"IMI_FRED_API_KEY":"test"}, client=c)
    assert result["count"] == 1 and result["items"][0]["value"] == 3.5
    assert result["instrument_type"] == "MACROECONOMIC_CONTEXT_ONLY"
    c.close()


def test_twelvedata_snapshot_requires_allowlist_and_operator_license():
    from app.data.vendor_adapters import fetch_twelvedata_snapshot
    with pytest.raises(VendorNotConfigured):
        fetch_twelvedata_snapshot("EURUSD", "M5", env={"IMI_TWELVEDATA_API_KEY":"test"})
