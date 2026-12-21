from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.data.provenance_attestation_registry import canonical_json
from app.research.independent_review_registry import (
    COI_NO_KNOWN_CONFLICT,
    CONFLICT_STATUS,
    CONTRACT_VERSION,
    IndependentReviewRegistry,
)


def reviewer_keys(private=None, reviewer_id="reviewer-001"):
    private = private or Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    keys = {"reviewer-key-001": {
        "public_key": base64.b64encode(public).decode("ascii"),
        "issuer_id": reviewer_id,
        "issuer_role": "INDEPENDENT_REVIEWER",
    }}
    return private, keys


def receipt(private, *, subject_type="SANDBOX_OOS_RUN", subject_id="a" * 64,
            coi_status=COI_NO_KNOWN_CONFLICT, outcome="PASS"):
    value = {
        "contract_version": CONTRACT_VERSION,
        "subject_type": subject_type,
        "subject_id": subject_id,
        "subject_sha256": subject_id,
        "review_scope": ["MATHEMATICAL_VALIDITY", "METHOD_MAPPING"],
        "reviewer_id": "reviewer-001",
        "reviewer_role": "INDEPENDENT_REVIEWER",
        "credential_reference": "https://credentials.example.org/reviewer-001",
        "credential_sha256": hashlib.sha256(b"credential record").hexdigest(),
        "coi_status": coi_status,
        "coi_statement": "I disclose all known financial, professional and personal conflicts relevant to this review.",
        "review_outcome": outcome,
        "review_statement": "The specified mathematical identity was independently checked within the stated scope.",
        "limitations": ["Credential bytes were not retrieved by this service.",
                        "This review statement is not a scientific promotion decision."],
        "evidence_uri": "https://evidence.example.org/review-001",
        "evidence_sha256": hashlib.sha256(b"review evidence").hexdigest(),
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "key_id": "reviewer-key-001",
    }
    value["signature"] = base64.b64encode(
        private.sign(canonical_json(value).encode("utf-8"))
    ).decode("ascii")
    return value


def test_independent_review_registry_verifies_identity_bound_reviewer_signature(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "reviews.sqlite3"))
    stored = registry.append(receipt(private), keys)
    assert stored["status"] == "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY"
    assert stored["review_outcome"] == "PASS"
    assert stored["coi_assessment_status"] == "REVIEWER_DECLARATION_ONLY"
    assert stored["credential_content_status"] == "NOT_FETCHED_OR_VERIFIED"
    assert stored["promotion"] == "FORBIDDEN"
    loaded = registry.get(stored["review_id"], keys)
    assert loaded["receipt"]["reviewer_id"] == "reviewer-001"


def test_independent_review_registry_content_addressed_and_idempotent(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "idempotent.sqlite3"))
    review = receipt(private)
    first = registry.append(review, keys)
    replay = registry.append(review, keys)
    assert first["review_id"] == replay["review_id"]
    assert len(first["review_id"]) == 64
    assert len(registry.list("SANDBOX_OOS_RUN", "a" * 64, keys)) == 1
    assert registry.get("f" * 64, keys) is None


def test_independent_review_registry_keeps_missing_trust_anchor_pending(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "pending.sqlite3"))
    stored = registry.append(receipt(private), {})
    assert stored["status"] == "PENDING_TRUST_ANCHOR"
    resolved = registry.get(stored["review_id"], keys)
    assert resolved["status"] == "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY"


def test_independent_review_registry_never_treats_conflict_as_independent(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "coi.sqlite3"))
    stored = registry.append(
        receipt(private, coi_status="CONFLICT_DISCLOSED"), keys)
    assert stored["status"] == CONFLICT_STATUS
    assert stored["review_outcome"] == "PASS"


def test_independent_review_registry_rejects_bad_signature_and_wrong_identity(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "bad-signature.sqlite3"))
    bad = receipt(private)
    bad["signature"] = base64.b64encode(b"x" * 64).decode("ascii")
    with pytest.raises(ValueError, match="signature does not verify"):
        registry.append(bad, keys)

    bad = receipt(private)
    wrong = {"reviewer-key-001": {
        **keys["reviewer-key-001"], "issuer_id": "different-reviewer",
    }}
    with pytest.raises(ValueError, match="identity or role"):
        registry.append(bad, wrong)


