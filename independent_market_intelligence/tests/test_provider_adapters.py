from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, parse_qs

import pytest

from app.data.providers.adapters import (
    FinnhubCalendarNewsProvider, ProviderNotConfigured, ProviderRequestError,
    TwelveDataFxProvider,
)


def twelve_payload(now, count=120):
    values=[]
    start=now-timedelta(minutes=5*(count-1))
    price=1.1
    for i in range(count):
        close=price+0.00001
        values.append({"datetime":(start+timedelta(minutes=5*i)).strftime("%Y-%m-%d %H:%M:%S"),
                       "open":str(price),"high":str(close+0.00001),
                       "low":str(price-0.00001),"close":str(close),"volume":"10"})
        price=close
    return {"status":"ok","values":values}


def test_twelvedata_adapter_normalizes_and_returns_real_source_metadata():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    payload=twelve_payload(now)
    calls=[]
    def http_get(url, headers=None, timeout=12):
        calls.append(url)
        return payload
    provider=TwelveDataFxProvider(api_key="secret",http_get=http_get,
        max_age_seconds=600,clock=lambda:now)
    snapshot=provider.latest("EURUSD","M5",120)
    assert snapshot.symbol=="EURUSD"
    assert snapshot.source=="TWELVEDATA_FX"
    assert len(snapshot.candles)==120
    assert snapshot.candles[-1]["timestamp"].endswith("+00:00")
    assert snapshot.snapshot_id.startswith("td-")
    query=parse_qs(urlparse(calls[0]).query)
    assert query["symbol"]==["EUR/USD"] and query["interval"]==["5min"]


def test_twelvedata_requires_credentials_and_rejects_stale_or_invalid_candles():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    with pytest.raises(ProviderNotConfigured):
        TwelveDataFxProvider(api_key="").latest("EURUSD","M5",120)
    stale=twelve_payload(now-timedelta(hours=2))
    provider=TwelveDataFxProvider(api_key="x",http_get=lambda *a,**k:stale,
        max_age_seconds=300,clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="stale"):
        provider.latest("EURUSD","M5",120)
    bad=twelve_payload(now)
    bad["values"][4]["high"]="0"
    provider=TwelveDataFxProvider(api_key="x",http_get=lambda *a,**k:bad,
        max_age_seconds=600,clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="invalid provider candle"):
        provider.latest("EURUSD","M5",120)


def test_twelvedata_rejects_unsupported_symbol_and_timeframe():
    provider=TwelveDataFxProvider(api_key="x",http_get=lambda *a,**k:{})
    with pytest.raises(ValueError):
        provider.latest("AUDUSD","M5",120)
    with pytest.raises(ValueError):
        provider.latest("EURUSD","M2",120)


def test_finnhub_calendar_marks_future_and_released_events_without_guessing_impact():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    payload={"economicCalendar":[
        {"id":"a","time":"2026-12-19T09:00:00Z","event":"CPI","country":"US",
         "actual":3.1,"estimate":3.0,"prev":2.9,"unit":"%","impact":"high"},
        {"id":"b","time":"2026-12-19T11:00:00Z","event":"Rate decision","country":"GB",
         "actual":None,"estimate":4.0,"prev":4.0,"unit":"%"},
    ]}
    provider=FinnhubCalendarNewsProvider(api_key="x",
        http_get=lambda *a,**k:payload,clock=lambda:now)
    events=provider.economic_calendar(now-timedelta(days=1),now+timedelta(days=1))
    assert events[0]["event_state"]=="SCHEDULED_TIME_ONLY"
    assert events[0]["actual"]==3.1
    assert events[1]["event_state"]=="SCHEDULED_TIME_ONLY"
    assert events[1]["impact"]=="UNKNOWN"
    assert events[0]["license_status"]=="UNKNOWN"


def test_finnhub_news_never_invents_impact_and_requires_credentials():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    provider=FinnhubCalendarNewsProvider(api_key="x",
        http_get=lambda *a,**k:[{"id":7,"datetime":int(now.timestamp()),
            "headline":"FX update","summary":"Summary","category":"forex"}],
        clock=lambda:now)
    rows=provider.news()
    assert rows[0]["impact"]=="UNKNOWN"
    assert rows[0]["event_state"]=="RELEASED"
    with pytest.raises(ProviderNotConfigured):
        FinnhubCalendarNewsProvider(api_key="").news()

