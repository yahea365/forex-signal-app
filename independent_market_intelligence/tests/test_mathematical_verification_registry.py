import sqlite3

import pytest

from app.research.mathematical_verification_registry import MathematicalVerificationRegistry


def receipt():
    return {
        "verifier_id": "imi-restricted-math-verifier",
        "verifier_version": "1.0.0",
        "proof_contract_version": "imi-math-proof-v1",
        "verified": False,
        "theorem_id": None,
        "method_sha256": None,
        "proof_sha256": None,
        "observations": 0,
        "max_absolute_error": None,
        "absolute_tolerance": 1e-10,
        "limitations": ["restricted allowlisted theorem; not a general theorem prover"],
        "reason": "unsupported theorem",
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
    }


def test_math_verification_registry_appends_and_verifies_receipt(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    stored = registry.append("a" * 64, receipt())
    loaded = registry.get(stored["receipt_id"])
    assert loaded["receipt_sha256"] == stored["receipt_sha256"]
    assert loaded["verifier_receipt"] == receipt()
    assert loaded["receipt"]["artifact_sha256"] == "a" * 64
    assert loaded["receipt_contract_version"] == "imi-math-verification-receipt-v1"
    assert loaded["status"] == "NOT_VERIFIED"
    assert loaded["immutable"] is True
    replay = registry.append("a" * 64, receipt())
    assert replay["receipt_id"] == stored["receipt_id"]
    assert replay["idempotent_replay"] is True
    assert len(registry.list()) == 1


def test_math_verification_registry_rejects_mutation_and_detects_tampering(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    stored = registry.append("b" * 64, receipt())
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE math_verification_receipts SET receipt_json='{}' WHERE receipt_id=?",
                       (stored["receipt_id"],))
        db.execute("DROP TRIGGER math_receipts_no_update")
        db.execute("UPDATE math_verification_receipts SET receipt_json='{}' WHERE receipt_id=?",
                   (stored["receipt_id"],))
    with pytest.raises(RuntimeError, match="integrity"):
        registry.get(stored["receipt_id"])


def test_math_verification_registry_validates_receipt_identity(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    with pytest.raises(ValueError):
        registry.append("bad", receipt())
    with pytest.raises(ValueError):
        registry.append("c" * 64, {"verified": True})


def test_math_verification_registry_rejects_non_hex_and_uppercase_artifact_digests(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    for digest in ("g" * 64, "A" * 64, "a" * 63, "a" * 65, True):
        with pytest.raises(ValueError, match="lowercase 64-character hexadecimal"):
            registry.append(digest, receipt())


def test_math_verification_registry_rejects_noncanonical_receipt_values(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    invalid = {**receipt(), "nonfinite": float("nan")}
    with pytest.raises(ValueError, match="canonical JSON"):
        registry.append("d" * 64, invalid)
    invalid_identity = {**receipt(), "verifier_id": 123}
    with pytest.raises(ValueError, match="versioned verifier"):
        registry.append("d" * 64, invalid_identity)


def test_math_verification_registry_uses_content_addressed_receipt_identity(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "content-addressed.sqlite3"))
    first = registry.append("e" * 64, receipt())
    second = registry.append("e" * 64, receipt())
    assert first["receipt_id"] == second["receipt_id"]
    assert len(first["receipt_id"]) == 64
    assert registry.get(first["receipt_id"])["status"] == "NOT_VERIFIED"


def test_math_verification_registry_rejects_receipt_from_unallowlisted_verifier(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "allowlist.sqlite3"))
    invalid = {**receipt(), "verifier_id": "caller-controlled-verifier"}
    with pytest.raises(ValueError, match="not allow-listed"):
        registry.append("f" * 64, invalid)


def test_math_verification_registry_persists_actual_server_verifier_result(tmp_path):
    import hashlib
    import math
    from app.research.mathematical_verifier import (
        LOG_RETURN_METHOD_DEFINITION, LOG_RETURN_METHOD_ID,
        LOG_RETURN_THEOREM_ID, PROOF_CONTRACT_VERSION,
        verify_mathematical_claim,
    )
    prices = [100.0, 101.0, 99.5, 105.0]
    method_sha = hashlib.sha256(LOG_RETURN_METHOD_DEFINITION.encode()).hexdigest()
    proof = {
        "contract_version": PROOF_CONTRACT_VERSION,
        "theorem_id": LOG_RETURN_THEOREM_ID,
        "method_sha256": method_sha,
        "prices": prices,
        "log_returns": [math.log(prices[i] / prices[i-1]) for i in range(1, len(prices))],
    }
    artifact = {
        "method_id": LOG_RETURN_METHOD_ID,
        "method_definition": LOG_RETURN_METHOD_DEFINITION,
        "method_sha256": method_sha,
        "mathematical_proof": proof,
    }
    verified_receipt = verify_mathematical_claim(artifact)
    assert verified_receipt["verified"] is True
    registry = MathematicalVerificationRegistry(str(tmp_path / "verified.sqlite3"))
    stored = registry.append("9" * 64, verified_receipt)
    loaded = registry.get(stored["receipt_id"])
    assert loaded["status"] == "VERIFIED"
    assert loaded["verifier_receipt"]["theorem_id"] == "log-return-telescoping-v1"
    assert loaded["verifier_receipt"]["proof_sha256"] == verified_receipt["proof_sha256"]
