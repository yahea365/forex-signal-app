from fastapi.testclient import TestClient

def test_scientific_evidence_endpoint_persists_fail_closed_assessment(monkeypatch, tmp_path):
    import app.main as main
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS",
        ScientificAssessmentRegistry(str(tmp_path / "scientific.sqlite3")))
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "trusted-feed")
    payload = {
        "artifact": {
            "method_id": "unvalidated-proposal",
            "method_sha256": "a" * 64,
            "dsl_version": "imi-dsl-v1",
            "mathematical_checks": {"bounded": True},
            "source": "untrusted-feed",
            "source_license_ref": "",
            "provider_dataset_id": "",
            "snapshot_sha256": "b" * 64,
            "timestamps": [],
            "gross_returns_bps": [],
            "net_returns_bps": [],
            "costs_bps": {"spread": 0, "commission": 0, "slippage": 0, "swap": 0},
            "folds": []
        },
        "preregistration": {}
    }
    client = TestClient(main.app)
    response = client.post("/api/research/scientific-assessments", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "RESEARCH_ONLY_BLOCKED"
    assert result["promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"
    assert result["artifact_authenticity"] == "NOT_INDEPENDENTLY_VERIFIED"
    listing = client.get("/api/research/scientific-assessments")
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 1
