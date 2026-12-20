from fastapi.testclient import TestClient


def test_math_verifier_manifest_and_receipts_api(monkeypatch, tmp_path):
    import app.main as main
    from app.research.mathematical_verification_registry import MathematicalVerificationRegistry

    ledger = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    monkeypatch.setattr(main, "MATH_VERIFICATIONS", ledger)
    client = TestClient(main.app)

    manifest = client.get("/api/research/math-verifier")
    assert manifest.status_code == 200
    assert manifest.json()["general_purpose_theorem_prover"] is False
    assert manifest.json()["unsupported_claims"] == "BLOCKED"

    assessed = client.post("/api/research/scientific-assessments",
                           json={"artifact": {}, "preregistration": {}})
    assert assessed.status_code == 200, assessed.text
    result = assessed.json()
    assert result["details"]["mathematical_verification_audit"]["immutable"] is True
    receipt_id = result["details"]["mathematical_verification_audit"]["receipt_id"]

    listed = client.get("/api/research/math-verification-receipts")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["receipt_id"] == receipt_id
    assert listed.json()["items"][0]["verifier_receipt"]["verified"] is False
    assert listed.json()["items"][0]["receipt_contract_version"] == "imi-math-verification-receipt-v1"
    fetched = client.get("/api/research/math-verification-receipts/" + receipt_id)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["verifier_receipt"]["verified"] is False


def test_direct_assessment_ignores_forged_caller_multiplicity_receipt():
    from fastapi.testclient import TestClient
    import app.main as main
    client = TestClient(main.app)
    response = client.post("/api/research/scientific-assessments", json={
        "artifact": {},
        "preregistration": {
            "multiple_testing": {"method": "holm", "family_preregistration_id": "fake"},
            "multiplicity_assessment": {
                "family_id": "fake", "family_spec_sha256": "a" * 64,
                "result_sha256": "b" * 64,
                "result": {"family_complete": True, "family_alpha": 0.05,
                           "correction_method": "holm", "hypotheses": ["primary"],
                           "registered_family_size": 1,
                           "results": [{"hypothesis_id": "primary",
                                        "evidence_sha256": "c" * 64,
                                        "adjusted_p_value": 0.001,
                                        "reject_null_at_family_alpha": True}],
                           "promotion": "FORBIDDEN", "signal_emission": "DISABLED"},
            },
        },
    })
    assert response.status_code == 200, response.text
    assert response.json()["gates"]["statistical_validity"] is False
    assert "missing" in " ".join(response.json()["gate_reasons"]["statistical_validity"])
