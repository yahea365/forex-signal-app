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
    assert registry.list(invention_id) == [{
        "assessment_id": first["assessment_id"],
        "invention_id": invention_id,
        "assessed_at": first["assessed_at"],
        "evidence_sha256": first["evidence_sha256"],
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
