"""Constrained research invention: generate falsifiable hypothesis DSL, never executable code.

The generator searches a finite, versioned grammar of feature relationships. Every
proposal is a research hypothesis; it cannot emit a live signal or alter an engine.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
GRAMMAR_VERSION = "imi-hypothesis-grammar-v1"

# The DSL names refer to features that a future, separately validated evaluator
# must compute from timestamp-safe OHLC data. No Python or SQL is generated.
TEMPLATES: dict[str, tuple[dict[str, Any], ...]] = {
    "SCALP": (
        {"name": "momentum_volatility_confirmation", "expression": "SIGN(momentum(short_window)) * INDICATOR(momentum(short_window) > 0 AND volatility(short_window) >= rolling_quantile(volatility, q))", "expected": "Short-horizon directional continuation is stronger when realized volatility confirms momentum."},
        {"name": "micro_pullback_reentry", "expression": "TREND(medium_window) AND PULLBACK_TO(ema(short_window)) AND MOMENTUM_REACCELERATES(short_window)", "expected": "Trend-aligned pullbacks with renewed short momentum outperform immediate continuation entries after costs."},
        {"name": "range_edge_reversal", "expression": "RANGE_POSITION(short_window) <= lower_quantile OR RANGE_POSITION(short_window) >= upper_quantile; CONFIRMATION = MOMENTUM_SIGN_CHANGE", "expected": "Confirmed reversals near recent range extremes have positive net expectancy."},
        {"name": "volatility_squeeze_release", "expression": "VOLATILITY(short_window) <= rolling_quantile(VOLATILITY, q_low) AND BREAKOUT(range_window) AND VOLUME_PROXY_INCREASES", "expected": "Breakouts following compressed volatility are more persistent than unconditional breakouts."},
        {"name": "noise_adjusted_momentum", "expression": "MOMENTUM(short_window) / MAX(REALIZED_VOLATILITY(short_window), epsilon) > threshold", "expected": "Volatility-normalized momentum reduces false positives without eliminating net edge."},
        {"name": "multi_scale_momentum_agreement", "expression": "SIGN(MOMENTUM(short_window)) == SIGN(MOMENTUM(medium_window)) AND ABS(MOMENTUM(short_window)) > threshold", "expected": "Short entries aligned with medium momentum have better net outcomes than short momentum alone."},
        {"name": "jump_filtered_continuation", "expression": "MOMENTUM(short_window) AND NOT EXTREME_RETURN(jump_threshold) AND SPREAD_WITHIN_LIMIT", "expected": "Filtering isolated jumps and excessive spread improves realized execution-adjusted expectancy."},
        {"name": "time_of_day_conditioned_edge", "expression": "MOMENTUM(short_window) AND SESSION_LIQUIDITY(session) >= minimum_liquidity", "expected": "A stable session-conditioned effect survives out-of-sample and multiple-testing correction."},
    ),
    "SWING": (
        {"name": "trend_pullback_structure", "expression": "TREND(medium_window) AND PULLBACK_TO(ema(long_window)) AND STRUCTURE_HOLDS", "expected": "Structured pullbacks in established trends improve swing entry efficiency."},
        {"name": "range_break_retest", "expression": "BREAKOUT(range_window) AND RETEST(level, tolerance) AND CLOSE_RECLAIMS(level)", "expected": "Confirmed retests outperform first-touch breakout entries after transaction costs."},
        {"name": "volatility_regime_trend", "expression": "TREND(medium_window) AND VOLATILITY_REGIME(long_window) == EXPANSION", "expected": "Trend continuation differs materially across volatility regimes."},
        {"name": "mean_reversion_after_extension", "expression": "ABS(PRICE_ZSCORE(long_window)) >= extreme AND MOMENTUM_DECELERATES", "expected": "Extreme extensions with decelerating momentum predict a short-lived correction."},
        {"name": "cross_horizon_alignment", "expression": "SIGN(MOMENTUM(medium_window)) == SIGN(MOMENTUM(long_window)) AND PULLBACK_CONFIRMED", "expected": "Cross-horizon agreement improves swing stability over a single-horizon trend rule."},
        {"name": "structure_volatility_stop_distance", "expression": "ENTRY_AT(structure_level) AND STOP_DISTANCE = MAX(ATR(medium_window), STRUCTURE_INVALIDATION_DISTANCE)", "expected": "Volatility- and structure-aware invalidation improves net expectancy and drawdown."},
        {"name": "change_point_reassessment", "expression": "CHANGEPOINT_PROBABILITY(long_window) >= threshold AND TREND_RECONFIRMED(medium_window)", "expected": "Requiring trend re-confirmation after a change-point alert reduces premature reversals."},
        {"name": "carry_cost_conditioned_swing", "expression": "TREND(medium_window) AND EXPECTED_MOVE(long_window) > ALL_IN_CARRY_AND_EXECUTION_COST", "expected": "Filtering trades whose expected move cannot cover holding costs improves net returns."},
    ),
    "MULTI_DAY": (
        {"name": "persistent_drift_quality", "expression": "DRIFT(long_window) / MAX(REALIZED_VOLATILITY(long_window), epsilon) >= threshold AND TREND_STABILITY >= minimum", "expected": "Persistent volatility-adjusted drift has positive net expectancy on untouched multi-day holdouts."},
        {"name": "macro_proxy_regime_alignment", "expression": "PRICE_TREND(long_window) AND CROSS_ASSET_CONTEXT_CONFIRMS AND DATA_ASOF_VALID", "expected": "As-of-valid cross-asset context adds incremental information beyond price-only trend."},
        {"name": "volatility_targeted_trend", "expression": "TREND(long_window) AND POSITION_SCALE = TARGET_VOLATILITY / FORECAST_VOLATILITY", "expected": "Volatility scaling improves risk-adjusted outcomes without introducing leverage assumptions."},
        {"name": "slow_trend_acceleration", "expression": "MOMENTUM(long_window) > threshold AND MOMENTUM_SLOPE(long_window) > 0", "expected": "Acceleration in persistent drift adds information beyond trend level."},
        {"name": "drawdown_recovery_confirmation", "expression": "TREND(long_window) AND DRAWDOWN_FROM_PEAK <= limit AND RECOVERY_STRUCTURE_CONFIRMED", "expected": "Confirmed recoveries within long trends outperform unconditional dip buying."},
        {"name": "regime_persistence_filter", "expression": "PERSISTENCE_PROBABILITY(regime_model, long_window) >= threshold AND MODEL_FIT_TRAIN_ONLY", "expected": "Regime persistence improves multi-day selection after accounting for model uncertainty."},
        {"name": "cost_horizon_efficiency", "expression": "EXPECTED_ABSOLUTE_MOVE(long_window) / ALL_IN_COST >= minimum_ratio", "expected": "A predeclared move-to-cost threshold improves net economic validity."},
        {"name": "trend_exhaustion_exit", "expression": "TREND(long_window) AND MOMENTUM_DIVERGENCE AND VOLATILITY_SPIKE", "expected": "Exhaustion evidence improves exit timing without hindsight leakage."},
    ),
    "FUTURE_TURNING_POINT": (
        {"name": "multi_scale_inflection", "expression": "SIGN(MOMENTUM(short_window)) != SIGN(MOMENTUM(medium_window)) AND INFLECTION_CONFIRMED", "expected": "A confirmed multi-scale momentum inflection predicts a directional turning region."},
        {"name": "volatility_adjusted_exhaustion", "expression": "PRICE_EXTENSION(long_window) >= threshold AND MOMENTUM_DECELERATION AND VOLATILITY_ADJUSTED", "expected": "Volatility-adjusted exhaustion identifies turning regions earlier without excessive false alarms."},
        {"name": "change_point_reversal_confirmation", "expression": "CHANGEPOINT_PROBABILITY(medium_window) >= threshold AND STRUCTURE_BREAK_CONFIRMED", "expected": "Change-point evidence plus price-structure confirmation predicts turning points better than either alone."},
        {"name": "failed_breakout_reversal", "expression": "BREAKOUT(range_window) AND CLOSE_RETURNS_INSIDE(range) AND FOLLOW_THROUGH_FAILS", "expected": "Failed breakouts predict reversal more reliably than simple range-edge touches."},
        {"name": "divergence_with_trigger", "expression": "PRICE_MAKES_EXTREME AND OSCILLATOR_DIVERGENCE AND REVERSAL_TRIGGER_CONFIRMED", "expected": "Divergence becomes useful only when paired with a predeclared trigger and costs."},
        {"name": "support_resistance_confluence", "expression": "DISTANCE_TO_LEVEL(support_or_resistance) <= tolerance AND MOMENTUM_TURNS AND LEVEL_IS_ASOF_VALID", "expected": "Confluence with independently defined levels improves turning-point precision."},
        {"name": "tail_reversal_hazard", "expression": "TAIL_EVENT_PROBABILITY >= threshold AND POST_EVENT_STABILIZATION AND NO_LOOKAHEAD", "expected": "Post-tail stabilization contains incremental turning-point information beyond the tail event itself."},
        {"name": "turning_point_uncertainty_band", "expression": "P(TURN_WITHIN(horizon)) >= threshold AND PREDICTION_INTERVAL_WIDTH <= maximum_width", "expected": "Probability forecasts with bounded uncertainty identify actionable turning windows more reliably than point estimates."},
    ),
}

WINDOWS = {
    "SCALP": {"short_window": [3, 5, 8], "medium_window": [12, 20], "long_window": [30]},
    "SWING": {"short_window": [5, 8], "medium_window": [20, 30], "long_window": [60, 90]},
    "MULTI_DAY": {"short_window": [10, 20], "medium_window": [30, 60], "long_window": [90, 120, 180]},
    "FUTURE_TURNING_POINT": {"short_window": [3, 5, 8], "medium_window": [12, 20, 30], "long_window": [60]},
}


# Explicitly executable baseline hypotheses. These are deliberately narrow:
# the expression and execution binding describe the same single-window momentum
# rule; richer templates remain specification-only until their operators exist.
for _family in FAMILIES:
    TEMPLATES[_family] = TEMPLATES[_family] + ({
        "name": "bounded_momentum_baseline",
        "expression": "MOMENTUM(short_window) >= threshold OR MOMENTUM(short_window) <= -threshold",
        "expected": "A bounded single-window momentum baseline provides a transparent comparator for richer family-specific hypotheses.",
        "sandbox_binding": {
            "operator": "momentum_threshold",
            "window_parameter": "short_window",
            "threshold_bps": 5.0,
            "hold_bars": 1,
        },
    },)


def generate_inventions(family: str | None = None, limit: int = 32) -> list[dict[str, Any]]:
    """Return deterministic, bounded hypotheses without starving later families.

    With no family selected, proposals are interleaved by template position so
    a global limit is distributed across all four families. A family-scoped
    request preserves that family's declared template order.
    """
    if family is not None:
        family = family.upper()
        if family not in FAMILIES:
            raise ValueError("unknown research family")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 32:
        raise ValueError("limit must be an integer between 1 and 32")

    selected = (family,) if family else FAMILIES
    proposals: list[dict[str, Any]] = []
    template_rows = [
        (family_name, template)
        for index in range(max(len(TEMPLATES[name]) for name in selected))
        for family_name in selected
        for template in TEMPLATES[family_name][index:index + 1]
    ]
    for family_name, template in template_rows:
        spec = {
            "grammar_version": GRAMMAR_VERSION,
            "family": family_name,
            "name": template["name"],
            "expression_dsl": template["expression"],
            "parameter_space": WINDOWS[family_name],
            "falsifiable_hypothesis": template["expected"],
            "required_controls": [
                "chronological purged walk-forward split",
                "untouched temporal holdout",
                "spread commission slippage and swap",
                "baseline and ablation comparison",
                "multiple-testing correction",
                "as-of timestamp and no-lookahead audit",
            ],
            "acceptance_gates": [
                "mathematical_validity",
                "statistical_validity",
                "data_sufficiency",
                "temporal_oos",
                "net_economic_validity",
            ],
            "execution_status": "SANDBOX_COMPILABLE_RESEARCH_ONLY" if "sandbox_binding" in template else "SPECIFICATION_ONLY_NOT_EXECUTABLE",
            "sandbox_binding": template.get("sandbox_binding"),
            "promotion_status": "FORBIDDEN_PENDING_ALL_FIVE_GATES_AND_INDEPENDENT_REVIEW",
        }
        canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        spec["invention_id"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        proposals.append(spec)
        if len(proposals) >= limit:
            break
    return proposals
