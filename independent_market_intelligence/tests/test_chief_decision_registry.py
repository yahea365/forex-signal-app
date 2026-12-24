import sqlite3

import pytest

from app.research.chief_decision_registry import ChiefDecisionRegistry, CHIEF_ID


def test_chief_decision_is_append_only_and_tamper_evident(tmp_path):
    registry = ChiefDecisionRegistry(str(tmp_path / "chief.sqlite3"))
    record = registry.append(
        event_id="FAMILY-REPORT-001",
        decision="ISSUE_CORRECTIVE_ACTION",
        rationale="Scanner coverage was incomplete and the family manager must investigate.",
        corrective_action="Restore the missing scanner and submit a fresh evidence packet.",
    )
    assert record["chief_id"] == CHIEF_ID
    assert record["authority"] == "SINGLE_FINAL_ORGANIZATIONAL_AUTHORITY"
    assert record["signal_emission"] == "NOT_AUTHORIZED_BY_THIS_RECORD"
    assert registry.list(10)[0]["decision_id"] == record["decision_id"]
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE chief_decisions SET payload='{}' WHERE decision_id=?", (record["decision_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM chief_decisions WHERE decision_id=?", (record["decision_id"],))


def test_chief_decision_requires_valid_decision_and_rationale(tmp_path):
    registry = ChiefDecisionRegistry(str(tmp_path / "chief.sqlite3"))
    with pytest.raises(ValueError, match="unsupported"):
        registry.append(event_id="R1", decision="PUBLISH_LIVE", rationale="This is long enough.")
    with pytest.raises(ValueError, match="corrective_action"):
        registry.append(event_id="R1", decision="ISSUE_CORRECTIVE_ACTION", rationale="This rationale is long enough.")
