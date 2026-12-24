import os

from fastapi.testclient import TestClient

from app.main import app


def test_organization_manifest_requires_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).get("/api/research/organization/manifest")
    assert response.status_code == 401


def test_organization_manifest_exposes_five_families_without_trade_authority(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).get("/api/research/organization/manifest")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload["families"]) == {
        "SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT", "INDEPENDENT_AI"
    }
    assert payload["organizational_family_count"] == 5
    assert payload["families"]["INDEPENDENT_AI"]["risk_exit_unit"] is None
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


def test_organization_status_reports_each_family_and_real_blockers(monkeypatch, tmp_path):
    import app.research.organizational_api as organization_api
    from app.research.organizational import OrganizationReportRegistry, FamilyExitPlanRegistry
    from app.research.organizational_self_audit import OrganizationSelfAuditRegistry

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.delenv("IMI_MARKET_DATA_URL", raising=False)
    monkeypatch.setattr(organization_api, "REGISTRY", OrganizationReportRegistry(str(tmp_path / "reports.sqlite3")))
    monkeypatch.setattr(organization_api, "SELF_AUDIT_REGISTRY", OrganizationSelfAuditRegistry(str(tmp_path / "audits.sqlite3")))
    monkeypatch.setattr(organization_api, "EXIT_REGISTRIES", {
        family: FamilyExitPlanRegistry(str(tmp_path / f"{family}.sqlite3"), family)
        for family in ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
    })

    response = TestClient(app).get("/api/research/organization/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["organization_state"] == "SHADOW_RESEARCH_ONLY"
    assert payload["organizational_family_count"] == 5
    assert payload["independent_ai_family"]["provider_status"] == "NOT_CONNECTED"
    assert payload["independent_ai_family"]["signal_emission"] == "DISABLED"
    assert payload["operational_state"] == "BLOCKED_NO_APPROVED_LIVE_DATA_CONFIGURATION"
    assert set(payload["families"]) == {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
    assert all(item["manager_reports_observed"] == 0 for item in payload["families"].values())
    assert payload["status_count_limit_per_family"] == 2000
    assert payload["family_reports_observed_last_2000_per_family"] == 0
    assert payload["exit_plans_observed_last_2000_per_family"] == 0
    assert all(item["exit_plans_observed_last_2000"] == 0 for item in payload["families"].values())
    assert all(item["count_scope"] == "MOST_RECENT_2000_RECORDS_PER_FAMILY"
               for item in payload["families"].values())
    assert all(item["external_specialists"] == "NOT_CONNECTED" for item in payload["families"].values())
    assert payload["readiness"]["configured"]["generic_market_data_adapter_configured"] is False
    assert payload["execution"]["signal_emission"] == "DISABLED"
    assert payload["status_is_diagnostic_only"] is True


def test_organization_status_requires_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    assert TestClient(app).get("/api/research/organization/status").status_code == 401



def test_weekly_quality_office_api_returns_owner_and_chief_report(monkeypatch):
    from app.research import organizational_api

    class EmptyReportRegistry:
        def list(self, family=None, limit=100):
            return []

    class EmptyAuditRegistry:
        def append(self, receipt):
            return {"audit_id": receipt["audit_id"]}

    class EmptyQualityRegistry:
        def append(self, report):
            return {"report_id": "weekly-test-id", "report_sha256": "b" * 64}

        def list(self, limit=52):
            return []

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setattr(organizational_api, "REGISTRY", EmptyReportRegistry())
    monkeypatch.setattr(organizational_api, "SELF_AUDIT_REGISTRY", EmptyAuditRegistry())
    monkeypatch.setattr(organizational_api, "QUALITY_OFFICE_REGISTRY", EmptyQualityRegistry())
    response = TestClient(app).post("/api/research/organization/quality-office/weekly/run")
    assert response.status_code == 200
    payload = response.json()
    assert payload["report_id"] == "weekly-test-id"
    assert payload["organization_status"] == "SHADOW_RESEARCH_ONLY"
    assert payload["management_summary"]["predictive_accuracy_assessed"] is False
    assert payload["families"]["SCALP"]["status"] == "NO_WEEKLY_EVIDENCE"


def test_weekly_quality_office_api_requires_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).post("/api/research/organization/quality-office/weekly/run")
    assert response.status_code == 401



def test_chief_inbox_unifies_manager_reports_audits_and_quality_reviews(monkeypatch):
    from app.research import organizational_api

    class Reports:
        def list(self, family=None, limit=100):
            return [{
                "report_id": "FMR-1", "recorded_at": "2026-12-20T10:00:00+00:00",
                "family": "SCALP", "manager_status": "REVIEW_COMPLETE_WITH_SCANNER_GAPS",
                "manager_recommendation": "FOR_CHIEF_REVIEW_WITH_SCANNER_GAPS",
                "candidate": {"direction": "BUY"}, "scanner_review": {"suite_status": "PARTIAL"},
                "tool_recommendations": [{"tool_id": "TOOL-1"}],
                "invention_feedback": [{"invention_id": "INV-1"}],
                "research_needs": [{"need_id": "NEED-1"}], "specialist_dissent": [],
                "risk_exit_review": {"status": "RESEARCH_PLAN_AVAILABLE"},
                "gate_result": {"approved": False},
            }]

    class Audits:
        def list(self, limit=100):
            return [{"audit_id": "AUD-1", "recorded_at": "2026-12-20T11:00:00+00:00",
                     "family": "SCALP", "status": "NOT_READY_BLOCKING_FINDINGS"}]

    class Quality:
        def list(self, limit=52):
            return [{"report_id": "WQO-1", "generated_at": "2026-12-20T12:00:00+00:00",
                     "management_summary": {"families_requiring_correction": 2}}]

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setattr(organizational_api, "REGISTRY", Reports())
    monkeypatch.setattr(organizational_api, "SELF_AUDIT_REGISTRY", Audits())
    monkeypatch.setattr(organizational_api, "QUALITY_OFFICE_REGISTRY", Quality())
    response = TestClient(app).get("/api/research/organization/chief/inbox")
    assert response.status_code == 200
    payload = response.json()
    assert payload["recipient"] == "CHIEF-DECISION-ENGINEER-001"
    event_types = {item["event_type"] for item in payload["items"]}
    assert {
        "FAMILY_MANAGER_REPORT", "INDEPENDENT_ORGANIZATION_AUDIT",
        "WEEKLY_QUALITY_OFFICE_REVIEW",
    } <= event_types
    manager_item = next(item for item in payload["items"]
                        if item["event_type"] == "FAMILY_MANAGER_REPORT")
    assert manager_item["summary"]["tool_recommendations"][0]["tool_id"] == "TOOL-1"
    assert manager_item["summary"]["invention_feedback"][0]["invention_id"] == "INV-1"
    assert manager_item["priority"] == "HIGH"
    assert payload["delivery_semantics"] == "AUTHENTICATED_PULL_INBOX_NOT_PUSH_EMAIL_OR_CHAT"


def test_chief_inbox_requires_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).get("/api/research/organization/chief/inbox")
    assert response.status_code == 401