from app.data.providers.adapters import FREDMacroRatesProvider, BrokerQuoteHttpProvider


def test_fred_macro_provider_uses_only_explicit_currency_series_mapping():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    calls=[]
    def http_get(url, headers=None, timeout=12):
        calls.append(url)
        return {"observations":[{"date":"2026-12-18","value":"3.75","realtime_start":"2026-12-18"}]}
    provider=FREDMacroRatesProvider(api_key="fred-secret",
        series_map={"USD":{"series_id":"DFF","unit":"percent","metric":"policy_rate"}},
        http_get=http_get,clock=lambda:now)
    rows=provider.policy_rates(["USD","EUR"],now-timedelta(days=5),now)
    assert len(rows)==1
    assert rows[0]["currency"]=="USD"
    assert rows[0]["value"]==3.75
    assert rows[0]["timestamp_semantics"]=="OBSERVATION_DATE_NOT_RELEASE_TIMESTAMP"
    assert rows[0]["license_status"]=="UNKNOWN"
    assert "series_id=DFF" in calls[0]


def test_fred_macro_provider_requires_key_and_explicit_mapping():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    with pytest.raises(ProviderNotConfigured):
        FREDMacroRatesProvider(api_key="",series_map={"USD":{"series_id":"DFF","unit":"%","metric":"rate"}}).policy_rates(
            ["USD"],now-timedelta(days=1),now)
    with pytest.raises(ProviderNotConfigured):
        FREDMacroRatesProvider(api_key="x",series_map={}).policy_rates(
            ["USD"],now-timedelta(days=1),now)


def test_broker_quote_adapter_validates_bid_ask_and_freshness():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    calls=[]
    def http_get(url,headers=None,timeout=8):
        calls.append((url,headers))
        return {"bid":"1.1000","ask":"1.1002","timestamp":now.isoformat(),
                "venue":"TEST-VENUE","sequence":17,"order_flow_imbalance":0.25}
    provider=BrokerQuoteHttpProvider(endpoint="https://broker.example/quote",
        token="broker-token",http_get=http_get,clock=lambda:now)
    quote=provider.quote("EURUSD")
    assert quote["spread_bps"]>0
    assert quote["order_flow_imbalance"]==0.25
    assert quote["venue"]=="TEST-VENUE"
    assert calls[0][1]["Authorization"]=="Bearer broker-token"


def test_broker_quote_adapter_rejects_stale_inverted_and_invalid_imbalance():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    stale={"bid":1.1,"ask":1.1002,"timestamp":(now-timedelta(minutes=1)).isoformat()}
    provider=BrokerQuoteHttpProvider(endpoint="https://broker.example/q",token="x",
        http_get=lambda *a,**k:stale,clock=lambda:now,max_age_seconds=10)
    with pytest.raises(ProviderRequestError,match="stale"):
        provider.quote("EURUSD")
    inverted={"bid":1.1003,"ask":1.1002,"timestamp":now.isoformat()}
    provider=BrokerQuoteHttpProvider(endpoint="https://broker.example/q",token="x",
        http_get=lambda *a,**k:inverted,clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="ask"):
        provider.quote("EURUSD")
    bad_imbalance={"bid":1.1,"ask":1.1002,"timestamp":now.isoformat(),"order_flow_imbalance":1.5}
    provider=BrokerQuoteHttpProvider(endpoint="https://broker.example/q",token="x",
        http_get=lambda *a,**k:bad_imbalance,clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="imbalance"):
        provider.quote("EURUSD")

