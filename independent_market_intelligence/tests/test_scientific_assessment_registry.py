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
