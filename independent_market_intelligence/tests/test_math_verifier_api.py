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
    assert listed.json()["items"][0]["receipt"]["verified"] is False