def test_finnhub_calendar_naive_provider_timestamp_is_interpreted_as_documented_utc():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    payload={"economicCalendar":[{"id":"utc-naive","time":"2026-12-19 09:00:00",
        "event":"Employment report","country":"US","actual":1.0,"estimate":0.9}]}
    provider=FinnhubCalendarNewsProvider(api_key="x",
        http_get=lambda *a,**k:payload,clock=lambda:now)
    rows=provider.economic_calendar(now-timedelta(days=1),now+timedelta(days=1))
    assert len(rows)==1
    assert rows[0]["event_state"]=="SCHEDULED_TIME_ONLY"
    assert rows[0]["observed_at"].endswith("+00:00")


def test_fred_rejects_naive_date_range_instead_of_using_machine_timezone():
    provider=FREDMacroRatesProvider(api_key="x",
        series_map={"USD":{"series_id":"DFF","unit":"percent","metric":"policy_rate"}},
        http_get=lambda *a,**k:{"observations":[]})
    with pytest.raises(ValueError,match="timezone-aware"):
        provider.policy_rates(["USD"],datetime(2026,1,1),datetime(2026,1,2))


def test_broker_quote_requires_https_endpoint_and_rejects_embedded_credentials():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    payload={"bid":1.1,"ask":1.1002,"timestamp":now.isoformat()}
    provider=BrokerQuoteHttpProvider(endpoint="http://broker.example/quote",token="x",
        http_get=lambda *a,**k:payload,clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="HTTPS"):
        provider.quote("EURUSD")
    provider=BrokerQuoteHttpProvider(endpoint="https://user:pass@broker.example/quote",token="x",
        http_get=lambda *a,**k:payload,clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="HTTPS"):
        provider.quote("EURUSD")


def test_broker_quote_rejects_naive_provider_clock():
    provider=BrokerQuoteHttpProvider(endpoint="https://broker.example/quote",token="x",
        http_get=lambda *a,**k:{"bid":1.1,"ask":1.1002,
            "timestamp":"2026-12-19T10:00:00+00:00"},
        clock=lambda:datetime(2026,12,19,10,0))
    with pytest.raises(ValueError,match="timezone-aware"):
        provider.quote("EURUSD")


def test_fred_filters_out_of_range_observations_and_deduplicates_currency_requests():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    calls=[]
    def http_get(url,headers=None,timeout=12):
        calls.append(url)
        return {"observations":[
            {"date":"2026-12-18","value":"3.5"},
            {"date":"2025-01-01","value":"3.0"},
            {"date":"2027-01-01","value":"4.0"},
        ]}
    provider=FREDMacroRatesProvider(api_key="x",
        series_map={"USD":{"series_id":"DFF","unit":"percent","metric":"policy_rate"}},
        http_get=http_get,clock=lambda:now)
    rows=provider.policy_rates(["USD","USD"],now-timedelta(days=5),now)
    assert len(calls)==1
    assert len(rows)==1
    assert rows[0]["value"]==3.5


def test_twelvedata_rejects_nan_volume_and_naive_clock():
    now=datetime(2026,12,19,10,0,tzinfo=timezone.utc)
    payload=twelve_payload(now)
    payload["values"][10]["volume"]="nan"
    provider=TwelveDataFxProvider(api_key="x",http_get=lambda *a,**k:payload,
        clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="volume"):
        provider.latest("EURUSD","M5",120)
    payload=twelve_payload(now)
    provider=TwelveDataFxProvider(api_key="x",http_get=lambda *a,**k:payload,
        clock=lambda:datetime(2026,12,19,10,0))
    with pytest.raises(ValueError,match="timezone-aware"):
        provider.latest("EURUSD","M5",120)


def test_twelvedata_validates_explicit_freshness_and_timeout_bounds():
    with pytest.raises(ValueError,match="max_age_seconds"):
        TwelveDataFxProvider(api_key="x",max_age_seconds=0)
    with pytest.raises(ValueError,match="timeout_seconds"):
        TwelveDataFxProvider(api_key="x",timeout_seconds=0)


from app.data.providers.adapters import OfficialReleaseFeedProvider


