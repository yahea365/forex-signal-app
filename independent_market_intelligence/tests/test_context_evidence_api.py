from datetime import datetime, timezone, timedelta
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
