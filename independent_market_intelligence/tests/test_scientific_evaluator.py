from datetime import datetime, timezone, timedelta
import hashlib

import pytest

from app.research.scientific_evaluator import evaluate_scientific_evidence, _artifact_fingerprint


def fixture():
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    timestamps = [(start + timedelta(days=i)).isoformat() for i in range(60)]
    method_definition = "method_id=demo-method-v1\\nformula=close[t]-close[t-1]\\nlookahead=false"
    artifact = {
        "artifact_contract_version": "imi-method-artifact-v1",
        "method_id": "demo-method-v1",
        "method_definition": method_definition,
        "method_sha256": hashlib.sha256(method_definition.encode("utf-8")).hexdigest(),
        "dsl_version": "imi-dsl-v1",
        "mathematical_checks": {"bounded_parameters": True, "no_lookahead": True},
        "source": "licensed-provider",
        "source_license_ref": "licence:dataset-123",
        "provider_dataset_id": "dataset-123",
        "snapshot_sha256": "",
        "timestamps": timestamps,
        "gross_returns_bps": [2.0] * 60,
        "net_returns_bps": [1.0] * 60,
        "costs_bps": {"spread": 0.25, "commission": 0.25,
                      "slippage": 0.25, "swap": 0.25},
        "folds": [
            {"train_end": timestamps[19], "test_start": timestamps[23],
             "test_end": timestamps[42], "purged": True},
            {"train_end": timestamps[42], "test_start": timestamps[46],
             "test_end": timestamps[59], "purged": True},
        ],
    }
    artifact["snapshot_payload"] = {
        "contract_version": "imi-evidence-snapshot-v1",
        "provider_dataset_id": artifact["provider_dataset_id"],
        "timestamps": list(artifact["timestamps"]),
        "gross_returns_bps": list(artifact["gross_returns_bps"]),
        "net_returns_bps": list(artifact["net_returns_bps"]),
        "costs_bps": dict(artifact["costs_bps"]),
    }
    artifact["snapshot_sha256"] = _artifact_fingerprint(artifact["snapshot_payload"])
    return artifact


def preregistration():
    return {
        "family": "SWING",
        "minimum_effective_observations": 30,
        "minimum_independent_date_clusters": 10,
        "alpha": 0.05,
        "minimum_net_expectancy_bps": 0.1,
        "planned_holding_period_bars": 3,
        "bootstrap_replicates": 1000,
        "bootstrap_block_length": 5,
        "bootstrap_seed": 20261220,
        "temporal_split": {
            "training_window": "initial expanding window",
            "purge_gap": "3 bars",
            "oos_window": "chronological folds",
            "holdout_policy": "final untouched segment",
        },
    }


