from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from app.research.final_chain_evaluator import digest, evaluate_final_chain
from app.research.final_chain_registry import FinalChainEvaluationRegistry
from app.research.multiple_testing import evaluate_preregistered_family


def _attach_record_digest(record,field):
    payload=dict(record)
    payload.pop(field,None)
    record[field]=hashlib.sha256(
        json.dumps(payload,sort_keys=True,separators=(",",":"),
                   ensure_ascii=False,allow_nan=False).encode("utf-8")
    ).hexdigest()
    return record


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
    family = {"family_id": family_id, "created_at":"2025-12-01T00:00:00+00:00",
              "spec_sha256": family_sha, "specification": family_spec}
    prereg_spec = {
        "invention_id": invention_id, "family": "SCALP",
        "method_id": "log-return-v1", "method_sha256": method_sha,
        "invention_method_binding": {
            "contract_version": "imi-invention-method-binding-v1",
            "invention_id": invention_id,
            "method_id": "log-return-v1",
            "method_sha256": method_sha,
            "relation": "RESEARCH_VARIANT",
            "mapping_statement": (
                "The frozen method definition is represented by the registered method identity; "
                "the walk-forward evaluator and restricted sandbox program are not asserted to be "
                "algorithmically equivalent."
            ),
            "mapping_sha256": hashlib.sha256(
                ("The frozen method definition is represented by the registered method identity; "
                 "the walk-forward evaluator and restricted sandbox program are not asserted to be "
                 "algorithmically equivalent.").encode("utf-8")
            ).hexdigest(),
            "limitations": [
                "Independent equivalence between the declared method, walk-forward evaluator and sandbox program is unverified."
            ],
        },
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
        "created_at":"2025-12-02T00:00:00+00:00",
        "preregistration_sha256": prereg_sha,
        "specification": prereg_spec,
    }
    snapshot = {
        "snapshot_id": "snapshot-001", "created_at":"2025-12-02T12:00:00+00:00",
        "checksum_sha256": snapshot_sha,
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
        "run_id": run_id, "created_at":"2025-12-04T00:00:00+00:00",
        "payload": {
            "invention_id": invention_id, "snapshot_id": "snapshot-001",
            "snapshot_checksum_sha256": snapshot_sha,
            "preregistration_id": prereg_id, "preregistration_sha256": prereg_sha,
            "report": report,
            "evidence": {
                "program": program,
                "program_sha256": hashlib.sha256(
                    json.dumps(program,sort_keys=True,separators=(",",":"),
                               ensure_ascii=False,allow_nan=False).encode("utf-8")
                ).hexdigest(),
                "provenance_attestation_id": provenance_id,
            },
        },
    }
    grid = {
        "grid_id": "grid-001", "created_at":"2025-12-03T00:00:00+00:00",
        "grid_sha256": "6" * 64,
        "specification": {
            "scientific_preregistration_id": prereg_id,
            "scientific_preregistration_sha256": prereg_sha,
            "method_id": "log-return-v1", "method_sha256": method_sha,
            "family": "SCALP", "snapshot_id": "snapshot-001",
            "snapshot_sha256": snapshot_sha,
            "candidate_grid": [
                {"fast": 5, "slow": 20, "hypothesis_id": "h1"},
                {"fast": 8, "slow": 34, "hypothesis_id": "h2"},
            ],
            "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                           "slippage_bps": 0.2, "swap_bps": 0.0},
            "hold_bars": 1, "folds": 2,
        },
    }
    candidate_evidence = {
        "evidence_id": "candidate-evidence-001", "created_at":"2025-12-04T01:00:00+00:00",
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
            "evaluation_status": "RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW",
            "observations": [
                {"fold": 1, "bar_index": 10, "timestamp": "2026-01-01T00:10:00+00:00",
                 "gross_return_bps": 1.5, "net_return_bps": 1.0, "date_cluster": "2026-01-01"},
                {"fold": 2, "bar_index": 20, "timestamp": "2026-01-02T00:10:00+00:00",
                 "gross_return_bps": 1.5, "net_return_bps": 1.0, "date_cluster": "2026-01-02"},
            ],
        },
    }
    scientific = {
        "assessment_id": references["scientific_assessment_id"],
        "created_at":"2025-12-07T00:01:00+00:00",
        "assessment_version":"imi-five-gate-evidence-v1",
        "family":"SCALP","status":"RESEARCH_SCREEN_PASS_PENDING_INDEPENDENT_REVIEW",
        "promotion":"FORBIDDEN","signal_emission":"DISABLED",
        "artifact_sha256": artifact_sha, "preregistration_sha256": prereg_sha,
        "registered_preregistration_id": prereg_id,
        "primary_hypothesis_id": "h1",
        "multiplicity_family_preregistration_id": family_id,
        "multiplicity_family_preregistration_sha256": family_sha,
        "parameter_grid_id": "grid-001", "parameter_grid_sha256": "6" * 64,
        "parameter_candidate_evidence_id": "candidate-evidence-001",
        "parameter_candidate_evidence_sha256": "7" * 64,
        "source_snapshot_id": "snapshot-001", "source_snapshot_sha256": snapshot_sha,
        "gates": {"mathematical_validity": True, "statistical_validity": True,
                  "data_sufficiency": True, "temporal_oos": True,
                  "net_economic_validity": True},
        "details": {
            "observations": 2, "independent_date_clusters": 2,
            "effective_sample_size": 2, "mean_net_bps": 1.0,
            "raw_p_value_one_sided": 0.01,
            "mathematical_verification_audit": {"receipt_id": math_receipt_id},
            "multiplicity_assessment": {"assessment_id": multiplicity_id},
        },
    }
    second_evidence = {
        "evidence_id": "candidate-evidence-002",
        "created_at":"2025-12-04T01:00:00+00:00",
        "evidence_sha256": "8" * 64,
        "record": {
            **candidate_evidence["record"],
            "hypothesis_id": "h2",
            "candidate": {"fast": 8, "slow": 34},
        },
    }
    pre_adjustment_scientific = {
        **scientific,
        "assessment_id": "7" * 64,
        "created_at":"2025-12-05T00:00:00+00:00",
        "gates": {**scientific["gates"], "statistical_validity": False},
        "status":"RESEARCH_ONLY_BLOCKED",
        "details": {key:value for key,value in scientific["details"].items()
                    if key != "multiplicity_assessment"},
    }
    second_scientific = {
        **pre_adjustment_scientific,
        "assessment_id": "9" * 64,
        "artifact_sha256": "a" * 64,
        "parameter_candidate_evidence_id": second_evidence["evidence_id"],
        "parameter_candidate_evidence_sha256": second_evidence["evidence_sha256"],
        "primary_hypothesis_id": "h2",
        "details": {**pre_adjustment_scientific["details"], "raw_p_value_one_sided": 0.02},
    }
    _attach_record_digest(scientific,"assessment_sha256")
    _attach_record_digest(pre_adjustment_scientific,"assessment_sha256")
    _attach_record_digest(second_scientific,"assessment_sha256")
    multiplicity_candidates = [
        {"hypothesis_id": "h1", "evidence_sha256": artifact_sha,
         "scientific_assessment_id": pre_adjustment_scientific["assessment_id"], "p_value": 0.01},
        {"hypothesis_id": "h2", "evidence_sha256": second_scientific["artifact_sha256"],
         "scientific_assessment_id": second_scientific["assessment_id"], "p_value": 0.02},
    ]
    multiplicity_result = evaluate_preregistered_family(
        [{"hypothesis_id":item["hypothesis_id"],"evidence_sha256":item["evidence_sha256"],
          "p_value":item["p_value"]} for item in multiplicity_candidates],
        method="holm",alpha=0.05,expected_family_ids=["h1","h2"],
    )
    multiplicity = {
        "assessment_id": multiplicity_id, "created_at":"2025-12-06T00:00:00+00:00",
        "family_id": family_id,
        "family_spec_sha256": family_sha,
        "candidates": multiplicity_candidates,
        "result": multiplicity_result,
    }
    multiplicity["result_sha256"] = hashlib.sha256(
        json.dumps(multiplicity_result,sort_keys=True,separators=(",",":"),
                   ensure_ascii=False,allow_nan=False).encode("utf-8")
    ).hexdigest()
    multiplicity_candidate_chains = [
        {"candidate":multiplicity_candidates[0],"scientific_assessment":pre_adjustment_scientific,
         "candidate_evidence":candidate_evidence,"parameter_grid":grid,
         "reconstructed_artifact_sha256":artifact_sha,"resolution_error":None},
        {"candidate":multiplicity_candidates[1],"scientific_assessment":second_scientific,
         "candidate_evidence":second_evidence,"parameter_grid":grid,
         "reconstructed_artifact_sha256":second_scientific["artifact_sha256"],"resolution_error":None},
    ]
    math_receipt = {
        "receipt_id": math_receipt_id, "created_at":"2025-12-07T00:00:00+00:00",
        "receipt_sha256": "c" * 64,
        "artifact_sha256": artifact_sha,
        "status": "VERIFIED",
        "verifier_receipt": {
            "verified": True, "method_sha256": method_sha,
            "theorem_id": "log-return-telescoping-v1",
        },
    }
    _attach_record_digest(math_receipt,"receipt_sha256")
    provenance = {
        "attestation_id": provenance_id, "created_at":"2025-12-03T00:00:00+00:00",
        "snapshot_id": "snapshot-001",
        "snapshot_checksum_sha256": snapshot_sha,
        "status": "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY",
        "evidence_content_status": "HASH_MATCHED_TO_SIGNED_CLAIM",
        "evidence_content_verification": {
            "verification_id":"5"*64,
            "created_at":"2025-12-03T00:01:00+00:00",
            "attestation_type":"PROVENANCE_ATTESTATION",
            "attestation_id":provenance_id,
            "evidence_role":"SOURCE_LICENSE_DOCUMENT",
            "expected_sha256":"a"*64,"observed_sha256":"a"*64,
            "content_size_bytes":128,
            "status":"HASH_MATCHED_TO_SIGNED_CLAIM",
            "raw_content_retained":False,
        },
        "receipt": {"issued_at":"2025-12-03T00:00:00+00:00"},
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
        candidate_artifact_sha256=data["scientific"]["artifact_sha256"],
        multiplicity_candidate_chains=data["multiplicity_candidate_chains"],
    )


