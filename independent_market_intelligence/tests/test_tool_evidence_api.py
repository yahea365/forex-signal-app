from fastapi.testclient import TestClient
import app.main as main
from app.main import app
from app.research.tool_evidence_registry import ToolEvidenceRegistry


def test_tool_evidence_api_append_and_segment_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TOOL_EVIDENCE",
                        ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite")))
    client = TestClient(app)
    record = {
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "tool": "indicator-a", "effective_oos_n": 50,
        "independent_date_clusters": 14, "net_expectancy_lcb_bps": 0.2,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
    }
    posted = client.post("/api/research/tools/evidence", json={"evidence": record})
    assert posted.status_code == 200
    assert posted.json()["promotion"] == "FORBIDDEN"
    listed = client.get("/api/research/tools/evidence",
                         params={"family": "SCALP", "session": "LONDON"})
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["evidence"]["tool"] == "indicator-a"


def test_tool_evidence_api_rejects_raw_data_and_invalid_input(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TOOL_EVIDENCE",
                        ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite")))
    client = TestClient(app)
    r = client.post("/api/research/tools/evidence",
                    json={"evidence": {"family": "SCALP", "returns": [1, 2]}})
    assert r.status_code == 422


def test_tool_evidence_api_reports_validation_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TOOL_EVIDENCE",
                        ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite")))
    client = TestClient(app)
    r = client.post("/api/research/tools/evidence", json={"evidence": {"family": "SCALP"}})
    assert r.status_code == 422