def test_math_gate_stays_blocked_without_trusted_server_verifier():
    result = evaluate_scientific_evidence(fixture(), preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["mathematical_validity"] is False
    assert result["details"]["method_identity_verified_by_digest"] is True
    assert result["details"]["preregistered_purge_gap_observations"] == 3
    assert result["details"]["observed_fold_purge_gaps"] == [3, 3]
    assert result["details"]["mathematical_verifier"] == "imi-restricted-math-verifier"
    assert result["details"]["mathematical_claims_independently_verified"] is False
    assert result["status"] == "RESEARCH_ONLY_BLOCKED"
    assert result["promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"
    assert any("exact server-registered theorem definition" in item
               for item in result["gate_reasons"]["mathematical_validity"])


def test_server_registered_log_return_theorem_can_pass_math_gate():
    import math
    from app.research.mathematical_verifier import (
        LOG_RETURN_METHOD_DEFINITION, LOG_RETURN_METHOD_ID, LOG_RETURN_THEOREM_ID,
        PROOF_CONTRACT_VERSION,
    )
    artifact = fixture()
    definition = LOG_RETURN_METHOD_DEFINITION
    digest = hashlib.sha256(definition.encode("utf-8")).hexdigest()
    prices = [100.0, 101.0, 99.5, 105.0]
    artifact.update({
        "method_id": LOG_RETURN_METHOD_ID,
        "method_definition": definition,
        "method_sha256": digest,
        "mathematical_proof": {
            "contract_version": PROOF_CONTRACT_VERSION,
            "theorem_id": LOG_RETURN_THEOREM_ID,
            "method_sha256": digest,
            "prices": prices,
            "log_returns": [math.log(prices[i]) - math.log(prices[i-1])
                            for i in range(1, len(prices))],
        },
    })
    plan = preregistration()
    plan.update({"method_id": LOG_RETURN_METHOD_ID, "method_sha256": digest})
    result = evaluate_scientific_evidence(artifact, plan,
                                          {"licensed-provider"})
    assert result["gates"]["mathematical_validity"] is True, result["details"]["mathematical_verification_receipt"]
    assert result["details"]["mathematical_claims_independently_verified"] is True
    assert result["details"]["mathematical_verification_receipt"]["verified"] is True
    assert result["promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"


def test_verified_theorem_does_not_depend_on_caller_boolean_declarations():
    import math
    from app.research.mathematical_verifier import (
        LOG_RETURN_METHOD_DEFINITION, LOG_RETURN_METHOD_ID, LOG_RETURN_THEOREM_ID,
        PROOF_CONTRACT_VERSION,
    )
    artifact = fixture()
    definition = LOG_RETURN_METHOD_DEFINITION
    digest = hashlib.sha256(definition.encode("utf-8")).hexdigest()
    prices = [10.0, 10.5, 9.75]
    artifact.update({
        "method_id": LOG_RETURN_METHOD_ID,
        "method_definition": definition,
        "method_sha256": digest,
        "mathematical_proof": {
            "contract_version": PROOF_CONTRACT_VERSION,
            "theorem_id": LOG_RETURN_THEOREM_ID,
            "method_sha256": digest,
            "prices": prices,
            "log_returns": [math.log(prices[i]) - math.log(prices[i-1])
                            for i in range(1, len(prices))],
        },
    })
    artifact.pop("mathematical_checks", None)
    plan = preregistration()
    plan.update({"method_id": LOG_RETURN_METHOD_ID, "method_sha256": digest})
    result = evaluate_scientific_evidence(artifact, plan,
                                          {"licensed-provider"})
    assert result["gates"]["mathematical_validity"] is True, result["details"]["mathematical_verification_receipt"]


def test_caller_supplied_gate_booleans_and_math_assertions_cannot_pass():
    artifact = fixture()
    artifact["gates"] = {name: True for name in (
        "mathematical_validity", "statistical_validity", "data_sufficiency",
        "temporal_oos", "net_economic_validity")}
    artifact["mathematical_checks"] = {"arbitrary_caller_claim": True}
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["mathematical_validity"] is False
    assert result["status"] == "RESEARCH_ONLY_BLOCKED"


def test_unapproved_or_unlicensed_source_fails_data_gate():
    artifact = fixture()
    artifact["source_license_ref"] = ""
    result = evaluate_scientific_evidence(artifact, preregistration(), set())
    assert result["gates"]["data_sufficiency"] is False


def test_gross_net_cost_mismatch_fails_economic_gate():
    artifact = fixture()
    artifact["net_returns_bps"][0] = 1.5
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["net_economic_validity"] is False
    assert any("reconcile" in item for item in
               result["gate_reasons"]["net_economic_validity"])


def test_overlapping_or_unpurged_fold_fails_temporal_gate():
    artifact = fixture()
    artifact["folds"][0]["purged"] = False
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["temporal_oos"] is False


def test_temporal_gate_verifies_observed_purge_gap_not_just_boolean_claim():
    artifact = fixture()
    artifact["folds"][0]["test_start"] = artifact["timestamps"][20]
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["temporal_oos"] is False
    assert result["details"]["preregistered_purge_gap_observations"] == 3
    assert result["details"]["observed_fold_purge_gaps"][0] == 0


def test_missing_preregistration_fails_closed():
    result = evaluate_scientific_evidence(fixture(), {}, {"licensed-provider"})
    assert not all(result["gates"].values())
    assert result["status"] == "RESEARCH_ONLY_BLOCKED"


def test_nonfinite_returns_are_rejected():
    artifact = fixture()
    artifact["net_returns_bps"][3] = float("nan")
    with pytest.raises(ValueError):
        evaluate_scientific_evidence(artifact, preregistration(),
                                     {"licensed-provider"})


def test_method_digest_must_match_canonical_definition():
    artifact = fixture()
    artifact["method_definition"] += "\\nchanged=true"
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["mathematical_validity"] is False
    assert any("does not match" in item for item in
               result["gate_reasons"]["mathematical_validity"])


def test_unversioned_or_missing_method_definition_fails_math_gate():
    artifact = fixture()
    artifact.pop("artifact_contract_version")
    artifact.pop("method_definition")
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["mathematical_validity"] is False


def test_oos_folds_must_not_overlap_or_run_out_of_timestamp_series():
    artifact = fixture()
    artifact["folds"][1]["test_start"] = artifact["folds"][0]["test_start"]
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["temporal_oos"] is False

    artifact = fixture()
    artifact["folds"][0]["test_start"] = "2024-02-01T12:00:00+00:00"
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["temporal_oos"] is False


def test_statistical_gate_reports_hac_cluster_robust_uncertainty():
    artifact = fixture()
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    details = result["details"]
    assert "hac_standard_error_bps" in details
    assert "cluster_robust_standard_error_bps" in details
    assert "effective_sample_size" in details
    assert "iid_standard_error_bps" not in details
    assert "familywise multiplicity control" in details["inference_warning"]


def test_statistical_gate_rejects_insufficient_independent_date_clusters():
    artifact = fixture()
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    artifact["timestamps"] = [
        (start + timedelta(minutes=5 * i)).isoformat() for i in range(60)
    ]
    artifact["folds"] = [
        {"train_end": artifact["timestamps"][19],
         "test_start": artifact["timestamps"][23],
         "test_end": artifact["timestamps"][41], "purged": True},
        {"train_end": artifact["timestamps"][41],
         "test_start": artifact["timestamps"][45],
         "test_end": artifact["timestamps"][59], "purged": True},
    ]
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["statistical_validity"] is False
    assert result["gates"]["data_sufficiency"] is False


def test_snapshot_digest_must_match_canonical_payload():
    artifact = fixture()
    artifact["snapshot_payload"]["net_returns_bps"][0] = 999.0
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["data_sufficiency"] is False
    assert result["details"]["snapshot_digest_verified"] is False


def test_snapshot_payload_must_align_with_assessed_return_series():
    artifact = fixture()
    artifact["snapshot_sha256"] = _artifact_fingerprint(artifact["snapshot_payload"])
    artifact["net_returns_bps"][0] = 999.0
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["data_sufficiency"] is False
    assert result["details"]["snapshot_digest_verified"] is True
    assert result["details"]["snapshot_return_series_alignment_verified"] is False


def test_snapshot_payload_requires_explicit_contract_version():
    artifact = fixture()
    artifact["snapshot_payload"].pop("contract_version")
    artifact["snapshot_sha256"] = hashlib.sha256(
        __import__("json").dumps(artifact["snapshot_payload"], sort_keys=True,
            separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()
    result = evaluate_scientific_evidence(artifact, preregistration(),
                                          {"licensed-provider"})
    assert result["gates"]["data_sufficiency"] is False
    assert result["details"]["snapshot_digest_verified"] is True
    assert result["details"]["snapshot_return_series_alignment_verified"] is False


def test_statistical_gate_requires_frozen_bootstrap_plan():
    plan = preregistration()
    plan.pop("bootstrap_seed")
    result = evaluate_scientific_evidence(fixture(), plan, {"licensed-provider"})
    assert result["gates"]["statistical_validity"] is False
    assert any("block-bootstrap" in item for item in
               result["gate_reasons"]["statistical_validity"])


def test_statistical_gate_reports_reproducible_block_bootstrap():
    result = evaluate_scientific_evidence(fixture(), preregistration(),
                                          {"licensed-provider"})
    bootstrap = result["details"]["block_bootstrap"]
    assert bootstrap["method"] == "circular_moving_block_bootstrap_percentile_lower_bound_and_centered_null_test"
    assert bootstrap["seed"] == 20261220
    assert bootstrap["bootstrap_replicates"] == 1000
    assert bootstrap["target_exceeded_by_lower_bound"] is True



def test_source_indexed_candidate_artifact_verifies_oos_fold_geometry():
    import json
    from datetime import timedelta

    artifact = fixture()
    market_timestamps = list(artifact["timestamps"])
    last_market_time = datetime.fromisoformat(market_timestamps[-1])
    market_timestamps.extend(
        (last_market_time + timedelta(days=i + 1)).isoformat() for i in range(60)
    )
    bar_indices = list(range(21, 41)) + list(range(44, 58))
    timestamps = [market_timestamps[index] for index in bar_indices]
    gross = [2.0] * len(bar_indices)
    net = [1.0] * len(bar_indices)
    costs = dict(artifact["costs_bps"])
    fold_ids = [0] * 20 + [1] * 14
    artifact.update({
        "timestamps": timestamps,
        "gross_returns_bps": gross,
        "net_returns_bps": net,
        "bar_indices": bar_indices,
        "market_snapshot_timestamps": market_timestamps,
        "observation_fold_ids": fold_ids,
        "source_snapshot_sha256": "f" * 64,
        "folds": [
            {"fold": 0, "train_end_index_exclusive": 20,
             "latest_possible_train_signal_origin": 16,
             "latest_train_label_end_index": 19,
             "first_oos_signal_origin": 20, "first_oos_entry_index": 21,
             "test_end_index_exclusive": 43, "purge_gap_observations": 3},
            {"fold": 1, "train_end_index_exclusive": 43,
             "latest_possible_train_signal_origin": 39,
             "latest_train_label_end_index": 42,
             "first_oos_signal_origin": 43, "first_oos_entry_index": 44,
             "test_end_index_exclusive": 60, "purge_gap_observations": 3},
        ],
    })
    artifact["snapshot_payload"] = {
        "contract_version": "imi-evidence-snapshot-v1",
        "provider_dataset_id": artifact["provider_dataset_id"],
        "timestamps": timestamps,
        "gross_returns_bps": gross,
        "net_returns_bps": net,
        "costs_bps": costs,
        "bar_indices": bar_indices,
        "market_snapshot_timestamps": market_timestamps,
        "observation_fold_ids": fold_ids,
        "source_snapshot_sha256": artifact["source_snapshot_sha256"],
    }
    artifact["snapshot_sha256"] = _artifact_fingerprint(artifact["snapshot_payload"])
    result = evaluate_scientific_evidence(
        artifact, preregistration(), {"licensed-provider"})
    assert result["details"]["snapshot_digest_verified"] is True
    assert result["details"]["snapshot_return_series_alignment_verified"] is True
    assert result["details"]["observed_fold_purge_gaps"] == [3, 3]
    assert result["gates"]["temporal_oos"] is True
