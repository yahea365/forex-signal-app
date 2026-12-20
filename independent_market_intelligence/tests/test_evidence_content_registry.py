from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from app.research.evidence_content_registry import EvidenceContentVerificationRegistry


def test_evidence_content_registry_matches_signed_digest_without_retaining_bytes(tmp_path):
    content = b"independently supplied license bytes"
    expected = hashlib.sha256(content).hexdigest()
    registry = EvidenceContentVerificationRegistry(str(tmp_path / "evidence.sqlite3"))
    first = registry.append("PROVENANCE_ATTESTATION", "a" * 64,
                            "SOURCE_LICENSE_DOCUMENT", expected, content)
    replay = registry.append("PROVENANCE_ATTESTATION", "a" * 64,
                             "SOURCE_LICENSE_DOCUMENT", expected, content)
    assert first["verification_id"] == replay["verification_id"]
    assert replay["idempotent_replay"] is True
    assert first["status"] == "HASH_MATCHED_TO_SIGNED_CLAIM"
    assert first["raw_content_retained"] is False
    assert registry.get_for_attestation(
        "PROVENANCE_ATTESTATION", "a" * 64, "SOURCE_LICENSE_DOCUMENT"
    )["observed_sha256"] == expected


def test_evidence_content_registry_rejects_mismatch_and_invalid_roles(tmp_path):
    registry = EvidenceContentVerificationRegistry(str(tmp_path / "mismatch.sqlite3"))
    with pytest.raises(ValueError, match="do not match"):
        registry.append("PROVENANCE_ATTESTATION", "b" * 64,
                        "SOURCE_LICENSE_DOCUMENT", "0" * 64, b"wrong bytes")
    with pytest.raises(ValueError, match="unsupported"):
        registry.append("PROVENANCE_ATTESTATION", "b" * 64,
                        "REVIEWER_CREDENTIAL", "0" * 64, b"wrong bytes")
    with pytest.raises(ValueError, match="non-empty"):
        registry.append("INDEPENDENT_REVIEW", "b" * 64,
                        "REVIEW_EVIDENCE", hashlib.sha256(b"x").hexdigest(), b"")


def test_evidence_content_registry_append_only_and_tamper_detection(tmp_path):
    path = tmp_path / "tamper.sqlite3"
    content = b"credential evidence"
    registry = EvidenceContentVerificationRegistry(str(path))
    item = registry.append("INDEPENDENT_REVIEW", "c" * 64,
                           "REVIEWER_CREDENTIAL", hashlib.sha256(content).hexdigest(), content)
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE evidence_content_verifications SET content_size_bytes=0 WHERE verification_id=?",
                       (item["verification_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM evidence_content_verifications WHERE verification_id=?",
                       (item["verification_id"],))
        db.execute("DROP TRIGGER evidence_content_verifications_no_update")
        row = db.execute("SELECT record_json FROM evidence_content_verifications WHERE verification_id=?",
                         (item["verification_id"],)).fetchone()
        record = json.loads(row[0])
        record["content_size_bytes"] = 0
        db.execute("UPDATE evidence_content_verifications SET record_json=? WHERE verification_id=?",
                   (json.dumps(record, sort_keys=True, separators=(",", ":")),
                    item["verification_id"]))
    with pytest.raises(RuntimeError, match="integrity failure"):
        registry.get(item["verification_id"])


def test_evidence_content_registry_enforces_size_limit(tmp_path):
    registry = EvidenceContentVerificationRegistry(str(tmp_path / "large.sqlite3"))
    content = b"x" * (10 * 1024 * 1024 + 1)
    with pytest.raises(ValueError, match="10 MiB"):
        registry.append("PROVENANCE_ATTESTATION", "d" * 64,
                        "SOURCE_LICENSE_DOCUMENT", hashlib.sha256(content).hexdigest(), content)
