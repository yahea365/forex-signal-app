from __future__ import annotations

import hashlib
import json

import pytest

from app.research.final_chain_evaluator import digest, evaluate_final_chain
from app.research.final_chain_registry import FinalChainEvaluationRegistry


def fixtures():
    invention_id = "a" * 64
    prereg_sha = "b" * 64
    snapshot_sha = "c" * 64
    method_sha = "d" * 64
    artifact_sha = "e" * 64
    run_id = "f" * 64
    prereg_id = "prereg-001"
    family_id = "family-001"
    family_sha = "1" * 64
    math_receipt_id = "2" * 64
    multiplicity_id = "3" * 64
    provenance_id = "4" * 64

    references = {
        "invention_id": invention_id,
        "preregistration_id": prereg_id,
        "snapshot_id": "snapshot-001",
        "sandbox_run_id": run_id,
        "parameter_grid_id": "grid-001",
        "candidate_evidence_id": "candidate-evidence-001",
        "multiplicity_family_id": family_id,
        "multiplicity_assessment_id": multiplicity_id,
        "scientific_assessment_id": "5" * 64,
        "mathematical_receipt_id": math_receipt_id,
        "provenance_attestation_id": provenance_id,
        "independent_review_id": None,
    }
    invention = {"invention_id": invention_id, "family": "SCALP"}
    family_spec = {
        "correction_method": "holm", "alpha": 0.05,
        "hypothesis_ids": ["h1", "h2"],
    }
    family = {"family_id": family_id, "spec_sha256": family_sha,
              "specification": family_spec}
    prereg_spec = {
        "invention_id": invention_id, "family": "SCALP",
        "method_id": "log-return-v1", "method_sha256": method_sha,
        "invention_method_binding": {"invention_id": invention_id},
        "minimum_observations": 2, "minimum_independent_clusters": 2,
        "alpha": 0.05,
        "multiple_testing": {
            "method": "Holm", "family_preregistration_id": family_id,
            "family_preregistration_sha256": family_sha,
        },
        "temporal_split": {"training_window": "expanding", "purge_gap": "3 bars"},
        "cost_model": {
            "spread_bps": 0.2, "commission_bps": 0.1,
            "slippage_bps": 0.2, "swap_bps": 0.0,
        },
    }
    prereg = {
        "preregistration_id": prereg_id,
        "preregistration_sha256": prereg_sha,
        "specification": prereg_spec,
    }
    snapshot = {
        "snapshot_id": "snapshot-001", "checksum_sha256": snapshot_sha,
        "source": "provider-001", "source_license_ref": "license-001",
        "provider_dataset_id": "dataset-001",
    }
    trades = [
        {"fold": 1, "signal_timestamp": "2026-01-01T00:05:00+00:00",
         "entry_timestamp": "2026-01-01T00:10:00+00:00",
         "exit_timestamp": "2026-01-01T00:15:00+00:00", "net_return_bps": 1.0},
        {"fold": 1, "signal_timestamp": "2026-01-01T00:20:00+00:00",
         "entry_timestamp": "2026-01-01T00:25:00+00:00",
         "exit_timestamp": "2026-01-01T00:30:00+00:00", "net_return_bps": 1.0},
    ]
    report = {
        "invention_id": invention_id, "snapshot_id": "snapshot-001",
        "snapshot_checksum_sha256": snapshot_sha, "trade_count": 2,
        "trades": trades, "fold_count": 1,
        "fold_summaries": [{
            "fold": 1, "start_timestamp": "2026-01-01T00:00:00+00:00",
            "end_timestamp": "2026-01-01T00:35:00+00:00", "trade_count": 2,
        }],
        "promotion": "FORBIDDEN", "signal_emission": "DISABLED",
    }
    program = {"costs_bps": {"spread": 0.2, "commission": 0.1,
                             "slippage": 0.2, "swap": 0.0}}
    sandbox = {
        "run_id": run_id,
        "payload": {
            "invention_id": invention_id, "snapshot_id": "snapshot-001",
            "snapshot_checksum_sha256": snapshot_sha,
            "preregistration_id": prereg_id, "preregistration_sha256": prereg_sha,
            "report": report,
            "evidence": {"program": program, "provenance_attestation_id": provenance_id},
        },
    }
    multiplicity_result = {
        "contract_version": "imi-familywise-assessment-v1",
        "correction_method": "holm", "family_alpha": 0.05,
        "registered_family_size": 2, "hypotheses": ["h1", "h2"],
        "results": [], "family_complete": True,
        "promotion": "FORBIDDEN", "signal_emission": "DISABLED",
    }
    multiplicity_result["assessment_sha256"] = hashlib.sha256(
        json.dumps(multiplicity_result, sort_keys=True, separators=(",", ":"),
                   allow_nan=False).encode()
    ).hexdigest()
    multiplicity = {
        "assessment_id": multiplicity_id, "family_id": family_id,
        "family_spec_sha256": family_sha, "result": multiplicity_result,
    }
    grid = {
        "grid_id": "grid-001", "grid_sha256": "6" * 64,
        "specification": {
            "scientific_preregistration_id": prereg_id,
            "scientific_preregistration_sha256": prereg_sha,
            "method_id": "log-return-v1", "method_sha256": method_sha,
            "family": "SCALP", "snapshot_id": "snapshot-001",
            "snapshot_sha256": snapshot_sha,
            "candidate_grid": [{"fast": 5, "slow": 20, "hypothesis_id": "h1"}],
            "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                           "slippage_bps": 0.2, "swap_bps": 0.0},
            "hold_bars": 1, "folds": 2,
        },
    }
    candidate_evidence = {
        "evidence_id": "candidate-evidence-001",
        "evidence_sha256": "7" * 64,
        "record": {
            "grid_id": "grid-001", "grid_sha256": "6" * 64,
            "scientific_preregistration_id": prereg_id,
            "scientific_preregistration_sha256": prereg_sha,
            "snapshot_id": "snapshot-001", "snapshot_sha256": snapshot_sha,
            "hypothesis_id": "h1", "candidate": {"fast": 5, "slow": 20},
            "source": "provider-001", "source_license_ref": "license-001",
            "provider_dataset_id": "dataset-001", "family": "SCALP",
            "costs_bps": {"spread": 0.2, "commission": 0.1,
                          "slippage": 0.2, "swap": 0.0},
            "hold_bars": 1, "folds": [{}, {}],
        },
    }
    scientific = {
        "assessment_id": references["scientific_assessment_id"],
        "artifact_sha256": artifact_sha, "preregistration_sha256": prereg_sha,
        "parameter_grid_id": "grid-001", "parameter_grid_sha256": "6" * 64,
        "parameter_candidate_evidence_id": "candidate-evidence-001",
        "parameter_candidate_evidence_sha256": "7" * 64,
        "source_snapshot_id": "snapshot-001", "source_snapshot_sha256": snapshot_sha,
        "gates": {"statistical_validity": True, "data_sufficiency": True,
                  "temporal_oos": True, "net_economic_validity": True},
        "details": {
            "observations": 2, "independent_date_clusters": 2,
            "effective_sample_size": 2,
            "mathematical_verification_audit": {"receipt_id": math_receipt_id},
            "multiplicity_assessment": {"assessment_id": multiplicity_id},
        },
    }
    math_receipt = {
        "receipt_id": math_receipt_id, "artifact_sha256": artifact_sha,
        "status": "VERIFIED",
        "verifier_receipt": {
            "verified": True, "method_sha256": method_sha,
            "theorem_id": "log-return-telescoping-v1",
        },
    }
    provenance = {
        "attestation_id": provenance_id, "snapshot_id": "snapshot-001",
        "snapshot_checksum_sha256": snapshot_sha,
        "status": "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY",
        "evidence_content_status": "HASH_MATCHED_TO_SIGNED_CLAIM",
    }
    return locals()


