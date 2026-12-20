"""Fail-closed final chain evaluator for the five scientific acceptance gates.

This evaluator reconciles immutable references. It never promotes a method.
A gate PASS means the corresponding registered evidence contract was satisfied;
it does not convert an unsupported scientific claim into a proven result.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from typing import Any

from app.research.dependence import dependence_diagnostics
from app.research.multiple_testing import evaluate_preregistered_family


CONTRACT_VERSION = "imi-final-scientific-chain-v1"
GATE_NAMES = (
    "mathematical_validity",
    "statistical_validity",
    "oos_information_validity",
    "temporal_validity",
    "economic_validity",
)


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("final-chain payload must be finite canonical JSON") from exc


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _gate(status: str, reasons: list[str], evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    if status not in {"PASS", "FAIL", "BLOCKED", "LEGACY"}:
        raise ValueError("unsupported final-chain gate status")
    return {"status": status, "reasons": reasons, "evidence": evidence or {}}



TIMESTAMP_MANIFEST_VERSION = "imi-final-chain-timestamp-manifest-v1"


def _build_timestamp_manifest(
    *, invention, preregistration, snapshot, sandbox_run, parameter_grid,
    candidate_evidence, invention_assessment, multiplicity_family,
    multiplicity_assessment, scientific_assessment, mathematical_receipt,
    provenance_attestation, independent_review, multiplicity_candidate_chains,
) -> dict[str, Any]:
    entries: dict[tuple[str,str],dict[str,Any]] = {}

    def add(role, record, id_field, digest_field, time_field="created_at", event_time=None):
        if not isinstance(record,dict):
            return
        record_id=record.get(id_field)
        if not isinstance(record_id,str) or not record_id:
            return
        entry={
            "role":role,
            "record_id":record_id,
            "created_at":record.get(time_field),
            "event_time":event_time,
            "content_digest":record.get(digest_field),
        }
        key=(role,record_id)
        previous=entries.get(key)
        if previous is not None and previous!=entry:
            raise ValueError("conflicting timestamp manifest entries for one immutable reference")
        entries[key]=entry

    add("invention",invention,"invention_id","invention_id")
    add("scientific_preregistration",preregistration,"preregistration_id","preregistration_sha256")
    add("source_snapshot",snapshot,"snapshot_id","checksum_sha256")
    add("sandbox_oos_run",sandbox_run,"run_id","run_id")
    add("parameter_grid",parameter_grid,"grid_id","grid_sha256")
    add("candidate_evidence",candidate_evidence,"evidence_id","evidence_sha256")
    add("invention_assessment",invention_assessment,"assessment_id","evidence_sha256","assessed_at")
    add("multiplicity_family",multiplicity_family,"family_id","spec_sha256")
    add("multiplicity_assessment",multiplicity_assessment,"assessment_id","result_sha256")
    add("scientific_assessment",scientific_assessment,"assessment_id","assessment_sha256")
    add("mathematical_receipt",mathematical_receipt,"receipt_id","receipt_sha256")
    provenance_receipt=(provenance_attestation.get("receipt",{})
                        if isinstance(provenance_attestation,dict) else {})
    review_receipt=(independent_review.get("receipt",{})
                    if isinstance(independent_review,dict) else {})
    add("source_provenance_attestation",provenance_attestation,"attestation_id","attestation_id",
        event_time=provenance_receipt.get("issued_at"))
    add("independent_review",independent_review,"review_id","review_id",
        event_time=review_receipt.get("reviewed_at"))
    if isinstance(provenance_attestation,dict):
        add("provenance_content_verification",
            provenance_attestation.get("evidence_content_verification"),
            "verification_id","verification_id")
    if isinstance(independent_review,dict):
        add("reviewer_credential_content_verification",
            independent_review.get("credential_content_verification"),
            "verification_id","verification_id")
        add("review_evidence_content_verification",
            independent_review.get("review_evidence_content_verification"),
            "verification_id","verification_id")

    for chain in multiplicity_candidate_chains or []:
        if not isinstance(chain,dict):
            continue
        candidate=chain.get("candidate",{})
        hypothesis=(candidate.get("hypothesis_id") if isinstance(candidate,dict) else None)
        for role,record,id_field,digest_field in (
            ("multiplicity_member_assessment",chain.get("scientific_assessment"),"assessment_id","assessment_sha256"),
            ("multiplicity_member_evidence",chain.get("candidate_evidence"),"evidence_id","evidence_sha256"),
            ("multiplicity_member_grid",chain.get("parameter_grid"),"grid_id","grid_sha256"),
        ):
            if isinstance(record,dict):
                add(f"{role}:{hypothesis}",record,id_field,digest_field)

    ordered=sorted(entries.values(),key=lambda item:(item["role"],item["record_id"]))
    payload={"contract_version":TIMESTAMP_MANIFEST_VERSION,"entries":ordered}
    return {**payload,"manifest_sha256":digest(payload)}


def _parse_aware(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.timestamp()
    except (ValueError, OverflowError):
        return None


def _temporal_integrity(report: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    folds = report.get("fold_summaries")
    trades = report.get("trades")
    if not isinstance(folds, list) or not folds or not isinstance(trades, list):
        return False, ["complete fold summaries and OOS observations are missing"]
    by_fold = {item.get("fold"): item for item in folds if isinstance(item, dict)}
    if len(by_fold) != len(folds):
        return False, ["fold identifiers are missing or duplicated"]
    last_fold_end = None
    for expected, fold in enumerate(folds, start=1):
        if fold.get("fold") != expected:
            reasons.append("folds are not ordered and contiguous by identifier")
        start = _parse_aware(fold.get("start_timestamp"))
        end = _parse_aware(fold.get("end_timestamp"))
        if start is None or end is None or start >= end:
            reasons.append(f"fold {expected} has invalid temporal boundaries")
        if last_fold_end is not None and start is not None and start <= last_fold_end:
            reasons.append("chronological folds overlap or are out of order")
        if end is not None:
            last_fold_end = end
    last_exit_by_fold: dict[int, float] = {}
    observed_by_fold: dict[int, int] = {key: 0 for key in by_fold}
    for item in trades:
        if not isinstance(item, dict):
            reasons.append("OOS observation is not an object")
            continue
        fold_id = item.get("fold")
        fold = by_fold.get(fold_id)
        if fold is None:
            reasons.append("OOS observation references an unknown fold")
            continue
        start = _parse_aware(fold.get("start_timestamp"))
        end = _parse_aware(fold.get("end_timestamp"))
        signal = _parse_aware(item.get("signal_timestamp"))
        entry = _parse_aware(item.get("entry_timestamp"))
        exit_time = _parse_aware(item.get("exit_timestamp"))
        if None in (start, end, signal, entry, exit_time):
            reasons.append("OOS observation has invalid timezone-aware timestamps")
            continue
        if not (start <= signal < entry <= exit_time <= end):
            reasons.append("OOS observation crosses its registered fold boundary")
        previous_exit = last_exit_by_fold.get(fold_id)
        if previous_exit is not None and entry <= previous_exit:
            reasons.append("OOS positions overlap within a fold")
        last_exit_by_fold[fold_id] = exit_time
        observed_by_fold[fold_id] += 1
    for fold_id, fold in by_fold.items():
        if observed_by_fold.get(fold_id, 0) != fold.get("trade_count"):
            reasons.append(f"fold {fold_id} observation count does not reconcile")
    return not reasons, reasons


def evaluate_final_chain(
    *,
    references: dict[str, str | None],
    invention: dict[str, Any] | None,
    preregistration: dict[str, Any] | None,
    snapshot: dict[str, Any] | None,
    sandbox_run: dict[str, Any] | None,
    parameter_grid: dict[str, Any] | None,
    candidate_evidence: dict[str, Any] | None,
    invention_assessment: dict[str, Any] | None,
    multiplicity_family: dict[str, Any] | None,
    multiplicity_assessment: dict[str, Any] | None,
    scientific_assessment: dict[str, Any] | None,
    mathematical_receipt: dict[str, Any] | None,
    provenance_attestation: dict[str, Any] | None,
    independent_review: dict[str, Any] | None,
    candidate_artifact_sha256: str | None = None,
    candidate_artifact_error: str | None = None,
    multiplicity_candidate_chains: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate a resolved chain and return explicit gate decisions and blockers."""
    gates: dict[str, dict[str, Any]] = {}
    global_reasons: list[str] = []

    if invention is None or preregistration is None:
        global_reasons.append("registered invention and immutable scientific preregistration are both required")
    else:
        spec = preregistration.get("specification", {})
        if scientific_assessment is not None and scientific_assessment.get("preregistration_sha256") != preregistration.get("preregistration_sha256"):
            global_reasons.append("scientific assessment preregistration digest mismatch")
        if spec.get("invention_id") != invention.get("invention_id"):
            global_reasons.append("preregistration invention reference mismatch")
        if spec.get("family") != invention.get("family"):
            global_reasons.append("preregistration and invention family mismatch")
        binding = spec.get("invention_method_binding")
        if not isinstance(binding, dict) or binding.get("invention_id") != invention.get("invention_id"):
            global_reasons.append("versioned invention-to-method binding is missing or mismatched")

    if scientific_assessment is None:
        global_reasons.append("immutable registered scientific assessment is required")
    else:
        if scientific_assessment.get("assessment_id") != references.get("scientific_assessment_id"):
            global_reasons.append("scientific assessment row identity differs from requested immutable reference")
        scientific_gates=scientific_assessment.get("gates",{})
        required_scientific_gates={
            "mathematical_validity","statistical_validity","data_sufficiency",
            "temporal_oos","net_economic_validity",
        }
        if scientific_assessment.get("assessment_version") != "imi-five-gate-evidence-v1":
            global_reasons.append("scientific assessment version is not the supported five-gate contract")
        if scientific_assessment.get("family") != preregistration.get("specification",{}).get("family"):
            global_reasons.append("scientific assessment family differs from frozen preregistration")
        if scientific_assessment.get("promotion") != "FORBIDDEN" or scientific_assessment.get("signal_emission") != "DISABLED":
            global_reasons.append("scientific assessment must remain research-only with promotion and signal emission disabled")
        if (not isinstance(scientific_gates,dict)
                or set(scientific_gates) != required_scientific_gates
                or any(not isinstance(value,bool) for value in scientific_gates.values())):
            global_reasons.append("scientific assessment does not contain the complete boolean five-gate contract")
        else:
            expected_scientific_status=(
                "RESEARCH_SCREEN_PASS_PENDING_INDEPENDENT_REVIEW"
                if all(value is True for value in scientific_gates.values())
                else "RESEARCH_ONLY_BLOCKED"
            )
            if scientific_assessment.get("status") != expected_scientific_status:
                global_reasons.append("scientific assessment status is inconsistent with its five gate results")
        expected_grid_id=scientific_assessment.get("parameter_grid_id")
        expected_evidence_id=scientific_assessment.get("parameter_candidate_evidence_id")
        if expected_grid_id != references.get("parameter_grid_id"):
            global_reasons.append("scientific assessment parameter-grid reference mismatch")
        if expected_evidence_id != references.get("candidate_evidence_id"):
            global_reasons.append("scientific assessment candidate-evidence reference mismatch")
        if candidate_artifact_sha256 is None:
            reason = "candidate scientific artifact could not be reconstructed from immutable source registries"
            if candidate_artifact_error:
                reason += f": {candidate_artifact_error}"
            global_reasons.append(reason)
        elif candidate_artifact_sha256 != scientific_assessment.get("artifact_sha256"):
            global_reasons.append("reconstructed candidate scientific artifact digest differs from stored assessment")
    if parameter_grid is None or candidate_evidence is None:
        global_reasons.append("frozen parameter grid and immutable candidate evidence are required")
    elif preregistration is not None and snapshot is not None and scientific_assessment is not None:
        grid_spec=parameter_grid.get("specification",{})
        evidence_record=candidate_evidence.get("record",{})
        prereg=preregistration.get("specification",{})
        if parameter_grid.get("grid_id") != references.get("parameter_grid_id"):
            global_reasons.append("parameter-grid ID mismatch")
        if parameter_grid.get("grid_sha256") != scientific_assessment.get("parameter_grid_sha256"):
            global_reasons.append("parameter-grid digest does not match scientific assessment")
        if candidate_evidence.get("evidence_id") != references.get("candidate_evidence_id"):
            global_reasons.append("candidate-evidence ID mismatch")
        if candidate_evidence.get("evidence_sha256") != scientific_assessment.get("parameter_candidate_evidence_sha256"):
            global_reasons.append("candidate-evidence digest does not match scientific assessment")
        if (evidence_record.get("grid_id") != parameter_grid.get("grid_id")
                or evidence_record.get("grid_sha256") != parameter_grid.get("grid_sha256")):
            global_reasons.append("candidate evidence does not belong to the resolved frozen parameter grid")
        if (grid_spec.get("scientific_preregistration_id") != preregistration.get("preregistration_id")
                or grid_spec.get("scientific_preregistration_sha256") != preregistration.get("preregistration_sha256")):
            global_reasons.append("parameter grid does not match the scientific preregistration")
        if (evidence_record.get("scientific_preregistration_id") != preregistration.get("preregistration_id")
                or evidence_record.get("scientific_preregistration_sha256") != preregistration.get("preregistration_sha256")):
            global_reasons.append("candidate evidence preregistration reference mismatch")
        if (grid_spec.get("snapshot_id") != snapshot.get("snapshot_id")
                or grid_spec.get("snapshot_sha256") != snapshot.get("checksum_sha256")
                or evidence_record.get("snapshot_id") != snapshot.get("snapshot_id")
                or evidence_record.get("snapshot_sha256") != snapshot.get("checksum_sha256")):
            global_reasons.append("parameter grid or candidate evidence snapshot reference mismatch")
        if (grid_spec.get("method_id") != prereg.get("method_id")
                or grid_spec.get("method_sha256") != prereg.get("method_sha256")
                or grid_spec.get("family") != prereg.get("family")):
            global_reasons.append("parameter grid method/family does not match frozen preregistration")
        hypotheses={item.get("hypothesis_id"):item for item in grid_spec.get("candidate_grid",[]) if isinstance(item,dict)}
        hypothesis=evidence_record.get("hypothesis_id")
        candidate=hypotheses.get(hypothesis)
        if candidate is None or evidence_record.get("candidate") != {
            "fast":candidate.get("fast"),"slow":candidate.get("slow")
        }:
            global_reasons.append("candidate evidence hypothesis or parameter values are outside the frozen grid")
        if scientific_assessment.get("source_snapshot_id") != snapshot.get("snapshot_id") or scientific_assessment.get("source_snapshot_sha256") != snapshot.get("checksum_sha256"):
            global_reasons.append("scientific assessment snapshot reference mismatch")
        if (evidence_record.get("source") != snapshot.get("source")
                or evidence_record.get("source_license_ref") != snapshot.get("source_license_ref")
                or evidence_record.get("provider_dataset_id") != snapshot.get("provider_dataset_id")):
            global_reasons.append("candidate evidence source/license/dataset provenance mismatch")
        if evidence_record.get("family") != prereg.get("family"):
            global_reasons.append("candidate evidence family does not match scientific preregistration")
        grid_costs=grid_spec.get("cost_model",{})
        evidence_costs=evidence_record.get("costs_bps",{})
        prereg_costs=prereg.get("cost_model",{})
        cost_map={"spread":"spread_bps","commission":"commission_bps",
                  "slippage":"slippage_bps","swap":"swap_bps"}
        if any(evidence_costs.get(k) != prereg_costs.get(v)
               or grid_costs.get(v) != prereg_costs.get(v)
               for k,v in cost_map.items()):
            global_reasons.append("candidate evidence, parameter grid and preregistration cost models do not match")
        if evidence_record.get("hold_bars") != grid_spec.get("hold_bars"):
            global_reasons.append("candidate evidence holding period does not match frozen parameter grid")
        if not isinstance(evidence_record.get("folds"),list) or len(evidence_record["folds"]) != grid_spec.get("folds"):
            global_reasons.append("candidate evidence fold count does not match frozen parameter grid")
    if sandbox_run is None or snapshot is None:
        global_reasons.append("resolved immutable sandbox OOS run and snapshot are required")
    else:
        payload = sandbox_run["payload"]
        report = payload["report"]
        evidence = payload["evidence"]
        if payload["snapshot_id"] != snapshot.get("snapshot_id"):
            global_reasons.append("sandbox run snapshot ID mismatch")
        if payload["snapshot_checksum_sha256"] != snapshot.get("checksum_sha256"):
            global_reasons.append("sandbox run snapshot checksum mismatch")
        if payload["invention_id"] != references.get("invention_id"):
            global_reasons.append("sandbox run invention ID mismatch")
        if payload.get("preregistration_id") != references.get("preregistration_id"):
            global_reasons.append("sandbox run preregistration ID mismatch")
        if payload.get("preregistration_sha256") != (
            preregistration.get("preregistration_sha256") if preregistration else None
        ):
            global_reasons.append("sandbox run preregistration digest mismatch")
        if report.get("promotion") != "FORBIDDEN" or report.get("signal_emission") != "DISABLED":
            global_reasons.append("sandbox run attempted to enable forbidden promotion or signal emission")
        if evidence.get("provenance_attestation_id") != references.get("provenance_attestation_id"):
            global_reasons.append("sandbox run provenance attestation reference mismatch")
    required_invention_assessment_id=(
        preregistration.get("specification",{}).get("invention_assessment_id")
        if preregistration else None
    )
    if required_invention_assessment_id is not None and invention_assessment is None:
        global_reasons.append("preregistered invention assessment reference is missing")
    if invention_assessment is not None and sandbox_run is not None:
        invention_evidence = invention_assessment.get("evidence") or {}
        sandbox_evidence = sandbox_run.get("payload",{}).get("evidence",{})
        if (invention_assessment.get("assessment_id") != required_invention_assessment_id
                or invention_assessment.get("invention_id") != references.get("invention_id")
                or invention_assessment.get("evidence_sha256") != preregistration.get("specification",{}).get("invention_evidence_sha256")
                or invention_assessment.get("evidence_integrity_status") != "VERIFIED"
                or invention_assessment.get("assessment",{}).get("sandbox_run_id") != references.get("sandbox_run_id")
                or invention_evidence.get("sandbox_run_id") != references.get("sandbox_run_id")
                or invention_evidence.get("snapshot_id") != snapshot.get("snapshot_id")
                or invention_evidence.get("snapshot_checksum_sha256") != snapshot.get("checksum_sha256")
                or invention_evidence.get("program_sha256") != sandbox_evidence.get("program_sha256")):
            global_reasons.append("linked invention assessment evidence, program, snapshot and sandbox run do not reconcile")

    math_reasons: list[str] = []
    if not mathematical_receipt or not scientific_assessment:
        math_reasons.append("immutable mathematical receipt and scientific assessment are required")
    else:
        verifier = mathematical_receipt.get("verifier_receipt", {})
        audit = scientific_assessment.get("details", {}).get("mathematical_verification_audit", {})
        spec = preregistration.get("specification", {}) if preregistration else {}
        if mathematical_receipt.get("status") != "VERIFIED" or verifier.get("verified") is not True:
            math_reasons.append("server mathematical verifier did not return VERIFIED")
        if mathematical_receipt.get("artifact_sha256") != scientific_assessment.get("artifact_sha256"):
            math_reasons.append("mathematical receipt is not bound to this scientific assessment artifact")
        if audit.get("receipt_id") != mathematical_receipt.get("receipt_id"):
            math_reasons.append("scientific assessment does not reference the supplied mathematical receipt")
        if verifier.get("method_sha256") != spec.get("method_sha256"):
            math_reasons.append("mathematical receipt method digest differs from frozen preregistration")
        if verifier.get("theorem_id") != "log-return-telescoping-v1":
            math_reasons.append("receipt theorem is outside the currently allow-listed theorem contract")
    gates["mathematical_validity"] = _gate(
        "PASS" if not math_reasons else "BLOCKED", math_reasons,
        {"receipt_id": references.get("mathematical_receipt_id")},
    )

    statistical_reasons: list[str] = []
    expected_hypotheses: list[str] = []
    if not multiplicity_assessment or not multiplicity_family or not preregistration or not scientific_assessment:
        statistical_reasons.append("registered multiplicity family, its complete assessment, preregistration and scientific assessment are required")
    else:
        spec = preregistration["specification"]
        multiple = spec.get("multiple_testing", {})
        result = multiplicity_assessment.get("result", {})
        family_spec = multiplicity_family.get("specification", {})
        family_id = multiple.get("family_preregistration_id")
        if multiplicity_family.get("family_id") != family_id or multiplicity_assessment.get("family_id") != family_id:
            statistical_reasons.append("multiplicity assessment or family ID mismatch")
        if (multiplicity_family.get("spec_sha256") != multiple.get("family_preregistration_sha256")
                or multiplicity_assessment.get("family_spec_sha256") != multiple.get("family_preregistration_sha256")):
            statistical_reasons.append("multiplicity assessment or preregistered family digest mismatch")
        if result.get("family_complete") is not True:
            statistical_reasons.append("multiplicity assessment does not cover the complete registered family")
        if result.get("correction_method") != str(multiple.get("method", "")).lower() or result.get("correction_method") != family_spec.get("correction_method"):
            statistical_reasons.append("multiplicity correction method mismatch")
        if result.get("family_alpha") != spec.get("alpha") or result.get("family_alpha") != family_spec.get("alpha"):
            statistical_reasons.append("multiplicity alpha differs from frozen family/scientific preregistration")
        expected_hypotheses = sorted(family_spec.get("hypothesis_ids", []))
        if result.get("hypotheses") != expected_hypotheses:
            statistical_reasons.append("multiplicity assessment hypothesis list differs from the frozen family")
        if result.get("registered_family_size") != len(expected_hypotheses):
            statistical_reasons.append("multiplicity family size and hypothesis list do not reconcile")
        result_digest = result.get("assessment_sha256")
        digest_payload = dict(result)
        digest_payload.pop("assessment_sha256", None)
        for wrapper_key in ("family_preregistration_id","family_preregistration_sha256","assessment_scope"):
            digest_payload.pop(wrapper_key, None)
        observed_result_digest = digest(digest_payload)
        if not isinstance(result_digest, str) or observed_result_digest != result_digest:
            statistical_reasons.append("multiplicity result internal content digest is invalid")
        linked_details = scientific_assessment.get("details", {}).get("multiplicity_assessment", {})
        if linked_details.get("assessment_id") != multiplicity_assessment.get("assessment_id"):
            statistical_reasons.append("scientific assessment does not reference this multiplicity assessment")
        gates_report = scientific_assessment.get("gates", {})
        if gates_report.get("statistical_validity") is not True:
            statistical_reasons.append("scientific assessment statistical gate is not PASS")

        stored_candidates = multiplicity_assessment.get("candidates", [])
        chains = multiplicity_candidate_chains if isinstance(multiplicity_candidate_chains,list) else []
        chain_by_hypothesis = {
            item.get("candidate",{}).get("hypothesis_id"):item
            for item in chains if isinstance(item,dict) and isinstance(item.get("candidate"),dict)
        }
        stored_by_hypothesis = {
            item.get("hypothesis_id"):item
            for item in stored_candidates if isinstance(item,dict)
        } if isinstance(stored_candidates,list) else {}
        if (not isinstance(stored_candidates,list)
                or len(stored_candidates) != len(expected_hypotheses)
                or set(stored_by_hypothesis) != set(expected_hypotheses)
                or set(chain_by_hypothesis) != set(expected_hypotheses)):
            statistical_reasons.append("multiplicity ledger does not resolve every frozen hypothesis to a stored scientific assessment")
        primary_hypothesis_id=scientific_assessment.get("primary_hypothesis_id")
        primary_chain=chain_by_hypothesis.get(primary_hypothesis_id)
        primary_family_assessment=(
            primary_chain.get("scientific_assessment")
            if isinstance(primary_chain,dict) else None
        )
        if not isinstance(primary_family_assessment,dict):
            statistical_reasons.append("primary hypothesis has no resolved member assessment in the complete multiplicity family")
        else:
            current_details=scientific_assessment.get("details",{})
            family_member_details=primary_family_assessment.get("details",{})
            if (scientific_assessment.get("artifact_sha256") != primary_family_assessment.get("artifact_sha256")
                    or scientific_assessment.get("registered_preregistration_id") != primary_family_assessment.get("registered_preregistration_id")
                    or scientific_assessment.get("preregistration_sha256") != primary_family_assessment.get("preregistration_sha256")
                    or scientific_assessment.get("parameter_grid_id") != primary_family_assessment.get("parameter_grid_id")
                    or scientific_assessment.get("parameter_grid_sha256") != primary_family_assessment.get("parameter_grid_sha256")
                    or scientific_assessment.get("parameter_candidate_evidence_id") != primary_family_assessment.get("parameter_candidate_evidence_id")
                    or scientific_assessment.get("parameter_candidate_evidence_sha256") != primary_family_assessment.get("parameter_candidate_evidence_sha256")
                    or current_details.get("raw_p_value_one_sided") != family_member_details.get("raw_p_value_one_sided")):
                statistical_reasons.append("primary post-adjustment assessment does not preserve the exact pre-adjustment family evidence and raw p-value")
        recomputed_candidates = []
        for hypothesis_id in expected_hypotheses:
            stored_candidate = stored_by_hypothesis.get(hypothesis_id)
            chain = chain_by_hypothesis.get(hypothesis_id)
            if stored_candidate is None or chain is None:
                continue
            candidate_assessment = chain.get("scientific_assessment")
            candidate_evidence_record = chain.get("candidate_evidence")
            candidate_grid_record = chain.get("parameter_grid")
            if chain.get("resolution_error"):
                statistical_reasons.append(f"hypothesis {hypothesis_id}: {chain['resolution_error']}")
                continue
            if not isinstance(candidate_assessment,dict) or not isinstance(candidate_evidence_record,dict) or not isinstance(candidate_grid_record,dict):
                statistical_reasons.append(f"hypothesis {hypothesis_id} lacks resolved immutable evidence")
                continue
            candidate_evidence_payload = candidate_evidence_record.get("record",{})
            candidate_details = candidate_assessment.get("details",{})
            candidate_gates = candidate_assessment.get("gates",{})
            candidate_raw_p = candidate_details.get("raw_p_value_one_sided")
            candidate_id = stored_candidate.get("scientific_assessment_id")
            candidate_gate_set={
                "mathematical_validity","statistical_validity","data_sufficiency",
                "temporal_oos","net_economic_validity",
            }
            if (not isinstance(parameter_grid,dict)
                    or candidate_assessment.get("assessment_version") != "imi-five-gate-evidence-v1"
                    or candidate_assessment.get("family") != preregistration.get("specification",{}).get("family")
                    or candidate_assessment.get("promotion") != "FORBIDDEN"
                    or candidate_assessment.get("signal_emission") != "DISABLED"
                    or not isinstance(candidate_gates,dict)
                    or set(candidate_gates) != candidate_gate_set
                    or any(not isinstance(value,bool) for value in candidate_gates.values())
                    or candidate_assessment.get("status") != (
                        "RESEARCH_SCREEN_PASS_PENDING_INDEPENDENT_REVIEW"
                        if all(value is True for value in candidate_gates.values())
                        else "RESEARCH_ONLY_BLOCKED"
                    )
                    or candidate_assessment.get("assessment_id") != candidate_id
                    or candidate_assessment.get("primary_hypothesis_id") != hypothesis_id
                    or candidate_assessment.get("artifact_sha256") != stored_candidate.get("evidence_sha256")
                    or candidate_assessment.get("registered_preregistration_id") != preregistration.get("preregistration_id")
                    or candidate_assessment.get("preregistration_sha256") != preregistration.get("preregistration_sha256")
                    or candidate_assessment.get("source_snapshot_id") != snapshot.get("snapshot_id")
                    or candidate_assessment.get("source_snapshot_sha256") != snapshot.get("checksum_sha256")
                    or candidate_assessment.get("multiplicity_family_preregistration_id") != family_id
                    or candidate_assessment.get("multiplicity_family_preregistration_sha256") != multiplicity_family.get("spec_sha256")
                    or candidate_assessment.get("parameter_grid_id") != candidate_grid_record.get("grid_id")
                    or candidate_grid_record.get("grid_id") != references.get("parameter_grid_id")
                    or candidate_grid_record.get("grid_sha256") != parameter_grid.get("grid_sha256")
                    or candidate_assessment.get("parameter_grid_sha256") != candidate_grid_record.get("grid_sha256")
                    or candidate_assessment.get("parameter_candidate_evidence_id") != candidate_evidence_record.get("evidence_id")
                    or candidate_assessment.get("parameter_candidate_evidence_sha256") != candidate_evidence_record.get("evidence_sha256")
                    or candidate_evidence_payload.get("hypothesis_id") != hypothesis_id
                    or candidate_evidence_payload.get("grid_id") != candidate_grid_record.get("grid_id")
                    or candidate_evidence_payload.get("grid_sha256") != candidate_grid_record.get("grid_sha256")
                    or chain.get("reconstructed_artifact_sha256") != candidate_assessment.get("artifact_sha256")
                    or candidate_evidence_payload.get("evaluation_status") != "RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW"
                    or not all(candidate_gates.get(name) is True for name in
                               ("mathematical_validity","data_sufficiency","temporal_oos","net_economic_validity"))
                    or isinstance(candidate_raw_p,bool) or not isinstance(candidate_raw_p,(int,float))
                    or not math.isfinite(candidate_raw_p) or not 0 <= candidate_raw_p <= 1):
                statistical_reasons.append(f"hypothesis {hypothesis_id} scientific assessment/evidence linkage is invalid")
                continue
            if ("p_value" in stored_candidate and stored_candidate.get("p_value") != candidate_raw_p):
                statistical_reasons.append(f"hypothesis {hypothesis_id} stored p-value differs from its server assessment")
            recomputed_candidates.append({
                "hypothesis_id":hypothesis_id,
                "evidence_sha256":candidate_assessment["artifact_sha256"],
                "p_value":float(candidate_raw_p),
            })
        if len(recomputed_candidates) == len(expected_hypotheses):
            try:
                recomputed_family = evaluate_preregistered_family(
                    recomputed_candidates,
                    method=str(multiple.get("method","")).lower(),
                    alpha=spec.get("alpha"),
                    expected_family_ids=expected_hypotheses,
                )
                if any(result.get(key) != value for key,value in recomputed_family.items()):
                    statistical_reasons.append("multiplicity corrected results do not reproduce from the resolved complete family assessments")
            except (TypeError,ValueError) as exc:
                statistical_reasons.append(f"multiplicity family could not be independently recomputed: {exc}")
    gates["statistical_validity"] = _gate(
        "PASS" if not statistical_reasons else "BLOCKED", statistical_reasons,
        {"multiplicity_assessment_id": references.get("multiplicity_assessment_id"),
         "family_size":len(expected_hypotheses),
         "hypothesis_ids":expected_hypotheses},
    )

    oos_reasons: list[str] = []
    candidate_observations = (
        candidate_evidence.get("record",{}).get("observations",[])
        if isinstance(candidate_evidence,dict) else []
    )
    candidate_returns = [
        item.get("net_return_bps") for item in candidate_observations
        if isinstance(item,dict)
    ]
    candidate_clusters = [
        item.get("date_cluster") for item in candidate_observations
        if isinstance(item,dict)
    ]
    observed_sample_metrics: dict[str, Any] = {}
    if len(candidate_returns) >= 2 and len(candidate_returns) == len(candidate_clusters):
        try:
            observed_sample_metrics = dependence_diagnostics(candidate_returns,candidate_clusters)
        except (TypeError,ValueError,OverflowError):
            oos_reasons.append("candidate OOS dependence diagnostics could not be independently reproduced")
    if not sandbox_run or not preregistration or not provenance_attestation:
        oos_reasons.append("sandbox run, frozen preregistration and independent provenance attestation are required")
    else:
        report = sandbox_run["payload"]["report"]
        spec = preregistration["specification"]
        if sandbox_run["payload"].get("preregistration_id") != preregistration.get("preregistration_id"):
            oos_reasons.append("OOS run is not bound to the frozen preregistration")
        if provenance_attestation.get("status") != "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY":
            oos_reasons.append("source/license attestation lacks a trusted independent signature")
        if provenance_attestation.get("evidence_content_status") != "HASH_MATCHED_TO_SIGNED_CLAIM":
            oos_reasons.append("source/license evidence bytes have not been matched to the signed digest")
        if (provenance_attestation.get("snapshot_id") != sandbox_run["payload"]["snapshot_id"]
                or provenance_attestation.get("snapshot_checksum_sha256") != sandbox_run["payload"]["snapshot_checksum_sha256"]):
            oos_reasons.append("provenance attestation does not cover the OOS snapshot")
        if report.get("trade_count", 0) < spec.get("minimum_observations", 0):
            oos_reasons.append("OOS observation count is below the preregistered minimum")
        details = scientific_assessment.get("details", {}) if scientific_assessment else {}
        if not scientific_assessment or scientific_assessment.get("gates", {}).get("data_sufficiency") is not True:
            oos_reasons.append("scientific assessment data-sufficiency gate is not PASS")
        if not isinstance(candidate_evidence,dict):
            oos_reasons.append("immutable candidate OOS evidence is missing")
        observations = details.get("observations")
        clusters = details.get("independent_date_clusters")
        effective_n = details.get("effective_sample_size")
        if not isinstance(observations,int) or observations < spec.get("minimum_observations",0):
            oos_reasons.append("scientific assessment observations are below the preregistered minimum")
        if not isinstance(clusters,int) or clusters < spec.get("minimum_independent_clusters",0):
            oos_reasons.append("independent date clusters are below the preregistered minimum")
        if not isinstance(effective_n,(int,float)) or effective_n < spec.get("minimum_observations",0):
            oos_reasons.append("dependence-adjusted effective sample size is below the preregistered minimum")
        if not observed_sample_metrics:
            oos_reasons.append("candidate OOS sample statistics could not be independently recomputed")
        else:
            observed_count = observed_sample_metrics.get("observations")
            observed_clusters = observed_sample_metrics.get("cluster_count")
            observed_effective_n = observed_sample_metrics.get("effective_sample_size")
            observed_mean = sum(candidate_returns)/len(candidate_returns)
            if observations != observed_count or clusters != observed_clusters:
                oos_reasons.append("scientific assessment observation or independent-cluster counts do not match candidate evidence")
            if not isinstance(effective_n,(int,float)) or not math.isclose(
                float(effective_n),float(observed_effective_n),rel_tol=1e-9,abs_tol=1e-9
            ):
                oos_reasons.append("scientific assessment effective sample size does not match independent recomputation")
            if not isinstance(details.get("mean_net_bps"),(int,float)) or not math.isclose(
                float(details["mean_net_bps"]),observed_mean,rel_tol=1e-9,abs_tol=1e-9
            ):
                oos_reasons.append("scientific assessment mean net return does not match immutable candidate observations")
        evidence_record = candidate_evidence.get("record",{}) if isinstance(candidate_evidence,dict) else {}
        if evidence_record.get("evaluation_status") != "RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW":
            oos_reasons.append("candidate evidence is not marked as a research-screen pass")
    gates["oos_information_validity"] = _gate(
        "PASS" if not oos_reasons else "BLOCKED", oos_reasons,
        {"sandbox_run_id": references.get("sandbox_run_id"),
         "provenance_attestation_id": references.get("provenance_attestation_id")},
    )

    temporal_reasons: list[str] = []
    if not sandbox_run or not preregistration:
        temporal_reasons.append("sandbox run and temporal preregistration are required")
    else:
        report = sandbox_run["payload"]["report"]
        temporal = preregistration["specification"].get("temporal_split")
        if not isinstance(temporal, dict):
            temporal_reasons.append("frozen temporal split contract is missing")
        temporal_ok, temporal_errors = _temporal_integrity(report)
        if not temporal_ok:
            temporal_reasons.extend(temporal_errors)
        if not scientific_assessment or scientific_assessment.get("gates", {}).get("temporal_oos") is not True:
            temporal_reasons.append("scientific assessment temporal OOS gate is not PASS")

        def recorded_time(record: dict[str, Any] | None, field: str = "created_at") -> float | None:
            return _parse_aware(record.get(field)) if isinstance(record,dict) else None

        family_time=recorded_time(multiplicity_family)
        prereg_time=recorded_time(preregistration)
        snapshot_time=recorded_time(snapshot)
        grid_time=recorded_time(parameter_grid)
        evidence_time=recorded_time(candidate_evidence)
        run_time=recorded_time(sandbox_run)
        assessment_time=recorded_time(scientific_assessment)
        multiplicity_time=recorded_time(multiplicity_assessment)
        math_time=recorded_time(mathematical_receipt)
        provenance_receipt=(
            provenance_attestation.get("receipt",{})
            if isinstance(provenance_attestation,dict) else {}
        )
        provenance_time=_parse_aware(provenance_receipt.get("issued_at"))
        provenance_content_record=(
            provenance_attestation.get("evidence_content_verification")
            if isinstance(provenance_attestation,dict) else None
        )
        provenance_content_time=recorded_time(provenance_content_record)
        required_times={
            "multiplicity family preregistration":family_time,
            "scientific preregistration":prereg_time,
            "immutable source snapshot":snapshot_time,
            "parameter grid":grid_time,
            "candidate evidence":evidence_time,
            "sandbox OOS run":run_time,
            "scientific assessment":assessment_time,
            "multiplicity assessment":multiplicity_time,
            "mathematical verification receipt":math_time,
            "source provenance attestation":provenance_time,
        }
        for label,value in required_times.items():
            if value is None:
                temporal_reasons.append(f"{label} lacks a valid timezone-aware immutable creation timestamp")
        if all(value is not None for value in required_times.values()):
            if family_time > prereg_time:
                temporal_reasons.append("multiplicity family was registered after the scientific preregistration")
            if prereg_time >= snapshot_time:
                temporal_reasons.append("immutable source snapshot must post-date scientific preregistration")
            if snapshot_time > grid_time or snapshot_time > evidence_time or snapshot_time > run_time:
                temporal_reasons.append("parameter grid, candidate evidence and sandbox execution must post-date the frozen source snapshot")
            if prereg_time >= grid_time or prereg_time >= evidence_time or prereg_time >= run_time:
                temporal_reasons.append("parameter grid, candidate evidence and sandbox execution must post-date scientific preregistration")
            if provenance_time < snapshot_time:
                temporal_reasons.append("source provenance attestation must be created after the frozen source snapshot")
            if grid_time > evidence_time:
                temporal_reasons.append("candidate evidence predates its frozen parameter grid")
            if evidence_time > assessment_time:
                temporal_reasons.append("scientific assessment predates its immutable candidate evidence")
            if provenance_time > run_time:
                temporal_reasons.append("source provenance attestation was created after the sandbox OOS run")
            if (not isinstance(provenance_content_record,dict)
                    or provenance_content_time is None
                    or provenance_content_time < provenance_time
                    or provenance_content_time > run_time):
                temporal_reasons.append("source/license content verification must be timestamped after its signed attestation and before sandbox execution")
            if math_time > assessment_time:
                temporal_reasons.append("mathematical verification receipt was created after its scientific assessment")
            if multiplicity_time >= assessment_time:
                temporal_reasons.append("primary scientific assessment must be created after the complete family correction")

            for chain in (multiplicity_candidate_chains or []):
                candidate_ref=chain.get("candidate",{}) if isinstance(chain,dict) else {}
                hypothesis_id=candidate_ref.get("hypothesis_id","unknown")
                member_assessment=chain.get("scientific_assessment") if isinstance(chain,dict) else None
                member_evidence=chain.get("candidate_evidence") if isinstance(chain,dict) else None
                member_assessment_time=recorded_time(member_assessment)
                member_evidence_time=recorded_time(member_evidence)
                if member_assessment_time is None or member_evidence_time is None:
                    temporal_reasons.append(f"multiplicity hypothesis {hypothesis_id} lacks immutable assessment/evidence timestamps")
                    continue
                if not prereg_time < member_assessment_time <= multiplicity_time:
                    temporal_reasons.append(f"multiplicity hypothesis {hypothesis_id} assessment is not chronologically between preregistration and family correction")
                if not grid_time <= member_evidence_time <= member_assessment_time:
                    temporal_reasons.append(f"multiplicity hypothesis {hypothesis_id} evidence is not chronologically after its grid and before assessment")

            if invention_assessment is not None:
                invention_time=recorded_time(invention_assessment,"assessed_at")
                if invention_time is None or invention_time < run_time:
                    temporal_reasons.append("linked invention assessment timestamp is missing or predates its sandbox run")
            if independent_review is not None:
                review_receipt=independent_review.get("receipt",{})
                review_time=_parse_aware(review_receipt.get("reviewed_at"))
                if review_time is None or review_time < run_time:
                    temporal_reasons.append("signed independent review time must be after the sandbox OOS run")
                for verification_key in ("credential_content_verification","review_evidence_content_verification"):
                    verification=independent_review.get(verification_key)
                    verification_time=recorded_time(verification)
                    if (not isinstance(verification,dict) or verification_time is None
                            or review_time is None or verification_time < review_time):
                        temporal_reasons.append(f"{verification_key} must be verified and timestamped after the signed review receipt")
            if provenance_time < snapshot_time:
                temporal_reasons.append("signed source provenance issue time predates the frozen snapshot")
    gates["temporal_validity"] = _gate(
        "PASS" if not temporal_reasons else "BLOCKED", temporal_reasons,
        {"sandbox_run_id": references.get("sandbox_run_id")},
    )

    economic_reasons: list[str] = []
    if sandbox_run and preregistration:
        program_costs = sandbox_run["payload"]["evidence"].get("program", {}).get("costs_bps", {})
        prereg_costs = preregistration["specification"].get("cost_model", {})
        mapping = {
            "spread": "spread_bps", "commission": "commission_bps",
            "slippage": "slippage_bps", "swap": "swap_bps",
        }
        if any(program_costs.get(k) != prereg_costs.get(v) for k, v in mapping.items()):
            economic_reasons.append("sandbox program costs do not exactly match the frozen preregistered cost model")
        if not scientific_assessment or scientific_assessment.get("gates", {}).get("net_economic_validity") is not True:
            economic_reasons.append("scientific assessment net economic gate is not PASS after registered costs")
    else:
        economic_reasons.append("sandbox run and frozen cost model are required")
    economic_limitations = []
    if not economic_reasons:
        economic_limitations.append(
            "PASS applies to net-return arithmetic under the frozen four-component cost model; actual broker fills and market-impact realization remain outside this research screen."
        )
    gates["economic_validity"] = _gate(
        "PASS" if not economic_reasons else "BLOCKED", economic_reasons,
        {"sandbox_run_id": references.get("sandbox_run_id"),
         "limitations": economic_limitations},
    )

    review_reasons: list[str] = []
    if independent_review is None:
        review_reasons.append("signed independent review is missing")
    else:
        review_receipt = independent_review.get("receipt", {})
        if independent_review.get("status") != "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY":
            review_reasons.append("reviewer signature is not independently trusted")
        if review_receipt.get("subject_type") != "SANDBOX_OOS_RUN" or review_receipt.get("subject_id") != references.get("sandbox_run_id"):
            review_reasons.append("review is not bound to this sandbox OOS run")
        if "FULL_CHAIN" not in review_receipt.get("review_scope", []):
            review_reasons.append("review scope does not include FULL_CHAIN")
        if review_receipt.get("review_outcome") != "PASS":
            review_reasons.append("reviewer outcome is not PASS")
        if review_receipt.get("coi_status") != "DECLARED_NO_KNOWN_CONFLICT":
            review_reasons.append("reviewer did not declare no known conflict")
        if independent_review.get("credential_content_status") != "HASH_MATCHED_TO_SIGNED_CLAIM":
            review_reasons.append("reviewer credential bytes have not been matched to the signed digest")
        if independent_review.get("review_evidence_content_status") != "HASH_MATCHED_TO_SIGNED_CLAIM":
            review_reasons.append("review evidence bytes have not been matched to the signed digest")
        review_reasons.append("COI remains a signed self-declaration; independent external COI verification is not complete")
    gates["independent_review"] = _gate(
        "PASS" if not review_reasons else "BLOCKED", review_reasons,
        {"independent_review_id": references.get("independent_review_id")},
    )

    timestamp_manifest=_build_timestamp_manifest(
        invention=invention,preregistration=preregistration,snapshot=snapshot,
        sandbox_run=sandbox_run,parameter_grid=parameter_grid,
        candidate_evidence=candidate_evidence,invention_assessment=invention_assessment,
        multiplicity_family=multiplicity_family,multiplicity_assessment=multiplicity_assessment,
        scientific_assessment=scientific_assessment,mathematical_receipt=mathematical_receipt,
        provenance_attestation=provenance_attestation,independent_review=independent_review,
        multiplicity_candidate_chains=multiplicity_candidate_chains,
    )
    prereg_spec = preregistration.get("specification",{}) if isinstance(preregistration,dict) else {}
    method_binding = prereg_spec.get("invention_method_binding")
    sandbox_evidence = (
        sandbox_run.get("payload",{}).get("evidence",{})
        if isinstance(sandbox_run,dict) else {}
    )
    method_implementation_binding = {
        "status": "DECLARED_PENDING_INDEPENDENT_REVIEW" if isinstance(method_binding,dict) else "UNBOUND",
        "relation": method_binding.get("relation") if isinstance(method_binding,dict) else None,
        "method_id": prereg_spec.get("method_id"),
        "method_sha256": prereg_spec.get("method_sha256"),
        "program_sha256": sandbox_evidence.get("program_sha256") if isinstance(sandbox_evidence,dict) else None,
        "invention_assessment_id": required_invention_assessment_id,
        "independent_equivalence_verified": False,
    }
    all_five_pass = all(gates[name]["status"] == "PASS" for name in GATE_NAMES)
    overall = (
        "PASS" if all_five_pass
        and gates["independent_review"]["status"] == "PASS"
        and method_implementation_binding["independent_equivalence_verified"] is True
        and not global_reasons else "BLOCKED"
    )
    return {
        "contract_version": CONTRACT_VERSION,
        "references": references,
        "timestamp_manifest": timestamp_manifest,
        "method_implementation_binding": method_implementation_binding,
        "gates": gates,
        "overall_status": overall,
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
        "limitations": [
            "The current sandbox is a restricted experimental DSL and not a general method executor.",
            "Candidate OOS evidence is produced by the server-side walk-forward evaluator; the declared method text and restricted sandbox program are not yet independently proven algorithmically equivalent.",
            "A PASS is an evidence-contract result, not a guarantee of future performance.",
            "An economic gate PASS covers arithmetic under the frozen four-component modelled cost schedule; actual broker fills and market-impact realization remain unverified.",
            "An OOS information gate PASS requires immutable candidate observations and preregistered independent date-cluster minima; it is not a guarantee of future information stability.",
            "Independent reviewer credentials and COI remain signed declarations until their source documents are independently retrieved and verified.",
        ],
        "global_reasons": global_reasons,
    }
