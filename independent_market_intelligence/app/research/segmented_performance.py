"""Research-only attribution of tool outcomes by family/session/regime.

Consumes explicitly labelled untouched OOS observations. It computes a compact
summary; callers remain responsible for supplying provenance-authenticated data.
No signal execution or strategy promotion is performed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from statistics import mean
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "OVERLAP", "OFF_HOURS", "UNKNOWN"}
REGIMES = {"TRENDING", "RANGING", "HIGH_VOLATILITY", "LOW_VOLATILITY", "TRANSITION", "UNKNOWN"}


def session_from_utc(timestamp: str) -> str:
    dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("OOS timestamps must be timezone-aware")
    hour = dt.astimezone(timezone.utc).hour
    if 0 <= hour < 7:
        return "ASIA"
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 16:
        return "OVERLAP"
    if 16 <= hour < 21:
        return "NEW_YORK"
    return "OFF_HOURS"


def summarize_segmented_oos(
    family: str,
    tool: str,
    observations: list[dict[str, Any]],
    regime_by_timestamp: dict[str, str],
    costs_included: bool,
    temporal_holdout_passed: bool,
    multiple_testing_adjusted: bool,
    independent_review_passed: bool,
    provenance_verified: bool,
) -> list[dict[str, Any]]:
    family = family.upper()
    if family not in FAMILIES or not isinstance(tool, str) or not tool.strip():
        raise ValueError("valid family and tool identifier required")
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    grouped: dict[tuple[str, str], list[tuple[float, str]]] = {}
    seen: set[str] = set()
    for item in observations:
        if not isinstance(item, dict):
            raise ValueError("each OOS observation must be an object")
        ts = item.get("timestamp")
        if not isinstance(ts, str):
            raise ValueError("OOS timestamp must be ISO-8601 text")
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("OOS timestamps must be timezone-aware")
        canonical = dt.astimezone(timezone.utc).isoformat()
        if canonical in seen:
            raise ValueError("duplicate OOS timestamp")
        seen.add(canonical)
        value = item.get("net_return")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            raise ValueError("net_return must be finite numeric")
        regime = regime_by_timestamp.get(ts, "UNKNOWN").upper()
        if regime not in REGIMES:
            raise ValueError("unknown market regime label")
        grouped.setdefault((session_from_utc(ts), regime), []).append((float(value), canonical[:10]))

    results = []
    for (session, regime), values in sorted(grouped.items()):
        returns = [x[0] for x in values]
        dates = {x[1] for x in values}
        n = len(returns)
        # Conservative first-order autocorrelation screen; negative autocorrelation
        # is not allowed to inflate effective sample size above raw n.
        rho = 0.0
        if n > 2:
            m = mean(returns)
            variance = sum((x - m) ** 2 for x in returns)
            if variance > 0:
                rho = sum((returns[i] - m) * (returns[i - 1] - m)
                          for i in range(1, n)) / variance
        rho = max(0.0, min(0.95, rho))
        effective_n = max(1, min(n, int(n * (1 - rho) / (1 + rho))))
        wins = sum(1 for x in returns if x > 0)
        results.append({
            "family": family, "tool": tool.strip(), "session": session, "regime": regime,
            "effective_oos_n": effective_n, "raw_oos_observations": n,
            "independent_date_clusters": len(dates),
            "oos_win_rate": wins / n if n else 0.0,
            "net_expectancy_bps": mean(returns) * 10000 if n else 0.0,
            "net_expectancy_lcb_bps": None,
            "all_costs_included": costs_included is True,
            "temporal_holdout_passed": temporal_holdout_passed is True,
            "multiple_testing_adjusted": multiple_testing_adjusted is True,
            "independent_review_passed": independent_review_passed is True,
            "provenance_verified": provenance_verified is True,
            "status": "SEGMENTED_OOS_SUMMARY_RESEARCH_ONLY",
            "warning": "No confidence bound is estimated here; positive LCB must come from a registered dependence-aware evaluator.",
            "promotion": "FORBIDDEN",
        })
    return results
