from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from app.main import app


def test_forecast_ledger_api_records_and_closes_after_horizon():
    client=TestClient(app)
    record={
        "forecast_id":"api-test-forecast-20261219-01",
        "issued_at":"2026-12-19T08:00:00+00:00",
        "symbol":"EURUSD","family":"SCALP","session":"LONDON",
        "anchor_price":1.1,"horizon_bars":2,
        "data_source":"test-feed","data_version":"fixture-v1",
        "scenarios":["CONTINUATION"],
    }
    created=client.post("/api/research/forecast-ledger",json={"record":record})
    assert created.status_code==200
    assert created.json()["inserted"] is True
    short=client.post("/api/research/forecast-ledger/close",json={
        "forecast_id":record["forecast_id"],"future_candles":[{
            "timestamp":"2026-12-19T08:05:00+00:00","open":1.1,"high":1.101,
            "low":1.099,"close":1.1005,
        }]})
    assert short.status_code==422
    bars=[]
    for i,close in enumerate((1.1005,1.1010)):
        bars.append({"timestamp":(datetime(2026,12,19,8,5,tzinfo=timezone.utc)
                     +timedelta(minutes=5*i)).isoformat(),
                     "open":close-0.0001,"high":close+0.0002,
                     "low":close-0.0002,"close":close})
    closed=client.post("/api/research/forecast-ledger/close",json={
        "forecast_id":record["forecast_id"],"future_candles":bars})
    assert closed.status_code==200
    assert closed.json()["outcome"]["realized_path_direction"]=="UP"
    assert closed.json()["outcome"]["operational_update"]=="DISABLED"
    listing=client.get("/api/research/forecast-ledger")
    assert listing.status_code==200
    assert any(x["forecast_id"]==record["forecast_id"] for x in listing.json()["forecasts"])
    assert "error_hypotheses" in listing.json()
    assert listing.json()["error_hypotheses"]["policy"].startswith("No automatic")


def test_forecast_ledger_api_rejects_bad_record():
    client=TestClient(app)
    response=client.post("/api/research/forecast-ledger",json={"record":{"forecast_id":"bad"}})
    assert response.status_code==422

    
def test_directional_audit_api_reports_closed_forecasts_only_and_no_promotion():
    from app.main import FORECAST_LEDGER
    FORECAST_LEDGER.add_forecast({
        "forecast_id":"api-direction-audit-20261219-01",
        "issued_at":"2026-12-19T08:00:00+00:00",
        "symbol":"GBPUSD","family":"SWING","session":"LONDON",
        "anchor_price":1.25,"horizon_bars":2,
        "data_source":"test-feed","data_version":"fixture-v1",
        "expected_path_direction":"UP",
    })
    bars=[]
    for i,close in enumerate((1.2505,1.2510)):
        bars.append({"timestamp":(datetime(2026,12,19,8,5,tzinfo=timezone.utc)
                     +timedelta(minutes=5*i)).isoformat(),
                     "open":close-0.0001,"high":close+0.0002,
                     "low":close-0.0002,"close":close})
    FORECAST_LEDGER.close_forecast("api-direction-audit-20261219-01",bars)
    response=TestClient(app).get("/api/research/forecast-ledger/directional-audit?min_sample=30")
    assert response.status_code==200
    report=response.json()
    group=next(g for g in report["groups"] if g["scope"]["family"]=="SWING"
               and g["scope"]["symbol"]=="GBPUSD")
    assert group["closed_directional_forecasts"]==1
    assert group["directional_hits"]==1
    assert group["sample_sufficient_for_review"] is False
    assert group["operational_promotion"]=="DISABLED"
    assert report["mode"]=="CLOSED_FORECAST_DIRECTIONAL_AUDIT"
