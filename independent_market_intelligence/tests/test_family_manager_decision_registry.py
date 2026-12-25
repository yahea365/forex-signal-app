from __future__ import annotations

import sqlite3

import pytest

from app.research.family_manager_decision_registry import FamilyManagerDecisionRegistry


def test_manager_decision_is_candidate_bound_and_immutable(tmp_path):
    registry = FamilyManagerDecisionRegistry(str(tmp_path / "family-manager.sqlite3"))
    result = registry.append(
        signal_id="signal-1",
        family="SCALP",
        manager_role_id="FAMILY-MANAGER-SCALP-001",
        decision="APPROVE",
        rationale="Structure, spread and risk evidence reviewed.",
        evidence_refs=["snapshot-1", "a" * 64, "news-event-1"],
        snapshot_id="snapshot-1",
        snapshot_sha256="a" * 64,
    )
    assert result["decision"] == "APPROVE"
    assert result["manager_role_id"] == "FAMILY-MANAGER-SCALP-001"
    assert result["broker_execution"] == "DISABLED"
    assert registry.latest_for_signal("signal-1")["decision_id"] == result["decision_id"]
    assert registry.for_family("SCALP")[0]["signal_id"] == "signal-1"

    with sqlite3.connect(tmp_path / "family-manager.sqlite3") as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE family_manager_decisions SET decision='REJECT'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM family_manager_decisions")


def test_manager_decision_requires_snapshot_id_and_checksum_evidence(tmp_path):
    registry = FamilyManagerDecisionRegistry(str(tmp_path / "family-manager.sqlite3"))
    with pytest.raises(ValueError, match="snapshot ID and checksum"):
        registry.append(
            signal_id="signal-1", family="SWING",
            manager_role_id="FAMILY-MANAGER-SWING-001",
            decision="APPROVE", rationale="Reviewed.",
            evidence_refs=["news-1"], snapshot_id="snapshot-1",
            snapshot_sha256="b" * 64,
        )


def test_manager_registry_rejects_unknown_family_and_weak_snapshot_hash(tmp_path):
    registry = FamilyManagerDecisionRegistry(str(tmp_path / "family-manager.sqlite3"))
    with pytest.raises(ValueError):
        registry.append(
            signal_id="signal-1", family="AI",
            manager_role_id="FAMILY-MANAGER-AI-001",
            decision="APPROVE", rationale="Reviewed.",
            evidence_refs=["snapshot-1", "x"],
            snapshot_id="snapshot-1", snapshot_sha256="x",
        )
