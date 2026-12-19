"""Build auditable TQI metrics from frozen chronological OOS forecast/trade observations.

This module is the data-to-index bridge. It never trains, selects, promotes or trades.
Each row is a matched candidate/incumbent case with calibrated probabilities,
realized binary outcome, active-trade flags, gross returns and explicit costs.
"""
from __future__ import annotations

from datetime import datetime
from math import isfinite
from statistics import mean
from app.research.tool_qualification_index import calculate_tool_qualification_index


_COST_KEYS = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _time(value, name):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be timezone-aware ISO-8601 text")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be timezone-aware ISO-8601 text") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware ISO-8601 text")
    return parsed


def _brier(probabilities, outcomes):
    return mean((p - y) ** 2 for p, y in zip(probabilities, outcomes))


def _ece(probabilities, outcomes, bins=10):
    buckets = [[] for _ in range(bins)]
    for p, y in zip(probabilities, outcomes):
        buckets[min(int(p * bins), bins - 1)].append((p, y))
    total = len(probabilities)
    return sum(
        len(bucket) / total * abs(mean(p for p, _ in bucket) - mean(y for _, y in bucket))
        for bucket in buckets if bucket
    )


def _max_drawdown(returns):
    equity = peak = 1.0
    worst = 0.0
    for value in returns:
        equity *= 1.0 + value / 10000.0
        peak = max(peak, equity)
        if peak > 0:
            worst = max(worst, (peak - equity) / peak)
    return worst * 100.0