def test_independent_review_registry_rejects_invalid_scope_and_subject_digest(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "schema.sqlite3"))
    bad = receipt(private)
    bad["review_scope"] = ["UNSUPPORTED_SCOPE"]
    bad["signature"] = base64.b64encode(
        private.sign(canonical_json({k:v for k,v in bad.items() if k!="signature"}).encode())
    ).decode()
    with pytest.raises(ValueError, match="unsupported scope"):
        registry.append(bad, keys)

    bad = receipt(private)
    bad["subject_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="must match"):
        registry.append(bad, keys)


def test_independent_review_registry_append_only_and_tamper_detection(tmp_path):
    path = tmp_path / "append-only.sqlite3"
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(path))
    stored = registry.append(receipt(private), keys)
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE independent_reviews SET reviewer_id='changed' WHERE review_id=?",
                       (stored["review_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM independent_reviews WHERE review_id=?", (stored["review_id"],))
        db.execute("DROP TRIGGER independent_reviews_no_update")
        row = db.execute("SELECT receipt_json FROM independent_reviews WHERE review_id=?",
                         (stored["review_id"],)).fetchone()
        payload = json.loads(row[0])
        payload["review_statement"] = "tampered"
        db.execute("UPDATE independent_reviews SET receipt_json=? WHERE review_id=?",
                   (json.dumps(payload, sort_keys=True, separators=(",", ":")),
                    stored["review_id"]))
    with pytest.raises(RuntimeError, match="integrity verification failed"):
        registry.get(stored["review_id"], keys)


def test_independent_review_api_resolves_math_receipt_and_reviewer_claim(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main
    from app.research.mathematical_verification_registry import MathematicalVerificationRegistry
    from app.research.evidence_content_registry import EvidenceContentVerificationRegistry

    private, keys = reviewer_keys()
    math_registry = MathematicalVerificationRegistry(str(tmp_path / "math.sqlite3"))
    verifier_receipt = {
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
    subject = math_registry.append("b" * 64, verifier_receipt)
    reviews = IndependentReviewRegistry(str(tmp_path / "reviews.sqlite3"))
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "MATH_VERIFICATIONS", math_registry)
    monkeypatch.setattr(main, "INDEPENDENT_REVIEWS", reviews)
    monkeypatch.setattr(main, "EVIDENCE_CONTENT_VERIFICATIONS",
                        EvidenceContentVerificationRegistry(str(tmp_path / "review-evidence.sqlite3")))
    monkeypatch.setattr(main, "REVIEW_TRUSTED_KEYS", keys)
    signed = receipt(private, subject_type="MATHEMATICAL_RECEIPT",
                     subject_id=subject["receipt_id"])
    client = TestClient(main.app)
    response = client.post("/api/research/independent-reviews", json={"receipt": signed})
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["status"] == "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY"
    credential_upload = client.post("/api/research/evidence-content/verify", json={
        "attestation_type": "INDEPENDENT_REVIEW",
        "attestation_id": created["review_id"],
        "evidence_role": "REVIEWER_CREDENTIAL",
        "content_base64": base64.b64encode(b"credential record").decode("ascii"),
    })
    assert credential_upload.status_code == 200, credential_upload.text
    review_evidence_upload = client.post("/api/research/evidence-content/verify", json={
        "attestation_type": "INDEPENDENT_REVIEW",
        "attestation_id": created["review_id"],
        "evidence_role": "REVIEW_EVIDENCE",
        "content_base64": base64.b64encode(b"review evidence").decode("ascii"),
    })
    assert review_evidence_upload.status_code == 200, review_evidence_upload.text
    fetched = client.get("/api/research/independent-reviews/" + created["review_id"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["receipt"]["subject_id"] == subject["receipt_id"]
    assert fetched.json()["credential_content_status"] == "HASH_MATCHED_TO_SIGNED_CLAIM"
    assert fetched.json()["review_evidence_content_status"] == "HASH_MATCHED_TO_SIGNED_CLAIM"
    listed = client.get(
        "/api/research/subjects/MATHEMATICAL_RECEIPT/" + subject["receipt_id"] +
        "/independent-reviews")
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["items"]) == 1
    missing = client.post("/api/research/independent-reviews", json={
        "receipt": receipt(private, subject_type="MATHEMATICAL_RECEIPT",
                           subject_id="f" * 64),
    })
    assert missing.status_code == 404



def test_independent_review_registry_accepts_content_addressed_invention_assessment(tmp_path):
    private, keys = reviewer_keys()
    registry = IndependentReviewRegistry(str(tmp_path / "invention-review.sqlite3"))
    invention_id = hashlib.sha256(b"immutable invention specification").hexdigest()
    signed = receipt(private, subject_type="INVENTION_ASSESSMENT", subject_id=invention_id)
    stored = registry.append(signed, keys)
    assert stored["subject_type"] == "INVENTION_ASSESSMENT"
    assert stored["subject_id"] == invention_id
    assert stored["status"] == "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY"
    assert stored["promotion"] == "FORBIDDEN"
    assert len(registry.list("INVENTION_ASSESSMENT", invention_id, keys)) == 1
