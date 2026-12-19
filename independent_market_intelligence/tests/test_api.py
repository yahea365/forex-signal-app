from fastapi.testclient import TestClient
import app.main as main
from app.main import app

def test_dashboard_and_health():
    client=TestClient(app)
    assert client.get("/health").json()["trading"]=="DISABLED"
    assert "Independent Market Intelligence" in client.get("/").text

def test_wait_signal_api():
    client=TestClient(app)
    r=client.post("/api/signals",json={"family":"SCALP","symbol":"EURUSD",
        "direction":"WAIT","data_status":"NO_DATA"})
    assert r.status_code==200
    assert r.json()["status"]=="WAIT"


def test_evaluate_api_returns_four_family_comparison_without_persisting_raw_samples(monkeypatch):
    persisted=[]
    samples_by_family={
        "SCALP":[0.001+0.00001*(i%3) for i in range(12)],
        "SWING":[0.0004+0.00001*(i%3) for i in range(12)],
        "MULTI_DAY":[0.0008+0.00001*(i%3) for i in range(12)],
        "FUTURE_TURNING_POINT":[0.0002+0.00001*(i%3) for i in range(12)],
    }
    class FakeExperiments:
        def list(self,limit=500): return []
        def save(self,item):
            persisted.append(dict(item))
            return {"experiment_id":str(len(persisted)),**item}
    def fake_evaluate(snapshot,family,**kwargs):
        return {"family":family,"symbol":snapshot["symbol"],
                "oos_trades":len(samples_by_family[family]),
                "oos_return_samples":list(samples_by_family[family]),
                "status":"RESEARCH_ONLY"}
    monkeypatch.setattr(main,"EXPERIMENTS",FakeExperiments())
    monkeypatch.setattr(main,"next_parameter_generation",lambda family,history:((3,6),))
    monkeypatch.setattr(main,"evaluate_walk_forward",fake_evaluate)
    client=TestClient(app)
    candles=[]
    for i in range(140):
        price=1.1+0.0001*i
        candles.append({"timestamp":f"2026-01-{(i//24)+1:02d}T{(i%24):02d}:00:00Z",
            "open":price,"high":price+0.0002,"low":price-0.0002,"close":price+0.00005})
    payload={"symbol":"EURUSD","timeframe":"M5","source":"licensed-test-feed",
        "source_timestamp":"2026-12-19T23:59:00Z","snapshot_id":"api-family-comparison",
        "candles":candles,"spread_bps":1.0,"commission_bps":0.5,
        "slippage_bps":1.0,"swap_bps":0.5,"folds":3,"min_oos_trades":1}
    response=client.post("/api/research/evaluate",json=payload)
    assert response.status_code==200,response.text
    result=response.json()
    assert result["family_comparison"]["status"]=="RESEARCH_ONLY"
    assert len(result["family_comparison"]["pairwise_comparisons"])==6
    assert len(result["results"])==4
    assert len(persisted)==4
    assert all("oos_return_samples" not in item for item in persisted)
