from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient

import app.main as main
from app.data.contracts import MarketSnapshot
from app.data.snapshot_registry import SnapshotRegistry


def make_snapshot():
    now=datetime.now(timezone.utc)
    candles=[]
    price=1.1
    for i in range(120):
        stamp=now-timedelta(minutes=5*(119-i))
        close=price+0.00001
        candles.append({"timestamp":stamp.isoformat(),"open":price,
            "high":close+0.00001,"low":price-0.00001,"close":close})
        price=close
    return MarketSnapshot("EURUSD","M5",tuple(candles),"TEST_PROVIDER",
        candles[-1]["timestamp"],"test-snapshot-provider-route")


def test_provider_status_never_claims_unverified_live_readiness():
    client=TestClient(main.app)
    response=client.get("/api/data/providers")
    assert response.status_code==200
    body=response.json()
    assert body["live_data_ready"] is False
    assert body["macro_rates"]["status"]=="NOT_CONFIGURED"
    assert body["microstructure_quote"]["status"]=="NOT_CONFIGURED"
    assert body["specialist_injection"]=="DISABLED"


def test_market_snapshot_route_persists_provider_snapshot(monkeypatch,tmp_path):
    class Provider:
        PROVIDER_ID="TEST_PROVIDER"
        def latest(self,symbol,timeframe,outputsize):
            return make_snapshot()
    monkeypatch.setattr(main,"TWELVE_DATA",Provider())
    monkeypatch.setattr(main,"SNAPSHOTS",SnapshotRegistry(str(tmp_path/"snapshots.sqlite3")))
    client=TestClient(main.app)
    response=client.get("/api/data/market-snapshot/EURUSD/M5?outputsize=120")
    assert response.status_code==200,response.json()
    body=response.json()
    assert body["data_status"]=="VALID_PROVIDER_RESPONSE"
    assert body["research_eligibility"].startswith("DISABLED")
    assert body["snapshot"]["status"]=="STORED"
    assert main.SNAPSHOTS.get("test-snapshot-provider-route") is not None


def test_calendar_route_keeps_scheduled_context_and_does_not_invent_impact(monkeypatch):
    now=datetime.now(timezone.utc)
    class Provider:
        PROVIDER_ID="TEST_CALENDAR"
        def economic_calendar(self,start,end):
            return [
                {"evidence_id":"release","provider_id":"TEST_CALENDAR",
                 "event_state":"RELEASED","impact":"HIGH",
                 "scheduled_at":now.isoformat(),"actual_published_at":now.isoformat(),
                 "retrieved_at":now.isoformat(),
                 "publication_time_provenance":{
                     "provider_id":"TEST_CALENDAR","evidence_id":"release",
                     "source_url":"https://example.com/release",
                     "source_field":"published_at","captured_at":now.isoformat()}},
                {"evidence_id":"future","provider_id":"TEST_CALENDAR",
                 "event_state":"SCHEDULED","impact":"UNKNOWN",
                 "scheduled_at":(now+timedelta(hours=1)).isoformat()},
            ]
    monkeypatch.setattr(main,"FINNHUB",Provider())
    client=TestClient(main.app)
    response=client.get("/api/data/economic-calendar",params={
        "start":(now-timedelta(days=1)).isoformat(),
        "end":(now+timedelta(days=1)).isoformat()})
    assert response.status_code==200,response.json()
    body=response.json()
    assert body["scheduled_context_count"]==1
    assert body["released_count"]==1
    assert body["specialist_injection"]=="DISABLED"


def test_news_route_returns_provenance_preflight_without_enabling_injection(monkeypatch):
    now=datetime.now(timezone.utc)
    class Provider:
        PROVIDER_ID="TEST_NEWS"
        def news(self,category):
            return [{
                "evidence_id":"news-1","evidence_type":"NEWS",
                "provider_id":"TEST_NEWS","provider_version":"v1","revision_id":"1",
                "observed_at":now.isoformat(),"retrieved_at":now.isoformat(),
                "license_status":"UNKNOWN","license_reference":"",
                "event_state":"RELEASED","headline":"Test headline",
            }]
    monkeypatch.setattr(main,"FINNHUB",Provider())
    client=TestClient(main.app)
    response=client.get("/api/data/news")
    assert response.status_code==200,response.json()
    body=response.json()
    assert body["provenance_preflight"]["records"][0]["research_eligible"] is False
    assert body["specialist_injection"]=="DISABLED"


def test_provider_routes_reject_naive_calendar_timestamps():
    client=TestClient(main.app)
    response=client.get("/api/data/economic-calendar",params={
        "start":"2026-12-19T00:00:00","end":"2026-12-20T00:00:00"})
    assert response.status_code==422

def test_macro_rate_and_microstructure_routes_keep_evidence_shadow_only(monkeypatch):
    now=datetime.now(timezone.utc)
    class Macro:
        PROVIDER_ID="TEST_FRED"
        def policy_rates(self,currencies,start,end):
            return [{"currency":"USD","value":3.5,"unit":"percent",
                "timestamp_semantics":"OBSERVATION_DATE_NOT_RELEASE_TIMESTAMP"}]
    class Quotes:
        PROVIDER_ID="TEST_QUOTES"
        def quote(self,symbol):
            return {"symbol":symbol,"spread_bps":1.2,"order_flow_imbalance":None}
    monkeypatch.setattr(main,"FRED_MACRO",Macro())
    monkeypatch.setattr(main,"BROKER_QUOTES",Quotes())
    client=TestClient(main.app)
    macro=client.get("/api/data/macro-rates",params={
        "currencies":"USD,EUR","start":(now-timedelta(days=2)).isoformat(),
        "end":now.isoformat()})
    assert macro.status_code==200,macro.json()
    assert macro.json()["specialist_injection"]=="DISABLED"
    quote=client.get("/api/data/microstructure/EURUSD")
    assert quote.status_code==200,quote.json()
    assert quote.json()["specialist_injection"]=="DISABLED"
