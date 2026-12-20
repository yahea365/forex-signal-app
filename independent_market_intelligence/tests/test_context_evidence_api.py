from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.research.context_evidence import canonical_sha256
from app.research.context_registry import ContextEvidenceRegistry
import app.main as main


def api_news_envelope():
    now=datetime.now(timezone.utc)
    payload=[{"id":"api-event","title":"Employment release","impact":"HIGH",
        "currencies":["USD"],"event_at":(now+timedelta(hours=1)).isoformat(),
        "released":False}]
    return {"kind":"NEWS","provider_id":"approved-news",
        "source_license_ref":"contract:verified","dataset_id":"news-dataset-1",
        "observed_at":(now-timedelta(minutes=1)).isoformat(),
        "payload":payload,"payload_sha256":canonical_sha256(payload)}


def test_context_evidence_api_validates_persists_and_retrieves(monkeypatch,tmp_path):
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES","approved-news")
    monkeypatch.setattr(main,"CONTEXT_EVIDENCE",ContextEvidenceRegistry(str(tmp_path/"ctx.sqlite3")))
    client=TestClient(main.app)
    response=client.post("/api/research/context-evidence",json={"envelope":api_news_envelope()})
    assert response.status_code==200,response.text
    receipt=response.json()
    assert receipt["storage"]=="APPENDED"
    assert receipt["promotion"]=="FORBIDDEN"
    get=client.get("/api/research/context-evidence/"+receipt["evidence_sha256"])
    assert get.status_code==200
    assert get.json()["evidence_sha256"]==receipt["evidence_sha256"]
    assert client.get("/api/research/context-evidence?kind=NEWS").status_code==200


def test_context_evidence_api_rejects_unapproved_provider(monkeypatch,tmp_path):
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES","")
    monkeypatch.setattr(main,"CONTEXT_EVIDENCE",ContextEvidenceRegistry(str(tmp_path/"ctx.sqlite3")))
    response=TestClient(main.app).post("/api/research/context-evidence",
                                       json={"envelope":api_news_envelope()})
    assert response.status_code==422
    assert "operator-approved" in response.json()["detail"]


def test_provider_context_api_uses_configured_adapter_and_persists(monkeypatch,tmp_path):
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES","approved-news")
    monkeypatch.setattr(main,"CONTEXT_EVIDENCE",ContextEvidenceRegistry(str(tmp_path/"ctx-provider.sqlite3")))
    monkeypatch.setattr(main,"fetch_context_envelope",lambda kind: api_news_envelope())
    response=TestClient(main.app).post("/api/data/provider/context?kind=NEWS")
    assert response.status_code==200,response.text
    assert response.json()["storage"]=="APPENDED"


def test_provider_context_api_returns_503_when_provider_unconfigured(monkeypatch):
    from app.data.context_provider_client import ContextProviderNotConfigured
    monkeypatch.setattr(main,"fetch_context_envelope",
                        lambda kind: (_ for _ in ()).throw(ContextProviderNotConfigured("provider not configured")))
    response=TestClient(main.app).post("/api/data/provider/context?kind=NEWS")
    assert response.status_code==503


def test_context_evidence_list_returns_generic_500_on_ledger_integrity_failure(monkeypatch):
    class BrokenRegistry:
        def list(self, limit, kind):
            raise RuntimeError("sensitive internal checksum detail")
    monkeypatch.setattr(main, "CONTEXT_EVIDENCE", BrokenRegistry())
    response = TestClient(main.app).get(
        "/api/research/context-evidence",
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 500
    assert response.json()["detail"] == "Stored context evidence integrity check failed"
    assert "sensitive" not in response.text
