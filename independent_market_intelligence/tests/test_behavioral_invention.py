"""Market behavior, adaptive research and hypothesis-generation primitives.

This is a constrained research invention lab, not autonomous arbitrary-code execution.
Generated strategies are proposals and remain shadow-only until independent validation.
"""
from __future__ import annotations

from itertools import product
from typing import Any

BEHAVIOR_LABELS = {
    "RANGE_COMPRESSION", "DIRECTIONAL_IMPULSE", "WICK_REJECTION",
    "EXPANSION_WITH_REJECTION", "CHOPPY_ROTATION", "MIXED_TRANSITION",
}
HORIZONS = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
GATES = ["mathematical", "statistical", "untouched_OOS", "temporal_stability",
         "net_economic_after_costs"]


def market_behavior_features(candles: list[dict]) -> dict[str, float | str]:
    """Explainable OHLC behavior proxies; never labels trader emotion as fact."""
    if len(candles) < 40:
        raise ValueError("at least 40 candles required")
    close = [float(x["close"]) for x in candles]
    opn = [float(x["open"]) for x in candles]
    high = [float(x["high"]) for x in candles]
    low = [float(x["low"]) for x in candles]
    if any(min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h)
           for o, h, l, c in zip(opn, high, low, close)):
        raise ValueError("invalid OHLC values")
    ranges = [high[i] - low[i] for i in range(len(close))]
    recent_range = sum(ranges[-8:]) / 8
    prior_range = sum(ranges[-32:-8]) / 24
    range_ratio = recent_range / max(prior_range, 1e-12)
    last_range = max(ranges[-1], 1e-12)
    body_ratio = abs(close[-1] - opn[-1]) / last_range
    close_location = (close[-1] - low[-1]) / last_range
    upper_wick = high[-1] - max(opn[-1], close[-1])
    lower_wick = min(opn[-1], close[-1]) - low[-1]
    wick_rejection = max(upper_wick, lower_wick) / last_range
    returns = [close[i] / close[i-1] - 1 for i in range(1, len(close))]
    directional_path = sum(abs(x) for x in returns[-20:])
    net_move = close[-1] / close[-21] - 1
    efficiency = abs(net_move) / max(directional_path, 1e-12)
    recent_momentum = close[-1] / close[-6] - 1
    previous_momentum = close[-6] / close[-11] - 1
    momentum_shift = recent_momentum - previous_momentum
    if range_ratio >= 1.8 and body_ratio < 0.35:
        behavior = "EXPANSION_WITH_REJECTION"
    elif range_ratio <= 0.65:
        behavior = "RANGE_COMPRESSION"
    elif wick_rejection >= 0.62:
        behavior = "WICK_REJECTION"
    elif efficiency >= 0.55 and abs(net_move) >= 0.002:
        behavior = "DIRECTIONAL_IMPULSE"
    elif efficiency <= 0.22:
        behavior = "CHOPPY_ROTATION"
    else:
        behavior = "MIXED_TRANSITION"
    return {
        "behavior": behavior, "range_ratio": round(range_ratio, 5),
        "body_ratio": round(body_ratio, 5), "close_location": round(close_location, 5),
        "wick_rejection": round(wick_rejection, 5), "directional_efficiency": round(efficiency, 5),
        "momentum_shift": round(momentum_shift, 8), "net_move_20": round(net_move, 8),
        "recent_range": round(recent_range, 8), "prior_range": round(prior_range, 8),
        "interpretation_limit": "OHLC behavior proxies only; no direct trader emotion, positioning, order flow or market-maker intent.",
    }


