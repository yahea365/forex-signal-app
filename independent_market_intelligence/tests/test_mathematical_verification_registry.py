import sqlite3

import pytest

from app.research.mathematical_verification_registry import MathematicalVerificationRegistry


def receipt():
    return {
        "verifier_id": "imi-restricted-math-verifier",
        "verifier_version": "1.0.0",
        "verified": False,
        "reason": "unsupported theorem",
    }


def test_math_verification_registry_appends_and_verifies_receipt(tmp_path):
    registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    stored = registry.append("a" * 64, receipt())
    loaded = registry.get(stored["receipt_id"])
    assert loaded["receipt_sha256"] == stored["receipt_sha256"]
    assert loaded["receipt"] == receipt()
    assert loaded["immutable"] is True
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