def test_official_release_feed_reads_rss_pubdate_as_source_attested_time():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<?xml version="1.0"?><rss><channel><item>
      <title>Consumer Price Index - November 2026</title>
      <link>https://www.bls.gov/news.release/cpi.htm</link>
      <guid>cpi-2026-11</guid><pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"BLS_CPI":{"url":"https://www.bls.gov/feed/cpi.rss","currency":"USD","event_family":"CPI"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    rows=provider.fetch_releases(now-timedelta(hours=1),now+timedelta(hours=1))
    assert len(rows)==1
    row=rows[0]
    assert row["actual_published_at"]=="2026-12-19T10:00:00+00:00"
    assert row["scheduled_at"] is None
    assert row["event_family"]=="CPI"
    assert row["impact"]=="UNKNOWN"
    assert row["publication_time_provenance"]["source_field"]=="pubdate"
    assert row["publication_time_provenance"]["captured_at"]==now.isoformat()


def test_official_release_feed_accepts_atom_published_but_never_updated_only():
    now=datetime(2026,12,19,15,5,tzinfo=timezone.utc)
    atom="""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>FOMC statement</title><id>tag:fed.example,2026:fomc</id>
      <published>2026-12-19T10:00:00-05:00</published>
      <updated>2026-12-19T15:04:00Z</updated>
      <link href="https://www.federalreserve.gov/newsevents/pressreleases/monetary20261219a.htm"/>
    </entry><entry><title>Updated-only item</title>
      <updated>2026-12-19T15:04:00Z</updated></entry></feed>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"FED":{"url":"https://www.federalreserve.gov/feeds/press_monetary.xml","currency":"USD","event_family":"FED_MONETARY"}},
        http_get=lambda *a,**k:atom,clock=lambda:now)
    rows=provider.fetch_releases(now-timedelta(hours=1),now+timedelta(hours=1))
    assert len(rows)==1
    assert rows[0]["actual_published_at"]=="2026-12-19T15:00:00+00:00"
    assert rows[0]["publication_time_provenance"]["source_field"]=="published"


def test_official_release_feed_rejects_non_agency_urls_and_dtd():
    with pytest.raises(ValueError,match="allowlisted HTTPS"):
        OfficialReleaseFeedProvider(feeds={"BAD":{"url":"https://evilbls.gov/feed.xml","currency":"USD","event_family":"CPI"}})
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    provider=OfficialReleaseFeedProvider(
        feeds={"BLS":{"url":"https://www.bls.gov/feed/cpi.rss","currency":"USD","event_family":"CPI"}},
        http_get=lambda *a,**k:'<!DOCTYPE rss [<!ENTITY x "x">]><rss/>',clock=lambda:now)
    with pytest.raises(ProviderRequestError,match="DTD"):
        provider.fetch_releases(now-timedelta(hours=1),now+timedelta(hours=1))


def test_official_ecb_feed_is_allowlisted_and_attributed_to_eur():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<rss><channel><item><title>Monetary policy decisions</title>
      <link>https://www.ecb.europa.eu/press/pr/date/2026/html/index.en.html</link>
      <guid>ecb-monetary-2026-12</guid>
      <pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"ECB_PRESS":{"url":"https://www.ecb.europa.eu/rss/press.html","currency":"EUR","event_family":"ECB_MONETARY"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    rows=provider.fetch_releases(now-timedelta(hours=1),now+timedelta(hours=1))
    assert len(rows)==1
    assert rows[0]["currency"]=="EUR"
    assert rows[0]["event_family"]=="ECB_MONETARY"
    assert rows[0]["provider_id"]=="OFFICIAL_RELEASE_FEED:ECB_PRESS"


def test_ons_published_rss_items_are_classified_per_title_and_unknowns_skipped():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<?xml version="1.0"?><rss><channel>
      <item><title>Consumer price inflation, UK: November 2026</title>
        <link>https://www.ons.gov.uk/releases/consumerpriceinflationuknovember2026</link>
        <guid>ons-cpi-2026-11</guid><pubDate>Wed, 16 Dec 2026 07:00:00 +0000</pubDate></item>
      <item><title>Labour market overview, UK: December 2026</title>
        <link>https://www.ons.gov.uk/releases/labourmarketoverviewukdecember2026</link>
        <guid>ons-labour-2026-12</guid><pubDate>Tue, 15 Dec 2026 07:00:00 +0000</pubDate></item>
      <item><title>Retail sales, Great Britain: November 2026</title>
        <link>https://www.ons.gov.uk/releases/retailsalesgreatbritainnovember2026</link>
        <guid>ons-retail-2026-11</guid><pubDate>Fri, 18 Dec 2026 07:00:00 +0000</pubDate></item>
      <item><title>Deaths registered weekly in England and Wales</title>
        <link>https://www.ons.gov.uk/releases/deaths</link>
        <guid>ons-deaths</guid><pubDate>Fri, 18 Dec 2026 09:30:00 +0000</pubDate></item>
    </channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"ONS_RELEASES":{"url":"https://www.ons.gov.uk/releasecalendar?rss&highlight=true&limit=10&page=1&release-type=type-published&sort=date-newest","currency":"GBP","event_family":"CLASSIFY_FROM_TITLE"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    rows=provider.fetch_releases(now-timedelta(days=5),now+timedelta(days=1))
    assert {row["event_family"] for row in rows}=={"CPI","EMPLOYMENT","RETAIL_SALES"}
    assert all(row["currency"]=="GBP" and row["country"]=="GB" for row in rows)
    assert all(row["publication_time_provenance"]["source_field"]=="pubdate" for row in rows)


def test_ons_feed_rejects_timezone_naive_pubdate_and_unknown_title_family():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<rss><channel>
      <item><title>GDP quarterly national accounts, UK</title>
        <guid>ons-gdp-no-zone</guid><pubDate>2026-12-18T07:00:00</pubDate></item>
      <item><title>Unrelated statistical bulletin</title>
        <guid>ons-unknown</guid><pubDate>Fri, 18 Dec 2026 07:00:00 +0000</pubDate></item>
    </channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"ONS_RELEASES":{"url":"https://www.ons.gov.uk/releasecalendar?rss","currency":"GBP","event_family":"CLASSIFY_FROM_TITLE"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    assert provider.fetch_releases(now-timedelta(days=2),now+timedelta(days=1))==[]


def test_ons_official_rss_classifies_each_item_by_title_and_preserves_gbp_provenance():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<?xml version="1.0"?><rss><channel>
      <item><title>Consumer price inflation, UK: November 2026</title>
        <link>https://www.ons.gov.uk/releases/consumerpriceinflationuknovember2026</link>
        <guid>ons-cpi-2026-11</guid><pubDate>Wed, 16 Dec 2026 07:00:00 +0000</pubDate>
      </item>
      <item><title>Labour market overview, UK: December 2026</title>
        <link>https://www.ons.gov.uk/releases/labourmarketoverviewukdecember2026</link>
        <guid>ons-labour-2026-12</guid><pubDate>Tue, 15 Dec 2026 07:00:00 +0000</pubDate>
      </item>
      <item><title>Producer price inflation, UK: November 2026</title>
        <guid>ons-ppi-2026-11</guid><pubDate>Wed, 16 Dec 2026 07:00:00 +0000</pubDate>
      </item>
      <item><title>Retail sales, Great Britain: November 2026</title>
        <guid>ons-retail-2026-11</guid><pubDate>Fri, 18 Dec 2026 07:00:00 +0000</pubDate>
      </item>
      <item><title>Deaths registered monthly in England and Wales: November 2026</title>
        <guid>ons-other-2026-11</guid><pubDate>Thu, 17 Dec 2026 09:30:00 +0000</pubDate>
      </item>
    </channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"ONS_RELEASES":{
            "url":"https://www.ons.gov.uk/releasecalendar?rss",
            "currency":"GBP","event_family":"CLASSIFY_FROM_TITLE"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    rows=provider.fetch_releases(now-timedelta(days=5),now)
    assert {row["event_family"] for row in rows} == {
        "EMPLOYMENT","CPI","PPI","RETAIL_SALES"}
    assert all(row["currency"]=="GBP" and row["country"]=="GB" for row in rows)
    assert all(row["provider_id"]=="OFFICIAL_RELEASE_FEED:ONS_RELEASES" for row in rows)
    cpi=next(row for row in rows if row["event_family"]=="CPI")
    assert cpi["actual_published_at"]=="2026-12-16T07:00:00+00:00"
    assert cpi["publication_time_provenance"]["source_field"]=="pubdate"
    assert cpi["publication_time_provenance"]["source_item_url"].startswith("https://www.ons.gov.uk/")


def test_ons_feed_does_not_assign_a_generic_family_to_unknown_releases():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<rss><channel><item>
      <title>Deaths registered monthly in England and Wales</title>
      <guid>ons-unknown-1</guid><pubDate>Fri, 18 Dec 2026 07:00:00 +0000</pubDate>
    </item></channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"ONS_RELEASES":{
            "url":"https://www.ons.gov.uk/releasecalendar?rss",
            "currency":"GBP","event_family":"CLASSIFY_FROM_TITLE"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    assert provider.fetch_releases(now-timedelta(days=2),now)==[]


def test_ons_feed_rejects_timezone_naive_pubdate():
    now=datetime(2026,12,19,10,5,tzinfo=timezone.utc)
    xml="""<rss><channel><item><title>Consumer price inflation, UK</title>
      <guid>ons-naive-1</guid><pubDate>Wed, 16 Dec 2026 07:00:00</pubDate>
    </item></channel></rss>"""
    provider=OfficialReleaseFeedProvider(
        feeds={"ONS_RELEASES":{
            "url":"https://www.ons.gov.uk/releasecalendar?rss",
            "currency":"GBP","event_family":"CLASSIFY_FROM_TITLE"}},
        http_get=lambda *a,**k:xml,clock=lambda:now)
    assert provider.fetch_releases(now-timedelta(days=5),now)==[]


def test_bea_feed_classifies_only_gdp_releases_and_skips_unrelated_items():
    from app.data.providers.adapters import OfficialReleaseFeedProvider
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    xml = """<rss><channel>
      <item><title>Gross Domestic Product, Third Estimate, Third Quarter 2026</title>
        <guid>bea-gdp-1</guid><pubDate>Fri, 18 Dec 2026 13:30:00 +0000</pubDate>
      </item>
      <item><title>Personal Income and Outlays, November 2026</title>
        <guid>bea-pce-1</guid><pubDate>Fri, 18 Dec 2026 13:30:00 +0000</pubDate>
      </item>
    </channel></rss>"""
    provider = OfficialReleaseFeedProvider(
        feeds={"BEA_RELEASES": {
            "url": "https://apps.bea.gov/rss/rss.xml",
            "currency": "USD", "event_family": "CLASSIFY_FROM_TITLE",
        }},
        http_get=lambda *a, **k: xml, clock=lambda: now,
    )
    rows = provider.fetch_releases(now - timedelta(days=2), now)
    assert len(rows) == 1
    assert rows[0]["event_family"] == "BEA_RELEASE"
    assert "Gross Domestic Product" in rows[0]["event_name"]


def test_ecb_press_feed_does_not_treat_all_press_releases_as_monetary_policy():
    from app.data.providers.adapters import OfficialReleaseFeedProvider
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    xml = """<rss><channel>
      <item><title>Monetary policy decisions</title>
        <guid>ecb-mp-1</guid><pubDate>Fri, 18 Dec 2026 14:00:00 +0000</pubDate>
      </item>
      <item><title>ECB publishes supervisory statistics</title>
        <guid>ecb-other-1</guid><pubDate>Fri, 18 Dec 2026 14:00:00 +0000</pubDate>
      </item>
    </channel></rss>"""
    provider = OfficialReleaseFeedProvider(
        feeds={"ECB_PRESS": {
            "url": "https://www.ecb.europa.eu/rss/press.html",
            "currency": "EUR", "event_family": "CLASSIFY_FROM_TITLE",
        }},
        http_get=lambda *a, **k: xml, clock=lambda: now,
    )
    rows = provider.fetch_releases(now - timedelta(days=2), now)
    assert len(rows) == 1
    assert rows[0]["event_family"] == "ECB_MONETARY"
    assert rows[0]["event_name"] == "Monetary policy decisions"
