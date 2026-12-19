from fastapi.testclient import TestClient

from app import main


class FakeExperiments:
    def list(self,limit=500):
        return []
    def save(self,result):
        return result


def test_research_api_compares_four_families_without_persisting_raw_returns(monkeypatch):
    monkeypatch.setattr(main,"EXPERIMENTS",FakeExperiments())
    monkeypatch.setattr(main,"next_parameter_generation",lambda family,history:[(3,6)])
    def fake_evaluate(snapshot,family,**kwargs):
        means={"SCALP":0.001,"SWING":0.0002,"MULTI_DAY":0.0005,
               "FUTURE_TURNING_POINT":-0.0002}
        return {"family":family,"status":"RESEARCH_ONLY","oos_trades":40,
                "oos_return_samples":[means[family]+0.00001*((i%5)-2) for i in range(40)]}
    monkeypatch.setattr(main,"evaluate_walk_forward",fake_evaluate)
    client=TestClient(main.app)
    response=client.post("/api/research/evaluate",json={
        "symbol":"EURUSD","timeframe":"M5","source":"licensed-historical-test",
        "source_timestamp":"2026-12-19T18:00:00Z","snapshot_id":"api-family-comparison",
        "candles":[{"open":1.0,"high":1.1,"low":0.9,"close":1.0,"timestamp":i} for i in range(120)],"spread_bps":0.5,"commission_bps":0.5,
        "slippage_bps":0.5,"swap_bps":0.5,"folds":3,"min_oos_trades":1})
    assert response.status_code==200
    payload=response.json()
    assert payload["family_comparison"]["status"]=="RESEARCH_ONLY"
    assert len(payload["family_comparison"]["pairwise_comparisons"])==6
    assert all("oos_return_samples" not in item for item in payload["results"])
