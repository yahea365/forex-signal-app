"""Need-driven, bounded adapter from diagnostics to declarative tool hypotheses.

It reuses the existing allow-listed tool DSL composer. It never writes executable
code, evaluates trades, changes live policies, or promotes a candidate.
"""
from __future__ import annotations

from app.research.tool_invention import FEATURES, invent_tool_candidates

ELIGIBLE_NEED_TYPES = {
    "MISSED_OPPORTUNITY", "NEGATIVE_NET_ECONOMICS", "CALIBRATION_WEAKNESS",
    "FALSE_BREAKOUTS", "REVERSAL_DETECTION_GAP", "DRAWDOWN_CONTROL",
    "EVALUATOR_REVISION", "OVER_FILTERING_COVERAGE_LOSS",
    "DIRECTIONAL_FORECAST_ERROR",
}


def invent_from_need_report(
    need_report: dict,
    available_features: list[str],
    max_candidates_per_need: int = 4,
    blocked_tool_ids: set[str] | None = None,
) -> dict:
    if not isinstance(need_report, dict) or need_report.get("mode") != "DETERMINISTIC_RESEARCH_NEED_DETECTION":
        raise ValueError("a valid deterministic research need report is required")
    needs = need_report.get("needs")
    if not isinstance(needs, list) or len(needs) > 500:
        raise ValueError("need report must contain a bounded needs list")
    if not isinstance(available_features, list):
        raise ValueError("available_features must be a list")
    normalized_features = {str(item).upper() for item in available_features}
    unknown = normalized_features - FEATURES
    if unknown:
        raise ValueError("unsupported available features: " + ", ".join(sorted(unknown)))
    if isinstance(max_candidates_per_need, bool) or not isinstance(max_candidates_per_need, int) or not 1 <= max_candidates_per_need <= 8:
        raise ValueError("max_candidates_per_need must be between 1 and 8")
    if blocked_tool_ids is None:
        blocked_tool_ids = set()
    if not isinstance(blocked_tool_ids, set) or any(not isinstance(item, str) for item in blocked_tool_ids):
        raise ValueError("blocked_tool_ids must be a set of tool ID strings")

    proposals = []
    skipped = []
    seen = set()
    for need in needs:
        if not isinstance(need, dict):
            raise ValueError("each need must be an object")
        need_type = str(need.get("need_type") or "")
        need_status = str(need.get("status") or "")
        if need_type not in ELIGIBLE_NEED_TYPES or need_status != "RESEARCH_NEEDED":
            skipped.append({"need_id": need.get("need_id"), "reason": "NEED_NOT_ELIGIBLE_FOR_INVENTION"})
            continue
        context = need.get("context")
        if not isinstance(context, dict):
            raise ValueError("eligible need requires a context object")
        family = str(context.get("family") or "").upper()
        session = str(context.get("session") or "").upper()
        regime = str(context.get("market_regime") or "UNKNOWN").upper()
        required = need.get("required_features", [])
        if not isinstance(required, list):
            raise ValueError("need required_features must be a list")
        required_features = {str(item).upper() for item in required}
        if required_features - FEATURES:
            raise ValueError("need contains unsupported required features")
        missing = sorted(required_features - normalized_features)
        if missing:
            skipped.append({"need_id": need.get("need_id"),
                            "reason": "BLOCKED_REQUIRED_FEATURES_UNAVAILABLE",
                            "missing_features": missing})
            continue
        candidates = invent_tool_candidates(
            family=family,
            session=session,
            regime=regime,
            available_features=sorted(normalized_features),
            max_candidates=max_candidates_per_need,
        )
        relevant = [candidate for candidate in candidates
                    if required_features.intersection(candidate["required_features"])
                    and candidate["tool_id"] != str(need.get("parent_tool_id") or "")
                    and candidate["tool_id"] not in blocked_tool_ids]
        if not relevant:
            skipped.append({"need_id": need.get("need_id"),
                            "reason": "NO_COMPATIBLE_ALLOWLISTED_TEMPLATE"})
            continue
        for candidate in relevant:
            identity = (need.get("need_id"), candidate["tool_id"])
            if identity in seen:
                continue
            seen.add(identity)
            proposals.append({
                **candidate,
                "need_id": need.get("need_id"),
                "need_type": need_type,
                "revision_of": need.get("parent_tool_id"),
                "parent_tool_id": need.get("parent_tool_id"),
                "evaluator_feedback_id": need.get("evaluator_feedback_id"),
                "version_lineage": {
                    "version": 2 if need.get("parent_tool_id") else 1,
                    "parent_tool_id": need.get("parent_tool_id"),
                    "source_need_id": need.get("need_id"),
                    "source_evaluator_feedback_id": need.get("evaluator_feedback_id"),
                    "content_identity": candidate["tool_id"],
                },
                "preregistration_required": True,
                "independent_evaluation_required": True,
                "operational_eligibility": "NOT_ELIGIBLE",
                "execution": "DISABLED",
            })

    proposals.sort(key=lambda item: (item["need_id"] or "", item["tool_id"]))
    return {
        "mode": "NEED_DRIVEN_BOUNDED_TOOL_INVENTION",
        "proposals": proposals,
        "proposal_count": len(proposals),
        "skipped_needs": skipped,
        "skipped_count": len(skipped),
        "policy": {
            "composer": "EXISTING_ALLOWLISTED_IMI_TOOL_DSL",
            "arbitrary_code_generation": False,
            "automatic_evaluation": False,
            "automatic_revision": False,
            "automatic_promotion": False,
            "tool_selection": "DISABLED",
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        },
        "limitations": [
            "Generated items are falsifiable hypotheses, not validated tools or forecasts.",
            "Only existing allow-listed templates and features are used.",
            "Missing required data blocks invention; requirements are never silently weakened.",
            "A candidate requires fresh preregistration and untouched chronological OOS evaluation.",
        ],
    }
