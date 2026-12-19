"""Top-level orchestration: specialists -> four family engines -> central arbiter -> self-audit."""
from __future__ import annotations
from typing import Any, Callable

from app.research.research_supervisor import (
    supervise_family_decisions, audit_closed_outcomes, propose_adaptation,
)


def run_supervised_research(snapshots: dict[str, list[dict]], *,
                            max_candidates: int = 12,
                            specialist_inputs: dict[str, dict] | None = None,
                            closed_oos_outcomes: list[dict] | None = None,
                            brain_runner: Callable[..., dict] | None = None) -> dict:
    """Run the existing central brain and add a final audit envelope.

    The default brain runner is imported lazily. Injectable runner enables isolated
    orchestration tests. This is still shadow research and cannot deliver/executetrades.
    """
    if brain_runner is None:
        from app.research.central_brain import run_central_brain
        brain_runner = run_central_brain
    result = brain_runner(snapshots, max_candidates=max_candidates,
                          specialist_inputs=specialist_inputs)
    if not isinstance(result, dict):
        raise ValueError("central brain must return an object")
    arbiter = result.get("final_decision_engine")
    if not isinstance(arbiter, dict) or not isinstance(arbiter.get("decisions"), list):
        raise ValueError("central brain final arbiter output missing")
    latest = []
    for symbol, candles in snapshots.items():
        if not isinstance(candles, list) or not candles:
            raise ValueError(f"{symbol} snapshot candles missing")
        latest.append(candles[-1].get("timestamp"))
    # Each source snapshot remains its own provenance; top-level as-of is the
    # earliest latest-candle timestamp so no later pair can leak into the review.
    timestamps = [str(x) for x in latest if x is not None]
    if len(timestamps) != len(snapshots):
        raise ValueError("every symbol must provide latest candle timestamp")
    as_of = min(timestamps)
    supervisor = supervise_family_decisions(
        arbiter["decisions"], result.get("specialist_reports", []),
        snapshot_id="MULTI_SNAPSHOT_RESEARCH_RUN",
        as_of_timestamp=as_of,
    )
    outcomes = closed_oos_outcomes or []
    audit = audit_closed_outcomes(outcomes)
    adaptation = propose_adaptation(audit)
    result["central_supervisor"] = supervisor
    result["self_audit"] = audit
    result["adaptive_research"] = adaptation
    result["research_run_status"] = "SHADOW_ONLY"
    result["signal_delivery"] = "DISABLED"
    result["trade_execution"] = "DISABLED"
    result["automatic_strategy_switch"] = "DISABLED"
    return result
