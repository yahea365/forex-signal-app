import pytest
from app.research.scientific_assessment_registry import ScientificAssessmentRegistry

def test_registry_appends_assessments_and_keeps_history(tmp_path):
    registry = ScientificAssessmentRegistry(str(tmp_path / "assessments.sqlite3"))
    item = {"artifact_sha256": "a" * 64, "preregistration_sha256": "b" * 64,
            "status": "RESEARCH_ONLY_BLOCKED", "gates": {"math": False}}
    first, second = registry.append(item), registry.append(item)
    assert first["assessment_id"] != second["assessment_id"]
    assert registry.get(first["assessment_id"])["gates"] == {"math": False}
    assert len(registry.list()) == 2

def test_registry_rejects_unfingerprinted_assessment(tmp_path):
    registry = ScientificAssessmentRegistry(str(tmp_path / "assessments.sqlite3"))
    try:
        registry.append({"status": "PASS"})
    except ValueError as exc:
        assert "fingerprinted" in str(exc)
    else:
        raise AssertionError("missing fingerprint must fail closed")


def test_scientific_assessment_ledger_is_append_only_and_detects_tampering(tmp_path):
    import sqlite3
    registry = ScientificAssessmentRegistry(str(tmp_path / "immutable.sqlite"))
    stored = registry.append({
        "artifact_sha256": "c" * 64, "preregistration_sha256": "d" * 64,
        "status": "RESEARCH_ONLY_BLOCKED", "details": {"raw_p_value_one_sided": 0.2},
        "gates": {"statistical_validity": False},
    })
    loaded = registry.get(stored["assessment_id"])
    assert loaded["details"]["raw_p_value_one_sided"] == 0.2
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE scientific_assessments SET status='PASS' WHERE assessment_id=?",
                       (stored["assessment_id"],))
        db.execute("DROP TRIGGER scientific_assessments_no_update")
        db.execute("UPDATE scientific_assessments SET assessment_json='{}' WHERE assessment_id=?",
                   (stored["assessment_id"],))
    with pytest.raises(RuntimeError, match="integrity"):
        registry.get(stored["assessment_id"])


def test_scientific_assessment_read_checks_row_identity_and_timestamp(tmp_path):
    import sqlite3
    registry = ScientificAssessmentRegistry(str(tmp_path / "row-metadata.sqlite"))
    stored = registry.append({
        "artifact_sha256":"e"*64,"preregistration_sha256":"f"*64,
        "status":"RESEARCH_ONLY_BLOCKED","gates":{},"details":{},
    })
    forged_id = "1" * 64
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER scientific_assessments_no_update")
        db.execute("UPDATE scientific_assessments SET assessment_id=? WHERE assessment_id=?",
                   (forged_id,stored["assessment_id"]))
    with pytest.raises(RuntimeError,match="indexed metadata"):
        registry.get(forged_id)
