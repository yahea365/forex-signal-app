from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from app.research.sandbox_run_registry import (
    CONTRACT_VERSION,
    SandboxRunConflict,
    SandboxRunRegistry,
)


def sample(invention_id="a" * 64, preregistration_id=None, preregistration_sha256=None):
    program = {"dsl_version": "imi-sandbox-dsl-v1"}
    program_sha256 = hashlib.sha256(json.dumps(
        program,sort_keys=True,separators=(",",":"),ensure_ascii=False,
        allow_nan=False).encode("utf-8")).hexdigest()
    attestation_id = "e" * 64 if preregistration_id is not None else None
    provenance_status = (
        "INDEPENDENT_ATTESTATION_VERIFIED_CLAIM_ONLY" if attestation_id is not None
        else "UNVERIFIED_NO_INDEPENDENT_ATTESTATION"
    )
    report = {
        "status": "SANDBOX_EXECUTED_RESEARCH_ONLY",
        "invention_id": invention_id,
        "snapshot_id": "snapshot-001",
        "snapshot_checksum_sha256": "b" * 64,
        "program_sha256": program_sha256,
        "preregistration_id": preregistration_id,
        "preregistration_sha256": preregistration_sha256,
        "preregistration_linkage_status": (
            "DECLARED_PENDING_INDEPENDENT_REVIEW" if preregistration_id is not None
            else "UNLINKED_EXPLORATORY_NOT_ELIGIBLE"
        ),
        "provenance_attestation_id": attestation_id,
        "provenance_attestation_sha256": attestation_id,
        "provenance_attestation_status": provenance_status,
        "trade_count": 2,
        "oos_start_timestamp": "2026-01-01T00:00:00+00:00",
        "oos_end_timestamp": "2026-01-01T03:00:00+00:00",
        "fold_count": 2,
        "fold_summaries": [
            {"fold": 1, "start_timestamp": "2026-01-01T00:00:00+00:00",
             "end_timestamp": "2026-01-01T01:00:00+00:00", "bars": 12,
             "trade_count": 1, "net_return_bps": 2.0},
            {"fold": 2, "start_timestamp": "2026-01-01T02:00:00+00:00",
             "end_timestamp": "2026-01-01T03:00:00+00:00", "bars": 12,
             "trade_count": 1, "net_return_bps": -1.0},
        ],
        "trades": [
            {"fold": 1, "direction": "BUY", "net_return_bps": 2.0},
            {"fold": 2, "direction": "SELL", "net_return_bps": -1.0},
        ],
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
    }
    evidence = {
        "invention_id": invention_id,
        "snapshot_id": report["snapshot_id"],
        "snapshot_checksum_sha256": report["snapshot_checksum_sha256"],
        "program_sha256": report["program_sha256"],
        "program": program,
        "preregistration_id": preregistration_id,
        "preregistration_sha256": preregistration_sha256,
        "preregistration_linkage_status": (
            "DECLARED_PENDING_INDEPENDENT_REVIEW" if preregistration_id is not None
            else "UNLINKED_EXPLORATORY_NOT_ELIGIBLE"
        ),
        "provenance_attestation_id": attestation_id,
        "provenance_attestation_sha256": attestation_id,
        "provenance_attestation_status": provenance_status,
        "source_provider": "licensed-provider",
        "source_timestamp": "2026-01-02T00:00:00+00:00",
        "source_license_ref": "license-reference-001",
        "provider_dataset_id": "dataset-001",
        "fold_summaries": report["fold_summaries"],
        "oos_start_timestamp": "2026-01-01T00:00:00+00:00",
        "oos_end_timestamp": "2026-01-01T03:00:00+00:00",
    }
    return report, evidence


def append(registry, **overrides):
    report, evidence = sample(**overrides)
    return registry.append(
        invention_id=report["invention_id"],
        report=report,
        evidence=evidence,
        preregistration_id=overrides.get("preregistration_id"),
        preregistration_sha256=overrides.get("preregistration_sha256"),
    )


