"""Session- and regime-conditioned tool performance audit.

Only completed, net-of-cost observations are accepted. Output is a shadow review
ranking, never an automatic tool switch or a model/threshold update.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from math import sqrt
from statistics import NormalDist, mean
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}


def _wilson(wins: int, n: int, z: float) -> tuple[float, float]:
    p = wins / n
    denom = 1.0 + z*z/n
    center = (p + z*z/(2*n))/denom
    margin = z*sqrt((p*(1-p)/n)+(z*z/(4*n*n)))/denom
    return max(0.0, center-margin), min(1.0, center+margin)


def audit_session_tools(
    observations: list[dict[str, Any]],
    min_sample: int = 100,
) -> dict:
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    if isinstance(min_sample, bool) or not isinstance(min_sample, int) or min_sample < 30:
        raise ValueError("min_sample must be an integer of at least 30")

    groups: dict[tuple, list[dict]] = defaultdict(list)
    ignored_without_tool_attribution = 0
    ignored_incomplete_tool_records = 0
    for index, row in enumerate(observations):
        if not isinstance(row, dict):
            raise ValueError(f"observation {index} must be an object")
        family = str(row.get("family") or "").upper()
        symbol = str(row.get("symbol") or "").upper()
        session = str(row.get("session") or "").upper()
        regime = str(row.get("market_regime_at_issue") or "UNKNOWN").upper()
        timeframe = str(row.get("timeframe") or "UNKNOWN").upper()
        tool_id = str(row.get("tool_id") or "").strip().upper()
        outcome = str(row.get("outcome") or "").upper()
        accepted = row.get("accepted")
        net = row.get("net_return_bps")
        if not tool_id:
            ignored_without_tool_attribution += 1
            continue
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"observation {index} has unsupported family, symbol or session")
        if len(tool_id) > 100:
            raise ValueError(f"observation {index} has an oversized tool_id")
        if (outcome not in {"WIN", "LOSS", "BREAKEVEN"} or accepted is not True
                or not isinstance(net, (int, float)) or isinstance(net, bool)
                or not isinstance(row.get("closed_at"), str) or not row["closed_at"]):
            ignored_incomplete_tool_records += 1
            continue
        try:
            closed_at = datetime.fromisoformat(row["closed_at"].replace("Z", "+00:00"))
            if closed_at.tzinfo is None:
                raise ValueError("timezone offset required")
        except ValueError as exc:
            raise ValueError(f"observation {index} closed_at must be timezone-aware ISO-8601") from exc
        key = (family, symbol, session, regime, timeframe)
        groups[key].append({"tool_id": tool_id, "outcome": outcome, "net": float(net)})

    reports = []
    for context, rows in sorted(groups.items()):
        by_tool: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            by_tool[row["tool_id"]].append(row)
        tool_count = len(by_tool)
        # Bonferroni-adjusted simultaneous Wilson intervals reduce selection bias
        # when many tools are compared in the same context.
        z = NormalDist().inv_cdf(1.0 - 0.05/(2.0*max(tool_count, 1)))
        candidates = []
        for tool_id, tool_rows in sorted(by_tool.items()):
            n = len(tool_rows)
            wins = sum(r["outcome"] == "WIN" for r in tool_rows)
            losses = sum(r["outcome"] == "LOSS" for r in tool_rows)
            net_values = [r["net"] for r in tool_rows]
            lo, hi = _wilson(wins, n, z) if n else (0.0, 1.0)
            sufficient = n >= min_sample
            positive_expectancy = mean(net_values) > 0 if n else False
            robust_win_signal = sufficient and lo > 0.5
            candidates.append({
                "tool_id": tool_id,
                "closed_trades": n,
                "wins": wins,
                "losses": losses,
                "breakeven": n-wins-losses,
                "win_rate": round(wins/n, 4) if n else None,
                "simultaneous_wilson_95": [round(lo, 4), round(hi, 4)],
                "mean_net_return_bps": round(mean(net_values), 4) if n else None,
                "sample_sufficient": sufficient,
                "positive_net_expectancy": positive_expectancy,
                "shadow_review_eligible": robust_win_signal and positive_expectancy,
                "automatic_selection": False,
            })
        candidates.sort(key=lambda item: (
            item["shadow_review_eligible"],
            item["mean_net_return_bps"] if item["mean_net_return_bps"] is not None else float("-inf"),
            item["closed_trades"],
        ), reverse=True)
        reports.append({
            "context": {
                "family": context[0], "symbol": context[1], "session": context[2],
                "market_regime_at_issue": context[3], "timeframe": context[4],
            },
            "comparison_count": tool_count,
            "tools": candidates,
            "top_shadow_review_candidate": next(
                (item["tool_id"] for item in candidates if item["shadow_review_eligible"]), None
            ),
            "selection_policy": "REVIEW_ONLY; REQUIRE_CHRONOLOGICAL_UNTOUCHED_OOS_AND_INDEPENDENT_APPROVAL",
        })
    return {
        "mode": "SESSION_CONDITIONED_TOOL_SELF_AUDIT",
        "groups": reports,
        "group_count": len(reports),
        "ignored_without_tool_attribution": ignored_without_tool_attribution,
        "ignored_incomplete_tool_records": ignored_incomplete_tool_records,
        "min_sample": min_sample,
        "uncertainty": "BONFERRONI_ADJUSTED_SIMULTANEOUS_WILSON_INTERVALS_WITHIN_EACH_CONTEXT",
        "switch_authorized": False,
        "model_update": "DISABLED",
        "promotion": "DISABLED",
        "limitations": [
            "Only supplied closed trades with verified net-of-cost returns are evaluated.",
            "Tool identity, provenance, execution costs and chronological split must be verified upstream.",
            "A review candidate is not a proven best tool and cannot be auto-selected.",
        ],
    }
