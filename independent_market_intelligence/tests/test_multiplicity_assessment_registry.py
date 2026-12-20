from fastapi.testclient import TestClient


def test_multiplicity_assessment_api_persists_immutable_audit_receipt(monkeypatch, tmp_path):
    import app.main as main
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry

    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS",
        ScientificAssessmentRegistry(str(tmp_path / "scientific.sqlite")))
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
        MultiplicityFamilyRegistry(str(tmp_path / "families.sqlite")))
    ledger_path = str(tmp_path / "assessments.sqlite")
    monkeypatch.setattr(main, "MULTIPLICITY_ASSESSMENTS",
        MultiplicityAssessmentRegistry(ledger_path))
    client = TestClient(main.app)
    spec = {"contract_version":"imi-multiplicity-prereg-v1",
        "correction_method":"bonferroni","alpha":0.05,
        "hypothesis_ids":["h1","h2"],
        "selection_protocol":"Freeze all two candidates before results."}
    family = client.post("/api/research/multiplicity-families",
        json={"specification":spec}).json()
    gates = {"mathematical_validity":True,"data_sufficiency":True,
             "temporal_oos":True,"net_economic_validity":True,
             "statistical_validity":False}
    first = main.SCIENTIFIC_ASSESSMENTS.append({
        "artifact_sha256":"1"*64,"preregistration_sha256":"a"*64,
        "status":"RESEARCH_ONLY_BLOCKED","gates":gates,
        "registered_preregistration_id":"registered-h1","primary_hypothesis_id":"h1",
        "multiplicity_family_preregistration_id":family["family_id"],
        "multiplicity_family_preregistration_sha256":family["spec_sha256"],
        "details":{"raw_p_value_one_sided":0.01}})
    second = main.SCIENTIFIC_ASSESSMENTS.append({
        "artifact_sha256":"2"*64,"preregistration_sha256":"b"*64,
        "status":"RESEARCH_ONLY_BLOCKED","gates":gates,
        "registered_preregistration_id":"registered-h2","primary_hypothesis_id":"h2",
        "multiplicity_family_preregistration_id":family["family_id"],
        "multiplicity_family_preregistration_sha256":family["spec_sha256"],
        "details":{"raw_p_value_one_sided":0.4}})
    candidates = [
        {"hypothesis_id":"h1","p_value":0.01,"evidence_sha256":"1"*64,
         "scientific_assessment_id":first["assessment_id"]},
        {"hypothesis_id":"h2","p_value":0.4,"evidence_sha256":"2"*64,
         "scientific_assessment_id":second["assessment_id"]},
    ]
    assessed = client.post("/api/research/multiplicity-families/assess",
        json={"family_id":family["family_id"],"candidates":candidates})
    assert assessed.status_code == 200, assessed.text
    receipt = assessed.json()
    assert receipt["immutable"] is True
    assert receipt["input_sha256"] and receipt["result_sha256"]
    listed = client.get("/api/research/multiplicity-assessments",
        params={"family_id":family["family_id"]})
    assert listed.status_code == 200
    assert listed.json()["items"][0]["assessment_id"] == receipt["assessment_id"]
    assert listed.json()["items"][0]["result_sha256"] == receipt["result_sha256"]
    forged = [dict(candidates[0], p_value=0.02), candidates[1]]
    rejected = client.post("/api/research/multiplicity-families/assess",
        json={"family_id":family["family_id"],"candidates":forged})
    assert rejected.status_code == 422



def test_multiplicity_assessment_ledger_detects_tampering(tmp_path):
    import sqlite3
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    ledger = MultiplicityAssessmentRegistry(str(tmp_path / "ledger.sqlite"))
    result = {"promotion":"FORBIDDEN","signal_emission":"DISABLED"}
    receipt = ledger.append("family-1","a"*64,[{"id":"candidate"}],result)
    with sqlite3.connect(ledger.path) as db:
        try:
            db.execute("UPDATE multiplicity_assessments SET result_json=? WHERE assessment_id=?",
                ('{"promotion":"ALLOWED"}',receipt["assessment_id"]))
        except sqlite3.IntegrityError as exc:
            assert "append-only" in str(exc)
        else:
            raise AssertionError("database must reject updates")
        db.execute("DROP TRIGGER multiplicity_assessments_no_update")
        db.execute("UPDATE multiplicity_assessments SET result_json=? WHERE assessment_id=?",
            ('{"promotion":"ALLOWED"}',receipt["assessment_id"]))
    try:
        ledger.list()
    except RuntimeError as exc:
        assert "integrity" in str(exc)
    else:
        raise AssertionError("out-of-band tampering must be detected")


def test_multiplicity_assessment_get_returns_only_integrity_verified_record(tmp_path):
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    ledger = MultiplicityAssessmentRegistry(str(tmp_path / "lookup.sqlite"))
    result = {"family_complete": True, "promotion": "FORBIDDEN",
              "signal_emission": "DISABLED"}
    stored = ledger.append("family-1", "c" * 64,
                           [{"hypothesis_id": "h1"}, {"hypothesis_id": "h2"}], result)
    loaded = ledger.get(stored["assessment_id"])
    assert loaded["result_sha256"] == stored["result_sha256"]
    assert loaded["family_spec_sha256"] == "c" * 64
    assert len(loaded["candidates"]) == 2
    assert loaded["immutable"] is True
