"""Evidence-gated, auditable tool selection by family/session/regime.

This selector is research-only. Caller-supplied evidence is never treated as
vendor-authenticated or automatically promoted to live signal execution.
"""
from __future__ import annotations

from typing import Any
import math

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
SESSIONS = ("ASIA", "LONDON", "NEW_YORK", "OVERLAP", "OFF_HOURS", "UNKNOWN")
REGIMES = ("TRENDING", "RANGING", "HIGH_VOLATILITY", "LOW_VOLATILITY", "TRANSITION", "UNKNOWN")
EVENT_CONTEXTS = ("PRE_RELEASE", "RELEASE", "POST_RELEASE", "NO_EVENT", "UNKNOWN")


def _positive_int(item: dict[str, Any], key: str) -> int:
    value = item.get(key, 0)
    if isinstance(value, bool):
        return 0
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return number if number >= 0 else 0


def select_research_tools(
    family: str,
    session: str,
    regime: str,
    performance: list[dict[str, Any]] | None = None,
    min_effective_n: int = 30,
    min_date_clusters: int = 10,
    event_context: str = "UNKNOWN",
    event_type: str = "UNKNOWN",
) -> dict[str, Any]:
    family, session, regime = family.upper(), session.upper(), regime.upper()
    event_context = event_context.upper()
    if not isinstance(event_type, str) or not event_type.strip() or len(event_type) > 64:
        raise ValueError("event_type must be a non-empty identifier of at most 64 characters")
    event_type = event_type.strip().upper()
    if family not in FAMILIES or session not in SESSIONS or regime not in REGIMES or event_context not in EVENT_CONTEXTS:
        raise ValueError("unknown family, session, regime or event context")
    if not isinstance(min_effective_n, int) or min_effective_n < 1:
        raise ValueError("min_effective_n must be a positive integer")
    if not isinstance(min_date_clusters, int) or min_date_clusters < 1:
        raise ValueError("min_date_clusters must be a positive integer")
    if performance is not None and not isinstance(performance, list):
        raise ValueError("performance must be a list of evidence records")

    eligible: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    segment_items = [
        item for item in (performance or [])
        if isinstance(item, dict)
        and (item.get("family", "").upper(), item.get("session", "").upper(),
             item.get("regime", "").upper(), item.get("event_context", "UNKNOWN").upper(),
             item.get("event_type", "UNKNOWN").upper())
             == (family, session, regime, event_context, event_type)
    ]
    tool_counts: dict[str, int] = {}
    for item in segment_items:
        name = item.get("tool")
        if isinstance(name, str) and name.strip():
            tool_counts[name.strip()] = tool_counts.get(name.strip(), 0) + 1
    seen: set[str] = set()
    for item in performance or []:
        if not isinstance(item, dict):
            rejected.append({"tool": None, "reasons": ["malformed_evidence_record"]})
            continue
        key = (item.get("family", "").upper(), item.get("session", "").upper(),
               item.get("regime", "").upper(), item.get("event_context", "UNKNOWN").upper(),
               item.get("event_type", "UNKNOWN").upper())
        if key != (family, session, regime, event_context, event_type):
            continue
        tool = item.get("tool")
        reasons: list[str] = []
        if not isinstance(tool, str) or not tool.strip():
            reasons.append("missing_tool_identifier")
        elif tool_counts.get(tool.strip(), 0) > 1:
            reasons.append("duplicate_tool_evidence_record")
        else:
            seen.add(tool.strip())
        n = _positive_int(item, "effective_oos_n")
        clusters = _positive_int(item, "independent_date_clusters")
        if n < min_effective_n:
            reasons.append("insufficient_effective_oos_sample")
        if clusters < min_date_clusters:
            reasons.append("insufficient_independent_date_clusters")
        try:
            lcb = float(item.get("net_expectancy_lcb_bps"))
        except (TypeError, ValueError, OverflowError):
            lcb = float("nan")
        if not math.isfinite(lcb) or lcb <= 0:
            reasons.append("non_positive_or_missing_lower_confidence_bound")
        for field, reason in (
            ("all_costs_included", "all_transaction_costs_not_verified"),
            ("temporal_holdout_passed", "untouched_temporal_holdout_not_passed"),
            ("multiple_testing_adjusted", "multiple_testing_not_controlled"),
            ("independent_review_passed", "independent_review_not_passed"),
            ("provenance_verified", "data_provenance_not_verified"),
        ):
            if item.get(field) is not True:
                reasons.append(reason)
        if item.get("operationally_approved") is True:
            reasons.append("operational_promotion_is_not_supported_by_research_selector")
        if reasons:
            rejected.append({"tool": tool, "reasons": reasons})
        else:
            eligible.append({**item, "tool": tool.strip(), "_score": lcb, "_n": n})

    eligible.sort(key=lambda x: (x["_score"], x["_n"], x["tool"]), reverse=True)
    public_eligible = [{k: v for k, v in x.items() if not k.startswith("_")} for x in eligible]
    return {
        "family": family, "session": session, "regime": regime,
        "event_context": event_context, "event_type": event_type,
        "selected_tool": eligible[0]["tool"] if eligible else "BASELINE_ONLY",
        "eligible_tools": [x["tool"] for x in eligible],
        "rejected_tools": rejected,
        "selection_status": "EVIDENCE_BACKED_RESEARCH_SELECTION" if eligible else "NO_TOOL_HAS_SUFFICIENT_SEGMENTED_EVIDENCE",
        "min_effective_oos_n": min_effective_n,
        "min_independent_date_clusters": min_date_clusters,
        "operational_promotion": "FORBIDDEN",
        "segmentation_rule": "No borrowing of performance across families, sessions, regimes, event windows or economic indicator types.",
        "evidence_boundary": "Inputs are caller-supplied; independent authenticity is not established by this selector.",
    }
