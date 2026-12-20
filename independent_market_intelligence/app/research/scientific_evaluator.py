"""Evidence-derived five-gate scientific evaluator.

Inputs are immutable experiment artifacts, not caller-provided gate booleans.
Missing/invalid provenance or preregistration fails closed. Mathematical
assertions supplied by a caller are declarations only. The mathematical gate
passes only for theorem contracts explicitly supported by the versioned,
server-side restricted verifier; unsupported claims remain blocked. This is a
research screen only; it never promotes a method or emits a signal.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from statistics import mean
from typing import Any
from app.research.artifact_contract import validate_method_identity
from app.research.dependence import dependence_diagnostics
from app.research.block_bootstrap import circular_block_bootstrap_mean
from app.research.mathematical_verifier import verify_mathematical_claim
from statistics import NormalDist

GATE_NAMES = (
    "mathematical_validity",
    "statistical_validity",
    "data_sufficiency",
    "temporal_oos",
    "net_economic_validity",
)


def _finite_series(values: Any, label: str) -> list[float]:
    if not isinstance(values, list) or not values:
        raise ValueError(f"{label} must be a non-empty list")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{label} contains a non-numeric observation")
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f"{label} contains a non-finite observation")
        result.append(value)
    return result


def _utc_epoch(value: Any) -> float:
    from datetime import datetime
    if isinstance(value, bool):
        raise ValueError("timestamps must be numeric or timezone-aware ISO-8601")
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    if not isinstance(value, str):
        raise ValueError("timestamps must be numeric or timezone-aware ISO-8601")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return parsed.timestamp()


def _artifact_fingerprint(artifact: dict[str, Any]) -> str:
    try:
        payload = json.dumps(artifact, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("artifact must be canonical finite JSON") from exc
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def evaluate_scientific_evidence(
    artifact: dict[str, Any],
    preregistration: dict[str, Any],
    approved_sources: set[str],
) -> dict[str, Any]:
    """Derive gate outcomes from evidence; never trust artifact.gates/status booleans.

    Expected artifact keys: method_id, method_sha256, dsl_version,
    mathematical_checks (declarative only until a trusted verifier exists),
    source, source_license_ref, provider_dataset_id, snapshot_sha256,
    timestamps, net_returns_bps, gross_returns_bps, costs_bps
    (spread/commission/slippage/swap), folds, and train_test_boundary_epochs.
    """
    if not isinstance(artifact, dict) or not isinstance(preregistration, dict):
        raise ValueError("artifact and preregistration must be objects")
    reasons: dict[str, list[str]] = {name: [] for name in GATE_NAMES}
    details: dict[str, Any] = {}
    artifact_fingerprint = _artifact_fingerprint(artifact)

    checks = artifact.get("mathematical_checks")
    identity_ok, identity_reasons = validate_method_identity(artifact)
    # Only an exact server-allowlisted theorem contract can pass this gate.
    # Caller booleans are retained as declarations, never treated as proof.
    math_receipt = verify_mathematical_claim(artifact, preregistration)
    math_ok = identity_ok and math_receipt.get("verified") is True
    if not identity_ok:
        reasons["mathematical_validity"].extend(identity_reasons)
    if not math_receipt.get("verified"):
        reasons["mathematical_validity"].append(
            math_receipt.get("reason") or "restricted server-side mathematical verification failed"
        )
    details["method_artifact_contract"] = "imi-method-artifact-v1"
    details["method_identity_verified_by_digest"] = identity_ok
    details["mathematical_check_declarations"] = checks if isinstance(checks, dict) else {}
    details["mathematical_verifier"] = math_receipt["verifier_id"]
    details["mathematical_verifier_version"] = math_receipt["verifier_version"]
    details["mathematical_verification_receipt"] = math_receipt
    details["mathematical_claims_independently_verified"] = math_ok

    try:
        net = _finite_series(artifact.get("net_returns_bps"), "net_returns_bps")
        gross = _finite_series(artifact.get("gross_returns_bps"), "gross_returns_bps")
        if len(net) != len(gross):
            raise ValueError("gross and net observations must be aligned")
    except ValueError as exc:
        net, gross = [], []
        reasons["statistical_validity"].append(str(exc))
        reasons["data_sufficiency"].append(str(exc))
        reasons["net_economic_validity"].append(str(exc))

    n = len(net)
    prereg_n = preregistration.get("minimum_effective_observations")
    prereg_clusters = preregistration.get("minimum_independent_date_clusters")
    alpha = preregistration.get("alpha")
    target = preregistration.get("minimum_net_expectancy_bps")
    family = preregistration.get("family")
    valid_prereg = (
        family in {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
        and isinstance(prereg_n, int) and not isinstance(prereg_n, bool) and prereg_n >= 2
        and isinstance(prereg_clusters, int) and not isinstance(prereg_clusters, bool)
        and prereg_clusters >= 2
        and isinstance(alpha, (int, float)) and not isinstance(alpha, bool)
        and math.isfinite(alpha) and 0 < alpha < 0.5
        and isinstance(target, (int, float)) and not isinstance(target, bool)
        and math.isfinite(target)
    )
    if not valid_prereg:
        reasons["statistical_validity"].append(
            "valid immutable family-specific statistical preregistration is required"
        )
        reasons["data_sufficiency"].append("preregistered sample and cluster minima are missing")

    timestamps = artifact.get("timestamps")
    clusters = set()
    temporal_ok = isinstance(timestamps, list) and len(timestamps) == n and n > 0
    epochs = []
    if temporal_ok:
        try:
            epochs = [_utc_epoch(value) for value in timestamps]
            temporal_ok = all(epochs[i] < epochs[i + 1] for i in range(len(epochs) - 1))
            clusters = {int(epoch // 86400) for epoch in epochs}
        except (ValueError, OverflowError):
            temporal_ok = False
    boundaries = artifact.get("train_test_boundary_epochs")
    folds = artifact.get("folds")
    bar_indices = artifact.get("bar_indices")
    market_timestamps = artifact.get("market_snapshot_timestamps")
    observation_fold_ids = artifact.get("observation_fold_ids")
    index_temporal_contract = isinstance(bar_indices, list) and isinstance(market_timestamps, list)
    temporal_plan = preregistration.get("temporal_split")
    purge_text = temporal_plan.get("purge_gap") if isinstance(temporal_plan, dict) else None
    purge_match = re.fullmatch(
        r"\s*(\d+)\s*(?:bars?|candles?|observations?)\s*",
        purge_text,
        flags=re.IGNORECASE,
    ) if isinstance(purge_text, str) else None
    required_purge_observations = int(purge_match.group(1)) if purge_match else None
    observed_purge_gaps = []
    if required_purge_observations is None or required_purge_observations < 1:
        temporal_ok = False
        reasons["temporal_oos"].append(
            "preregistered purge_gap must be a positive integer number of bars, candles or observations"
        )
    if not isinstance(folds, list) or not folds:
        temporal_ok = False
        reasons["temporal_oos"].append("chronological OOS fold records are missing")
    elif index_temporal_contract:
        hold_bars = preregistration.get("planned_holding_period_bars")
        index_series_ok = (
            isinstance(bar_indices, list) and len(bar_indices) == n
            and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in bar_indices)
            and all(bar_indices[i] < bar_indices[i + 1] for i in range(len(bar_indices) - 1))
            and isinstance(market_timestamps, list) and len(market_timestamps) >= 120
            and isinstance(observation_fold_ids, list) and len(observation_fold_ids) == n
            and all(isinstance(v, int) and not isinstance(v, bool) for v in observation_fold_ids)
        )
        market_epochs = []
        if index_series_ok:
            try:
                market_epochs = [_utc_epoch(value) for value in market_timestamps]
                index_series_ok = all(market_epochs[i] < market_epochs[i + 1]
                                      for i in range(len(market_epochs) - 1))
                index_series_ok = index_series_ok and all(
                    index < len(market_epochs) and epochs[pos] == market_epochs[index]
                    for pos, index in enumerate(bar_indices)
                )
            except (ValueError, OverflowError):
                index_series_ok = False
        if not index_series_ok:
            temporal_ok = False
            bar_indices = []
            observation_fold_ids = []
        if isinstance(hold_bars, bool) or not isinstance(hold_bars, int) or hold_bars < 1:
            temporal_ok = False
            hold_bars = 1
        previous_test_end = -1
        assigned_observations = set()
        fold_ranges = {}
        for fold in folds:
            if not isinstance(fold, dict):
                temporal_ok = False
                break
            try:
                fold_id = fold["fold"]
                latest_train_origin = fold["latest_possible_train_signal_origin"]
                latest_train_label_end = fold["latest_train_label_end_index"]
                first_oos_origin = fold["first_oos_signal_origin"]
                first_entry = fold["first_oos_entry_index"]
                test_end = fold["test_end_index_exclusive"]
                gap_observations = fold["purge_gap_observations"]
                train_end = fold["train_end_index_exclusive"]
                values = (fold_id, train_end, latest_train_origin, latest_train_label_end,
                          first_oos_origin, first_entry, test_end, gap_observations)
                if any(isinstance(v, bool) or not isinstance(v, int) for v in values):
                    temporal_ok = False
                    continue
                actual_gap = first_oos_origin - latest_train_origin - 1
                observed_purge_gaps.append(actual_gap)
                if (latest_train_origin < 0 or latest_train_origin != fold["train_end_index_exclusive"] - hold_bars - 1
                    or first_oos_origin != fold["train_end_index_exclusive"]
                    or latest_train_label_end != latest_train_origin + hold_bars
                    or latest_train_label_end >= first_oos_origin
                    or first_entry != first_oos_origin + 1
                    or first_oos_origin >= test_end
                    or actual_gap != gap_observations
                    or required_purge_observations is None
                    or actual_gap < required_purge_observations
                    or first_oos_origin < previous_test_end):
                    temporal_ok = False
                if fold_id in fold_ranges:
                    temporal_ok = False
                fold_ranges[fold_id] = (first_entry, test_end - hold_bars)
                previous_test_end = test_end
            except (KeyError, ValueError, OverflowError):
                temporal_ok = False
        for pos, index in enumerate(bar_indices):
            bounds = fold_ranges.get(observation_fold_ids[pos])
            if bounds is None or not bounds[0] <= index <= bounds[1]:
                temporal_ok = False
            assigned_observations.add(pos)
        if len(assigned_observations) != n or len(fold_ranges) != len(folds):
            temporal_ok = False
    else:
        previous_test_end = None
        timestamp_indices = {epoch: index for index, epoch in enumerate(epochs)}
        for fold in folds:
            if not isinstance(fold, dict):
                temporal_ok = False
                break
            try:
                train_end = _utc_epoch(fold["train_end"])
                test_start = _utc_epoch(fold["test_start"])
                test_end = _utc_epoch(fold["test_end"])
                if not train_end < test_start < test_end:
                    temporal_ok = False
                if train_end not in timestamp_indices or test_start not in timestamp_indices or test_end not in timestamp_indices:
                    temporal_ok = False
                else:
                    gap_observations = timestamp_indices[test_start] - timestamp_indices[train_end] - 1
                    observed_purge_gaps.append(gap_observations)
                    if required_purge_observations is None or gap_observations < required_purge_observations:
                        temporal_ok = False
                if previous_test_end is not None and (
                    test_start <= previous_test_end or train_end < previous_test_end
                ):
                    temporal_ok = False
                if fold.get("purged") is not True:
                    temporal_ok = False
                previous_test_end = test_end
            except (KeyError, ValueError, OverflowError):
                temporal_ok = False
    details["preregistered_purge_gap_observations"] = required_purge_observations
    details["observed_fold_purge_gaps"] = observed_purge_gaps
    if boundaries is not None and not isinstance(boundaries, dict):
        temporal_ok = False
    if not temporal_ok:
        reasons["temporal_oos"].append(
            "strict chronology, observed purge gap, aligned timestamps and non-overlapping OOS folds required"
        )

    costs = artifact.get("costs_bps")
    source = artifact.get("source")
    snapshot_payload = artifact.get("snapshot_payload")
    snapshot_digest_ok = False
    snapshot_alignment_ok = False
    snapshot_contract_ok = False
    if isinstance(snapshot_payload, dict):
        try:
            snapshot_contract_ok = snapshot_payload.get("contract_version") == "imi-evidence-snapshot-v1"
            snapshot_digest = _artifact_fingerprint(snapshot_payload)
            snapshot_digest_ok = (
                isinstance(artifact.get("snapshot_sha256"), str)
                and artifact["snapshot_sha256"] == snapshot_digest
            )
            snapshot_alignment_ok = snapshot_contract_ok and (
                snapshot_payload.get("timestamps") == timestamps
                and snapshot_payload.get("gross_returns_bps") == artifact.get("gross_returns_bps")
                and snapshot_payload.get("net_returns_bps") == artifact.get("net_returns_bps")
                and snapshot_payload.get("costs_bps") == costs
                and snapshot_payload.get("provider_dataset_id") == artifact.get("provider_dataset_id")
                and (not index_temporal_contract or (
                    snapshot_payload.get("bar_indices") == bar_indices
                    and snapshot_payload.get("market_snapshot_timestamps") == market_timestamps
                    and snapshot_payload.get("observation_fold_ids") == observation_fold_ids
                    and snapshot_payload.get("source_snapshot_sha256") == artifact.get("source_snapshot_sha256")
                ))
            )
        except (ValueError, TypeError):
            snapshot_digest_ok = False
            snapshot_alignment_ok = False
    provenance_ok = (
        isinstance(source, str) and source.strip().casefold() in
        {item.strip().casefold() for item in approved_sources if isinstance(item, str)}
        and isinstance(artifact.get("source_license_ref"), str)
        and bool(artifact["source_license_ref"].strip())
        and isinstance(artifact.get("provider_dataset_id"), str)
        and bool(artifact.get("provider_dataset_id").strip())
        and snapshot_digest_ok and snapshot_alignment_ok
    )
    details["verified_snapshot_contract_version"] = (
        "imi-evidence-snapshot-v1" if snapshot_contract_ok else None
    )
    details["snapshot_digest_algorithm"] = "SHA-256 canonical UTF-8 JSON"
    details["snapshot_digest_verified"] = snapshot_digest_ok
    details["snapshot_return_series_alignment_verified"] = snapshot_alignment_ok
    details["snapshot_payload_utf8_bytes"] = (
        len(json.dumps(snapshot_payload, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, allow_nan=False).encode("utf-8"))
        if isinstance(snapshot_payload, dict) else 0
    )
    if not snapshot_digest_ok:
        reasons["data_sufficiency"].append(
            "snapshot_sha256 must match canonical snapshot_payload content"
        )
    if not snapshot_alignment_ok:
        reasons["data_sufficiency"].append(
            "snapshot payload timestamps, gross/net returns, costs and provider dataset must match assessed series"
        )
    enough = valid_prereg and n >= prereg_n and len(clusters) >= prereg_clusters
    if not provenance_ok:
        reasons["data_sufficiency"].append(
            "approved source, licence reference, dataset ID and snapshot fingerprint required"
        )
    if not enough:
        reasons["data_sufficiency"].append(
            "observations or independent date clusters do not meet preregistered minima"
        )

    costs = artifact.get("costs_bps")
    cost_keys = {"spread", "commission", "slippage", "swap"}
    costs_ok = isinstance(costs, dict) and set(costs) == cost_keys
    if costs_ok:
        for value in costs.values():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                costs_ok = False
    economic_ok = False
    if n and costs_ok:
        observed_cost = sum(float(value) for value in costs.values())
        reconciled = all(abs((g - observed_cost) - r) <= 1e-6
                         for g, r in zip(gross, net))
        avg_net = mean(net)
        economic_ok = reconciled and valid_prereg and avg_net > float(target)
        details["mean_net_expectancy_bps"] = avg_net
        details["per_observation_cost_bps"] = observed_cost
        if not reconciled:
            reasons["net_economic_validity"].append(
                "net returns do not reconcile to gross returns minus declared all-in costs"
            )
        if not economic_ok and reconciled:
            reasons["net_economic_validity"].append(
                "net expectancy does not exceed the preregistered minimum"
            )
    else:
        reasons["net_economic_validity"].append(
            "complete finite non-negative spread/commission/slippage/swap costs required"
        )

    statistical_ok = False
    computed_raw_p_value = None
    if n >= 2 and valid_prereg and temporal_ok:
        avg = mean(net)
        date_clusters = [str(int(epoch // 86400)) for epoch in epochs]
        diagnostics = dependence_diagnostics(net, date_clusters)
        robust_se = diagnostics["conservative_robust_standard_error"]
        effective_n = diagnostics["effective_sample_size"]
        critical_value = NormalDist().inv_cdf(1.0 - float(alpha))
        if robust_se > 0:
            z = (avg - float(target)) / robust_se
            if not math.isfinite(z):
                z = 1_000_000.0 if z > 0 else -1_000_000.0
        else:
            z = 999999.0 if avg > float(target) else 0.0
        computed_raw_p_value = max(0.0, min(1.0, 0.5 * math.erfc(z / math.sqrt(2.0))))
        bootstrap_replicates = preregistration.get("bootstrap_replicates")
        bootstrap_block_length = preregistration.get("bootstrap_block_length")
        bootstrap_seed = preregistration.get("bootstrap_seed")
        bootstrap = None
        try:
            bootstrap = circular_block_bootstrap_mean(
                net, target_bps=float(target), alpha=float(alpha),
                replicates=bootstrap_replicates,
                block_length=bootstrap_block_length, seed=bootstrap_seed,
            )
        except (ValueError, TypeError):
            reasons["statistical_validity"].append(
                "valid preregistered circular block-bootstrap parameters and evidence are required"
            )
        bootstrap_ok = bool(
            bootstrap and bootstrap["target_exceeded_by_lower_bound"]
        )
        statistical_ok = (
            effective_n >= prereg_n
            and diagnostics["cluster_count"] >= prereg_clusters
            and z >= critical_value
            and bootstrap_ok
        )
        details.update({
            "observations": n,
            "independent_date_clusters": diagnostics["cluster_count"],
            "mean_net_bps": avg,
            "effective_sample_size": effective_n,
            "hac_standard_error_bps": diagnostics["hac_standard_error"],
            "cluster_robust_standard_error_bps": diagnostics["cluster_robust_standard_error"],
            "conservative_dependence_aware_standard_error_bps": robust_se,
            "dependence_design_effect": diagnostics["combined_design_effect"],
            "screening_z_vs_preregistered_target": z,
            "raw_p_value_one_sided": computed_raw_p_value,
            "one_sided_critical_value": critical_value,
            "preregistered_alpha": float(alpha),
            "block_bootstrap": bootstrap,
            "inference_warning": "Dependence-aware HAC/cluster screen plus fixed-seed circular block-bootstrap percentile lower bound; cross-method familywise multiplicity control still requires a separate complete preregistered family assessment",
        })
    # Confirmatory statistical PASS also requires a server-retrieved, immutable
    # assessment of the complete frozen multiplicity family. Direct caller fields
    # are not sufficient; the API supplies this object only after ledger lookup.
    multiple = preregistration.get("multiple_testing")
    linked = preregistration.get("multiplicity_assessment")
    multiplicity_ok = False
    multiplicity_reason = "linked complete-family multiplicity assessment is missing"
    if isinstance(multiple, dict) and isinstance(linked, dict):
        family_result = linked.get("result")
        if isinstance(family_result, dict):
            primary_id = multiple.get("primary_hypothesis_id")
            family_ids = family_result.get("hypotheses")
            results = family_result.get("results")
            primary_result = next(
                (item for item in results if isinstance(item, dict)
                 and item.get("hypothesis_id") == primary_id),
                None,
            ) if isinstance(results, list) else None
            adjusted_p = primary_result.get("adjusted_p_value") if primary_result else None
            family_alpha = family_result.get("family_alpha")
            identity_matches = (
                linked.get("family_id") == multiple.get("family_preregistration_id")
                and linked.get("family_spec_sha256") == multiple.get("family_preregistration_sha256")
                and isinstance(linked.get("result_sha256"), str)
                and len(linked["result_sha256"]) == 64
                and family_result.get("family_complete") is True
                and family_result.get("correction_method") == str(multiple.get("method", "")).lower()
                and family_result.get("promotion") == "FORBIDDEN"
                and family_result.get("signal_emission") == "DISABLED"
                and isinstance(family_ids, list) and primary_id in family_ids
                and family_result.get("registered_family_size") == len(family_ids)
                and family_alpha == alpha
            )
            primary_evidence_matches = (
                isinstance(primary_result, dict)
                and primary_result.get("evidence_sha256") == artifact_fingerprint
            )
            primary_raw_p = primary_result.get("raw_p_value") if primary_result else None
            raw_p_matches = (
                isinstance(primary_raw_p, (int, float)) and not isinstance(primary_raw_p, bool)
                and math.isfinite(primary_raw_p) and computed_raw_p_value is not None
                and abs(primary_raw_p - computed_raw_p_value) <= 1e-12
            )
            adjusted_p_valid = (
                isinstance(adjusted_p, (int, float)) and not isinstance(adjusted_p, bool)
                and math.isfinite(adjusted_p) and 0 <= adjusted_p <= 1
                and adjusted_p <= family_alpha
                and primary_result.get("reject_null_at_family_alpha") is True
                and raw_p_matches
            ) if primary_result and isinstance(family_alpha, (int, float)) else False
            multiplicity_ok = identity_matches and primary_evidence_matches and adjusted_p_valid
            if not identity_matches:
                multiplicity_reason = "linked multiplicity assessment does not match the frozen family contract"
            elif not primary_evidence_matches:
                multiplicity_reason = "primary hypothesis evidence digest does not match the assessed artifact"
            elif not adjusted_p_valid:
                multiplicity_reason = "primary raw p-value does not match server-computed evidence or does not pass the family-adjusted alpha"
            if multiplicity_ok:
                details["multiplicity_assessment"] = {
                    "assessment_id": linked.get("assessment_id"),
                    "family_id": linked.get("family_id"),
                    "family_spec_sha256": linked.get("family_spec_sha256"),
                    "result_sha256": linked.get("result_sha256"),
                    "primary_hypothesis_id": primary_id,
                    "primary_adjusted_p_value": adjusted_p,
                    "primary_raw_p_value": primary_raw_p,
                    "server_computed_raw_p_value": computed_raw_p_value,
                    "family_alpha": family_alpha,
                    "family_size": len(family_ids),
                    "family_complete": True,
                    "evidence_matches_artifact": True,
                }
    if not multiplicity_ok:
        statistical_ok = False
        reasons["statistical_validity"].append(multiplicity_reason)
    if not statistical_ok:
        reasons["statistical_validity"].append(
            "effective sample size, independent date clusters, dependence-aware uncertainty and complete-family multiplicity requirements not all satisfied"
        )

    gates = {name: not reasons[name] for name in GATE_NAMES}
    passed = all(gates.values())
    return {
        "assessment_version": "imi-five-gate-evidence-v1",
        "artifact_sha256": artifact_fingerprint,
        "preregistration_sha256": _artifact_fingerprint(preregistration),
        "family": family if valid_prereg else None,
        "gates": gates,
        "gate_reasons": reasons,
        "details": details,
        "status": "RESEARCH_SCREEN_PASS_PENDING_INDEPENDENT_REVIEW" if passed else "RESEARCH_ONLY_BLOCKED",
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
        "limitations": [
            "Evidence must be independently sourced and immutable; this function validates structure and arithmetic, not vendor authenticity.",
            "Mathematical verification is restricted to the exact server-allowlisted theorem contracts; unsupported methods remain blocked and this verifier is not a general theorem prover.",
            "Dependence-aware HAC/cluster and circular block-bootstrap outputs are research screens, not confirmatory inference; cross-method familywise multiplicity requires a separate preregistered family assessment.",
            "A research screen pass is not proof of profitability and cannot authorize live trading.",
        ],
    }
