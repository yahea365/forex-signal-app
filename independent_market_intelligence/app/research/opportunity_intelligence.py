"""Evidence-led opportunity discovery, hypothesis invention and empirical evaluation.

This module deliberately separates:
1) market-state discovery (diagnostics, never trade signals),
2) hypothesis invention (bounded declarative DSL, never executable code),
3) OOS evaluation (computed from timestamped, cost-explicit trade observations), and
4) chief arbitration (multi-objective ranking without majority voting or quota).

No probability is emitted when the evidence is too small or lacks independent date
clusters. Even when emitted, the estimate is descriptive and uncalibrated until
independent forward validation and calibration are completed.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime
from statistics import NormalDist
from typing import Any, Iterable

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
GRAMMAR_VERSION = "imi-discovery-invention-grammar-v1"
MIN_PROBABILITY_TRADES = 30
MIN_INDEPENDENT_DATE_CLUSTERS = 10
COST_KEYS = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _aware_timestamp(value: Any, name: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a timezone-aware ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be a timezone-aware ISO-8601 string") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return parsed


def _closes(snapshot: Any) -> list[float]:
    snapshot.validate()
    candles = list(snapshot.candles)
    closes = [_finite(item["close"], "candle.close") for item in candles]
    if len(closes) < 120 or any(value <= 0 for value in closes):
        raise ValueError("at least 120 positive closing prices are required")
    return closes


def _momentum_bps(closes: list[float], window: int) -> float:
    return (closes[-1] / closes[-window - 1] - 1.0) * 10000.0


def _realized_volatility_bps(closes: list[float], window: int) -> float:
    returns = [(closes[i] / closes[i - 1] - 1.0) * 10000.0
               for i in range(len(closes) - window, len(closes))]
    mean = sum(returns) / len(returns)
    variance = sum((value - mean) ** 2 for value in returns) / max(1, len(returns) - 1)
    return math.sqrt(max(0.0, variance))


def _efficiency_ratio(closes: list[float], window: int) -> float:
    section = closes[-window - 1:]
    path = sum(abs(section[i] - section[i - 1]) for i in range(1, len(section)))
    return abs(section[-1] - section[0]) / path if path > 0 else 0.0


def discover_opportunities(snapshot: Any) -> dict[str, Any]:
    """Find research candidates from a validated snapshot; never emits trade instructions."""
    closes = _closes(snapshot)
    plans = {
        "SCALP": (5, 20),
        "SWING": (10, 30),
        "MULTI_DAY": (30, 90),
        "FUTURE_TURNING_POINT": (6, 12),
    }
    opportunities = []
    for family, (fast_window, slow_window) in plans.items():
        fast = _momentum_bps(closes, fast_window)
        slow = _momentum_bps(closes, slow_window)
        volatility = _realized_volatility_bps(closes, max(slow_window, 20))
        efficiency = _efficiency_ratio(closes, max(slow_window, 20))
        direction = "WAIT"
        thesis = "No directional asymmetry detected by this diagnostic."
        if family == "FUTURE_TURNING_POINT":
            previous = (closes[-7] / closes[-13] - 1.0) * 10000.0
            if previous < 0 < fast:
                direction, thesis = "BUY", "A short-horizon inflection follows negative prior momentum."
            elif previous > 0 > fast:
                direction, thesis = "SELL", "A short-horizon inflection follows positive prior momentum."
        elif fast > 0 and slow > 0:
            direction, thesis = "BUY", "Shorter and longer momentum diagnostics are positive."
        elif fast < 0 and slow < 0:
            direction, thesis = "SELL", "Shorter and longer momentum diagnostics are negative."
        alignment = 1.0 if (fast * slow > 0) else 0.0
        # A diagnostic priority score, not a probability and not a win-rate estimate.
        strength = min(1.0, abs(fast) / max(volatility, 1e-9) / math.sqrt(max(fast_window, 1)))
        discovery_score = round(0.45 * alignment + 0.35 * strength + 0.20 * efficiency, 6)
        opportunities.append({
            "family": family,
            "candidate_direction": direction,
            "diagnostic_priority_score": discovery_score,
            "score_semantics": "HEURISTIC_PRIORITY_NOT_PROBABILITY",
            "features": {
                "fast_momentum_bps": round(fast, 6),
                "slow_momentum_bps": round(slow, 6),
                "realized_volatility_bps": round(volatility, 6),
                "trend_efficiency_ratio": round(efficiency, 6),
                "momentum_alignment": bool(alignment),
            },
            "research_thesis": thesis,
            "status": "DISCOVERED_RESEARCH_CANDIDATE",
            "signal_emission": "DISABLED",
        })
    return {
        "mode": "MARKET_OPPORTUNITY_DISCOVERY",
        "snapshot": {
            "snapshot_id": snapshot.snapshot_id,
            "symbol": snapshot.symbol,
            "timeframe": snapshot.timeframe,
            "source": snapshot.source,
            "source_timestamp": snapshot.source_timestamp,
        },
        "opportunities": opportunities,
        "ordering": "HEURISTIC_DISCOVERY_PRIORITY_ONLY",
        "production_execution": "DISABLED",
        "limitations": [
            "These are market-state diagnostics, not predictive probabilities or trading signals.",
            "A validated historical and forward OOS study is required to estimate profitability.",
        ],
    }


def invent_hypotheses(snapshot: Any, family: str | None = None,
                      limit: int = 24) -> list[dict[str, Any]]:
    """Synthesize novel, bounded, declarative hypotheses from current market diagnostics."""
    if family is not None:
        family = family.upper()
        if family not in FAMILIES:
            raise ValueError("unknown research family")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 48:
        raise ValueError("limit must be an integer between 1 and 48")
    discovery = discover_opportunities(snapshot)
    selected = [item for item in discovery["opportunities"]
                if family is None or item["family"] == family]
    # The grammar is intentionally finite. The inventor can combine features,
    # but cannot emit Python, SQL, shell commands, or executable strategy code.
    recipes = (
        ("momentum_volatility_confirmation",
         "MOMENTUM_SIGN(fast_window) == TREND_SIGN(slow_window) AND VOLATILITY_STATE(slow_window) == EXPANSION",
         "Directional momentum alignment is more informative when volatility expands."),
        ("momentum_efficiency_filter",
         "MOMENTUM_SIGN(fast_window) == MOMENTUM_SIGN(slow_window) AND EFFICIENCY_RATIO(slow_window) >= threshold",
         "Directional persistence adds information beyond raw momentum."),
        ("volatility_compression_breakout",
         "VOLATILITY_STATE(slow_window) == COMPRESSION AND RANGE_BREAK(range_window) AND CLOSE_CONFIRMATION",
         "Breakouts after compression may have different net expectancy from unconditional breakouts."),
        ("exhaustion_reversal_confirmation",
         "ABS(PRICE_EXTENSION(slow_window)) >= threshold AND MOMENTUM_DECELERATION AND REVERSAL_CONFIRMATION",
         "A confirmed loss of momentum after extension may identify turning regions."),
        ("cross_horizon_disagreement",
         "SIGN(MOMENTUM(fast_window)) != SIGN(MOMENTUM(slow_window)) AND CHANGEPOINT_CONFIRMATION",
         "A confirmed cross-horizon disagreement may identify a transition earlier than a single-horizon model."),
        ("cost_aware_opportunity_filter",
         "EXPECTED_MOVE(slow_window) > SPREAD + COMMISSION + SLIPPAGE + SWAP",
         "Only opportunities with sufficient expected movement relative to all-in costs may have positive net expectancy."),
    )
    proposals = []
    for item in selected:
        for name, expression, expected in recipes:
            spec = {
                "grammar_version": GRAMMAR_VERSION,
                "family": item["family"],
                "name": name,
                "expression_dsl": expression,
                "context_snapshot_id": snapshot.snapshot_id,
                "context_features": item["features"],
                "falsifiable_hypothesis": expected,
                "baseline_required": "PRE_REGISTERED_SIMPLE_MOMENTUM_OR_NO_TRADE_BASELINE",
                "required_tests": [
                    "chronological purged walk-forward",
                    "untouched temporal holdout",
                    "all-in spread commission slippage and swap",
                    "ablation and baseline comparison",
                    "complete multiple-testing family correction",
                    "independent date-cluster robustness",
                    "adversarial leakage and selection-bias audit",
                ],
                "acceptance_gates": [
                    "mathematical_validity", "statistical_validity", "data_sufficiency",
                    "temporal_oos", "net_economic_validity",
                ],
                "execution_status": "SPECIFICATION_ONLY_NOT_EXECUTABLE",
                "promotion_status": "FORBIDDEN_PENDING_INDEPENDENT_VALIDATION",
            }
            canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False, allow_nan=False)
            spec["invention_id"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            proposals.append(spec)
            if len(proposals) >= limit:
                return proposals
    return proposals


def _wilson_interval(wins: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = wins / n
    denominator = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    radius = z * math.sqrt((p * (1 - p) / n) + z * z / (4 * n * n)) / denominator
    return max(0.0, center - radius), min(1.0, center + radius)


def evaluate_oos_trades(trades: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Compute cost-reconciled OOS metrics from chronological, date-clustered trade records."""
    rows = list(trades)
    if not rows:
        raise ValueError("at least one OOS trade is required")
    normalized = []
    previous_exit = None
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"trade {index} must be an object")
        entry = _aware_timestamp(row.get("entry_timestamp"), f"trade[{index}].entry_timestamp")
        exit_time = _aware_timestamp(row.get("exit_timestamp"), f"trade[{index}].exit_timestamp")
        if exit_time <= entry:
            raise ValueError("trade exit must be later than entry")
        if previous_exit is not None and entry < previous_exit:
            raise ValueError("OOS trades must be chronologically non-overlapping")
        previous_exit = exit_time
        gross = _finite(row.get("gross_return_bps"), "gross_return_bps")
        costs = {key: _finite(row.get(key, 0.0), key) for key in COST_KEYS}
        if any(value < 0 for value in costs.values()):
            raise ValueError("transaction costs cannot be negative")
        net = gross - sum(costs.values())
        if "net_return_bps" in row:
            declared = _finite(row["net_return_bps"], "net_return_bps")
            if not math.isclose(net, declared, rel_tol=1e-9, abs_tol=1e-7):
                raise ValueError("declared net return does not reconcile to gross return and all-in costs")
        cluster = row.get("date_cluster")
        fold = row.get("fold")
        if not isinstance(cluster, str) or not cluster.strip():
            raise ValueError("each trade requires an independent date_cluster identifier")
        if isinstance(fold, bool) or not isinstance(fold, int) or fold < 1:
            raise ValueError("each trade requires a positive integer OOS fold")
        normalized.append({
            "net": net, "gross": gross, "cluster": cluster.strip(), "fold": fold,
        })
    n = len(normalized)
    wins = sum(item["net"] > 0 for item in normalized)
    losses = sum(item["net"] < 0 for item in normalized)
    flats = n - wins - losses
    net_values = [item["net"] for item in normalized]
    mean_net = sum(net_values) / n
    clusters: dict[str, list[float]] = defaultdict(list)
    folds: dict[int, list[float]] = defaultdict(list)
    for item in normalized:
        clusters[item["cluster"]].append(item["net"])
        folds[item["fold"]].append(item["net"])
    cluster_sums = [sum(values) for values in clusters.values()]
    g = len(cluster_sums)
    if g > 1:
        cluster_variance = sum((value - sum(cluster_sums) / g) ** 2 for value in cluster_sums) / (g - 1)
        cluster_se = math.sqrt(g * cluster_variance) / n
    else:
        cluster_se = None
    ci_low, ci_high = _wilson_interval(wins, n)
    mean_ci = None
    probability_positive_expectancy = None
    probability_status = "NOT_ESTIMATED_INSUFFICIENT_INDEPENDENT_EVIDENCE"
    if n >= MIN_PROBABILITY_TRADES and g >= MIN_INDEPENDENT_DATE_CLUSTERS and cluster_se is not None:
        mean_ci = [mean_net - 1.959963984540054 * cluster_se,
                   mean_net + 1.959963984540054 * cluster_se]
        if cluster_se > 0:
            probability_positive_expectancy = NormalDist().cdf(mean_net / cluster_se)
            probability_status = "UNCALIBRATED_CLUSTER_NORMAL_APPROXIMATION"
        elif mean_net > 0:
            probability_positive_expectancy = 1.0
            probability_status = "DEGENERATE_ZERO_VARIANCE_REQUIRES_INDEPENDENT_REVIEW"
        elif mean_net < 0:
            probability_positive_expectancy = 0.0
            probability_status = "DEGENERATE_ZERO_VARIANCE_REQUIRES_INDEPENDENT_REVIEW"
        else:
            probability_positive_expectancy = 0.5
            probability_status = "DEGENERATE_ZERO_VARIANCE_REQUIRES_INDEPENDENT_REVIEW"
    equity = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for value in net_values:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    fold_returns = [sum(values) for _, values in sorted(folds.items())]
    stability = sum(value > 0 for value in fold_returns) / len(fold_returns)
    return {
        "trade_count": n,
        "independent_date_clusters": g,
        "oos_fold_count": len(folds),
        "wins": wins, "losses": losses, "flats": flats,
        "win_rate": wins / n,
        "win_rate_wilson_95_ci": [ci_low, ci_high],
        "mean_net_expectancy_bps": mean_net,
        "cluster_robust_standard_error_bps": cluster_se,
        "mean_net_expectancy_95_ci_bps": mean_ci,
        "estimated_probability_positive_net_expectancy": probability_positive_expectancy,
        "probability_status": probability_status,
        "positive_fold_fraction": stability,
        "max_drawdown_bps": max_drawdown,
        "gross_total_return_bps": sum(item["gross"] for item in normalized),
        "net_total_return_bps": sum(net_values),
        "all_in_costs_reconciled": True,
        "evidence_status": (
            "DESCRIPTIVE_OOS_EVIDENCE_REQUIRES_FIVE_GATES"
            if n >= MIN_PROBABILITY_TRADES and g >= MIN_INDEPENDENT_DATE_CLUSTERS
            else "INSUFFICIENT_FOR_PROBABILITY_ESTIMATE"
        ),
        "calibration": "NOT_CALIBRATED",
        "promotion": "FORBIDDEN",
        "limitations": [
            "Trade observations must originate from a preregistered, independently stored OOS study.",
            "The cluster-normal probability is not calibrated and is not a guarantee of future profitability.",
            "Win rate alone is not profitability; net expectancy and drawdown must be considered.",
        ],
    }


