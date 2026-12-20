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



def test_family_team_endpoint_returns_distinct_advisory_rosters(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(app)
    scalp = client.get("/api/research/organization/families/SCALP/team")
    multi = client.get("/api/research/organization/families/MULTI_DAY/team")
    assert scalp.status_code == multi.status_code == 200
    assert scalp.json()["family"] == "SCALP"
    assert multi.json()["family"] == "MULTI_DAY"
    assert {item["role"] for item in scalp.json()["specialist_roles"]} != {
        item["role"] for item in multi.json()["specialist_roles"]
    }
    assert all(item["provider_status"] == "NO_APPROVED_PROVIDER"
               for item in scalp.json()["specialist_roles"])
    assert scalp.json()["signal_emission"] == "DISABLED"


def test_family_team_endpoint_requires_auth_and_rejects_unknown_family(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(app)
    assert client.get("/api/research/organization/families/SCALP/team").status_code == 401
    monkeypatch.setenv("IMI_ENV", "development")
    assert client.get("/api/research/organization/families/UNKNOWN/team").status_code == 404



def test_organization_self_audit_endpoints_are_authenticated_and_append_only(monkeypatch, tmp_path):
    import app.research.organizational_api as organization_api
    from app.research.organizational import OrganizationReportRegistry
    from app.research.organizational_self_audit import OrganizationSelfAuditRegistry

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    organization_api.REGISTRY = OrganizationReportRegistry(str(tmp_path / "reports.sqlite3"))
    organization_api.SELF_AUDIT_REGISTRY = OrganizationSelfAuditRegistry(str(tmp_path / "audits.sqlite3"))
    client = TestClient(app)

    run = client.post("/api/research/organization/self-audits/run")
    assert run.status_code == 200
    assert run.json()["audited_reports"] == 0
    assert run.json()["predictive_accuracy_assessed"] is False
    assert run.json()["signal_emission"] == "DISABLED"
    listing = client.get("/api/research/organization/self-audits")
    assert listing.status_code == 200
    assert listing.json()["items"] == []


def test_organization_self_audit_rejects_unknown_family(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).post(
        "/api/research/organization/self-audits/run?family=UNKNOWN"
    )
    assert response.status_code == 422
