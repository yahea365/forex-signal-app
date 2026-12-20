import os

from fastapi.testclient import TestClient

from app.main import app


def test_organization_manifest_requires_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).get("/api/research/organization/manifest")
    assert response.status_code == 401


def test_organization_manifest_exposes_four_families_without_trade_authority(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).get("/api/research/organization/manifest")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload["families"]) == {
        "SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"
    }
    assert payload["governance"]["signal_emission"] == "DISABLED"
    assert payload["governance"]["broker_and_order_routing"] == "DISABLED"


def test_family_exit_policy_endpoint_is_separate_and_research_only(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(app)
    scalp = client.get("/api/research/organization/families/SCALP/exit-policy")
    swing = client.get("/api/research/organization/families/SWING/exit-policy")
    assert scalp.status_code == swing.status_code == 200
    assert scalp.json()["unit_id"] != swing.json()["unit_id"]
    assert scalp.json()["policy_version"] != swing.json()["policy_version"]
    assert scalp.json()["validation_status"] == "UNVALIDATED_RESEARCH_POLICY"
    assert scalp.json()["trading"] == "DISABLED"



def test_family_exit_plan_api_keeps_ledgers_separate(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(app)
    scalp = client.get("/api/research/organization/families/SCALP/exit-plans")
    swing = client.get("/api/research/organization/families/SWING/exit-plans")
    assert scalp.status_code == swing.status_code == 200
    assert scalp.json()["family"] == "SCALP"
    assert swing.json()["family"] == "SWING"
    assert all(item["family"] == "SCALP" for item in scalp.json()["items"])
    assert all(item["family"] == "SWING" for item in swing.json()["items"])
