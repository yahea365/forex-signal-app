import sqlite3

import pytest

from app.research.specialist_evidence_registry import SpecialistEvidenceRegistry
from app.research.specialist_contract import canonical_sha256


def valid_pair():
    manifest = {
        "contract_version": "imi-specialist-input-v1",
        "snapshot_id": "snap-1", "snapshot_sha256": "a" * 64,
        "snapshot_timestamp": "2026-01-01T00:00:00+00:00",
        "symbol": "EURUSD", "timeframe": "M5",
        "family": "SWING", "horizon": "SWING",
        "evidence_refs": [{"kind": "MARKET_SNAPSHOT", "reference": "snap-1", "sha256": "a" * 64}],
        "feature_bundle": {"status": "UNAVAILABLE"},
        "constraints": {"evidence_only": True, "signal_emission": False},
    }
    manifest["request_sha256"] = canonical_sha256(manifest)
    output = {
        "contract_version": "imi-specialist-evidence-v1",
        "specialist_id": "quant-stat-1", "role": "QUANT_STATISTICIAN",
        "provider_id": "unverified-vendor", "model_id": "model-x", "model_version": "v1",
        "request_sha256": manifest["request_sha256"], "snapshot_id": "snap-1",
        "snapshot_sha256": "a" * 64, "family": "SWING", "horizon": "SWING",
        "as_of": "2025-12-31T23:59:00+00:00", "assessment": "NEUTRAL",
        "confidence": None, "calibration_status": "UNCALIBRATED", "calibration_ref": None,
        "evidence_refs": manifest["evidence_refs"], "findings": ["test finding"],
        "dissent": [], "assumptions": [], "abstain_reason": None,
        "latency_ms": 100, "cost_usd": 0.0,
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


def test_specialist_registry_rejects_manifest_digest_tampering(tmp_path):
    registry = SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite"))
    manifest, output = valid_pair()
    manifest["symbol"] = "GBPUSD"
    with pytest.raises(ValueError, match="digest integrity"):
        registry.append(manifest, output)


def test_specialist_registry_rejects_output_snapshot_or_family_mismatch(tmp_path):
    registry = SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite"))
    manifest, output = valid_pair()
    output["snapshot_id"] = "other-snapshot"
    with pytest.raises(ValueError, match="identity differs"):
        registry.append(manifest, output)


def test_specialist_registry_rejects_wrong_contract_role_and_nonfinite_json(tmp_path):
    registry = SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite"))
    manifest, output = valid_pair()
    output["role"] = "MADE_UP_ROLE"
    with pytest.raises(ValueError, match="contract version or role"):
        registry.append(manifest, output)
    manifest, output = valid_pair()
    output["cost_usd"] = float("nan")
    with pytest.raises(ValueError, match="canonical JSON"):
        registry.append(manifest, output)
