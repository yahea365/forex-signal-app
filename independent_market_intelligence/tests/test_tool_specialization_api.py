import os

from fastapi.testclient import TestClient

from app.main import app
from app.research.specialization_api import REGISTRY


def _profile():
    return {
        "tool_id": "TOOL-API-TEST-001", "symbol": "EURUSD",
        "pair_families": ["G10_MAJOR"], "family": "SCALP", "horizon": "SCALP",
        "session": "LONDON", "regime": "TRENDING",
        "event_context": "NO_EVENT", "event_type": "UNKNOWN",
    }


def test_specialization_api_is_authenticated_and_research_only(monkeypatch, tmp_path):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(app)
    created = client.post("/api/research/tools/specializations/profiles",
                          json={"profile": _profile()})
    assert created.status_code == 200
    profile = created.json()
    evidence = {
        "profile_id": profile["profile_id"], "tool_id": profile["tool_id"],
        "context": {
            "symbol": "EURUSD", "pair_families": ["G10_MAJOR"],
            "family": "SCALP", "horizon": "SCALP", "session": "LONDON",
            "regime": "TRENDING", "event_context": "NO_EVENT", "event_type": "UNKNOWN",
        },
        "effective_oos_n": 80, "independent_date_clusters": 20,
        "net_expectancy_lcb_bps": 0.4,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
        "evidence_refs": [{"reference": "api-oos-report", "sha256": "b" * 64}],
    }
    stored = client.post("/api/research/tools/specializations/evidence",
                         json={"evidence": evidence})
    assert stored.status_code == 200
    selected = client.post("/api/research/tools/specializations/select", json={
        "context": evidence["context"]
    })
    assert selected.status_code == 200
    payload = selected.json()
    assert payload["eligible_tool_ids"] == ["TOOL-API-TEST-001"]
    assert payload["baseline_retained"] is True
    assert payload["operational_promotion"] == "FORBIDDEN"
    assert payload["signal_emission"] == "DISABLED"


def test_specialization_api_rejects_unauthenticated_production_requests(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.setenv("IMI_API_TOKEN", "test-token")
    client = TestClient(app)
    response = client.get("/api/research/tools/specializations/profiles")
    assert response.status_code == 401
    allowed = client.get("/api/research/tools/specializations/profiles",
                         headers={"Authorization": "Bearer test-token"})
    assert allowed.status_code == 200