def propose_adaptive_hypotheses(
    symbol: str, behavior: dict[str, Any], session: str,
    regime: str, horizons: tuple[str, ...] = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"),
) -> dict:
    """Invent falsifiable behavior-conditioned candidates without operational promotion."""
    symbol = symbol.upper()
    if symbol not in {"EURUSD", "GBPUSD", "USDJPY"}:
        raise ValueError("unsupported symbol")
    if behavior.get("behavior") not in BEHAVIOR_LABELS:
        raise ValueError("unknown behavior label")
    if any(h not in HORIZONS for h in horizons):
        raise ValueError("unknown family/horizon")
    b = behavior["behavior"]
    ideas = []
    if b == "RANGE_COMPRESSION":
        ideas.extend([
            ("COMPRESSION_BREAKOUT_CONFIRMATION", "Require close outside a pre-defined range and expanding ATR-normalized movement.", "Breakout returns into the prior range."),
            ("FALSE_BREAK_AND_RECLAIM", "Detect close beyond range followed by quick reclaim; treat as reversal candidate.", "Price holds outside the range for the pre-registered acceptance window."),
        ])
    if b in ("WICK_REJECTION", "EXPANSION_WITH_REJECTION"):
        ideas.extend([
            ("REJECTION_WITH_MOMENTUM_DECELERATION", "Require rejection extreme plus momentum slowdown before contrarian candidate.", "A new impulse accepts beyond rejection extreme."),
            ("SWEEP_RECLAIM_PROXY", "Label a local extreme sweep and close back inside as a proxy; require tick validation.", "Close accepts beyond the swept extreme."),
        ])
    if b == "DIRECTIONAL_IMPULSE":
        ideas.extend([
            ("TREND_PULLBACK_REENTRY", "Enter research candidate only after pullback and renewed impulse, not impulse chase.", "Structure breaks or normalized pullback threshold exceeded."),
            ("TREND_AGE_DECAY", "Test if continuation edge decays with trend age and volatility expansion.", "No stable age-dependent edge in untouched OOS."),
        ])
    if b in ("CHOPPY_ROTATION", "MIXED_TRANSITION"):
        ideas.extend([
            ("RANGE_EDGE_MEAN_REVERSION", "Test edge-only fades with volatility-scaled target and explicit stop.", "Range expands or edge fails net of costs."),
            ("TRANSITION_REGIME_DETECTION", "Compare early regime-change features against baseline with fixed false-alarm budget.", "No improvement in OOS detection lead time and false alarms."),
        ])
    if session == "LONDON_NEW_YORK_OVERLAP":
        ideas.append(("OVERLAP_COST_NORMALIZED_MOMENTUM", "Normalize momentum by pair/session baseline and live spread budget.", "Spread-adjusted OOS edge disappears."))
    proposals = []
    for family, method in product(horizons, ideas):
        name, trigger, invalidation = method
        proposals.append({
            "proposal_id": f"{symbol}:{family}:{name}",
            "symbol": symbol, "family": family, "method": name,
            "behavior_context": b, "session": session, "regime": regime,
            "trigger_hypothesis": trigger, "invalidation_hypothesis": invalidation,
            "counter_hypotheses": ["Random-walk/no-edge baseline", "Spread and slippage explain apparent edge",
                                  "Regime label is unstable or leaks future information"],
            "required_tests": ["pre-registered event definition", "chronological walk-forward",
                               "untouched OOS", "multiple-testing correction",
                               "net economics after spread/commission/slippage/swap"],
            "required_gates": GATES.copy(),
            "maturity": "HYPOTHESIS_ONLY", "operational_eligibility": "NOT_ELIGIBLE",
            "model_change_authorized": False,
        })
    return {
        "status": "BOUNDED_RESEARCH_INVENTION",
        "proposal_count": len(proposals), "proposals": proposals,
        "adaptation_policy": "Behavior-conditioned research priorities only; no unvalidated threshold or live strategy changes.",
        "autonomous_code_execution": False,
    }


def test_behavior_features_reject_nan_and_infinite_market_values():
    rows=candles(60)
    rows[10]["close"]=float("nan")
    with pytest.raises(ValueError,match="invalid OHLC"):
        market_behavior_features(rows)
    rows=candles(60)
    rows[10]["high"]=float("inf")
    with pytest.raises(ValueError,match="invalid OHLC"):
        market_behavior_features(rows)
