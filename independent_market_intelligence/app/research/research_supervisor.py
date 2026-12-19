"""Research supervisor: central final arbiter plus autonomous, evidence-gated self-audit.

Four families stay logically independent. Specialists provide evidence/context, while
the central arbiter owns the final research disposition. Adaptive changes are proposals
until preregistered OOS validation and human approval; no live trading is enabled.
"""
from __future__ import annotations

from collections import defaultdict
from math import isfinite
from statistics import mean
from typing import Any

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
AUDIT_DIMENSIONS = ("family", "symbol", "session", "regime", "tool_id")


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        raise ValueError(f"{label} must be finite numeric")
    return float(value)


def audit_closed_outcomes(rows: list[dict[str, Any]], min_n: int = 30) -> dict:
    """Descriptive closed-trade audit; net outcome must already include all costs."""
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    if isinstance(min_n, bool) or not isinstance(min_n, int) or min_n < 1:
        raise ValueError("min_n must be positive integer")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    ignored = 0
    seen = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {i} must be object")
        if row.get("status") != "CLOSED" or row.get("is_oos") is not True:
            ignored += 1
            continue
        if not row.get("snapshot_id") or not row.get("preregistration_id") or not row.get("outcome_id"):
            ignored += 1
            continue
        identity = (row["outcome_id"], row["snapshot_id"], row["preregistration_id"])
        if identity in seen:
            ignored += 1
            continue
        seen.add(identity)
        net = _number(row.get("net_return_bps"), "net_return_bps")
        context = []
        for field in AUDIT_DIMENSIONS:
            value = str(row.get(field) or "").strip().upper()
            if not value:
                raise ValueError(f"row {i} requires {field}")
            context.append(value)
        groups[tuple(context)].append({"net": net, "win": net > 0, "loss": net < 0})
    reports = []
    for context, outcomes in sorted(groups.items()):
        n = len(outcomes)
        wins = sum(x["win"] for x in outcomes)
        losses = sum(x["loss"] for x in outcomes)
        flats = n - wins - losses
        gross_wins = sum(x["net"] for x in outcomes if x["win"])
        gross_losses = -sum(x["net"] for x in outcomes if x["loss"])
        net_mean = mean(x["net"] for x in outcomes)
        expectancy = (gross_wins - gross_losses) / n
        reports.append({
            "context": dict(zip(AUDIT_DIMENSIONS, context)),
            "n": n, "wins": wins, "losses": losses, "flat": flats,
            "win_rate": wins / n,
            "mean_net_bps": net_mean,
            "profit_factor": gross_wins / gross_losses if gross_losses else (None if gross_wins == 0 else "UNDEFINED_NO_LOSSES"),
            "expectancy_bps": expectancy,
            "status": "DESCRIPTIVE_ONLY" if n >= min_n else "INSUFFICIENT_SAMPLE",
            "selection_bias_warning": "Group comparisons are descriptive; require preregistered OOS and untouched holdout.",
        })
    return {"reports": reports, "ignored_rows": ignored,
            "cost_policy": "net_return_bps must include spread, commission, slippage and swap",
            "claims": "No group is declared superior from descriptive statistics alone."}


def propose_adaptation(audit: dict, min_n: int = 100, min_improvement_bps: float = 1.0) -> dict:
    """Suggest research actions only; never switches the active model/tool."""
    _number(min_improvement_bps, "min_improvement_bps")
    reports = audit.get("reports", []) if isinstance(audit, dict) else []
    proposals = []
    for report in reports:
        if report.get("n", 0) < min_n or report.get("status") != "DESCRIPTIVE_ONLY":
            proposals.append({"context": report.get("context"), "action": "COLLECT_MORE_OOS",
                             "reason": "Insufficient evidence for tool/model adaptation."})
            continue
        if report.get("mean_net_bps", 0) <= 0 or report.get("expectancy_bps", 0) <= 0:
            action = "OPEN_RESEARCH_REDESIGN"
            reason = "Negative/non-positive net expectancy; investigate regime, costs, leakage and calibration."
        else:
            action = "PREREGISTER_CHALLENGER"
            reason = "Positive descriptive outcomes warrant a controlled challenger comparison, not automatic promotion."
        proposals.append({"context": report.get("context"), "action": action, "reason": reason,
                          "operational_switch_authorized": False,
                          "minimum_challenger_improvement_bps": min_improvement_bps,
                          "required_gates": ["preregistration", "purged_walk_forward_OOS",
                                            "multiple_testing_correction", "net_costs",
                                            "untouched_holdout", "human_review"]})
    return {"mode": "ADAPTIVE_RESEARCH_ONLY", "proposals": proposals,
            "automatic_tool_switch": False, "automatic_model_invention_promotion": False,
            "signal_quality_floor_change": False, "live_trading": False}


def supervise_family_decisions(decisions: list[dict], specialists: list[dict],
                               snapshot_id: str, as_of_timestamp: str) -> dict:
    """Audit the final arbiter output and preserve family-level independence."""
    if not snapshot_id or not as_of_timestamp:
        raise ValueError("snapshot_id and as_of_timestamp required")
    if not isinstance(decisions, list) or not isinstance(specialists, list):
        raise ValueError("decisions and specialists must be lists")
    family_results = {family: [] for family in FAMILIES}
    for item in decisions:
        if not isinstance(item, dict):
            raise ValueError("decision must be object")
        family = str(item.get("family") or "").upper()
        if family not in FAMILIES:
            raise ValueError("unknown family in final decisions")
        family_results[family].append(item)
    return {
        "supervisor": "CENTRAL_FINAL_RESEARCH_ARBITER",
        "snapshot_id": snapshot_id,
        "as_of_timestamp": as_of_timestamp,
        "family_decisions": family_results,
        "family_isolation": True,
        "specialist_evidence_count": len(specialists),
        "specialists_are_advisory_context": True,
        "missing_external_evidence_policy": "ABSTAIN_AND_MARK_PENDING; never fabricate or hard-veto solely for missing context",
        "decision_owner": "CENTRAL_ARBITER",
        "signal_delivery": "DISABLED",
        "trade_execution": "DISABLED",
        "self_audit": ["family coverage", "decision provenance", "evidence abstention",
                       "outcome sample size", "net-of-cost expectancy", "session/regime/tool stratification"],
    }
