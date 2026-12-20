import hashlib
import json
import sqlite3

import pytest

from app.research.invention_evaluation_registry import (
    InventionAssessmentConflict,
    InventionEvaluationRegistry,
)


def _assessment(invention_id):
    result = {
        "invention_id": invention_id,
        "status": "BLOCKED_INSUFFICIENT_EVIDENCE",
        "failed_gates": ["mathematical_validity"],
        "missing_artifacts": ["immutable_dataset_fingerprint"],
        "production_promotion": "FORBIDDEN",
    }
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    result["assessment_id"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return result


def _evidence_hash(evidence):
    canonical = json.dumps(evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_assessment_registry_is_idempotent_and_append_only(tmp_path):
    db_path = tmp_path / "assessments.sqlite3"
    registry = InventionEvaluationRegistry(str(db_path))
    invention_id = "a" * 64
    evidence = {"dataset": "unavailable", "status": "NO_DATA"}
    assessment = _assessment(invention_id)

    first = registry.record(invention_id, evidence, assessment)
    replay = registry.record(invention_id, evidence, assessment)
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    assert replay["assessed_at"] == first["assessed_at"]
    assert replay["evidence_integrity_status"] == "VERIFIED"
    assert registry.list(invention_id) == [{
        "assessment_id": first["assessment_id"],
        "invention_id": invention_id,
        "assessed_at": first["assessed_at"],
        "evidence_sha256": first["evidence_sha256"],
        "evidence": evidence,
        "evidence_integrity_status": "VERIFIED",
        "assessment": assessment,
    }]

    with sqlite3.connect(db_path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE invention_assessments SET invention_id=? WHERE assessment_id=?",
                       ("b" * 64, first["assessment_id"]))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM invention_assessments WHERE assessment_id=?",
                       (first["assessment_id"],))


def test_assessment_registry_rejects_reused_identity_with_different_evidence(tmp_path):
    registry = InventionEvaluationRegistry(str(tmp_path / "assessments.sqlite3"))
    invention_id = "b" * 64
    assessment = _assessment(invention_id)
    registry.record(invention_id, {"evidence": "first"}, assessment)
    with pytest.raises(InventionAssessmentConflict):
        registry.record(invention_id, {"evidence": "changed"}, assessment)


def test_assessment_registry_rejects_forged_assessment_identity(tmp_path):
    registry = InventionEvaluationRegistry(str(tmp_path / "assessments.sqlite3"))
    invention_id = "c" * 64
    assessment = _assessment(invention_id)
    assessment["status"] = "READY_FOR_SANDBOX_EXPERIMENT"
    with pytest.raises(ValueError, match="does not match"):
        registry.record(invention_id, {}, assessment)
    assert registry.list(invention_id) == []


def test_assessment_registry_detects_out_of_band_assessment_tampering(tmp_path):
    db_path = tmp_path / "assessments.sqlite3"
    registry = InventionEvaluationRegistry(str(db_path))
    invention_id = "d" * 64
    assessment = _assessment(invention_id)
    stored = registry.record(invention_id, {"evidence": "frozen"}, assessment)

    tampered = dict(assessment)
    tampered["status"] = "READY_FOR_SANDBOX_EXPERIMENT"
    with sqlite3.connect(db_path) as db:
        db.execute("DROP TRIGGER invention_assessments_no_update")
        db.execute("UPDATE invention_assessments SET assessment_json=? WHERE assessment_id=?",
                   (json.dumps(tampered), stored["assessment_id"]))

    with pytest.raises(RuntimeError, match="integrity check failed"):
        registry.list(invention_id)


def test_assessment_registry_detects_out_of_band_evidence_tampering(tmp_path):
    db_path = tmp_path / "assessments.sqlite3"
    registry = InventionEvaluationRegistry(str(db_path))
    invention_id = "e" * 64
    evidence = {"snapshot_id": "snap-1", "source": "unverified"}
    assessment = _assessment(invention_id)
    stored = registry.record(invention_id, evidence, assessment)

    with sqlite3.connect(db_path) as db:
        db.execute("DROP TRIGGER invention_assessments_no_update")
        db.execute("UPDATE invention_assessments SET evidence_json=? WHERE assessment_id=?",
                   (json.dumps({"snapshot_id": "tampered"}), stored["assessment_id"]))

    with pytest.raises(RuntimeError, match="evidence digest mismatch"):
        registry.list(invention_id)


def test_legacy_assessments_are_migrated_without_fabricating_missing_evidence(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    invention_id = "f" * 64
    assessment = _assessment(invention_id)
    evidence = {"legacy": "payload-not-retained"}
    with sqlite3.connect(db_path) as db:
        db.execute("""
            CREATE TABLE invention_assessments (
                assessment_id TEXT PRIMARY KEY,
                invention_id TEXT NOT NULL,
                assessed_at TEXT NOT NULL,
                evidence_sha256 TEXT NOT NULL,
                assessment_json TEXT NOT NULL
            )
        """)
        db.execute("INSERT INTO invention_assessments VALUES (?, ?, ?, ?, ?)", (
            assessment["assessment_id"], invention_id, "2026-12-20T00:00:00+00:00",
            _evidence_hash(evidence),
            json.dumps(assessment, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
        ))

    registry = InventionEvaluationRegistry(str(db_path))
    items = registry.list(invention_id)
    assert len(items) == 1
    assert items[0]["evidence"] is None
    assert items[0]["evidence_integrity_status"] == "LEGACY_NOT_RETAINED"


def test_assessment_registry_resolves_by_immutable_assessment_id(tmp_path):
    registry = InventionEvaluationRegistry(str(tmp_path / "lookup.sqlite3"))
    invention_id = "9" * 64
    evidence = {"snapshot_id": "snap-9", "snapshot_checksum_sha256": "a" * 64}
    assessment = _assessment(invention_id)
    created = registry.record(invention_id, evidence, assessment)
    loaded = registry.get(created["assessment_id"])
    assert loaded["assessment_id"] == created["assessment_id"]
    assert loaded["evidence_sha256"] == created["evidence_sha256"]
    assert loaded["evidence"] == evidence
    assert loaded["evidence_integrity_status"] == "VERIFIED"
    assert registry.get("f" * 64) is None
    with pytest.raises(ValueError, match="SHA-256"):
        registry.get("bad-id")


def test_assessment_registry_get_detects_out_of_band_evidence_tampering(tmp_path):
    db_path = tmp_path / "get-tamper.sqlite3"
    registry = InventionEvaluationRegistry(str(db_path))
    invention_id = "8" * 64
    assessment = _assessment(invention_id)
    stored = registry.record(invention_id, {"snapshot_id": "snap-safe"}, assessment)
    with sqlite3.connect(db_path) as db:
        db.execute("DROP TRIGGER invention_assessments_no_update")
        db.execute("UPDATE invention_assessments SET evidence_json=? WHERE assessment_id=?",
                   (json.dumps({"snapshot_id": "snap-tampered"}), stored["assessment_id"]))
    with pytest.raises(RuntimeError, match="evidence digest mismatch"):
        registry.get(stored["assessment_id"])