def arbitrate_opportunities(assessments: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank evidence-bearing candidates on a Pareto frontier; never force a signal quota."""
    if not isinstance(assessments, list):
        raise ValueError("assessments must be a list")
    candidates = []
    seen = set()
    for item in assessments:
        if not isinstance(item, dict):
            raise ValueError("each assessment must be an object")
        candidate_id = item.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id:
            raise ValueError("candidate_id is required")
        if candidate_id in seen:
            raise ValueError("candidate_id values must be unique")
        seen.add(candidate_id)
        metrics = item.get("metrics") or {}
        expectancy = metrics.get("mean_net_expectancy_bps")
        win_rate = metrics.get("win_rate")
        stability = metrics.get("positive_fold_fraction")
        drawdown = metrics.get("max_drawdown_bps")
        sample = metrics.get("trade_count", 0)
        valid = all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))
                    for v in (expectancy, win_rate, stability, drawdown))
        valid = valid and 0 <= win_rate <= 1 and 0 <= stability <= 1 and drawdown >= 0
        if not valid:
            candidates.append({"candidate_id": candidate_id, "tier": "UNRANKED_INSUFFICIENT_METRICS",
                               "pareto_optimal": False, "priority_score": None})
            continue
        candidates.append({
            "candidate_id": candidate_id, "tier": "RESEARCH_CANDIDATE",
            "pareto_optimal": False,
            "priority_score": round(
                0.40 * max(-1.0, min(1.0, expectancy / 10.0))
                + 0.20 * win_rate + 0.20 * stability
                - 0.20 * min(1.0, drawdown / 100.0), 6),
            "objectives": {
                "net_expectancy_bps": float(expectancy),
                "win_rate": float(win_rate),
                "positive_fold_fraction": float(stability),
                "drawdown_bps_to_minimize": float(drawdown),
                "trade_count_context_only": int(sample) if isinstance(sample, int) and not isinstance(sample, bool) else 0,
            },
        })
    ranked = [item for item in candidates if item.get("priority_score") is not None]
    for item in ranked:
        x = item["objectives"]
        dominated = False
        for other in ranked:
            if other is item:
                continue
            y = other["objectives"]
            no_worse = (y["net_expectancy_bps"] >= x["net_expectancy_bps"]
                        and y["win_rate"] >= x["win_rate"]
                        and y["positive_fold_fraction"] >= x["positive_fold_fraction"]
                        and y["drawdown_bps_to_minimize"] <= x["drawdown_bps_to_minimize"])
            strictly_better = (y["net_expectancy_bps"] > x["net_expectancy_bps"]
                               or y["win_rate"] > x["win_rate"]
                               or y["positive_fold_fraction"] > x["positive_fold_fraction"]
                               or y["drawdown_bps_to_minimize"] < x["drawdown_bps_to_minimize"])
            if no_worse and strictly_better:
                dominated = True
                break
        item["pareto_optimal"] = not dominated
        if item["pareto_optimal"]:
            item["tier"] = "PARETO_FRONTIER_RESEARCH_PRIORITY"
    ranked.sort(key=lambda item: (
        item.get("priority_score") is None,
        -(item.get("priority_score") or 0.0),
        item["candidate_id"],
    ))
    return {
        "decision_authority": "CHIEF_RESEARCH_ARBITER",
        "candidates": ranked,
        "candidate_count": len(ranked),
        "pareto_frontier_count": sum(item.get("pareto_optimal", False) for item in ranked),
        "quota_policy": "NO_FORCED_SIGNAL_COUNT",
        "quality_quantity_policy": "RANK_ALL_EVIDENCE_BEARING_CANDIDATES; DO_NOT_DELETE_LOWER_RANKS",
        "final_action": "RESEARCH_PRIORITIZATION_ONLY",
        "signal_emission": "DISABLED",
        "production_execution": "DISABLED",
    }
