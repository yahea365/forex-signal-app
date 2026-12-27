from __future__ import annotations

import sqlite3
import pytest

from app.research.chief_decision_registry import ChiefDecisionRegistry


def test_chief_decision_records_ai_candidate_review_without_signal_or_execution(tmp_path):
    registry = ChiefDecisionRegistry(str(tmp_path / "chief.sqlite3"))
    result = registry.append(
        signal_id="AI-CANDIDATE-001",
        origin_family="AI",
        decision="APPROVE",
        rationale="Evidence reviewed by Chief; research candidate only.",
        evidence_refs=["snapshot-1", "news-ECB-2"],
    )
    assert result["origin_family"] == "AI"
    assert result["authority"] == "CHIEF_DECISION_ENGINEER"
    assert result["decision"] == "APPROVE"
    assert result["evidence_refs"] == ["news-ECB-2", "snapshot-1"]
    assert result["signal_output"] == "DISABLED_RESEARCH_ONLY"
    assert result["broker_execution"] == "DISABLED"
    assert registry.list(10)[0]["decision_id"] == result["decision_id"]


def test_chief_decision_rejects_missing_rationale_or_evidence(tmp_path):
    registry = ChiefDecisionRegistry(str(tmp_path / "chief.sqlite3"))
    with pytest.raises(ValueError):
        registry.append(signal_id="s1", origin_family="SCALP", decision="APPROVE",
                        rationale="", evidence_refs=["snap"])
    with pytest.raises(ValueError):
        registry.append(signal_id="s1", origin_family="SCALP", decision="APPROVE",
                        rationale="Review done", evidence_refs=[])


def test_chief_decision_ledger_is_append_only(tmp_path):
    path = str(tmp_path / "chief.sqlite3")
    registry = ChiefDecisionRegistry(path)
    registry.append(signal_id="s1", origin_family="SWING", decision="REJECT",
                     rationale="Insufficient confirmation", evidence_refs=["snapshot-2"])
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM chief_signal_decisions")


def test_latest_chief_decision_supersedes_earlier_decision_without_mutating_history(tmp_path):
    registry = ChiefDecisionRegistry(str(tmp_path / "chief.sqlite3"))
    first = registry.append(
        signal_id="signal-1", origin_family="SCALP", decision="REQUEST_EVIDENCE",
        rationale="Need the latest completed candle and spread evidence.",
        evidence_refs=["snapshot-1"],
    )
    second = registry.append(
        signal_id="signal-1", origin_family="SCALP", decision="APPROVE",
        rationale="Evidence reviewed; allow research-only paper replay.",
        evidence_refs=["snapshot-1", "snapshot-sha256"],
    )
    assert registry.latest("signal-1")["decision_id"] == second["decision_id"]
    assert registry.latest("signal-1")["decision"] == "APPROVE"
    assert len(registry.list(10)) == 2
    assert first["decision_id"] != second["decision_id"]
