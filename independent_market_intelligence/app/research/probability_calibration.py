"""Strict out-of-sample probability calibration diagnostics.

This module evaluates probability forecasts against subsequently observed binary
net-profitability outcomes. It does not fit a calibrator, tune thresholds, approve
models, or authorize signals. Calibration and profitability are distinct properties.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime
from typing import Any


MIN_CALIBRATION_OBSERVATIONS = 200
MIN_CLASS_OBSERVATIONS = 10
MIN_INDEPENDENT_DATE_CLUSTERS = 20
DEFAULT_BINS = 10
_EPSILON = 1e-12


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed


def _finite_probability(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("predicted_probability must be a finite number in [0, 1]")
    probability = float(value)
    if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
        raise ValueError("predicted_probability must be a finite number in [0, 1]")
    return probability


def evaluate_probability_calibration(
    observations: list[dict[str, Any]],
    *,
    model_id: str,
    model_version: str,
    bins: int = DEFAULT_BINS,
) -> dict[str, Any]:
    """Evaluate frozen OOS probability forecasts against later net outcomes.

    Each row must represent a single preregistered candidate. The binary label is
    1 only when realized return after spread, commission, slippage and swap is
    strictly positive. Rows must be chronologically ordered by prediction time.
    """
    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("model_id is required")
    if not isinstance(model_version, str) or not model_version.strip():
        raise ValueError("model_version is required")
    if isinstance(bins, bool) or not isinstance(bins, int) or not 2 <= bins <= 20:
        raise ValueError("bins must be an integer from 2 through 20")
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    if not observations:
        raise ValueError("at least one OOS observation is required")

    normalized = []
    seen_ids: set[str] = set()
    previous_prediction_time: datetime | None = None
    clusters: set[str] = set()
    for index, row in enumerate(observations):
        if not isinstance(row, dict):
            raise ValueError(f"observation {index} must be an object")
        candidate_id = row.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("each observation requires a candidate_id")
        if candidate_id in seen_ids:
            raise ValueError("candidate_id values must be unique")
        seen_ids.add(candidate_id)
        probability = _finite_probability(row.get("predicted_probability"))
        label = row.get("net_profitable")
        if isinstance(label, bool):
            outcome = int(label)
        elif isinstance(label, int) and label in (0, 1):
            outcome = label
        else:
            raise ValueError("net_profitable must be boolean or integer 0/1")
        predicted_at = _timestamp(row.get("prediction_generated_at"),
                                  f"observation[{index}].prediction_generated_at")
        observed_at = _timestamp(row.get("outcome_observed_at"),
                                  f"observation[{index}].outcome_observed_at")
        if observed_at <= predicted_at:
            raise ValueError("outcome must be observed strictly after prediction generation")
        if previous_prediction_time is not None and predicted_at < previous_prediction_time:
            raise ValueError("observations must be ordered by prediction timestamp")
        previous_prediction_time = predicted_at
        cluster = row.get("date_cluster")
        if not isinstance(cluster, str) or not cluster.strip():
            raise ValueError("each observation requires an independent date_cluster")
        clusters.add(cluster.strip())
        normalized.append((probability, outcome, cluster.strip()))

    n = len(normalized)
    positives = sum(label for _, label, _ in normalized)
    negatives = n - positives
    prevalence = positives / n
    brier = sum((probability - label) ** 2 for probability, label, _ in normalized) / n
    baseline_brier = prevalence * (1.0 - prevalence)
    brier_skill = (1.0 - brier / baseline_brier) if baseline_brier > 0 else None
    log_loss = -sum(
        label * math.log(max(_EPSILON, probability))
        + (1 - label) * math.log(max(_EPSILON, 1.0 - probability))
        for probability, label, _ in normalized
    ) / n

    grouped: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for probability, label, _ in normalized:
        index = min(bins - 1, int(probability * bins))
        grouped[index].append((probability, label))

    reliability = []
    weighted_abs_error = 0.0
    maximum_abs_error = 0.0
    for bin_index in range(bins):
        values = grouped.get(bin_index, [])
        if not values:
            reliability.append({
                "bin": bin_index, "lower_bound": bin_index / bins,
                "upper_bound": (bin_index + 1) / bins,
                "count": 0, "mean_predicted_probability": None,
                "observed_net_win_rate": None, "calibration_error": None,
            })
            continue
        mean_probability = sum(item[0] for item in values) / len(values)
        observed_rate = sum(item[1] for item in values) / len(values)
        error = abs(mean_probability - observed_rate)
        weighted_abs_error += len(values) / n * error
        maximum_abs_error = max(maximum_abs_error, error)
        reliability.append({
            "bin": bin_index,
            "lower_bound": bin_index / bins,
            "upper_bound": (bin_index + 1) / bins,
            "count": len(values),
            "mean_predicted_probability": mean_probability,
            "observed_net_win_rate": observed_rate,
            "calibration_error": error,
        })

    enough_data = (
        n >= MIN_CALIBRATION_OBSERVATIONS
        and positives >= MIN_CLASS_OBSERVATIONS
        and negatives >= MIN_CLASS_OBSERVATIONS
        and len(clusters) >= MIN_INDEPENDENT_DATE_CLUSTERS
    )
    return {
        "calibration_audit_id": "IMI-PROBABILITY-CALIBRATION-AUDIT-001",
        "model_id": model_id,
        "model_version": model_version,
        "evaluation_design": "FROZEN_OUT_OF_SAMPLE_FORECASTS_ONLY",
        "label_definition": "NET_RETURN_AFTER_SPREAD_COMMISSION_SLIPPAGE_AND_SWAP_STRICTLY_GREATER_THAN_ZERO",
        "observations": n,
        "positive_net_outcomes": positives,
        "negative_or_zero_net_outcomes": negatives,
        "independent_date_clusters": len(clusters),
        "observed_net_win_rate": prevalence,
        "brier_score": brier,
        "brier_skill_vs_constant_prevalence_baseline": brier_skill,
        "log_loss": log_loss,
        "expected_calibration_error": weighted_abs_error,
        "maximum_calibration_error": maximum_abs_error,
        "reliability_bins": reliability,
        "evidence_status": (
            "DESCRIPTIVE_OOS_CALIBRATION_EVIDENCE_REQUIRES_INDEPENDENT_REPLICATION"
            if enough_data else "INSUFFICIENT_SAMPLE_FOR_CALIBRATION_ASSESSMENT"
        ),
        "calibration_status": "NOT_CERTIFIED",
        "model_promotion": "FORBIDDEN",
        "signal_authorization": "DISABLED",
        "limitations": [
            "This function evaluates forecasts; it does not fit or repair a calibrator.",
            "A good calibration score does not establish positive net expectancy.",
            "Results are descriptive and require untouched replication and drift monitoring.",
            "Overlapping positions or dependent outcomes can reduce effective sample size.",
            "Calibration bins are diagnostics and must not be used as post-hoc strategy thresholds.",
        ],
    }
