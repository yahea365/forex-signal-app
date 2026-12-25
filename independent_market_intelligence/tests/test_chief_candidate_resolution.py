from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi import HTTPException

from app.research import organizational_api as api


def _candidate_db(path, signal_id="sig-1", family="SCALP"):
    path.parent.mkdir(parents=True, exist_ok=True)
    packet = {
        "signal_id": signal_id, "family": family, "status": "ACTIVE_RULE_BASED_SIGNAL",
        "snapshot_id": "snap-immutable-1", "snapshot_sha256": "a" * 64,
        "symbol": "EURUSD", "direction": "BUY", "timeframe": "M5",
    }
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE signals(
            signal_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, family TEXT NOT NULL,
            market_timestamp TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)""")
        db.execute("INSERT INTO signals VALUES(?,?,?,?,?,?)",
                   (signal_id, "EURUSD", family, "2026-12-24T10:00:00Z",
                    "2026-12-24T10:00:01Z", json.dumps(packet)))


def test_chief_resolver_requires_candidate_to_exist_and_match_family(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DATA_DIR", tmp_path)
    _candidate_db(tmp_path / "active_signal_ledger.sqlite3")
    resolved = api._resolve_chief_candidate("sig-1", "SCALP")
    assert resolved["snapshot_id"] == "snap-immutable-1"
    assert resolved["snapshot_sha256"] == "a" * 64
    with pytest.raises(HTTPException) as missing:
        api._resolve_chief_candidate("invented-id", "SCALP")
    assert missing.value.status_code == 404
    with pytest.raises(HTTPException) as mismatch:
        api._resolve_chief_candidate("sig-1", "SWING")
    assert mismatch.value.status_code == 409


def test_chief_decision_endpoint_requires_family_manager_signoff_and_snapshot_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DATA_DIR", tmp_path)
    monkeypatch.setattr(api, "_authorize", lambda authorization: None)
    from app.research.chief_decision_registry import ChiefDecisionRegistry
    monkeypatch.setattr(api, "CHIEF_DECISION_REGISTRY", ChiefDecisionRegistry(str(tmp_path / "chief.sqlite3")))
    _candidate_db(tmp_path / "active_signal_ledger.sqlite3")
    with pytest.raises(HTTPException) as missing_evidence:
        api.append_chief_signal_decision({
            "signal_id": "sig-1", "origin_family": "SCALP", "decision": "APPROVE",
            "rationale": "Review candidate evidence and risk.",
            "evidence_refs": ["news-event-1"],
        })
    assert missing_evidence.value.status_code == 409
    from app.research.family_manager_decision_registry import FamilyManagerDecisionRegistry
    monkeypatch.setattr(
        api, "FAMILY_MANAGER_DECISION_REGISTRY",
        FamilyManagerDecisionRegistry(str(tmp_path / "family-manager.sqlite3")),
    )
    with pytest.raises(HTTPException) as missing_manager:
        api.append_chief_signal_decision({
            "signal_id": "sig-1", "origin_family": "SCALP", "decision": "APPROVE",
            "rationale": "Review candidate evidence and risk.",
            "evidence_refs": ["snap-immutable-1", "a" * 64],
        })
    assert missing_manager.value.status_code == 409
    manager = api.FAMILY_MANAGER_DECISION_REGISTRY.append(
        signal_id="sig-1", family="SCALP",
        manager_role_id="FAMILY-MANAGER-SCALP-001",
        decision="APPROVE", rationale="Manager reviewed structure and risk.",
        evidence_refs=["snap-immutable-1", "a" * 64],
        snapshot_id="snap-immutable-1", snapshot_sha256="a" * 64,
    )
    with pytest.raises(HTTPException) as missing_snapshot:
        api.append_chief_signal_decision({
            "signal_id": "sig-1", "origin_family": "SCALP", "decision": "APPROVE",
            "rationale": "Chief review must bind the decision to the candidate checksum.",
            "evidence_refs": ["news-event-1", manager["decision_id"], manager["payload_sha256"]],
        })
    assert missing_snapshot.value.status_code == 422
    result = api.append_chief_signal_decision({
        "signal_id": "sig-1", "origin_family": "SCALP", "decision": "APPROVE",
        "rationale": "Chief reviewed family sign-off, snapshot and risk evidence.",
        "evidence_refs": [
            "snap-immutable-1", "a" * 64,
            manager["decision_id"], manager["payload_sha256"],
        ],
    })
    assert result["candidate_verified"] is True
    assert result["organization_output"] == "DISABLED_RESEARCH_ONLY"
    assert result["signal_emission"] == "DISABLED"
    assert result["broker_execution"] == "DISABLED"