def test_tool_specialization_registry_api_is_contextual_and_requires_chief_promotion(monkeypatch, tmp_path):
    from app.research import organizational_api
    from app.research.tool_specialization import ToolSpecializationRegistry

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setattr(
        organizational_api, "TOOL_SPECIALIZATION_REGISTRY",
        ToolSpecializationRegistry(str(tmp_path / "tool-specialization.sqlite3")),
    )
    client = TestClient(app)
    profile = {
        "tool_id": "TOOL-MOMENTUM-001",
        "symbol": "EURUSD",
        "pair_families": ["MAJORS"],
        "family": "SCALP",
        "horizon": "SCALP",
        "session": "LONDON",
        "regime": "TRENDING",
        "event_context": "NO_EVENT",
        "event_type": "NONE",
        "profile_label": "EURUSD London trend momentum",
        "profile_version": "1.0.0",
    }
    created = client.post("/api/research/organization/tools/profiles", json=profile)
    assert created.status_code == 200
    created_payload = created.json()
    assert created_payload["tool_id"] == "TOOL-MOMENTUM-001"
    assert created_payload["activation"] == "NOT_AUTHORIZED"
    assert created_payload["chief_approval_required"] is True

    listed = client.get("/api/research/organization/tools/profiles?tool_id=TOOL-MOMENTUM-001")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1

    context = {
        "symbol": "EURUSD", "pair_families": ["MAJORS"],
        "family": "SCALP", "horizon": "SCALP", "session": "LONDON",
        "regime": "TRENDING", "event_context": "NO_EVENT", "event_type": "NONE",
    }
    selected = client.post("/api/research/organization/tools/select", json={"context": context})
    assert selected.status_code == 200
    assert selected.json()["selection_status"] == "BASELINE_ONLY_NO_QUALIFIED_SPECIALIST"
    assert selected.json()["automatic_tool_promotion"] == "DISABLED"
    assert selected.json()["chief_approval_required_before_family_adoption"] is True


def test_tool_specialization_api_requires_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    response = TestClient(app).get("/api/research/organization/tools/profiles")
    assert response.status_code == 401
