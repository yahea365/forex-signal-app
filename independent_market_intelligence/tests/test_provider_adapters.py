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
    assert events[0]["event_state"]=="RELEASED"
    assert events[0]["actual"]==3.1
    assert events[1]["event_state"]=="SCHEDULED"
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
