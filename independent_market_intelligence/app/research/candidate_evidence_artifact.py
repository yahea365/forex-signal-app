"""Build a scientific-evaluator artifact from server-resolved immutable OOS evidence.

The caller supplies only an evidence ID. All payloads and provenance are resolved
from the immutable candidate, grid, preregistration, and snapshot registries.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def build_registered_candidate_artifact(
    evidence_id: str,
    evidence_sha256: str,
    record: dict,
    grid: dict,
    snapshot: dict,
    preregistration: dict,
) -> dict:
    """Validate the complete reference chain and derive the evaluator artifact."""
    _require(isinstance(evidence_id, str) and bool(evidence_id.strip()),
             "candidate evidence ID is required")
    _require(isinstance(record, dict) and isinstance(grid, dict)
             and isinstance(snapshot, dict) and isinstance(preregistration, dict),
             "resolved evidence references must be objects")
    spec = preregistration.get("specification")
    grid_spec = grid.get("specification")
    _require(isinstance(spec, dict) and isinstance(grid_spec, dict),
             "registered specifications are unavailable")

    method_definition = spec.get("method_definition")
    method_digest = spec.get("method_sha256")
    _require(isinstance(method_definition, str) and bool(method_definition.strip())
             and isinstance(method_digest, str)
             and hashlib.sha256(method_definition.encode("utf-8")).hexdigest() == method_digest,
             "registered method definition does not match its frozen digest")

    _require(record.get("grid_id") == grid.get("grid_id")
             and record.get("grid_sha256") == grid.get("grid_sha256"),
             "candidate evidence does not match its immutable parameter grid")
    _require(_sha256(record) == evidence_sha256,
             "candidate evidence payload does not match its immutable digest")
    frozen_candidate = next((item for item in grid_spec.get("candidate_grid", [])
                             if isinstance(item, dict)
                             and item.get("hypothesis_id") == record.get("hypothesis_id")), None)
    _require(isinstance(frozen_candidate, dict)
             and frozen_candidate.get("fast") == record.get("candidate", {}).get("fast")
             and frozen_candidate.get("slow") == record.get("candidate", {}).get("slow"),
             "candidate hypothesis and parameters are not part of the frozen grid")
    _require(record.get("scientific_preregistration_id") == preregistration.get("preregistration_id")
             and record.get("scientific_preregistration_sha256") == preregistration.get("preregistration_sha256"),
             "candidate evidence does not match its immutable scientific preregistration")
    _require(grid_spec.get("scientific_preregistration_id") == preregistration.get("preregistration_id")
             and grid_spec.get("scientific_preregistration_sha256") == preregistration.get("preregistration_sha256"),
             "parameter grid does not match the scientific preregistration")
    _require(record.get("snapshot_id") == snapshot.get("snapshot_id")
             and record.get("snapshot_sha256") == snapshot.get("checksum_sha256")
             and grid_spec.get("snapshot_id") == snapshot.get("snapshot_id")
             and grid_spec.get("snapshot_sha256") == snapshot.get("checksum_sha256"),
             "candidate evidence, parameter grid and stored snapshot identities do not match")

    _require(record.get("family") == spec.get("family") == grid_spec.get("family"),
             "candidate family does not match the frozen scientific preregistration")
    _require(grid_spec.get("method_id") == spec.get("method_id")
             and grid_spec.get("method_sha256") == spec.get("method_sha256"),
             "parameter-grid method identity does not match the scientific preregistration")
    _require(record.get("source") == snapshot.get("source") == spec.get("data_plan", {}).get("provider"),
             "stored snapshot provider does not match the preregistered provider")
    _require(record.get("source_license_ref") == snapshot.get("source_license_ref")
             == spec.get("data_plan", {}).get("license_reference"),
             "stored snapshot license reference does not match preregistration")
    _require(record.get("provider_dataset_id") == snapshot.get("provider_dataset_id")
             == spec.get("data_plan", {}).get("dataset_version"),
             "stored snapshot dataset version does not match preregistration")

    expected_costs = {
        "spread": spec.get("cost_model", {}).get("spread_bps"),
        "commission": spec.get("cost_model", {}).get("commission_bps"),
        "slippage": spec.get("cost_model", {}).get("slippage_bps"),
        "swap": spec.get("cost_model", {}).get("swap_bps"),
    }
    _require(record.get("costs_bps") == expected_costs,
             "candidate evidence costs do not match the frozen cost model")
    grid_costs = grid_spec.get("cost_model", {})
    _require(expected_costs == {
        "spread": grid_costs.get("spread_bps"),
        "commission": grid_costs.get("commission_bps"),
        "slippage": grid_costs.get("slippage_bps"),
        "swap": grid_costs.get("swap_bps"),
    }, "parameter-grid costs do not match the scientific preregistration")

    temporal = spec.get("temporal_split", {})
    match = re.fullmatch(r"\s*([1-9]\d*)\s*(?:bars?|candles?|observations?)\s*",
                         str(temporal.get("purge_gap", "")), flags=re.IGNORECASE)
    _require(match is not None, "preregistered purge gap must be a positive number of bars")
    required_purge = int(match.group(1))
    hold_bars = spec.get("planned_holding_period_bars")
    _require(isinstance(hold_bars, int) and not isinstance(hold_bars, bool)
             and hold_bars == record.get("hold_bars") == grid_spec.get("hold_bars"),
             "candidate holding period does not match preregistration")
    _require(grid_spec.get("purge_gap_bars") == required_purge,
             "parameter-grid purge gap does not match scientific preregistration")

    snapshot_contract = {
        key: snapshot.get(key) for key in (
            "snapshot_id", "symbol", "timeframe", "source", "source_timestamp",
            "source_license_ref", "provider_dataset_id", "candles",
        )
    }
    _require(all(snapshot_contract.get(key) for key in snapshot_contract),
             "stored snapshot provenance is incomplete")
    _require(_sha256(snapshot_contract) == snapshot.get("checksum_sha256"),
             "resolved market snapshot checksum does not match its payload")

    candles = snapshot.get("candles")
    observations = record.get("observations")
    folds = record.get("folds")
    _require(isinstance(candles, list) and len(candles) >= 120,
             "resolved stored snapshot has insufficient candles")
    _require(isinstance(observations, list) and observations,
             "immutable candidate OOS observations are missing")
    _require(isinstance(folds, list) and len(folds) >= 2,
             "immutable chronological OOS fold boundaries are missing")
    fold_ids = {item.get("fold") for item in folds if isinstance(item, dict)}
    _require(len(fold_ids) == len(folds), "fold identifiers are invalid or duplicated")

    timestamps, gross, net, bar_indices, observation_fold_ids = [], [], [], [], []
    previous_index = -1
    for item in observations:
        index = item.get("bar_index")
        _require(isinstance(index, int) and not isinstance(index, bool)
                 and 0 <= index < len(candles) and index > previous_index,
                 "candidate OOS bar indices are invalid or not strictly increasing")
        _require(item.get("timestamp") == candles[index].get("timestamp"),
                 "candidate OOS timestamp does not match the immutable market snapshot")
        _require(item.get("fold") in fold_ids,
                 "candidate OOS observation references an unknown fold")
        timestamps.append(item["timestamp"])
        gross.append(item["gross_return_bps"])
        net.append(item["net_return_bps"])
        bar_indices.append(index)
        observation_fold_ids.append(item["fold"])
        previous_index = index

    for fold in folds:
        _require(fold.get("purge_gap_observations", 0) >= required_purge,
                 "observed fold purge gap is smaller than the preregistered gap")
        _require(fold.get("latest_train_label_end_index")
                 < fold.get("first_oos_signal_origin"),
                 "training labels overlap the OOS origin")

    market_timestamps = [item.get("timestamp") for item in candles]
    _require(all(isinstance(value, (str, int, float)) for value in market_timestamps),
             "market snapshot timestamps are incomplete")
    costs = dict(expected_costs)
    source_snapshot_sha256 = snapshot.get("checksum_sha256")
    snapshot_payload = {
        "contract_version": "imi-evidence-snapshot-v1",
        "provider_dataset_id": record["provider_dataset_id"],
        "timestamps": timestamps,
        "gross_returns_bps": gross,
        "net_returns_bps": net,
        "costs_bps": costs,
        "bar_indices": bar_indices,
        "market_snapshot_timestamps": market_timestamps,
        "observation_fold_ids": observation_fold_ids,
        "source_snapshot_sha256": source_snapshot_sha256,
        "candidate_evidence_id": evidence_id,
        "candidate_evidence_sha256": evidence_sha256,
    }
    artifact = {
        "artifact_contract_version": "imi-method-artifact-v1",
        "method_id": spec["method_id"],
        "method_sha256": spec["method_sha256"],
        "method_definition": spec["method_definition"],
        "dsl_version": "imi-parameter-grid-evaluator-v1",
        "mathematical_checks": {},
        "source": snapshot["source"],
        "source_license_ref": snapshot["source_license_ref"],
        "provider_dataset_id": snapshot["provider_dataset_id"],
        "source_snapshot_id": snapshot["snapshot_id"],
        "source_snapshot_sha256": source_snapshot_sha256,
        "candidate_evidence_id": evidence_id,
        "candidate_evidence_sha256": evidence_sha256,
        "parameter_grid_id": grid["grid_id"],
        "parameter_grid_sha256": grid["grid_sha256"],
        "snapshot_payload": snapshot_payload,
        "snapshot_sha256": _sha256(snapshot_payload),
        "timestamps": timestamps,
        "gross_returns_bps": gross,
        "net_returns_bps": net,
        "costs_bps": costs,
        "folds": folds,
        "bar_indices": bar_indices,
        "market_snapshot_timestamps": market_timestamps,
        "observation_fold_ids": observation_fold_ids,
        "temporal_protocol": {
            "training_window": temporal["training_window"],
            "purge_gap": temporal["purge_gap"],
            "oos_window": temporal["oos_window"],
            "holdout_policy": temporal["holdout_policy"],
        },
    }
    if spec.get("invention_id"):
        artifact["invention_id"] = spec["invention_id"]
        binding = spec.get("invention_method_binding")
        if binding is not None:
            artifact["invention_method_binding"] = binding
            artifact["method_binding_status"] = "DECLARED_PENDING_INDEPENDENT_REVIEW"
        else:
            artifact["method_binding_status"] = "MISSING"
        if spec.get("invention_assessment_id"):
            artifact["invention_assessment_id"] = spec["invention_assessment_id"]
            artifact["invention_evidence_sha256"] = spec["invention_evidence_sha256"]
            artifact["invention_linkage_status"] = "SANDBOX_RUN_LINKED_PENDING_REVIEW"
        else:
            artifact["invention_linkage_status"] = "REGISTERED_REFERENCE_PENDING_CHAIN_REVIEW"
    else:
        artifact["invention_linkage_status"] = "UNLINKED_LEGACY"
        artifact["method_binding_status"] = "MISSING"
    return artifact
