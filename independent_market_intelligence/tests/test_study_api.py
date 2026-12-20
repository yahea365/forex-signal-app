from fastapi.testclient import TestClient

from app import main
from app.research.study_registry import StudyRegistry


def test_study_preregistration_and_assessment_api(monkeypatch,tmp_path):
    monkeypatch.setattr(main,"STUDIES",StudyRegistry(str(tmp_path/"api-studies.sqlite3")))
    client=TestClient(main.app)
    created=client.post("/api/research/studies/preregister",json={
        "study_name":"GBPUSD confirmatory study","hypothesis_count":2,
        "planned_looks":4,"familywise_alpha":0.05,"correction":"holm",
        "hypothesis_ids":["main_edge","benchmark_gap"]})
    assert created.status_code==200
    study=created.json()
    assert study["status"]=="PREREGISTERED_BUT_ASSESSMENT_BLOCKED_PENDING_EVIDENCE_BINDING"
    assert study["assessment_api_enabled"] is False
    assessed=client.post(f"/api/research/studies/{study['study_id']}/assess",
        json={"look_number":1,"p_values":[0.001,0.03]})
    assert assessed.status_code==403
    assert "Caller-supplied p-values are not accepted" in assessed.json()["detail"]
    assert client.get("/api/research/studies").json()["items"][0]["assessment_count"]==0
    assert client.post("/api/research/studies/missing/assess",
        json={"look_number":1,"p_values":[0.01]}).status_code==403


def test_study_api_rejects_hypothesis_count_mismatch(monkeypatch,tmp_path):
    monkeypatch.setattr(main,"STUDIES",StudyRegistry(str(tmp_path/"api-studies.sqlite3")))
    client=TestClient(main.app)
    study=client.post("/api/research/studies/preregister",json={
        "study_name":"test study","hypothesis_count":2,"planned_looks":1}).json()
    response=client.post(f"/api/research/studies/{study['study_id']}/assess",
        json={"look_number":1,"p_values":[0.01]})
    assert response.status_code==403


def test_legacy_walk_forward_confirmatory_assessment_is_blocked_without_frozen_parameter_grid():
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        main._confirmatory_assessment("study-id", 1, {
            "status": "RESEARCH_ONLY",
            "pairwise_comparisons": [],
        })
    assert error.value.status_code == 422
    assert "parameter-generation grid is not frozen" in error.value.detail
