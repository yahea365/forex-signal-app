import pytest

from app.research.study_registry import StudyRegistry


def test_study_preregistration_alpha_spending_and_append_only_assessments(tmp_path):
    registry=StudyRegistry(str(tmp_path/"studies.sqlite3"))
    study=registry.preregister(study_name="EURUSD confirmation",hypothesis_count=2,
        planned_looks=5,familywise_alpha=0.05,correction="holm",
        hypothesis_ids=["primary_edge","baseline_difference"])
    assert study["immutable"] is True
    assert study["assumptions"]["look_alpha"]==pytest.approx(0.01)
    result=registry.assess(study["study_id"],look_number=1,p_values=[0.001,0.02])
    assert result["adjusted_p_values"]==pytest.approx([0.002,0.02])
    assert result["reject_null_hypotheses"]==[True,False]
    assert [item["hypothesis_id"] for item in result["hypothesis_results"]]==[
        "primary_edge","baseline_difference"]
    assert result["remaining_looks"]==4
    with pytest.raises(ValueError):
        registry.assess(study["study_id"],look_number=1,p_values=[0.001,0.02])
    with pytest.raises(ValueError):
        registry.assess(study["study_id"],look_number=6,p_values=[0.001,0.02])
    with pytest.raises(ValueError):
        registry.assess(study["study_id"],look_number=2,p_values=[0.001])
    assert registry.list()[0]["assessment_count"]==1


def test_study_registry_rejects_invalid_preregistration_and_pvalues(tmp_path):
    registry=StudyRegistry(str(tmp_path/"studies.sqlite3"))
    with pytest.raises(ValueError):
        registry.preregister(study_name="x",hypothesis_count=1,planned_looks=1)
    with pytest.raises(ValueError):
        registry.preregister(study_name="valid study",hypothesis_count=0,planned_looks=1)
    with pytest.raises(ValueError):
        registry.preregister(study_name="valid study",hypothesis_count=2,planned_looks=1,
                             hypothesis_ids=["same","same"])
    study=registry.preregister(study_name="valid study",hypothesis_count=1,planned_looks=1)
    with pytest.raises(ValueError):
        registry.assess(study["study_id"],look_number=1,p_values=[float("nan")])
    with pytest.raises(KeyError):
        registry.assess("missing",look_number=1,p_values=[0.01])


def test_study_preregistration_and_assessment_ledgers_reject_update_delete(tmp_path):
    import sqlite3
    registry=StudyRegistry(str(tmp_path/"immutable-studies.sqlite3"))
    study=registry.preregister(study_name="Immutable study record",
        hypothesis_count=1,planned_looks=1,hypothesis_ids=["primary"])
    assessment=registry.assess(study["study_id"],look_number=1,p_values=[0.25])
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError,match="append-only"):
            db.execute("UPDATE study_preregistrations SET study_name='changed' WHERE study_id=?",
                       (study["study_id"],))
        with pytest.raises(sqlite3.IntegrityError,match="append-only"):
            db.execute("DELETE FROM study_preregistrations WHERE study_id=?",
                       (study["study_id"],))
        with pytest.raises(sqlite3.IntegrityError,match="append-only"):
            db.execute("UPDATE study_assessments SET result_json='{}' WHERE assessment_id=?",
                       (assessment["assessment_id"],))
        with pytest.raises(sqlite3.IntegrityError,match="append-only"):
            db.execute("DELETE FROM study_assessments WHERE assessment_id=?",
                       (assessment["assessment_id"],))
