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
    assert assessed.json()["result"]["family_preregistration_sha256"] == created.json()["spec_sha256"]
    assert assessed.json()["result"]["promotion"] == "FORBIDDEN"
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
        json={"family_id": "unknown", "candidates": [\n            {"hypothesis_id": "m1", "p_value": 0.01, "evidence_sha256": "a" * 64},\n            {"hypothesis_id": "m2", "p_value": 0.02, "evidence_sha256": "b" * 64},\n        ]})
    assert response.status_code == 404


def test_assessment_api_fails_closed_when_preregistration_digest_is_corrupt(monkeypatch, tmp_path):
    import sqlite3
    import app.main as main
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry

    path = str(tmp_path / "corrupt-family.sqlite")
    registry = MultiplicityFamilyRegistry(path)
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES", registry)
    spec = {
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm",
        "alpha": 0.05,
        "hypothesis_ids": ["m1", "m2"],
        "selection_protocol": "Freeze the full family before observing results.",
    }
    receipt = registry.append(spec)
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER multiplicity_families_no_update")
        db.execute("UPDATE multiplicity_families SET spec_json=? WHERE family_id=?",
                   ('{"tampered":true}', receipt["family_id"]))

    response = TestClient(main.app).post(
        "/api/research/multiplicity-families/assess",
        json={"family_id": receipt["family_id"], "candidates": [
            {"hypothesis_id": "m1", "p_value": 0.01, "evidence_sha256": "a" * 64},
            {"hypothesis_id": "m2", "p_value": 0.02, "evidence_sha256": "b" * 64},
        ]},
    )
    assert response.status_code == 500
    assert "integrity check failed" in response.json()["detail"]
