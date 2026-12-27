import pytest
from fastapi.testclient import TestClient
import app.main as main
from app.main import app

def test_dashboard_and_health():
    client=TestClient(app)
    assert client.get("/health").json()["trading"]=="DISABLED"
    assert "Independent Market Intelligence" in client.get("/").text

def test_health_exposes_deployed_revision_metadata_without_secrets(monkeypatch):
    monkeypatch.setenv("IMI_BUILD_VERSION", "IMI-test-build")
    monkeypatch.setenv("IMI_DEPLOYED_GIT_SHA", "abc123def456")
    monkeypatch.setenv("IMI_DEPLOYED_BRANCH", "independent-market-intelligence/bootstrap")
    monkeypatch.setenv("IMI_DEPLOYED_AT_UTC", "2026-12-27T06:00:00Z")
    monkeypatch.setenv("IMI_API_TOKEN", "DO_NOT_EXPOSE_THIS_TOKEN")
    result = TestClient(app).get("/health").json()
    assert result["build_version"] == "IMI-test-build"
    assert result["build_commit"] == "abc123def456"
    assert result["deployment_branch"] == "independent-market-intelligence/bootstrap"
    assert result["deployed_at_utc"] == "2026-12-27T06:00:00Z"
    assert "DO_NOT_EXPOSE_THIS_TOKEN" not in str(result)


def test_operations_readiness_api_is_diagnostic_and_fail_closed(monkeypatch):
    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setattr(main, "API_TOKEN", "")
    client = TestClient(app)
    response = client.get("/api/operations/readiness")
    assert response.status_code == 401


def test_signal_emission_api_is_disabled(monkeypatch):
    class NoWriteStore:
        def add(self, payload):
            raise AssertionError("signal store must never be called")
    monkeypatch.setattr(main, "STORE", NoWriteStore())
    client=TestClient(app)
    r=client.post("/api/signals",json={"family":"SCALP","symbol":"EURUSD",
        "direction":"WAIT","data_status":"NO_DATA"})
    assert r.status_code==403
    assert "Signal emission is disabled" in r.json()["detail"]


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
                "oos_aligned_returns":[[i, samples_by_family[family][i]
                    if i < len(samples_by_family[family]) else 0.0] for i in range(24)],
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
    assert result["family_comparison"]["method"]=="paired_common_timeline_circular_block_bootstrap"
    assert result["family_comparison"]["aligned_oos_bar_count"]==24
    assert len(result["family_comparison"]["pairwise_comparisons"])==6
    assert len(result["results"])==4
    assert len(persisted)==4
    assert all("oos_return_samples" not in item and
               "oos_aligned_returns" not in item for item in persisted)


def test_legacy_walk_forward_rejects_confirmatory_assessment_without_frozen_parameter_grid(monkeypatch,tmp_path):
    import app.main as main
    from app.research.study_registry import StudyRegistry

    studies=StudyRegistry(str(tmp_path/"confirmatory-blocked.sqlite3"))
    prereg=studies.preregister(study_name="Adaptive grid must not confirm",
        hypothesis_count=6,planned_looks=1,
        hypothesis_ids=["SCALP__VS__SWING","SCALP__VS__MULTI_DAY",
                        "SCALP__VS__FUTURE_TURNING_POINT","SWING__VS__MULTI_DAY",
                        "SWING__VS__FUTURE_TURNING_POINT","MULTI_DAY__VS__FUTURE_TURNING_POINT"])
    monkeypatch.setattr(main,"STUDIES",studies)
    class Experiments:
        def list(self,limit=500):
            return []
        def save(self,result):
            return result
    monkeypatch.setattr(main,"EXPERIMENTS",Experiments())
    monkeypatch.setattr(main,"next_parameter_generation",lambda family,history:[(3,6)])
    monkeypatch.setattr(main,"evaluate_walk_forward",lambda snapshot,family,**kwargs:{
        "family":family,"status":"RESEARCH_ONLY","oos_trades":12,
        "oos_return_samples":[0.001*((i%5)-2) for i in range(12)]})
    candles=[{"open":1.0,"high":1.1,"low":0.9,"close":1.0,"timestamp":i}
             for i in range(120)]
    payload={"symbol":"EURUSD","timeframe":"M5","source":"licensed-test-feed",
        "source_timestamp":"2026-12-19T23:59:00Z","snapshot_id":"confirmatory-api",
        "candles":candles,"spread_bps":1.0,"commission_bps":0.5,
        "slippage_bps":1.0,"swap_bps":0.5,"folds":3,"min_oos_trades":1,
        "confirmatory_study_id":prereg["study_id"],"confirmatory_look_number":1}
    response=TestClient(main.app).post("/api/research/evaluate",json=payload)
    assert response.status_code==422
    assert "parameter-generation grid is not frozen" in response.json()["detail"]
    assert studies.list()[0]["assessment_count"]==0


def test_confirmatory_assessment_rejects_mismatched_preregistered_hypotheses(monkeypatch,tmp_path):
    import app.main as main
    from app.research.study_registry import StudyRegistry

    studies=StudyRegistry(str(tmp_path/"mismatch.sqlite3"))
    prereg=studies.preregister(study_name="Wrong family hypotheses",
        hypothesis_count=1,planned_looks=1,hypothesis_ids=["SCALP_ONLY"])
    monkeypatch.setattr(main,"STUDIES",studies)
    from app.main import _confirmatory_assessment
    comparison={"status":"RESEARCH_ONLY","pairwise_comparisons":[
        {"family_a":"SCALP","family_b":"SWING","two_sided_bootstrap_p_value":0.2}]}
    with pytest.raises(main.HTTPException) as exc:
        _confirmatory_assessment(prereg["study_id"],1,comparison)
    assert exc.value.status_code==422