def test_final_chain_timestamp_manifest_binds_content_verification_receipt():
    data = fixtures()
    result = evaluate(data)
    entries = result["timestamp_manifest"]["entries"]
    assert any(item["role"] == "provenance_content_verification"
               and item["record_id"] == data["provenance"]["evidence_content_verification"]["verification_id"]
               for item in entries)
    assert len(result["timestamp_manifest"]["manifest_sha256"]) == 64


def test_final_chain_fails_closed_and_reports_each_scientific_gate():
    data = fixtures()
    result = evaluate(data)
    assert result["gates"]["mathematical_validity"]["status"] == "PASS"
    assert result["gates"]["statistical_validity"]["status"] == "PASS", result["gates"]["statistical_validity"]["reasons"]
    assert result["gates"]["temporal_validity"]["status"] == "PASS"
    assert result["gates"]["oos_information_validity"]["status"] == "PASS"
    assert result["gates"]["economic_validity"]["status"] == "PASS"
    assert result["gates"]["independent_review"]["status"] == "BLOCKED"
    assert result["overall_status"] == "BLOCKED"
    assert result["method_implementation_binding"]["status"] == "DECLARED_PENDING_INDEPENDENT_REVIEW"
    assert result["method_implementation_binding"]["independent_equivalence_verified"] is False
    assert result["method_implementation_binding"]["program_sha256"] == data["sandbox"]["payload"]["evidence"]["program_sha256"]
    assert result["promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"


def test_final_chain_blocks_missing_scientific_assessment_without_crashing():
    data = fixtures()
    result = evaluate_final_chain(
        references=data["references"], invention=data["invention"],
        preregistration=data["prereg"], snapshot=data["snapshot"],
        sandbox_run=data["sandbox"], parameter_grid=data["grid"],
        candidate_evidence=data["candidate_evidence"], invention_assessment=None,
        multiplicity_family=data["family"], multiplicity_assessment=data["multiplicity"],
        scientific_assessment=None, mathematical_receipt=data["math_receipt"],
        provenance_attestation=data["provenance"], independent_review=None,
    )
    assert result["overall_status"] == "BLOCKED"
    assert any("scientific assessment is required" in reason
               for reason in result["global_reasons"])


def test_final_chain_blocks_reconstructed_artifact_digest_mismatch():
    data = fixtures()
    result = evaluate_final_chain(
        references=data["references"], invention=data["invention"],
        preregistration=data["prereg"], snapshot=data["snapshot"],
        sandbox_run=data["sandbox"], parameter_grid=data["grid"],
        candidate_evidence=data["candidate_evidence"], invention_assessment=None,
        multiplicity_family=data["family"], multiplicity_assessment=data["multiplicity"],
        scientific_assessment=data["scientific"], mathematical_receipt=data["math_receipt"],
        provenance_attestation=data["provenance"], independent_review=None,
        candidate_artifact_sha256="0" * 64,
        multiplicity_candidate_chains=data["multiplicity_candidate_chains"],
    )
    assert result["overall_status"] == "BLOCKED"
    assert any("reconstructed candidate scientific artifact digest" in reason
               for reason in result["global_reasons"])


def test_final_chain_recomputes_candidate_sample_size_and_dependence_metrics():
    data = fixtures()
    data["scientific"]["details"]["effective_sample_size"] = 1.0
    result = evaluate(data)
    assert result["gates"]["oos_information_validity"]["status"] == "BLOCKED"
    assert any("effective sample size does not match" in reason
               for reason in result["gates"]["oos_information_validity"]["reasons"])


def test_final_chain_blocks_incomplete_or_unreproducible_multiplicity_member():
    data = fixtures()
    data["multiplicity_candidate_chains"][1]["reconstructed_artifact_sha256"] = "0" * 64
    result = evaluate(data)
    assert result["gates"]["statistical_validity"]["status"] == "BLOCKED"
    assert any("scientific assessment/evidence linkage is invalid" in reason
               for reason in result["gates"]["statistical_validity"]["reasons"])


def test_final_chain_links_post_adjustment_primary_to_original_family_member():
    data = fixtures()
    reassessed = {**data["scientific"], "assessment_id":"6" * 64}
    references = {**data["references"], "scientific_assessment_id":reassessed["assessment_id"]}
    result = evaluate_final_chain(
        references=references, invention=data["invention"],
        preregistration=data["prereg"], snapshot=data["snapshot"],
        sandbox_run=data["sandbox"], parameter_grid=data["grid"],
        candidate_evidence=data["candidate_evidence"], invention_assessment=None,
        multiplicity_family=data["family"], multiplicity_assessment=data["multiplicity"],
        scientific_assessment=reassessed, mathematical_receipt=data["math_receipt"],
        provenance_attestation=data["provenance"], independent_review=None,
        candidate_artifact_sha256=reassessed["artifact_sha256"],
        multiplicity_candidate_chains=data["multiplicity_candidate_chains"],
    )
    assert result["gates"]["statistical_validity"]["status"] == "PASS"
    assert result["overall_status"] == "BLOCKED"


def test_final_chain_blocks_mismatched_multiplicity_family_and_math_receipt():
    data = fixtures()
    data["family"]["spec_sha256"] = "9" * 64
    data["math_receipt"]["verifier_receipt"]["method_sha256"] = "8" * 64
    result = evaluate(data)
    assert result["gates"]["statistical_validity"]["status"] == "BLOCKED"
    assert result["gates"]["mathematical_validity"]["status"] == "BLOCKED"


def test_final_chain_blocks_preregistration_created_after_evaluation_evidence():
    data = fixtures()
    data["prereg"]["created_at"] = "2025-12-08T00:00:00+00:00"
    result = evaluate(data)
    assert result["gates"]["temporal_validity"]["status"] == "BLOCKED"
    assert any("must post-date scientific preregistration" in reason
               for reason in result["gates"]["temporal_validity"]["reasons"])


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
    math_entry = next(item for item in result["timestamp_manifest"]["entries"]
                      if item["role"] == "mathematical_receipt")
    assert math_entry["content_digest"] == data["math_receipt"]["receipt_sha256"], {
        "manifest":math_entry,"receipt":data["math_receipt"],
    }
    registry = FinalChainEvaluationRegistry(str(tmp_path / "final-chain.sqlite3"))
    first = registry.append(data["references"], result)
    replay = registry.append(data["references"], result)
    assert first["evaluation_id"] == replay["evaluation_id"]
    assert replay["idempotent_replay"] is True
    assert registry.get(first["evaluation_id"])["integrity_status"] == "VERIFIED"
    assert len(registry.list()) == 1


def test_final_chain_registry_enforces_append_only_and_detects_database_tampering(tmp_path):
    data = fixtures()
    result = evaluate(data)
    path = tmp_path / "tamper-final-chain.sqlite3"
    registry = FinalChainEvaluationRegistry(str(path))
    stored = registry.append(data["references"], result)
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE final_chain_evaluations SET evaluation_json='{}' WHERE evaluation_id=?",
                       (stored["evaluation_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM final_chain_evaluations WHERE evaluation_id=?",
                       (stored["evaluation_id"],))
        db.execute("DROP TRIGGER final_chain_evaluations_no_update")
        db.execute("UPDATE final_chain_evaluations SET evaluation_json='{}' WHERE evaluation_id=?",
                   (stored["evaluation_id"],))
    with pytest.raises(RuntimeError, match="digest or identity mismatch"):
        registry.get(stored["evaluation_id"])


def test_final_chain_registry_rejects_inconsistent_blocked_decision_and_unknown_refs(tmp_path):
    data = fixtures()
    result = evaluate(data)
    for gate in result["gates"].values():
        gate["status"] = "PASS"
        gate["reasons"] = []
    result["global_reasons"] = []
    result["overall_status"] = "BLOCKED"
    registry = FinalChainEvaluationRegistry(str(tmp_path / "invalid-decision.sqlite3"))
    with pytest.raises(ValueError, match="overall BLOCKED requires"):
        registry.append(data["references"], result)

    valid_result = evaluate(data)
    invalid_references = {**data["references"], "unreviewed_reference": "unexpected"}
    with pytest.raises(ValueError, match="reference contract"):
        registry.append(invalid_references, valid_result)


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
            expected = (self.value.get("assessment_id") or self.value.get("evidence_id")
                        or self.value.get("grid_id") or self.value.get("invention_id")
                        or self.value.get("preregistration_id") or self.value.get("snapshot_id")
                        or self.value.get("run_id") or self.value.get("family_id")
                        or self.value.get("receipt_id") or self.value.get("attestation_id"))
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
    request_references = {
        key:value for key,value in data["references"].items()
        if key not in {
            "parameter_grid_id","candidate_evidence_id","multiplicity_family_id",
            "multiplicity_assessment_id","mathematical_receipt_id","provenance_attestation_id",
        }
    }
    response = client.post("/api/research/final-chain/evaluate", json=request_references)
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["evaluation"]["overall_status"] == "BLOCKED"
    assert created["references"]["parameter_grid_id"] == "grid-001"
    assert created["references"]["candidate_evidence_id"] == "candidate-evidence-001"
    assert created["references"]["multiplicity_assessment_id"] == data["multiplicity"]["assessment_id"]
    assert created["references"]["mathematical_receipt_id"] == data["math_receipt"]["receipt_id"]
    assert created["references"]["provenance_attestation_id"] == data["provenance"]["attestation_id"]
    fetched = client.get("/api/research/final-chain/evaluations/" + created["evaluation_id"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["current_reference_evaluation"]["overall_status"] == "BLOCKED"
    assert fetched.json()["timestamp_manifest_integrity"] == "VERIFIED"
    data["grid"]["created_at"] = "2026-01-01T00:00:00+00:00"
    changed = client.get("/api/research/final-chain/evaluations/" + created["evaluation_id"])
    assert changed.status_code == 200, changed.text
    assert changed.json()["timestamp_manifest_integrity"] == "MISMATCH"
    assert changed.json()["current_reference_evaluation"]["gates"]["temporal_validity"]["status"] == "BLOCKED"
    assert any("changed since the immutable final-chain evaluation" in reason
               for reason in changed.json()["current_reference_evaluation"]["global_reasons"])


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
            "reviewed_at": "2025-12-08T00:00:00+00:00",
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
    assert any("COI" in reason for reason in result["gates"]["independent_review"]["reasons"])
    assert result["overall_status"] == "BLOCKED"


def test_final_chain_blocks_oos_gate_until_source_document_bytes_match_signed_digest():
    data = fixtures()
    data["provenance"].pop("evidence_content_status")
    result = evaluate(data)
    assert result["gates"]["oos_information_validity"]["status"] == "BLOCKED"
    assert any("evidence bytes" in reason
               for reason in result["gates"]["oos_information_validity"]["reasons"])


def test_final_chain_blocks_snapshot_without_post_preregistration_timestamp():
    data = fixtures()
    data["snapshot"].pop("created_at")
    result = evaluate(data)
    assert result["gates"]["temporal_validity"]["status"] == "BLOCKED"
    assert any("immutable source snapshot lacks a valid" in reason
               for reason in result["gates"]["temporal_validity"]["reasons"])


def test_final_chain_blocks_provenance_attestation_created_before_snapshot():
    data = fixtures()
    data["provenance"]["receipt"]["issued_at"] = "2025-12-02T11:00:00+00:00"
    result = evaluate(data)
    assert result["gates"]["temporal_validity"]["status"] == "BLOCKED"
    assert any("signed source provenance issue time predates the frozen snapshot" in reason
               for reason in result["gates"]["temporal_validity"]["reasons"])


def test_final_chain_digest_uses_utf8_canonical_json_for_unicode_identifiers():
    payload = {"hypothesis_id": "بازگشت-روند", "p_value": 0.025}
    expected = hashlib.sha256(
        json.dumps(payload,sort_keys=True,separators=(",",":"),
                   ensure_ascii=False,allow_nan=False).encode("utf-8")
    ).hexdigest()
    assert digest(payload) == expected


def test_final_chain_registry_rejects_gate_without_structured_reasons_or_evidence(tmp_path):
    registry = FinalChainEvaluationRegistry(str(tmp_path / "gate-contract.sqlite3"))
    data = fixtures()
    evaluation = evaluate(data)
    broken = json.loads(json.dumps(evaluation))
    broken["gates"]["statistical_validity"]["evidence"] = None
    with pytest.raises(ValueError, match="versioned status"):
        registry.append(data["references"], broken)

    broken = json.loads(json.dumps(evaluation))
    broken["gates"]["statistical_validity"]["status"] = "BLOCKED"
    broken["gates"]["statistical_validity"]["reasons"] = []
    with pytest.raises(ValueError, match="non-PASS gate"):
        registry.append(data["references"], broken)


def test_final_chain_registry_rejects_method_binding_without_program_digest(tmp_path):
    registry = FinalChainEvaluationRegistry(str(tmp_path / "method-binding.sqlite3"))
    data = fixtures()
    evaluation = evaluate(data)
    evaluation["method_implementation_binding"]["program_sha256"] = None
    with pytest.raises(ValueError, match="method and sandbox program SHA-256"):
        registry.append(data["references"], evaluation)


def test_final_chain_registry_forbids_overall_pass_without_method_equivalence(tmp_path):
    registry = FinalChainEvaluationRegistry(str(tmp_path / "no-method-equivalence.sqlite3"))
    data = fixtures()
    evaluation = evaluate(data)
    for gate in evaluation["gates"].values():
        gate["status"] = "PASS"
        gate["reasons"] = []
    evaluation["overall_status"] = "PASS"
    evaluation["global_reasons"] = []
    with pytest.raises(ValueError, match="overall PASS requires independently verified method-to-program equivalence"):
        registry.append(data["references"], evaluation)
