"""Nightly signal outcome review sourced from immutable matured outcomes.

Win-rate and expectancy are computed only from resolved, cost-aware outcomes.
R-multiples are never fabricated: if risk-unit data is absent, the report uses
net basis points and labels that metric explicitly.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

WIN_RATE_TARGET = 70.0
MIN_TOOL_SAMPLE = 30
COST_KEYS = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")
APPROVED_PROVENANCE = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"


def build_matured_outcomes_from_ledger(outcome_ledger) -> dict:
    """Join append-only candidate/outcome events without inventing R-multiples."""
    integrity = outcome_ledger.verify()
    if not isinstance(integrity, dict) or integrity.get("valid") is not True:
        return {"status": "FAILED_LEDGER_INTEGRITY", "integrity": integrity, "items": []}
    events = outcome_ledger.candidate_outcome_events()
    candidates = {}
    outcomes = {}
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("payload"), dict):
            continue
        if event.get("event_type") == "CANDIDATE_REGISTERED":
            candidates[event.get("candidate_id")] = event["payload"]
        elif event.get("event_type") == "OUTCOME_RESOLVED":
            outcomes[event.get("candidate_id")] = event["payload"]

    items = []
    invalid = 0
    for candidate_id, outcome in outcomes.items():
        candidate = candidates.get(candidate_id)
        if not candidate or outcome.get("status") != "RESOLVED":
            continue
        prediction = candidate.get("prediction") if isinstance(candidate.get("prediction"), dict) else {}
        direction = prediction.get("direction")
        net_bps = outcome.get("net_return_bps")
        if direction not in {"BUY", "SELL"} or isinstance(net_bps, bool) or not isinstance(net_bps, (int, float)):
            invalid += 1
            continue
        if not isinstance(net_bps, (int, float)) or not float("-inf") < float(net_bps) < float("inf"):
            invalid += 1
            continue
        costs = candidate.get("cost_model_bps")
        costs_validated = isinstance(costs, dict) and all(
            isinstance(costs.get(key), (int, float)) and not isinstance(costs.get(key), bool)
            and float(costs[key]) >= 0 for key in COST_KEYS
        )
        candidate_provenance = candidate.get("data_provenance") or {}
        outcome_provenance = outcome.get("outcome_data_provenance") or {}
        data_validated = (
            candidate_provenance.get("status") == APPROVED_PROVENANCE
            and outcome_provenance.get("status") == APPROVED_PROVENANCE
            and bool(candidate.get("snapshot_sha256"))
            and bool(outcome.get("outcome_snapshot_sha256"))
        )
        net_value = float(net_bps)
        outcome_label = "WIN" if net_value > 0 else "LOSS" if net_value < 0 else "BREAKEVEN"
        items.append({
            "signal_id": candidate_id,
            "candidate_id": candidate_id,
            "family": candidate.get("family", "UNKNOWN"),
            "tool_id": candidate.get("engine_version") or candidate.get("scanner_version") or "UNKNOWN",
            "outcome": outcome_label,
            "net_r": None,
            "net_return_bps": net_value,
            "data_validated": data_validated,
            "costs_validated": costs_validated,
            "outcome_event_id": outcome.get("event_id"),
            "outcome_snapshot_id": outcome.get("outcome_snapshot_id"),
        })
    return {
        "status": "COMPLETED",
        "items": items,
        "resolved_candidate_count": len(outcomes),
        "matured_outcome_count": len(items),
        "invalid_records": invalid,
        "ledger_integrity": integrity,
        "risk_unit_semantics": "R_MULTIPLE_NOT_AVAILABLE_UNLESS_EXPLICITLY_STORED",
    }


def build_nightly_signal_review(*, matured_outcomes: list[dict], issued_counts: dict[str, int],
                                target_counts: dict[str, int], data_costs_validated: bool,
                                review_time: str = "22:30 Europe/Berlin") -> dict:
    by_family = defaultdict(list)
    by_tool = defaultdict(list)
    unresolved = 0
    invalid = 0
    for item in matured_outcomes:
        outcome = str(item.get("outcome", "")).upper()
        if outcome not in {"WIN", "LOSS", "BREAKEVEN"}:
            unresolved += 1
            continue
        has_net_r = item.get("net_r") is not None
        has_net_bps = item.get("net_return_bps") is not None
        if not item.get("signal_id") or not item.get("family") or not (has_net_r or has_net_bps):
            invalid += 1
            continue
        by_family[item["family"]].append(item)
        if item.get("tool_id"):
            by_tool[item["tool_id"]].append(item)

    def stats(items):
        wins = sum(str(row.get("outcome", "")).upper() == "WIN" for row in items)
        losses = sum(str(row.get("outcome", "")).upper() == "LOSS" for row in items)
        decisive = wins + losses
        all_have_r = bool(items) and all(row.get("net_r") is not None for row in items)
        all_have_bps = bool(items) and all(row.get("net_return_bps") is not None for row in items)
        net_r = sum(float(row["net_r"]) for row in items) if all_have_r else None
        net_bps = sum(float(row["net_return_bps"]) for row in items) if all_have_bps else None
        metric = "R" if all_have_r else "BPS" if all_have_bps else "MIXED_OR_UNAVAILABLE"
        total = net_r if all_have_r else net_bps if all_have_bps else None
        return {
            "matured_count": len(items), "decisive_count": decisive,
            "wins": wins, "losses": losses,
            "win_rate_pct": round(100 * wins / decisive, 2) if decisive else None,
            "net_r_total": round(net_r, 4) if net_r is not None else None,
            "net_return_bps_total": round(net_bps, 4) if net_bps is not None else None,
            "expectancy_metric": metric,
            "positive_expectancy": total > 0 if total is not None and decisive else None,
        }

    families = {family: stats(items) for family, items in by_family.items()}
    tools = {tool: stats(items) for tool, items in by_tool.items()}
    weak_tools = [
        tool for tool, result in tools.items()
        if result["decisive_count"] >= MIN_TOOL_SAMPLE
        and (result["win_rate_pct"] < WIN_RATE_TARGET or not result["positive_expectancy"])
    ]
    volume_gaps = {
        family: {
            "issued": int(issued_counts.get(family, 0)),
            "target": int(target_counts.get(family, 0)),
            "shortfall": max(0, int(target_counts.get(family, 0)) - int(issued_counts.get(family, 0))),
        }
        for family in target_counts
    }
    quality_measured = bool(data_costs_validated and any(row["decisive_count"] for row in families.values()))
    overall = stats([row for family_rows in by_family.values() for row in family_rows])
    return {
        "report_type": "IMI_NIGHTLY_SIGNAL_REVIEW",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scheduled_review_time": review_time,
        "execution_status": "REVIEW_DATA_PROCESSED" if matured_outcomes else "NO_MATURED_OUTCOMES",
        "overall": overall, "families": families, "tools": tools, "weak_tool_ids": weak_tools,
        "volume_gaps": volume_gaps, "unresolved_outcomes": unresolved, "invalid_records": invalid,
        "quality_status": "MEASURED" if quality_measured else "NOT_VERIFIABLE",
        "win_rate_target_pct": WIN_RATE_TARGET,
        "report_recipients": ["CHIEF_DECISION_ENGINEER", "EXTERNAL_AI_ADVISOR"],
        "improvement_queue": [
            {"action": "DIAGNOSE_AND_REPAIR_OR_RECALIBRATE", "tool_id": tool,
             "reason": "matured sample shows sub-target win rate or non-positive net expectancy"}
            for tool in weak_tools
        ] + [
            {"action": "INVESTIGATE_SIGNAL_VOLUME_SHORTFALL", "family": family,
             "shortfall": row["shortfall"]}
            for family, row in volume_gaps.items() if row["shortfall"]
        ],
        "automatic_tool_retirement": False, "automatic_model_promotion": False,
        "live_execution_enabled": False,
        "synthetic_or_unresolved_outcomes_counted_as_wins": False,
    }
