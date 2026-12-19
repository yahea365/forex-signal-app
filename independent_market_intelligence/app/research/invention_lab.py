"""Bounded hypothesis invention lab.

Generates falsifiable research ideas from observed context; it does not write or deploy
arbitrary code, and every proposal remains hypothesis-only until independently tested.
"""
from __future__ import annotations

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")


def invent_hypotheses(contexts: dict, features_by_symbol: dict,
                      cross_pair_context: dict, max_proposals: int = 24) -> list[dict]:
    if not 1 <= max_proposals <= 48:
        raise ValueError("max_proposals must be between 1 and 48")
    proposals = []

    def add(symbol, family, method, trigger, invalidation, rationale, tests):
        proposals.append({
            "hypothesis_id": f"{symbol}:{family}:{method}",
            "symbol": symbol,
            "family": family,
            "method": method,
            "trigger_hypothesis": trigger,
            "invalidation_hypothesis": invalidation,
            "rationale": rationale,
            "validation_plan": tests,
            "maturity": "HYPOTHESIS_ONLY",
            "operational_eligibility": "NOT_ELIGIBLE",
            "required_gates": ["mathematical", "statistical", "untouched_OOS",
                               "temporal_stability", "net_economic_after_costs"],
        })

    for symbol, context in contexts.items():
        features = features_by_symbol[symbol]
        if context.behavior == "RANGE_COMPRESSION":
            add(symbol, "SCALP", "VOLATILITY_COMPRESSION_BREAKOUT",
                "Trade only after a close beyond a pre-registered compression range with expansion confirmation.",
                "Close back inside the range or expansion fails within the pre-registered horizon.",
                "Compression may precede expansion; false-break frequency must be measured by session.",
                ["walk-forward breakout tests", "false-break rate", "spread/slippage sensitivity",
                 "separate London, New York and Asia results"])
            add(symbol, "SWING", "MULTI_SESSION_COMPRESSION_RELEASE",
                "Use higher-timeframe compression followed by a confirmed directional release.",
                "Price returns inside the compression structure or higher-timeframe context reverses.",
                "Aims to separate structural release from intraday noise.",
                ["multi-timeframe leakage audit", "regime-stratified OOS", "net expectancy by pair"])

        if context.behavior in ("EXPANSION_WITH_REJECTION", "WICK_REJECTION"):
            add(symbol, "FUTURE_TURNING_POINT", "FAILED_EXPANSION_REVERSAL",
                "Require range expansion, rejection wick and momentum deceleration before a reversal candidate.",
                "Price accepts beyond the rejection extreme or momentum resumes the prior trend.",
                "Tests whether failed continuation contains repeatable turning-point information.",
                ["turning-point timing error", "precision/recall at fixed alert budgets",
                 "adverse excursion and transaction-cost stress"])
            add(symbol, "SCALP", "LIQUIDITY_SWEEP_RECLAIM",
                "Require a sweep of a recent extreme followed by a close back within the prior range.",
                "Price holds outside the swept range or no reclaim occurs within the fixed window.",
                "OHLC is only a proxy for a liquidity sweep; tick/order-flow confirmation is required.",
                ["tick-level validation", "false-sweep rate", "execution and spread analysis"])

        if context.behavior == "DIRECTIONAL_IMPULSE":
            add(symbol, "SWING", "TREND_PULLBACK_REENTRY",
                "Wait for a controlled pullback within a persistent directional structure, then require renewed impulse.",
                "Structure breaks or pullback exceeds a volatility-normalized invalidation boundary.",
                "Attempts to retain trend participation without chasing extended candles.",
                ["pullback depth grid", "trend-age stratification", "net OOS return by session"])
            add(symbol, "MULTI_DAY", "VOLATILITY_NORMALIZED_TREND_CARRY",
                "Require persistent directional efficiency and stable volatility before multi-day continuation.",
                "Efficiency collapses, volatility shock occurs or structural trend invalidation is reached.",
                "Tests whether trend persistence survives beyond short-term momentum.",
                ["multiple holding horizons", "swap/financing inclusion", "regime transition stress"])

        if context.session == "LONDON_NEW_YORK_OVERLAP":
            add(symbol, "SCALP", "OVERLAP_SESSION_NORMALIZED_MOMENTUM",
                "Compare current momentum with the pair's own historical overlap-session distribution.",
                "Momentum falls below the pre-registered percentile or spread expands beyond its cost budget.",
                "Avoids assuming all sessions share the same volatility and execution profile.",
                ["session-specific baseline", "DST boundary tests", "pair-by-session untouched OOS"])

    consensus = cross_pair_context.get("consensus")
    if consensus in ("USD_STRONG", "USD_WEAK") and len(cross_pair_context.get("available_symbols", [])) >= 2:
        for symbol in contexts:
            add(symbol, "SWING", "CROSS_PAIR_USD_CONTEXT_CONFIRMATION",
                f"Use {consensus} agreement as a supporting context feature, never as a standalone entry.",
                "Cross-pair agreement breaks down or pair-specific structure contradicts the setup.",
                "Tests whether shared-USD context improves calibration without suppressing valid pair-specific opportunities.",
                ["leave-one-pair-out tests", "correlation/regime stability", "incremental value versus pair-only baseline"])

    unique = []
    seen = set()
    for proposal in proposals:
        key = proposal["hypothesis_id"]
        if key not in seen:
            unique.append(proposal)
            seen.add(key)
        if len(unique) >= max_proposals:
            break
    return unique
