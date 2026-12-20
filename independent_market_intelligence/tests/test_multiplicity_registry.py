import sqlite3
import pytest

from app.research.multiplicity_registry import MultiplicityFamilyRegistry


def test_preregistration_rows_are_append_only(tmp_path):
    path = str(tmp_path / "families.sqlite")
    registry = MultiplicityFamilyRegistry(path)
    spec = {
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm",
        "alpha": 0.05,
        "hypothesis_ids": ["h1", "h2"],
        "selection_protocol": "Freeze family before results are observed.",
    }
    receipt = registry.append(spec)
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE multiplicity_families SET spec_json=? WHERE family_id=?",
                       ("{}", receipt["family_id"]))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM multiplicity_families WHERE family_id=?",
                       (receipt["family_id"],))
    assert registry.get(receipt["family_id"])["specification"] == spec


def test_preregistration_digest_is_verified_on_read(tmp_path):
    path = str(tmp_path / "families.sqlite")
    registry = MultiplicityFamilyRegistry(path)
    spec = {
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm",
        "alpha": 0.05,
        "hypothesis_ids": ["h1", "h2"],
        "selection_protocol": "Freeze family before results are observed.",
    }
    receipt = registry.append(spec)
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER multiplicity_families_no_update")
        db.execute("UPDATE multiplicity_families SET spec_json=? WHERE family_id=?",
                   ('{"tampered":true}', receipt["family_id"]))
    with pytest.raises(RuntimeError, match="schema or JSON integrity failure|digest integrity"):
        registry.get(receipt["family_id"])
