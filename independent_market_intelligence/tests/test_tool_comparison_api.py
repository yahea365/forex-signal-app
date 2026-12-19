from fastapi.testclient import TestClient

from app.main import app
import app.main as main


def test_tool_comparison_registration_api_uses_stored_snapshot(monkeypatch):
    snapshot = {
        "snapshot_id": "SNAP-API-COMPARE", "symbol": "EURUSD",
        "timeframe": "M15", "checksum_sha256": "a" * 64,
    }
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: snapshot if sid == snapshot["snapshot_id"] else None)
    monkeypatch.setattr(main.TOOL_COMPARISONS, "register", lambda body, stored, dxy: {
        "comparison_id": "CMP-1", "status": "PREREGISTERED_ONE_SHOT",
        "snapshot_id": stored["snapshot_id"],
    })
    response = TestClient(app).post("/api/research/tool-comparisons/register", json={
        "snapshot_id": snapshot["snapshot_id"],
    })
    assert response.status_code == 200
    assert response.json()["comparison_id"] == "CMP-1"


def test_tool_comparison_evaluation_api_requires_registered_protocol_and_snapshot(monkeypatch):
    protocol = {"snapshot_id": "SNAP-API-COMPARE", "dxy_snapshot_id": None}
    snapshot = {
        "snapshot_id": "SNAP-API-COMPARE", "checksum_sha256": "a" * 64,
    }
    monkeypatch.setattr(main.TOOL_COMPARISONS, "get", lambda cid: (protocol, None) if cid == "CMP-1" else None)
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: snapshot if sid == snapshot["snapshot_id"] else None)
    monkeypatch.setattr(main.TOOL_COMPARISONS, "evaluate_once", lambda cid, stored, dxy: {
        "comparison_id": cid, "evaluation_record_status": "EVALUATED_AND_LOCKED",
    })
    response = TestClient(app).post("/api/research/tool-comparisons/CMP-1/evaluate")
    assert response.status_code == 200
    assert response.json()["evaluation_record_status"] == "EVALUATED_AND_LOCKED"


def test_tool_comparison_evaluation_api_returns_404_for_unknown_protocol():
    response = TestClient(app).post("/api/research/tool-comparisons/UNKNOWN/evaluate")
    assert response.status_code == 404
