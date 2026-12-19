"""Evidence-gated tool selection, segmented by family, session and regime."""
from __future__ import annotations

from typing import Any
import math

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
SESSIONS = ("ASIA", "LONDON", "NEW_YORK", "OVERLAP", "OFF_HOURS", "UNKNOWN")
REGIMES = ("TRENDING", "RANGING", "HIGH_VOLATILITY", "LOW_VOLATILITY", "TRANSITION", "UNKNOWN")


def select_research_tools(
    family: str,
    session: str,
    regime: str,
    performance: list[dict[str, Any]] | None = None,
    min_effective_n: int = 30,
    min_date_clusters: int = 10,
) -> dict[str, Any]:
    family, session, regime = family.upper(), session.upper(), regime.upper()
    if family not in FAMILIES or session not in SESSIONS or regime not in REGIMES:
        raise ValueError("unknown family, session or regime")
    eligible = []
    rejected = []
    for item in performance or []:
        if (item.get("family", "").upper(), item.get("session", "").upper(),
            item.get("regime", "").upper()) != (family, session, regime):
            continue
        reasons = []
        n = int(item.get("effective_oos_n", 0) or 0)
        clusters = int(item.get("independent_date_clusters", 0) or 0)
        if n < min_effective_n:
            reasons.append("insufficient_effective_oos_sample")
        if clusters < min_date_clusters:
            reasons.append("insufficient_independent_date_clusters")
        try:
            lcb = float(item.get("net_expectancy_lcb_bps"))
        except (TypeError, ValueError):
            lcb = float("nan")
        if not math.isfinite(lcb) or lcb <= 0:
            reasons.append("non_positive_or_missing_lower_confidence_bound")
        if not item.get("tool"):
            reasons.append("missing_tool_identifier")
        if item.get("all_costs_included") is not True:
            reasons.append("all_transaction_costs_not_verified")
        if item.get("temporal_holdout_passed") is not True:
            reasons.append("untouched_temporal_holdout_not_passed")
        if item.get("multiple_testing_adjusted") is not True:
            reasons.append("multiple_testing_not_controlled")
        if reasons:
            rejected.append({"tool": item.get("tool"), "reasons": reasons})
        else:
            eligible.append(item)
    eligible.sort(key=lambda x: (
        float(x["net_expectancy_lcb_bps"]),
        int(x["effective_oos_n"]),
    ), reverse=True)
    return {
        "family": family, "session": session, "regime": regime,
        "selected_tool": eligible[0]["tool"] if eligible else "BASELINE_ONLY",
        "eligible_tools": [x["tool"] for x in eligible],
        "rejected_tools": rejected,
        "selection_status": "EVIDENCE_BACKED_RESEARCH_SELECTION" if eligible else "NO_TOOL_HAS_SUFFICIENT_SEGMENTED_EVIDENCE",
        "min_effective_oos_n": min_effective_n,
        "min_independent_date_clusters": min_date_clusters,
        "operational_promotion": "FORBIDDEN",
        "segmentation_rule": "No borrowing of performance across families, sessions or regimes.",
    }
