from fastapi.testclient import TestClient

from app.main import app


def _payload():
    return {
        "source": "QWEN_OLLAMA",
        "model": "qwen2.5-coder:3b",
        "runtime": "OLLAMA_LOCAL",
        "audited_commit": "a" * 40,
        "report_sha256": "b" * 64,
        "report_ref": "https://github.com/yahea365/forex-signal-app/actions/runs/123",
        "summary": "Qwen source audit completed; high-priority findings require Chief review.",
        "status": "COMPLETED",
        "scope": "IMI_ONLY",
        "severity_counts": {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 0, "LOW": 0},
        "severity_counts_status": "COMPUTED",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "code_changes": "NONE",
        "chief_review_required": True,
    }


def test_qwen_audit_report_is_registered_and_visible_in_chief_inbox(monkeypatch, tmp_path):
    import app.research.organizational_api as organization_api
    from app.research.chief_ai_audit_registry import ChiefAIAuditReportRegistry

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    organization_api.CHIEF_AI_AUDIT_REGISTRY = ChiefAIAuditReportRegistry(
        str(tmp_path / "chief-ai-audits.sqlite3")
    )
    client = TestClient(app)

    submitted = client.post(
        "/api/research/organization/chief/ai-audit-reports", json=_payload()
    )
    assert submitted.status_code == 200
    receipt = submitted.json()
    assert receipt["review_status"] == "PENDING_CHIEF_REVIEW"
    assert receipt["signal_emission"] == "DISABLED"
    assert receipt["trading"] == "DISABLED"

    listing = client.get("/api/research/organization/chief/ai-audit-reports")
    assert listing.status_code == 200
    assert listing.json()["items"][0]["report_id"] == receipt["report_id"]

    inbox = client.get("/api/research/organization/chief/inbox")
    assert inbox.status_code == 200
    event = next(
        item for item in inbox.json()["items"]
        if item["event_type"] == "AI_SYSTEM_AUDIT_REPORT"
    )
    assert event["event_id"] == receipt["report_id"]
    assert event["family"] == "AI"
    assert event["priority"] == "HIGH"
    assert event["summary"]["review_status"] == "PENDING_CHIEF_REVIEW"
    assert event["summary"]["report_ref"] == _payload()["report_ref"]


def test_chief_ai_audit_report_endpoints_require_authentication(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(app)
    assert client.get("/api/research/organization/chief/ai-audit-reports").status_code == 401
    assert client.post(
        "/api/research/organization/chief/ai-audit-reports", json=_payload()
    ).status_code == 401


def test_chief_ai_audit_report_endpoint_rejects_execution_authority(monkeypatch, tmp_path):
    import app.research.organizational_api as organization_api
    from app.research.chief_ai_audit_registry import ChiefAIAuditReportRegistry

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    organization_api.CHIEF_AI_AUDIT_REGISTRY = ChiefAIAuditReportRegistry(
        str(tmp_path / "chief-ai-audits.sqlite3")
    )
    payload = _payload()
    payload["signal_emission"] = "ENABLED"
    response = TestClient(app).post(
        "/api/research/organization/chief/ai-audit-reports", json=payload
    )
    assert response.status_code == 422
