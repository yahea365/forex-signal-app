"""Daily signal-capacity policy and evidence-gated candidate accounting.

Targets express desired research capacity, never a quota to be filled with weak trades.
Only independently validated, calibrated, cost-reconciled evidence can count as qualified.
The module does not emit signals, probabilities, orders, or trading instructions.
"""
from __future__ import annotations

import math
from typing import Any

FAMILY_TARGETS = {
    "SCALP": {"minimum": 15, "maximum": 20, "unit": "per_day"},
    "SWING": {"minimum": 1, "maximum": 3, "unit": "per_day"},
    "MULTI_DAY": {"minimum": 1, "maximum": 1, "unit": "per_day"},
}
TURNING_POINT_POLICY = {
    "family": "FUTURE_TURNING_POINT",
    "mode": "EVENT_DRIVEN_NO_DAILY_QUOTA",
    "buy_location": "CONFIRMED_FLOOR_OR_SUPPORT_ZONE",
    "sell_location": "CONFIRMED_CEILING_OR_RESISTANCE_ZONE",
    "required_confirmation": [
        "independent_forward_oos_validation",
        "five_scientific_gates_pass",
        "calibrated_win_rate_strictly_above_70_percent",
        "positive_net_expectancy_after_all_costs",
        "location_and_reversal_confirmation",
    ],
}
TWO_WEEK_SPRINT = {
    "sprint_days": 14,
    "objective": "INCREASE_VALIDATED_SIGNAL_CAPACITY_WITHOUT_LOWERING_QUALITY",
    "daily_targets": {"SCALP": {"minimum": 15, "maximum": 20}, "SWING": {"minimum": 1, "maximum": 3}, "MULTI_DAY": {"minimum": 1, "maximum": 1}},
    "quality_target": {"calibrated_win_rate_strictly_above": 0.70, "positive_net_expectancy_after_all_costs": True},
    "review_cadence": ["nightly_family_evaluation", "weekly_organization_review", "chief_decision_engineer_review"],
    "shortfall_response": ["expand_candidate_discovery", "audit_data_coverage", "test_new_tools_and_models", "repair_or_retire_weak_tools", "report_unmet_targets_without_filler"],
    "status": "OBJECTIVE_NOT_ACHIEVED_UNTIL_INDEPENDENTLY_MEASURED",
}
SCIENTIFIC_GATES = (
    "mathematical_validity", "statistical_validity", "data_sufficiency",
    "temporal_oos", "net_economic_validity",
)


def daily_signal_targets() -> dict[str, Any]:
    """Return versioned capacity goals without implying current readiness."""
    return {
        "policy_version": "imi-two-week-signal-capacity-v2",
        "two_week_sprint": dict(TWO_WEEK_SPRINT),
        "daily_targets": {key: dict(value) for key, value in FAMILY_TARGETS.items()},
        "turning_point": dict(TURNING_POINT_POLICY),
        "quality_target": {
            "metric": "independently_validated_calibrated_win_rate",
            "operator": ">", "threshold": 0.70,
            "net_expectancy_must_be_positive": True,
        },
        "anti_quota_filling": "NEVER_RELAX_QUALITY_TO_FILL_TARGET",
        "shortfall_policy": "REPORT_SHORTFALL_AND_CONTINUE_DISCOVERY",
        "signal_emission": "DISABLED",
        "production_execution": "DISABLED",
    }


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _qualified(item: dict[str, Any], family: str) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    gates = item.get("scientific_gates") if isinstance(item.get("scientific_gates"), dict) else {}
    for gate in SCIENTIFIC_GATES:
        if gates.get(gate) != "PASS":
            reasons.append("GATE_NOT_PASSED:" + gate)
    if item.get("independent_forward_validation") is not True:
        reasons.append("INDEPENDENT_FORWARD_VALIDATION_MISSING")
    if item.get("calibration_status") != "VALIDATED":
        reasons.append("CALIBRATION_NOT_VALIDATED")
    if item.get("all_in_costs_reconciled") is not True:
        reasons.append("ALL_IN_COST_RECONCILIATION_MISSING")
    win_rate = metrics.get("win_rate")
    if not _is_finite_number(win_rate) or float(win_rate) <= 0.70:
        reasons.append("WIN_RATE_NOT_STRICTLY_ABOVE_70_PERCENT")
    expectancy = metrics.get("mean_net_expectancy_bps")
    if not _is_finite_number(expectancy) or float(expectancy) <= 0:
        reasons.append("NET_EXPECTANCY_NOT_POSITIVE")
    evidence_ref = item.get("independent_oos_evidence_ref")
    if not isinstance(evidence_ref, str) or not evidence_ref.strip():
        reasons.append("INDEPENDENT_OOS_EVIDENCE_REFERENCE_MISSING")
    if family == "FUTURE_TURNING_POINT":
        location, direction = item.get("turning_point_location"), item.get("direction")
        if not item.get("location_confirmation"):
            reasons.append("FLOOR_CEILING_LOCATION_NOT_CONFIRMED")
        if not item.get("reversal_confirmation"):
            reasons.append("REVERSAL_NOT_CONFIRMED")
        if not ((location == "FLOOR" and direction == "BUY")
                or (location == "CEILING" and direction == "SELL")):
            reasons.append("TURNING_POINT_DIRECTION_LOCATION_MISMATCH")
    return not reasons, reasons