def evaluate_tool_evidence(payload: dict) -> dict:
    """Calculate all TQI inputs from at least 100 matched, chronological OOS rows."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    required_meta = ("candidate_id", "incumbent_id", "preregistration_id", "data_snapshot_id")
    if any(not isinstance(payload.get(k), str) or not payload[k].strip() for k in required_meta):
        raise ValueError("candidate, incumbent, preregistration and snapshot IDs are required")
    rows = payload.get("observations")
    if not isinstance(rows, list) or not 100 <= len(rows) <= 50000:
        raise ValueError("observations must contain between 100 and 50000 OOS rows")
    normalized = []
    seen = set()
    previous_end = None
    fold_order = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"observations[{i}] must be an object")
        if row.get("is_oos") is not True:
            raise ValueError(f"observations[{i}] must be explicitly marked is_oos=true")
        event_id = row.get("event_id")
        if not isinstance(event_id, str) or not event_id.strip() or event_id in seen:
            raise ValueError(f"observations[{i}] requires a unique non-empty event_id")
        seen.add(event_id)
        issued = _time(row.get("issued_at"), f"observations[{i}].issued_at")
        resolved = _time(row.get("resolved_at"), f"observations[{i}].resolved_at")
        if resolved <= issued or (previous_end is not None and issued <= previous_end):
            raise ValueError("OOS intervals must be strictly chronological and non-overlapping")
        previous_end = resolved
        fold = row.get("fold_id")
        if not isinstance(fold, str) or not fold.strip():
            raise ValueError(f"observations[{i}].fold_id is required")
        if not fold_order or fold_order[-1] != fold:
            if fold in fold_order:
                raise ValueError("folds must be contiguous and chronologically ordered")
            fold_order.append(fold)
        outcome = row.get("outcome")
        if type(outcome) is not int or outcome not in (0, 1):
            raise ValueError(f"observations[{i}].outcome must be integer 0 or 1")
        cp = _finite(row.get("candidate_probability"), f"observations[{i}].candidate_probability")
        bp = _finite(row.get("baseline_probability"), f"observations[{i}].baseline_probability")
        if not 0 <= cp <= 1 or not 0 <= bp <= 1:
            raise ValueError("forecast probabilities must be between 0 and 1")
        candidate_active = row.get("candidate_active")
        baseline_active = row.get("baseline_active")
        if type(candidate_active) is not bool or type(baseline_active) is not bool:
            raise ValueError("candidate_active and baseline_active must be booleans")
        candidate_gross = _finite(row.get("candidate_gross_return_bps"), f"observations[{i}].candidate_gross_return_bps")
        baseline_gross = _finite(row.get("baseline_gross_return_bps"), f"observations[{i}].baseline_gross_return_bps")
        costs = {}
        for key in _COST_KEYS:
            costs[key] = _finite(row.get(key), f"observations[{i}].{key}")
            if costs[key] < 0:
                raise ValueError(f"{key} must be non-negative")
        total_cost = sum(costs.values())
        normalized.append({
            "fold_id": fold, "outcome": outcome, "candidate_probability": cp,
            "baseline_probability": bp, "candidate_active": candidate_active,
            "baseline_active": baseline_active,
            "candidate_net": candidate_gross - total_cost if candidate_active else 0.0,
            "baseline_net": baseline_gross - total_cost if baseline_active else 0.0,
        })
    if len(fold_order) < 2:
        raise ValueError("at least two chronological OOS folds are required")
    candidate_trades = [r["candidate_net"] for r in normalized if r["candidate_active"]]
    baseline_trades = [r["baseline_net"] for r in normalized if r["baseline_active"]]
    if not candidate_trades or not baseline_trades:
        raise ValueError("candidate and incumbent must each produce at least one OOS trade")
    fold_improvements = []
    for fold in fold_order:
        group = [r for r in normalized if r["fold_id"] == fold]
        c = [r["candidate_net"] for r in group if r["candidate_active"]]
        b = [r["baseline_net"] for r in group if r["baseline_active"]]
        if not c or not b:
            raise ValueError(f"each fold must contain candidate and incumbent trades: {fold}")
        fold_improvements.append(mean(c) - mean(b))
    candidate_brier = _brier([r["candidate_probability"] for r in normalized],
                             [r["outcome"] for r in normalized])
    baseline_brier = _brier([r["baseline_probability"] for r in normalized],
                            [r["outcome"] for r in normalized])
    metrics = {
        "oos_sample_size": len(normalized),
        "candidate_oos_trade_count": len(candidate_trades),
        "incumbent_oos_trade_count": len(baseline_trades),
        "baseline_brier": baseline_brier,
        "candidate_brier": candidate_brier,
        "baseline_net_expectancy_bps": mean(baseline_trades),
        "candidate_net_expectancy_bps": mean(candidate_trades),
        "calibration_error": _ece([r["candidate_probability"] for r in normalized],
                                  [r["outcome"] for r in normalized]),
        "max_drawdown_pct": _max_drawdown(candidate_trades),
        "fold_net_improvements_bps": fold_improvements,
        "all_trading_costs_included": True,
        "leakage_and_overlap_checked": True,
        "preregistration_id": payload["preregistration_id"].strip(),
        "data_snapshot_id": payload["data_snapshot_id"].strip(),
    }
    result = calculate_tool_qualification_index(metrics)
    result.update({
        "evidence_source": "COMPUTED_FROM_FROZEN_CHRONOLOGICAL_OOS_OBSERVATIONS",
        "candidate_id": payload["candidate_id"].strip(),
        "incumbent_id": payload["incumbent_id"].strip(),
        "metrics": {
            **metrics,
            "candidate_oos_trade_count": len(candidate_trades),
            "incumbent_oos_trade_count": len(baseline_trades),
            "candidate_coverage_pct": round(100 * len(candidate_trades) / len(normalized), 2),
            "incumbent_coverage_pct": round(100 * len(baseline_trades) / len(normalized), 2),
        },
        "methodology": {
            "probability_score": "Brier score over every matched OOS observation",
            "calibration": "10-bin expected calibration error",
            "economics": "Mean active-trade return after per-observation spread, commission, slippage and swap",
            "drawdown": "Chronological compounded candidate net-trade sequence",
            "folds": fold_order,
            "overlap_policy": "Every resolved interval must end before the next observation is issued",
        },
        "limitations": [
            "The caller must supply genuine frozen OOS observations and accurate costs.",
            "This evaluator validates chronology and structure, not the authenticity or licensing of source data.",
            "TQI qualification permits independent shadow review only; it is not proof of profitability.",
        ],
    })
    return result
