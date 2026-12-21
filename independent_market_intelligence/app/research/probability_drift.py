"""Pre-registered, descriptive probability-drift diagnostics.

This module compares two non-overlapping temporal OOS windows for the same frozen
model version. It never recalibrates, promotes, disables or authorizes a model.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from app.research.probability_calibration import (
    MIN_CALIBRATION_OBSERVATIONS,
    MIN_INDEPENDENT_DATE_CLUSTERS,
    evaluate_probability_calibration,
)


class DriftAssessmentError(ValueError):
    """Invalid or ineligible drift assessment request."""


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise DriftAssessmentError(f"{field} must be a timezone-aware ISO-8601 timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DriftAssessmentError(f"{field} must be a timezone-aware ISO-8601 timestamp") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise DriftAssessmentError(f"{field} must include a timezone")
    return result


def _psi(reference: list[dict[str, Any]], current: list[dict[str, Any]], bins: int) -> float:
    ref_counts = [0] * bins
    cur_counts = [0] * bins
    for row in reference:
        index = min(bins - 1, int(float(row["predicted_probability"]) * bins))
        ref_counts[index] += 1
    for row in current:
        index = min(bins - 1, int(float(row["predicted_probability"]) * bins))
        cur_counts[index] += 1
    ref_n, cur_n = len(reference), len(current)
    epsilon = 1e-6
    value = 0.0
    for ref_count, cur_count in zip(ref_counts, cur_counts):
        ref_share = (ref_count + epsilon) / (ref_n + epsilon * bins)
        cur_share = (cur_count + epsilon) / (cur_n + epsilon * bins)
        value += (cur_share - ref_share) * math.log(cur_share / ref_share)
    return value


def assess_probability_drift(
    *,
    baseline_observations: list[dict[str, Any]],
    current_observations: list[dict[str, Any]],
    model_id: str,
    model_version: str,
    preregistration_id: str,
    bins: int = 10,
    psi_review_threshold: float = 0.20,
    brier_degradation_review_threshold: float = 0.05,
    win_rate_shift_review_threshold: float = 0.10,
) -> dict[str, Any]:
    """Compare disjoint baseline/current OOS windows; return diagnostics, never a verdict."""
    for value, name in ((model_id, "model_id"), (model_version, "model_version"),
                        (preregistration_id, "preregistration_id")):
        if not isinstance(value, str) or not value.strip():
            raise DriftAssessmentError(f"{name} is required")
    if isinstance(bins, bool) or not isinstance(bins, int) or not 2 <= bins <= 20:
        raise DriftAssessmentError("bins must be an integer from 2 through 20")
    thresholds = {
        "psi_review_threshold": psi_review_threshold,
        "brier_degradation_review_threshold": brier_degradation_review_threshold,
        "win_rate_shift_review_threshold": win_rate_shift_review_threshold,
    }
    for name, value in thresholds.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise DriftAssessmentError(f"{name} must be a finite positive number")
    if not isinstance(baseline_observations, list) or not isinstance(current_observations, list):
        raise DriftAssessmentError("baseline_observations and current_observations must be lists")
    def collect_ids(rows: list[dict[str, Any]], window_name: str) -> set[str]:
        ids: set[str] = set()
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise DriftAssessmentError(f"{window_name} observation {index} must be an object")
            candidate_id = row.get("candidate_id")
            if not isinstance(candidate_id, str) or not candidate_id.strip():
                raise DriftAssessmentError(f"{window_name} observation {index} requires a non-empty candidate_id")
            if candidate_id in ids:
                raise DriftAssessmentError(f"{window_name} observations must have unique candidate_id values")
            ids.add(candidate_id)
        return ids

    baseline_ids = collect_ids(baseline_observations, "baseline")
    current_ids = collect_ids(current_observations, "current")
    if baseline_ids & current_ids:
        raise DriftAssessmentError("baseline and current windows must not reuse candidate_id values")

    try:
        baseline = evaluate_probability_calibration(
            baseline_observations, model_id=model_id, model_version=model_version, bins=bins
        )
        current = evaluate_probability_calibration(
            current_observations, model_id=model_id, model_version=model_version, bins=bins
        )
    except (TypeError, ValueError) as exc:
        raise DriftAssessmentError(str(exc)) from exc

    if (baseline["evidence_status"] != "DESCRIPTIVE_OOS_CALIBRATION_EVIDENCE_REQUIRES_INDEPENDENT_REPLICATION"
            or current["evidence_status"] != "DESCRIPTIVE_OOS_CALIBRATION_EVIDENCE_REQUIRES_INDEPENDENT_REPLICATION"):
        raise DriftAssessmentError(
            f"both windows require at least {MIN_CALIBRATION_OBSERVATIONS} observations, "
            f"both outcome classes, and {MIN_INDEPENDENT_DATE_CLUSTERS} date clusters"
        )

    baseline_end = max(_time(row["outcome_observed_at"], "baseline outcome_observed_at")
                       for row in baseline_observations)
    current_start = min(_time(row["prediction_generated_at"], "current prediction_generated_at")
                        for row in current_observations)
    if current_start <= baseline_end:
        raise DriftAssessmentError("current window must start strictly after every baseline outcome is observed")

    psi = _psi(baseline_observations, current_observations, bins)
    brier_delta = current["brier_score"] - baseline["brier_score"]
    win_rate_delta = current["observed_net_win_rate"] - baseline["observed_net_win_rate"]
    indicators = {
        "predicted_probability_distribution_shift": psi > psi_review_threshold,
        "brier_degradation": brier_delta > brier_degradation_review_threshold,
        "observed_net_win_rate_shift": abs(win_rate_delta) > win_rate_shift_review_threshold,
    }
    flags = [key for key, active in indicators.items() if active]
    return {
        "drift_audit_id": "IMI-PROBABILITY-DRIFT-AUDIT-001",
        "model_id": model_id,
        "model_version": model_version,
        "preregistration_id": preregistration_id,
        "baseline_window": {
            "observations": baseline["observations"],
            "independent_date_clusters": baseline["independent_date_clusters"],
            "observed_net_win_rate": baseline["observed_net_win_rate"],
            "brier_score": baseline["brier_score"],
            "log_loss": baseline["log_loss"],
            "expected_calibration_error": baseline["expected_calibration_error"],
        },
        "current_window": {
            "observations": current["observations"],
            "independent_date_clusters": current["independent_date_clusters"],
            "observed_net_win_rate": current["observed_net_win_rate"],
            "brier_score": current["brier_score"],
            "log_loss": current["log_loss"],
            "expected_calibration_error": current["expected_calibration_error"],
        },
        "deltas": {
            "probability_distribution_psi": psi,
            "brier_score_current_minus_baseline": brier_delta,
            "observed_net_win_rate_current_minus_baseline": win_rate_delta,
            "expected_calibration_error_current_minus_baseline": (
                current["expected_calibration_error"] - baseline["expected_calibration_error"]
            ),
        },
        "review_thresholds": thresholds,
        "review_indicators": indicators,
        "review_flags": flags,
        "status": "DRIFT_REVIEW_REQUIRED" if flags else "NO_CONFIGURED_REVIEW_THRESHOLD_EXCEEDED",
        "threshold_semantics": "SCREENING_HEURISTICS_ONLY_NOT_STATISTICAL_PROOF",
        "calibration_status": "NOT_CERTIFIED",
        "independent_replication": "REQUIRED",
        "model_promotion": "FORBIDDEN",
        "signal_authorization": "DISABLED",
        "trading": "DISABLED",
        "limitations": [
            "Both windows must be untouched, sequential, non-overlapping OOS samples for the same frozen model version.",
            "PSI and configured review thresholds are screening diagnostics, not calibrated hypothesis tests.",
            "No automatic recalibration, retraining, model rollback, promotion, signal or trading action is performed.",
            "Outcome dependence and overlapping positions can reduce effective sample size despite date-cluster counts.",
            "External source provenance and dataset licensing must be independently verified before interpreting results.",
        ],
    }
