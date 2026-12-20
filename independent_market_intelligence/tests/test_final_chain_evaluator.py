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
        "method_sha256": method_sha,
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
    snapshot = {"snapshot_id": "snapshot-001", "checksum_sha256": snapshot_sha}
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
    scientific = {
        "assessment_id": references["scientific_assessment_id"],
        "artifact_sha256": artifact_sha, "preregistration_sha256": prereg_sha,
        "gates": {"statistical_validity": True, "data_sufficiency": True},
        "details": {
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
    }
    return locals()


def evaluate(data):
    return evaluate_final_chain(
        references=data["references"], invention=data["invention"],
        preregistration=data["prereg"], snapshot=data["snapshot"],
        sandbox_run=data["sandbox"], multiplicity_family=data["family"],
        multiplicity_assessment=data["multiplicity"],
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
    assert result["gates"]["oos_information_validity"]["status"] == "BLOCKED"
    assert result["gates"]["economic_validity"]["status"] == "BLOCKED"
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
