from fastapi.testclient import TestClient
from app.main import app

def test_power_api_requires_preregistration_before_assessment():
    client=TestClient(app)
    created=client.post("/api/research/power/preregister",json={
        "standard_deviation_bps":12.0,
        "minimum_detectable_effect_bps":2.5,
        "alpha":0.05,
        "target_power":0.8,
        "temporal_design_effect":1.5,
        "cluster_design_effect":1.2,
        "cluster_size":5,
        "intracluster_correlation":0.1
    })
    assert created.status_code==200
    prereg=created.json()
    assert prereg["status"]=="PREREGISTERED_BEFORE_FINAL_OOS_ASSESSMENT"
    assert prereg["initial_plan"]["assumptions_preregistered"] is True

    missing=client.post("/api/research/power/not-a-real-id/assess",json={"observed_n":10})
    assert missing.status_code==404

    assessed=client.post(f"/api/research/power/{prereg['analysis_id']}/assess",
                         json={"observed_n":20})
    assert assessed.status_code==200
    result=assessed.json()["assessment"]
    assert result["analysis_id"]==prereg["analysis_id"]
    assert result["sample_requirement_met"] is False
    assert result["required_raw_n"] >= prereg["initial_plan"]["required_raw_n"]


def test_power_api_checks_observed_cluster_alignment():
    client=TestClient(app)
    prereg=client.post("/api/research/power/preregister",json={
        "standard_deviation_bps":10,
        "minimum_detectable_effect_bps":2
    }).json()
    response=client.post(f"/api/research/power/{prereg['analysis_id']}/assess",
                         json={"observed_n":3,"observed_returns_bps":[1,2,3],
                               "cluster_ids":["a","b"]})
    assert response.status_code==422
