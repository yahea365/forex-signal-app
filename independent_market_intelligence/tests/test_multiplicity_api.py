from fastapi.testclient import TestClient


def test_api_preregisters_complete_family_and_assesses_only_registered_members(monkeypatch, tmp_path):
    import app.main as main
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
        MultiplicityFamilyRegistry(str(tmp_path / "multiplicity.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS",
        ScientificAssessmentRegistry(str(tmp_path / "scientific.sqlite")))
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
    gates = {"mathematical_validity": True, "data_sufficiency": True,
             "temporal_oos": True, "net_economic_validity": True,
             "statistical_validity": False}
    stored = [
        main.SCIENTIFIC_ASSESSMENTS.append({
            "artifact_sha256": digest, "preregistration_sha256": "d" * 64,
            "status": "RESEARCH_ONLY_BLOCKED", "gates": gates,
            "registered_preregistration_id": "registered-" + digest[0],
            "primary_hypothesis_id": "m" + str(("a","b","c").index(digest[0]) + 1),
            "multiplicity_family_preregistration_id": family_id,
            "multiplicity_family_preregistration_sha256": created.json()["spec_sha256"],
            "details": {"raw_p_value_one_sided": p},
        })
        for digest, p in (("a" * 64, 0.001), ("b" * 64, 0.02), ("c" * 64, 0.15))
    ]
    results = [
        {"hypothesis_id": "m1", "p_value": 0.001, "evidence_sha256": "a" * 64,
         "scientific_assessment_id": stored[0]["assessment_id"]},
        {"hypothesis_id": "m2", "p_value": 0.02, "evidence_sha256": "b" * 64,
         "scientific_assessment_id": stored[1]["assessment_id"]},
        {"hypothesis_id": "m3", "p_value": 0.15, "evidence_sha256": "c" * 64,
         "scientific_assessment_id": stored[2]["assessment_id"]},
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
        json={"family_id": "unknown", "candidates": [
            {"hypothesis_id": "m1", "p_value": 0.01, "evidence_sha256": "a" * 64},
            {"hypothesis_id": "m2", "p_value": 0.02, "evidence_sha256": "b" * 64},
        ]})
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