def test_sandbox_run_registry_is_content_addressed_and_replayable(tmp_path):
    registry = SandboxRunRegistry(str(tmp_path / "runs.sqlite3"))
    first = append(registry)
    replay = append(registry)
    assert first["run_id"] == replay["run_id"]
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    loaded = registry.get(first["run_id"])
    assert loaded["integrity_status"] == "VERIFIED"
    assert loaded["payload"]["report"]["trades"][0]["net_return_bps"] == 2.0
    assert loaded["payload"]["report"]["fold_summaries"][1]["fold"] == 2
    assert len(registry.list("a" * 64)) == 1
    assert registry.get("f" * 64) is None


def test_sandbox_run_registry_binds_preregistration_id_and_digest(tmp_path):
    registry = SandboxRunRegistry(str(tmp_path / "linked.sqlite3"))
    item = append(
        registry,
        preregistration_id="prereg-001",
        preregistration_sha256="d" * 64,
    )
    loaded = registry.get(item["run_id"])
    assert loaded["payload"]["preregistration_id"] == "prereg-001"
    assert loaded["payload"]["preregistration_sha256"] == "d" * 64


def test_sandbox_run_registry_rejects_mismatched_snapshot_and_report(tmp_path):
    registry = SandboxRunRegistry(str(tmp_path / "mismatch.sqlite3"))
    report, evidence = sample()
    evidence["snapshot_checksum_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="evidence snapshot_checksum"):
        registry.append(invention_id="a" * 64, report=report, evidence=evidence)


def test_sandbox_run_registry_rejects_partial_preregistration_reference(tmp_path):
    registry = SandboxRunRegistry(str(tmp_path / "partial.sqlite3"))
    report, evidence = sample()
    evidence["preregistration_id"] = "prereg-001"
    with pytest.raises(ValueError, match="must be supplied together"):
        registry.append(
            invention_id="a" * 64, report=report, evidence=evidence,
            preregistration_id="prereg-001",
        )


def test_sandbox_run_registry_detects_out_of_band_payload_tampering(tmp_path):
    path = tmp_path / "tamper.sqlite3"
    registry = SandboxRunRegistry(str(path))
    item = append(registry)
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER sandbox_oos_runs_no_update")
        row = db.execute(
            "SELECT payload_json FROM sandbox_oos_runs WHERE run_id=?",
            (item["run_id"],),
        ).fetchone()
        payload = json.loads(row[0])
        payload["report"]["trades"][0]["net_return_bps"] = 999.0
        db.execute(
            "UPDATE sandbox_oos_runs SET payload_json=? WHERE run_id=?",
            (json.dumps(payload, sort_keys=True, separators=(",", ":")), item["run_id"]),
        )
    with pytest.raises(RuntimeError, match="digest or indexed metadata mismatch"):
        registry.get(item["run_id"])


def test_sandbox_run_registry_sqlite_triggers_prevent_update_and_delete(tmp_path):
    path = tmp_path / "append-only.sqlite3"
    registry = SandboxRunRegistry(str(path))
    item = append(registry)
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE sandbox_oos_runs SET created_at='changed' WHERE run_id=?",
                       (item["run_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM sandbox_oos_runs WHERE run_id=?", (item["run_id"],))


def test_sandbox_run_registry_rejects_program_digest_mismatch(tmp_path):
    registry = SandboxRunRegistry(str(tmp_path / "program-mismatch.sqlite3"))
    report, evidence = sample()
    evidence["program"] = {"dsl_version": "different-version"}
    with pytest.raises(ValueError, match="program digest"):
        registry.append(invention_id="a" * 64, report=report, evidence=evidence)


def test_sandbox_run_registry_requires_complete_provenance_and_fold_references(tmp_path):
    registry = SandboxRunRegistry(str(tmp_path / "provenance.sqlite3"))
    report, evidence = sample()
    evidence.pop("source_license_ref")
    with pytest.raises(ValueError, match="source_license_ref is required"):
        registry.append(invention_id="a" * 64, report=report, evidence=evidence)

    report, evidence = sample()
    evidence["fold_summaries"] = []
    with pytest.raises(ValueError, match="fold boundaries and time range"):
        registry.append(invention_id="a" * 64, report=report, evidence=evidence)
