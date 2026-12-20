import sqlite3

import pytest

from app.research.parameter_candidate_evidence_registry import ParameterCandidateEvidenceRegistry


def valid_record():
    return {
        "grid_id": "grid-1",
        "grid_sha256": "a" * 64,
        "scientific_preregistration_id": "science-1",
        "scientific_preregistration_sha256": "b" * 64,
        "snapshot_id": "snapshot-1",
        "snapshot_sha256": "c" * 64,
        "hypothesis_id": "hypothesis-1",
        "candidate": {"fast": 5, "slow": 12},
        "family": "SWING",
        "source": "trusted-feed",
        "source_license_ref": "licence-1",
        "provider_dataset_id": "dataset-1",
        "costs_bps": {"spread": 0.2, "commission": 0.1, "slippage": 0.2, "swap": 0.1},
        "hold_bars": 3,
        "folds": [
            {"fold": 0, "train_end_index_exclusive": 5,
             "latest_possible_train_signal_origin": 1, "latest_train_label_end_index": 4,
             "first_oos_signal_origin": 5, "first_oos_entry_index": 6,
             "test_end_index_exclusive": 20, "purge_gap_observations": 3},
            {"fold": 1, "train_end_index_exclusive": 20,
             "latest_possible_train_signal_origin": 16, "latest_train_label_end_index": 19,
             "first_oos_signal_origin": 20, "first_oos_entry_index": 21,
             "test_end_index_exclusive": 40, "purge_gap_observations": 3},
        ],
        "observations": [
            {"fold": 0, "bar_index": 12, "timestamp": "2026-01-01T01:00:00+00:00",
             "gross_return_bps": 1.0, "net_return_bps": 0.4, "date_cluster": "2026-01-01"},
            {"fold": 1, "bar_index": 30, "timestamp": "2026-01-01T03:00:00+00:00",
             "gross_return_bps": 1.0, "net_return_bps": 0.4, "date_cluster": "2026-01-01"},
        ],
        "evaluation_status": "REJECTED_OR_INSUFFICIENT",
    }


def test_candidate_evidence_is_content_addressed_and_idempotently_readable(tmp_path):
    registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    created = registry.append(valid_record())
    assert created["immutable"] is True
    assert created["status"] == "CANDIDATE_OOS_EVIDENCE_RESEARCH_ONLY"
    loaded = registry.get_for_hypothesis("grid-1", "hypothesis-1")
    assert loaded["evidence_sha256"] == created["evidence_sha256"]
    assert loaded["record"] == valid_record()
    assert len(registry.list_for_grid("grid-1")) == 1


def test_candidate_evidence_rejects_gross_net_cost_mismatch(tmp_path):
    registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    record = valid_record()
    record["observations"][0]["net_return_bps"] = 0.9
    with pytest.raises(ValueError, match="reconcile"):
        registry.append(record)


def test_candidate_evidence_rejects_observation_outside_oos_fold(tmp_path):
    registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    record = valid_record()
    record["observations"][0]["bar_index"] = 5
    with pytest.raises(ValueError, match="outside"):
        registry.append(record)


def test_candidate_evidence_rejects_insufficient_purge_gap(tmp_path):
    registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    record = valid_record()
    record["folds"][0]["purge_gap_observations"] = 2
    with pytest.raises(ValueError, match="boundaries"):
        registry.append(record)


def test_candidate_evidence_rejects_duplicate_grid_hypothesis(tmp_path):
    registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    registry.append(valid_record())
    with pytest.raises(ValueError, match="already exists"):
        registry.append(valid_record())


def test_candidate_evidence_sqlite_ledger_is_append_only(tmp_path):
    path = tmp_path / "evidence.sqlite"
    registry = ParameterCandidateEvidenceRegistry(str(path))
    registry.append(valid_record())
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM parameter_candidate_evidence")


def test_candidate_evidence_can_be_resolved_by_immutable_id(tmp_path):
    registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    created = registry.append(valid_record())
    loaded = registry.get(created["evidence_id"])
    assert loaded["evidence_id"] == created["evidence_id"]
    assert loaded["evidence_sha256"] == created["evidence_sha256"]
    assert loaded["record"] == valid_record()
    assert registry.get("missing-evidence") is None


def test_candidate_evidence_read_checks_indexed_metadata_and_schema(tmp_path):
    import hashlib
    import json
    path = tmp_path / "indexed.sqlite"
    registry = ParameterCandidateEvidenceRegistry(str(path))
    stored = registry.append(valid_record())
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER candidate_evidence_no_update")
        db.execute("UPDATE parameter_candidate_evidence SET grid_id=? WHERE evidence_id=?",
                   ("other-grid",stored["evidence_id"]))
    with pytest.raises(RuntimeError, match="indexed metadata"):
        registry.get(stored["evidence_id"])
