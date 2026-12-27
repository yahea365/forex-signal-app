import httpx
import pytest
from app.data.free_public_adapters import (
    fetch_gdelt_news, fetch_frankfurter_rates, fetch_ecb_reference_rates,
    fetch_stooq_daily_fx, fetch_yahoo_daily_history, fetch_eurostat_dataset, fetch_free_context_bundle,
    fetch_official_macro_news, FreeSourceContractError,
)


def make_client(payload, headers=None):
    def handler(request):
        if isinstance(payload, str):
            return httpx.Response(200, text=payload, headers=headers or {}, request=request)
        return httpx.Response(200, json=payload, request=request)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_gdelt_headlines_have_attribution_and_original_urls():
    c = make_client({"articles":[{"title":"FX moves","url":"https://news.test/a","domain":"news.test",
                                  "seendate":"20261223120000","language":"English","sourcecountry":"US"}]})
    r = fetch_gdelt_news(client=c)
    assert r["count"] == 1
    assert r["items"][0]["url"] == "https://news.test/a"
    assert r["items"][0]["news_id"].startswith("GDELT-")
    assert len(r["items"][0]["news_id"]) == 30
    assert "GDELT Project" in r["attribution"]
    assert r["operational_eligibility"] == "RESEARCH_CONTEXT_ONLY"
    c.close()


def test_frankfurter_rates_are_reference_only_and_validate_values():
    c = make_client([{"date":"2026-12-22","base":"EUR","quote":"USD","rate":1.17}])
    r = fetch_frankfurter_rates(client=c)
    assert r["items"][0]["rate"] == 1.17
    assert r["rate_type"] == "REFERENCE_NOT_EXECUTABLE"
    c.close()


def test_ecb_csv_reference_rates_parse():
    c = make_client("KEY,FREQ,CURRENCY,UNIT,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR,D,USD,USD,SP00,A,2026-12-22,1.17\n",
                    {"content-type":"text/csv"})
    r = fetch_ecb_reference_rates(client=c)
    assert r["count"] == 1 and r["items"][0]["quote"] == "USD"
    assert "DAILY_REFERENCE" in r["rate_type"]
    c.close()


def test_stooq_daily_csv_ohlc_contract_and_research_gate():
    c = make_client("Date,Open,High,Low,Close,Volume\n2026-12-22,1.1,1.2,1.0,1.15,0\n")
    r = fetch_stooq_daily_fx(client=c)
    assert r["count"] == 1 and r["candles"][0]["close"] == 1.15
    assert "NOT_LIVE_TICK" in r["data_type"]
    assert "terms_note" in r
    c.close()


def test_stooq_rejects_bad_high_low():
    c = make_client("Date,Open,High,Low,Close,Volume\n2026-12-22,1.1,1.0,1.0,1.15,0\n")
    with pytest.raises(FreeSourceContractError):
        fetch_stooq_daily_fx(client=c)
    c.close()


def test_stooq_pair_allowlist_fails_closed():
    with pytest.raises(ValueError):
        fetch_stooq_daily_fx("BTCUSD")


def test_eurostat_jsonstat_returns_indexed_finite_macro_values():
    c = make_client({"id":["geo","time"],"size":[1,2],"dimension":{"geo":{"category":{"index":{"DE":0}}},"time":{"category":{"index":{"2025":0,"2026":1}}}},"value":[2.1,None]})
    r = fetch_eurostat_dataset("demo_dataset", client=c)
    assert r["count"] == 1 and r["observations"][0]["value"] == 2.1
    assert r["provider_id"] == "EUROSTAT_API"
    c.close()


