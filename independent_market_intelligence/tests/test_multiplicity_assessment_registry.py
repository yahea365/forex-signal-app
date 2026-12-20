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
        {"hypothesis_id":"h1","evidence_sha256":"1"*64,
         "scientific_assessment_id":first["assessment_id"]},
        {"hypothesis_id":"h2","evidence_sha256":"2"*64,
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



def valid_assessment_payload(family_id="family-1", family_sha="a"*64):
    from app.research.multiple_testing import evaluate_preregistered_family
    candidates = [
        {"hypothesis_id":"h1","evidence_sha256":"1"*64,
         "scientific_assessment_id":"assessment-h1","p_value":0.01},
        {"hypothesis_id":"h2","evidence_sha256":"2"*64,
         "scientific_assessment_id":"assessment-h2","p_value":0.4},
    ]
    result = evaluate_preregistered_family(
        [{"hypothesis_id":item["hypothesis_id"],
          "evidence_sha256":item["evidence_sha256"],
          "p_value":item["p_value"]} for item in candidates],
        method="holm",alpha=0.05,expected_family_ids=["h1","h2"])
    result["family_preregistration_id"] = family_id
    result["family_preregistration_sha256"] = family_sha
    result["assessment_scope"] = "RESEARCH_MULTIPLICITY_SCREEN_ONLY"
    return candidates,result


def test_multiplicity_assessment_ledger_detects_tampering(tmp_path):
    import sqlite3
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    ledger = MultiplicityAssessmentRegistry(str(tmp_path / "ledger.sqlite"))
    candidates,result = valid_assessment_payload()
    receipt = ledger.append("family-1","a"*64,candidates,result)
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


def test_multiplicity_assessment_registry_recomputes_adjusted_values_not_just_digests(tmp_path):
    import hashlib
    import json
    import pytest
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    ledger = MultiplicityAssessmentRegistry(str(tmp_path / "forged-correction.sqlite"))
    candidates,result = valid_assessment_payload()
    result["results"][0]["adjusted_p_value"] = 0.01
    result["results"][0]["reject_null_at_family_alpha"] = True
    payload = dict(result)
    payload.pop("assessment_sha256",None)
    for key in ("family_preregistration_id","family_preregistration_sha256","assessment_scope"):
        payload.pop(key,None)
    result["assessment_sha256"] = hashlib.sha256(
        json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    ).hexdigest()
    with pytest.raises(ValueError,match="adjusted results do not reproduce"):
        ledger.append("family-1","a"*64,candidates,result)


def test_multiplicity_assessment_get_returns_only_integrity_verified_record(tmp_path):
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    ledger = MultiplicityAssessmentRegistry(str(tmp_path / "lookup.sqlite"))
    candidates,result = valid_assessment_payload("family-2","c"*64)
    stored = ledger.append("family-2","c"*64,candidates,result)
    loaded = ledger.get(stored["assessment_id"])
    assert loaded["result_sha256"] == stored["result_sha256"]
    assert loaded["family_spec_sha256"] == "c" * 64
    assert len(loaded["candidates"]) == 2
    assert loaded["immutable"] is True
