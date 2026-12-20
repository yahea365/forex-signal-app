from fastapi.testclient import TestClient


def test_api_preregisters_complete_family_and_assesses_only_registered_members(monkeypatch, tmp_path):
    import app.main as main
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
        MultiplicityFamilyRegistry(str(tmp_path / "multiplicity.sqlite")))
    client = TestClient(main.app)
    spec = {
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm",
        "alpha": 0.05,
        "hypothesis_ids": ["m1", "m2", "m3"],
        "selection_protocol": "All candidates defined before opening OOS results.",
    }
    created = client.post("/api/research/multiplicity-families",
                          json={"specification": spec})
    assert created.status_code == 200, created.text
    family_id = created.json()["family_id"]
    results = [
        {"hypothesis_id": "m1", "p_value": 0.001, "evidence_sha256": "a" * 64},
        {"hypothesis_id": "m2", "p_value": 0.02, "evidence_sha256": "b" * 64},
        {"hypothesis_id": "m3", "p_value": 0.15, "evidence_sha256": "c" * 64},
    ]
    assessed = client.post("/api/research/multiplicity-families/assess",
        json={"family_id": family_id, "candidates": results})
    assert assessed.status_code == 200, assessed.text
    assert assessed.json()["family_preregistration_sha256"] == created.json()["spec_sha256"]
    assert assessed.json()["promotion"] == "FORBIDDEN"
    missing = client.post("/api/research/multiplicity-families/assess",
        json={"family_id": family_id, "candidates": results[:2]})
    assert missing.status_code == 422


def test_multiplicity_family_api_rejects_unknown_preregistration(monkeypatch, tmp_path):
    import app.main as main
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
        MultiplicityFamilyRegistry(str(tmp_path / "multiplicity.sqlite")))
    client = TestClient(main.app)
    response = client.post("/api/research/multiplicity-families/assess",
        json={"family_id": "unknown", "candidates": []})
    assert response.status_code == 404