def test_stooq_snapshot_requires_operator_source_allowlist_and_d1():
    from app.data.free_public_adapters import fetch_stooq_snapshot, FreeSourceUnavailable
    env = {"IMI_APPROVED_DATA_SOURCES":"STOOQ_FX_HISTORY",
           "IMI_PROVIDER_LICENSE_REF":"RESEARCH_ONLY_TERMS_REVIEWED",
           "IMI_PROVIDER_DATASET_ID":"STOOQ_DAILY_FX"}
    c = make_client("Date,Open,High,Low,Close,Volume\n2026-12-22,1.1,1.2,1.0,1.15,0\n")
    result = fetch_stooq_snapshot("EURUSD", "D1", env=env, client=c)
    assert result["provider_id"] == "STOOQ_FX_HISTORY"
    assert result["license_reference"] == "RESEARCH_ONLY_TERMS_REVIEWED"
    assert result["timeframe"] == "D1"
    with pytest.raises(ValueError):
        fetch_stooq_snapshot("EURUSD", "M5", env=env, client=c)
    with pytest.raises(FreeSourceUnavailable):
        fetch_stooq_snapshot("EURUSD", "D1", env={}, client=c)
    c.close()


def test_stooq_is_selectable_as_strict_d1_snapshot_provider(monkeypatch):
    from datetime import date, timedelta
    from app.data.provider_client import fetch_provider_snapshot
    today = date(2026, 12, 22)
    lines = ["Date,Open,High,Low,Close,Volume"]
    for i in range(120):
        d = today - timedelta(days=119-i)
        lines.append(f"{d.isoformat()},1.1,1.2,1.0,1.15,0")
    env = {
        "IMI_MARKET_DATA_PROVIDER":"stooq",
        "IMI_APPROVED_DATA_SOURCES":"STOOQ_FX_HISTORY",
        "IMI_PROVIDER_LICENSE_REF":"RESEARCH_ONLY_TERMS_REVIEWED",
        "IMI_PROVIDER_DATASET_ID":"STOOQ_DAILY_FX",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    c = make_client("\n".join(lines) + "\n")
    snap = fetch_provider_snapshot("EURUSD", "D1", client=c)
    assert snap["source"] == "STOOQ_FX_HISTORY"
    assert snap["timeframe"] == "D1" and len(snap["candles"]) == 120
    c.close()


def test_free_context_bundle_collects_news_and_reference_rates_without_signal_authority():
    def handler(request):
        if "gdeltproject.org" in request.url.host:
            return httpx.Response(200, json={"articles":[{"title":"FX news","url":"https://news.test/fx","domain":"news.test","seendate":"20261223120000"}]}, request=request)
        if "frankfurter.dev" in request.url.host:
            return httpx.Response(200, json=[{"date":"2026-12-22","base":"EUR","quote":"USD","rate":1.17}], request=request)
        return httpx.Response(200, text="KEY,FREQ,CURRENCY,UNIT,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR,D,USD,USD,SP00,A,2026-12-22,1.17\n", headers={"content-type":"text/csv"}, request=request)
    c = httpx.Client(transport=httpx.MockTransport(handler))
    bundle = fetch_free_context_bundle(env={}, client=c)
    assert bundle["sources"]["gdelt_news"]["data"]["count"] == 1
    assert bundle["sources"]["frankfurter_fx_reference"]["data"]["count"] == 1
    assert bundle["sources"]["ecb_fx_reference"]["data"]["count"] == 1
    assert bundle["decision_authority"] == "CONTEXT_ONLY_NO_SIGNAL_VOTE_NO_ORDER"
    c.close()


def test_free_context_bundle_keeps_partial_data_when_news_provider_is_down():
    def handler(request):
        if "gdeltproject.org" in request.url.host:
            return httpx.Response(503, text="temporary unavailable", request=request)
        if "frankfurter.dev" in request.url.host:
            return httpx.Response(200, json=[{"date":"2026-12-22","base":"EUR","quote":"USD","rate":1.17}], request=request)
        return httpx.Response(200, text="KEY,FREQ,CURRENCY,UNIT,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR,D,USD,USD,SP00,A,2026-12-22,1.17\n", headers={"content-type":"text/csv"}, request=request)
    c = httpx.Client(transport=httpx.MockTransport(handler))
    bundle = fetch_free_context_bundle(env={}, client=c)
    assert bundle["sources"]["gdelt_news"]["status"] == "UNAVAILABLE"
    assert bundle["sources"]["frankfurter_fx_reference"]["status"] == "AVAILABLE"
    assert bundle["available_source_count"] == 2
    c.close()

def test_stooq_dxy_index_adapter_returns_only_real_daily_ohlc():
    from app.data.free_public_adapters import fetch_stooq_daily_index
    csv_text = "\n".join([
        "Date,Open,High,Low,Close,Volume",
        "2026-12-22,106.1,106.4,105.9,106.2,0",
    ]) + "\n"
    c = make_client(csv_text)
    result = fetch_stooq_daily_index("DXY", client=c)
    assert result["symbol"] == "DXY"
    assert result["candles"][0]["close"] == 106.2
    assert result["data_type"] == "HISTORICAL_DAILY_INDEX_OHLC_NOT_LIVE_TICK"
    assert result["operational_eligibility"].startswith("RESEARCH_ONLY")
    c.close()


def test_stooq_dxy_index_rejects_bad_ohlc_and_unknown_symbols():
    from app.data.free_public_adapters import fetch_stooq_daily_index, FreeSourceContractError
    c = make_client("Date,Open,High,Low,Close,Volume\\n2026-12-22,106.1,105.8,105.9,106.2,0\\n")
    with pytest.raises(FreeSourceContractError):
        fetch_stooq_daily_index("DXY", client=c)
    with pytest.raises(ValueError):
        fetch_stooq_daily_index("UUP", client=c)
    c.close()


def test_yahoo_daily_fx_and_dxy_chart_payload_is_parsed_as_research_ohlc():
    payload = {"chart": {"result": [{
        "timestamp": [1797897600, 1797984000],
        "meta": {"symbol": "EURUSD=X"},
        "indicators": {"quote": [{
            "open": [1.17, 1.18], "high": [1.19, 1.20],
            "low": [1.16, 1.17], "close": [1.18, 1.19],
        }]},
    }], "error": None}}
    c = make_client(payload)
    result = fetch_yahoo_daily_history("EURUSD", client=c)
    assert result["provider_id"] == "YAHOO_FINANCE_CHART_PUBLIC_RESEARCH"
    assert result["count"] == 2 and result["candles"][0]["close"] == 1.18
    assert result["operational_eligibility"] == "RESEARCH_ONLY_NO_EXECUTION_OR_REDISTRIBUTION"
    c.close()


def test_yahoo_daily_history_uses_exact_dxy_ticker_and_rejects_unlisted_symbols():
    payload = {"chart": {"result": [{
        "timestamp": [1797897600],
        "meta": {"symbol": "DX-Y.NYB"},
        "indicators": {"quote": [{
            "open": [98.1], "high": [98.5], "low": [97.9], "close": [98.3],
        }]},
    }], "error": None}}
    c = make_client(payload)
    result = fetch_yahoo_daily_history("DXY", client=c)
    assert result["ticker"] == "DX-Y.NYB" and result["symbol"] == "DXY"
    c.close()
    with pytest.raises(ValueError):
        fetch_yahoo_daily_history("UUP")




def test_yahoo_adapter_supports_intraday_research_intervals_and_rejects_unknown_interval():
    from app.data.free_public_adapters import fetch_yahoo_daily_history
    stamps = [1797897600 + 300*i for i in range(120)]
    payload = {"chart": {"result": [{
        "timestamp": stamps,
        "meta": {"symbol": "EURUSD=X"},
        "indicators": {"quote": [{
            "open": [1.17]*120, "high": [1.18]*120,
            "low": [1.16]*120, "close": [1.175]*120,
        }]},
    }], "error": None}}
    c = make_client(payload)
    result = fetch_yahoo_daily_history("EURUSD", "M5", client=c)
    assert result["interval"] == "M5"
    assert result["dataset_id"] == "YAHOO:EURUSD=X:5m:5d"
    assert result["count"] == 120
    c.close()
    with pytest.raises(ValueError):
        fetch_yahoo_daily_history("EURUSD", "M2")



def test_yahoo_adapter_excludes_isolated_bad_ohlc_row_and_reports_quality():
    from app.data.free_public_adapters import fetch_yahoo_daily_history
    stamps = [1797897600 + 86400*i for i in range(120)]
    opens = [1.17]*120
    highs = [1.18]*120
    lows = [1.16]*120
    closes = [1.175]*120
    highs[20] = 1.15
    payload = {"chart": {"result": [{
        "timestamp": stamps,
        "meta": {"symbol": "EURUSD=X"},
        "indicators": {"quote": [{"open": opens, "high": highs, "low": lows, "close": closes}]},
    }], "error": None}}
    c = make_client(payload)
    result = fetch_yahoo_daily_history("EURUSD", "D1", client=c)
    assert result["count"] == 119
    assert result["invalid_ohlc_rows_excluded"] == 1
    assert result["data_quality_status"] == "VALIDATED_WITH_EXCLUSIONS"
    c.close()





def test_official_macro_rss_parses_rss_and_atom_and_keeps_only_same_host_links():
    def handler(request):
        if request.url.host == "www.federalreserve.gov":
            return httpx.Response(
                200,
                text="""<rss><channel><item><title>Fed policy update</title><link>https://www.federalreserve.gov/newsevents/pressreleases/a.htm</link><pubDate>Sun, 27 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Bad external link</title><link>https://other.example/a</link></item></channel></rss>""",
                request=request,
            )
        if request.url.host == "www.ecb.europa.eu":
            return httpx.Response(
                200,
                text="""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>ECB monetary policy</title><link href="https://www.ecb.europa.eu/press/pr/date/2026/html/index.en.html"/><updated>2026-12-27T09:00:00Z</updated></entry></feed>""",
                request=request,
            )
        return httpx.Response(503, text="unavailable", request=request)

    c = httpx.Client(transport=httpx.MockTransport(handler))
    result = fetch_official_macro_news(client=c)
    assert result["provider_id"] == "OFFICIAL_CENTRAL_BANK_RSS"
    assert result["count"] == 2
    assert {item["source_domain"] for item in result["items"]} == {
        "www.federalreserve.gov", "www.ecb.europa.eu"
    }
    assert all(item["operational_eligibility"] == "RESEARCH_CONTEXT_ONLY"
               for item in result["items"])
    assert result["content_type"] == "HEADLINES_AND_ORIGINAL_LINKS_ONLY"
    assert result["feed_status"]["bank_of_england"]["status"] == "UNAVAILABLE"
    c.close()


def test_free_context_bundle_uses_official_rss_when_gdelt_is_unavailable(monkeypatch):
    from app.data import free_public_adapters as adapters

    monkeypatch.setattr(
        adapters, "fetch_gdelt_news",
        lambda **kwargs: (_ for _ in ()).throw(adapters.FreeSourceUnavailable("offline")),
    )
    monkeypatch.setattr(
        adapters, "fetch_official_macro_news",
        lambda **kwargs: {"count": 3, "items": [], "provider_id": "OFFICIAL_CENTRAL_BANK_RSS"},
    )
    monkeypatch.setattr(
        adapters, "fetch_frankfurter_rates",
        lambda **kwargs: {"count": 1, "items": []},
    )
    monkeypatch.setattr(
        adapters, "fetch_ecb_reference_rates",
        lambda **kwargs: {"count": 1, "items": []},
    )
    bundle = adapters.fetch_free_context_bundle(env={}, client=make_client({}))
    assert bundle["sources"]["gdelt_news"]["status"] == "UNAVAILABLE"
    assert bundle["sources"]["official_macro_rss"]["status"] == "AVAILABLE"
    assert bundle["available_source_count"] == 3
