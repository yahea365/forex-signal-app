import sqlite3

import pytest

from app.research.specialist_evidence_registry import SpecialistEvidenceRegistry


def valid_pair():
    manifest = {
        "contract_version": "imi-specialist-input-v1",
        "snapshot_id": "snap-1", "snapshot_sha256": "a" * 64,
        "family": "SWING", "horizon": "SWING",
        "request_sha256": "b" * 64,
    }
    output = {
        "role": "QUANT_STATISTICIAN",
        "request_sha256": "b" * 64,
        "provider_id": "unverified-vendor",
    }
    return manifest, output


def test_specialist_registry_append_get_list_and_idempotent_replay(tmp_path):
    registry = SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite"))
    manifest, output = valid_pair()
    first = registry.append(manifest, output)
    replay = registry.append(manifest, output)
    assert first["evidence_id"] == replay["evidence_id"]
    assert first["response_sha256"] == replay["response_sha256"]
    assert first["decision_authority"] == "ADVISORY_EVIDENCE_NOT_A_VOTE"
    assert registry.get(first["evidence_id"])["output"] == output
    assert len(registry.list(snapshot_id="snap-1", family="SWING")) == 1


def test_specialist_registry_rejects_mismatched_request_hash(tmp_path):
    registry = SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite"))
    manifest, output = valid_pair()
    output["request_sha256"] = "c" * 64
    with pytest.raises(ValueError, match="not bound"):
        registry.append(manifest, output)


def test_specialist_registry_is_append_only(tmp_path):
    path = tmp_path / "specialists.sqlite"
    registry = SpecialistEvidenceRegistry(str(path))
    registry.append(*valid_pair())
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM specialist_evidence")