def evaluate(data):
    return evaluate_final_chain(
        references=data["references"], invention=data["invention"],
        preregistration=data["prereg"], snapshot=data["snapshot"],
        sandbox_run=data["sandbox"], parameter_grid=data["grid"],
        candidate_evidence=data["candidate_evidence"], invention_assessment=None,
        multiplicity_family=data["family"], multiplicity_assessment=data["multiplicity"],
        scientific_assessment=data["scientific"],
        mathematical_receipt=data["math_receipt"],
        provenance_attestation=data["provenance"], independent_review=None,
    )


def test_final_chain_fails_closed_and_reports_each_scientific_gate():
    data = fixtures()
    result = evaluate(data)
    assert result["gates"]["mathematical_validity"]["status"] == "PASS"
    assert result["gates"]["statistical_validity"]["status"] == "PASS"
    assert result["gates"]["temporal_validity"]["status"] == "PASS"
    assert result["gates"]["oos_information_validity"]["status"] == "PASS"
    assert result["gates"]["economic_validity"]["status"] == "PASS"
    assert result["gates"]["independent_review"]["status"] == "BLOCKED"
    assert result["overall_status"] == "BLOCKED"
    assert result["promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"


def test_final_chain_blocks_mismatched_multiplicity_family_and_math_receipt():
    data = fixtures()
    data["family"]["spec_sha256"] = "9" * 64
    data["math_receipt"]["verifier_receipt"]["method_sha256"] = "8" * 64
    result = evaluate(data)
    assert result["gates"]["statistical_validity"]["status"] == "BLOCKED"
    assert result["gates"]["mathematical_validity"]["status"] == "BLOCKED"


def test_final_chain_blocks_temporal_overlap_and_unverified_provenance():
    data = fixtures()
    data["sandbox"]["payload"]["report"]["trades"][1]["entry_timestamp"] = "2026-01-01T00:12:00+00:00"
    data["provenance"]["status"] = "PENDING_TRUST_ANCHOR"
    result = evaluate(data)
    assert result["gates"]["temporal_validity"]["status"] == "BLOCKED"
    assert result["gates"]["oos_information_validity"]["status"] == "BLOCKED"


def test_final_chain_registry_is_content_addressed_append_only_and_replayable(tmp_path):
    data = fixtures()
    result = evaluate(data)
    registry = FinalChainEvaluationRegistry(str(tmp_path / "final-chain.sqlite3"))
    first = registry.append(data["references"], result)
    replay = registry.append(data["references"], result)
    assert first["evaluation_id"] == replay["evaluation_id"]
    assert replay["idempotent_replay"] is True
    assert registry.get(first["evaluation_id"])["integrity_status"] == "VERIFIED"
    assert len(registry.list()) == 1


def test_final_chain_registry_rejects_promotion_enabled_result(tmp_path):
    data = fixtures()
    result = evaluate(data)
    result["promotion"] = "ALLOWED"
    registry = FinalChainEvaluationRegistry(str(tmp_path / "forbidden.sqlite3"))
    with pytest.raises(ValueError, match="cannot enable promotion"):
        registry.append(data["references"], result)


def test_final_chain_api_persists_and_resolves_current_references(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main

    data = fixtures()

    class FakeRegistry:
        def __init__(self, value):
            self.value = value
        def get(self, record_id, *args):
            if self.value is None:
                return None
            expected = self.value.get("invention_id") or self.value.get("preregistration_id") or self.value.get("snapshot_id") or self.value.get("run_id") or self.value.get("family_id") or self.value.get("assessment_id") or self.value.get("receipt_id") or self.value.get("attestation_id")
            return self.value if expected is None or record_id == expected else None

    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "INVENTIONS", FakeRegistry(data["invention"]))
    monkeypatch.setattr(main, "SCIENTIFIC_PREREGISTRATIONS", FakeRegistry(data["prereg"]))
    monkeypatch.setattr(main, "SNAPSHOTS", FakeRegistry(data["snapshot"]))
    monkeypatch.setattr(main, "SANDBOX_RUNS", FakeRegistry(data["sandbox"]))
    monkeypatch.setattr(main, "PARAMETER_GRIDS", FakeRegistry(data["grid"]))
    monkeypatch.setattr(main, "PARAMETER_CANDIDATE_EVIDENCE", FakeRegistry(data["candidate_evidence"]))
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES", FakeRegistry(data["family"]))
    monkeypatch.setattr(main, "MULTIPLICITY_ASSESSMENTS", FakeRegistry(data["multiplicity"]))
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS", FakeRegistry(data["scientific"]))
    monkeypatch.setattr(main, "MATH_VERIFICATIONS", FakeRegistry(data["math_receipt"]))
    monkeypatch.setattr(main, "PROVENANCE_ATTESTATIONS", FakeRegistry(data["provenance"]))
    monkeypatch.setattr(main, "_verify_sandbox_run_references", lambda record: record)
    monkeypatch.setattr(
        main, "FINAL_CHAIN_EVALUATIONS",
        FinalChainEvaluationRegistry(str(tmp_path / "api-final-chain.sqlite3")),
    )
    client = TestClient(main.app)
    response = client.post("/api/research/final-chain/evaluate", json=data["references"])
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["evaluation"]["overall_status"] == "BLOCKED"
    fetched = client.get("/api/research/final-chain/evaluations/" + created["evaluation_id"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["current_reference_evaluation"]["overall_status"] == "BLOCKED"


def test_final_chain_does_not_upgrade_signed_reviewer_claim_to_credential_verification():
    data = fixtures()
    review = {
        "status": "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY",
        "credential_content_status": "HASH_MATCHED_TO_SIGNED_CLAIM",
        "review_evidence_content_status": "HASH_MATCHED_TO_SIGNED_CLAIM",
        "receipt": {
            "subject_type": "SANDBOX_OOS_RUN",
            "subject_id": data["references"]["sandbox_run_id"],
            "review_scope": ["FULL_CHAIN"],
            "review_outcome": "PASS",
            "coi_status": "DECLARED_NO_KNOWN_CONFLICT",
        },
    }
    result = evaluate_final_chain(
        references=data["references"], invention=data["invention"],
        preregistration=data["prereg"], snapshot=data["snapshot"],
        sandbox_run=data["sandbox"], parameter_grid=data["grid"],
        candidate_evidence=data["candidate_evidence"], invention_assessment=None,
        multiplicity_family=data["family"], multiplicity_assessment=data["multiplicity"],
        scientific_assessment=data["scientific"],
        mathematical_receipt=data["math_receipt"],
        provenance_attestation=data["provenance"],
        independent_review=review,
    )
    assert result["gates"]["independent_review"]["status"] == "BLOCKED"
    assert any("credential" in reason for reason in result["gates"]["independent_review"]["reasons"])
    assert result["overall_status"] == "BLOCKED"


def test_final_chain_blocks_oos_gate_until_source_document_bytes_match_signed_digest():
    data = fixtures()
    data["provenance"].pop("evidence_content_status")
    result = evaluate(data)
    assert result["gates"]["oos_information_validity"]["status"] == "BLOCKED"
    assert any("evidence bytes" in reason
               for reason in result["gates"]["oos_information_validity"]["reasons"])
