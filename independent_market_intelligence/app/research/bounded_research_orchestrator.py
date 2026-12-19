"""Bounded event-triggered orchestration of detector and hypothesis inventor."""
from __future__ import annotations

from hashlib import sha256
import json

from app.research.research_need_detector import detect_research_needs
from app.research.need_driven_inventor import invent_from_need_report


def run_bounded_research_cycle(
    observations: list[dict],
    diagnostics: list[dict] | None,
    available_features: list[str],
    min_sample: int = 100,
    max_needs: int = 20,
    max_candidates_per_need: int = 2,
    blocked_tool_ids: set[str] | None = None,
) -> dict:
    """Run one finite cycle; never schedules itself or evaluates/promotes candidates."""
    if isinstance(max_needs, bool) or not isinstance(max_needs, int) or not 1 <= max_needs <= 20:
        raise ValueError("max_needs must be between 1 and 20 per cycle")
    if isinstance(max_candidates_per_need, bool) or not isinstance(max_candidates_per_need, int) or not 1 <= max_candidates_per_need <= 2:
        raise ValueError("max_candidates_per_need must be between 1 and 2 per cycle")
    report = detect_research_needs(
        observations=observations,
        diagnostics=diagnostics,
        min_sample=min_sample,
        max_needs=max_needs,
    )
    invention = invent_from_need_report(
        need_report=report,
        available_features=available_features,
        max_candidates_per_need=max_candidates_per_need,
        blocked_tool_ids=blocked_tool_ids,
    )
    evidence_canonical = json.dumps({
        "needs": report["needs"],
        "observation_count": len(observations),
        "diagnostic_count": len(diagnostics or []),
        "proposal_ids": sorted(item["tool_id"] for item in invention["proposals"]),
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    cycle_id = "CYCLE-" + sha256(evidence_canonical.encode("utf-8")).hexdigest()[:20].upper()
    return {
        "cycle_id": cycle_id,
        "mode": "BOUNDED_EVENT_TRIGGERED_RESEARCH_CYCLE",
        "need_report": report,
        "invention": invention,
        "budgets": {
            "max_needs": max_needs,
            "max_candidates_per_need": max_candidates_per_need,
            "max_total_proposals": max_needs * max_candidates_per_need,
            "actual_needs": report["need_count"],
            "actual_proposals": invention["proposal_count"],
        },
        "independent_evaluator": "REQUIRED_NOT_AUTOMATICALLY_SIMULATED",
        "evaluation": "NOT_RUN",
        "automatic_revision": "ONLY_AFTER_PERSISTED_REVISE_FEEDBACK",
        "automatic_tool_selection": "DISABLED",
        "automatic_promotion": "DISABLED",
        "signal_delivery": "DISABLED",
        "trade_execution": "DISABLED",
        "limitations": [
            "This is a finite invocation, not an unbounded background loop.",
            "Caller-supplied diagnostic metrics and available-feature claims are not independently authenticated here.",
            "Candidates remain hypothesis-only and require fresh preregistration and untouched OOS evidence.",
        ],
    }
