from fastapi.testclient import TestClient


def test_multiplicity_assessment_api_persists_immutable_audit_receipt(monkeypatch, tmp_path):
    import app.main as main
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry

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
    candidates = [
        {"hypothesis_id":"h1","p_value":0.01,"evidence_sha256":"1"*64},
        {"hypothesis_id":"h2","p_value":0.4,"evidence_sha256":"2"*64},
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
