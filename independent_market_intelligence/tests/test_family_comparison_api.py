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


def test_stored_snapshot_endpoint_uses_paired_common_timeline(monkeypatch):
    persisted=[]
    class StoredExperiments:
        def list(self,limit=500):
            return []
        def save(self,result):
            persisted.append(dict(result))
            return {"experiment_id":str(len(persisted)),**result}
    class StoredSnapshots:
        def get(self,snapshot_id):
            return {"snapshot_id":snapshot_id,"symbol":"EURUSD","timeframe":"M5",
                    "source":"licensed-historical-feed",
                    "source_timestamp":"2026-12-19T18:00:00Z",
                    "candles":[],"checksum_sha256":"abc"}
    monkeypatch.setattr(main,"EXPERIMENTS",StoredExperiments())
    monkeypatch.setattr(main,"SNAPSHOTS",StoredSnapshots())
    monkeypatch.setattr(main,"next_parameter_generation",lambda family,history:[(3,6)])
    means={"SCALP":0.001,"SWING":0.0002,"MULTI_DAY":0.0005,
           "FUTURE_TURNING_POINT":-0.0002}
    def fake_evaluate(snapshot,family,**kwargs):
        returns=[means[family]+0.00001*((i%5)-2) for i in range(12)]
        return {"family":family,"status":"RESEARCH_ONLY","oos_trades":12,
                "oos_return_samples":returns,
                "oos_aligned_returns":[[i,returns[i] if i<12 else 0.0]
                                       for i in range(24)]}
    monkeypatch.setattr(main,"evaluate_walk_forward",fake_evaluate)
    client=TestClient(main.app)
    response=client.post("/api/research/snapshots/test-snapshot/evaluate",json={
        "spread_bps":0.5,"commission_bps":0.5,"slippage_bps":0.5,
        "swap_bps":0.5,"folds":3,"min_oos_trades":1})
    assert response.status_code==200,response.text
    payload=response.json()
    assert payload["family_comparison"]["method"]=="paired_common_timeline_circular_block_bootstrap"
    assert payload["family_comparison"]["aligned_oos_bar_count"]==24
    assert len(payload["family_comparison"]["pairwise_comparisons"])==6
    assert len(persisted)==4
    assert all("oos_return_samples" not in item and
               "oos_aligned_returns" not in item for item in persisted)