def build_daily_signal_capacity_plan(assessments: list[dict[str, Any]]) -> dict[str, Any]:
    """Count only evidence-qualified unique candidates; never create or emit signals.

    Metrics and gate statuses must be sourced from immutable independent registries.
    Caller-supplied values are not proof by themselves.
    """
    if not isinstance(assessments, list):
        raise ValueError("assessments must be a list")
    families = (*FAMILY_TARGETS, "FUTURE_TURNING_POINT")
    counts = {family: 0 for family in families}
    seen: set[str] = set()
    rejected, accepted = [], []
    for index, item in enumerate(assessments):
        if not isinstance(item, dict):
            raise ValueError(f"assessment[{index}] must be an object")
        candidate_id, family = item.get("candidate_id"), item.get("family")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError(f"assessment[{index}].candidate_id is required")
        if candidate_id in seen:
            raise ValueError("candidate_id values must be unique")
        seen.add(candidate_id)
        if family not in families:
            raise ValueError(f"assessment[{index}].family is unknown")
        qualified, reasons = _qualified(item, family)
        if qualified:
            counts[family] += 1
            accepted.append({"candidate_id": candidate_id, "family": family})
        else:
            rejected.append({"candidate_id": candidate_id, "family": family,
                             "status": "NOT_COUNTED_TOWARD_TARGET", "reasons": reasons})
    family_status = {}
    for family, target in FAMILY_TARGETS.items():
        count, minimum, maximum = counts[family], target["minimum"], target["maximum"]
        status = ("BELOW_TARGET_NO_FILLER" if count < minimum else
                  "ABOVE_TARGET_REVIEW_OVERTRADING" if count > maximum else "WITHIN_TARGET")
        family_status[family] = {
            "qualified_count": count, "minimum": minimum, "maximum": maximum,
            "status": status, "shortfall_to_minimum": max(0, minimum-count),
            "excess_over_maximum": max(0, count-maximum),
        }
    return {
        **daily_signal_targets(),
        "counts": counts,
        "daily_family_status": family_status,
        "turning_point": {
            **TURNING_POINT_POLICY,
            "qualified_event_driven_count": counts["FUTURE_TURNING_POINT"],
            "status": "VALIDATED_OPPORTUNITIES_PRESENT" if counts["FUTURE_TURNING_POINT"]
                      else "NO_VALIDATED_TURNING_POINT_NOW",
        },
        "qualified_candidates": accepted,
        "not_counted_candidates": rejected,
        "quality_shortfall_is_not_a_permission_to_lower_threshold": True,
        "signal_emission": "DISABLED",
        "production_execution": "DISABLED",
        "evidence_warning": (
            "This planner trusts no caller-supplied metrics by itself. Integrate it only "
            "with immutable registry records and independently verified gate receipts."
        ),
    }
