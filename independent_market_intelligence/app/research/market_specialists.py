"""Six independent market-domain specialist reports for the central brain.

All outputs are transparent evidence summaries. Missing external data is UNKNOWN,
never silently replaced by a guess. Scores are not probabilities.
"""
from __future__ import annotations

from statistics import mean, pstdev

SPECIALISTS = (
    "PRICE_STRUCTURE",
    "MACROECONOMICS",
    "NEWS_AND_EVENTS",
    "LIQUIDITY_MICROSTRUCTURE",
    "QUANTITATIVE_STATISTICS",
    "ADAPTIVE_MARKET_BEHAVIOR",
)


def _direction(value: float, epsilon: float = 1e-10) -> str:
    if value > epsilon:
        return "BUY"
    if value < -epsilon:
        return "SELL"
    return "NEUTRAL"


def _validated_external(record: dict | None, required: tuple[str, ...]) -> tuple[bool, str]:
    if not isinstance(record, dict):
        return False, "No independently validated source data was supplied."
    if not all(record.get(key) for key in ("source", "source_timestamp")):
        return False, "Source identity and timestamp are required."
    if not all(key in record for key in required):
        return False, "Required fields are missing; specialist abstains."
    return True, "Source metadata and required fields are present; freshness and provider authenticity still require verification."


def build_six_specialist_reports(context, features: dict,
                                 macro_context: dict | None = None,
                                 news_context: dict | None = None,
                                 microstructure_context: dict | None = None) -> list[dict]:
    closes = features["closes"]
    highs = features["highs"]
    lows = features["lows"]
    drift = features["drift_20"]
    direction = _direction(drift)

    prior_high = max(highs[-21:-1])
    prior_low = min(lows[-21:-1])
    breakout = "UPSIDE_BREAK" if closes[-1] > prior_high else (
        "DOWNSIDE_BREAK" if closes[-1] < prior_low else "NO_CONFIRMED_BREAK"
    )
    structure_score = round(min(100.0, 35 + 35 * context.trend_strength +
                                20 * context.directional_efficiency), 2)
    price_structure = {
        "specialist": SPECIALISTS[0], "status": "AVAILABLE",
        "directional_view": direction, "structure_score": structure_score,
        "breakout_state": breakout,
        "evidence": ["20-bar close structure", "20-bar directional efficiency",
                     "trend strength"],
        "caution": "A close beyond a range is a candidate breakout, not proof of acceptance or continuation.",
    }

    macro_ok, macro_reason = _validated_external(
        macro_context, ("policy_rate_differential", "yield_differential", "next_central_bank_event")
    )
    macro = {
        "specialist": SPECIALISTS[1], "status": "EVIDENCE_PENDING" if not macro_ok else "INPUTS_PRESENT_UNVERIFIED",
        "directional_view": "UNKNOWN", "evidence": [],
        "reason": macro_reason,
        "required_inputs": ["policy_rate_differential", "yield_differential",
                            "central-bank guidance", "rates repricing"],
    }

    news_ok, news_reason = _validated_external(
        news_context, ("events",)
    )
    news = {
        "specialist": SPECIALISTS[2], "status": "EVIDENCE_PENDING" if not news_ok else "INPUTS_PRESENT_UNVERIFIED",
        "directional_view": "UNKNOWN", "evidence": [],
        "reason": news_reason,
        "required_inputs": ["event timestamp", "currency", "impact", "consensus",
                            "actual", "surprise", "post-release price reaction"],
    }

    micro_ok, micro_reason = _validated_external(
        microstructure_context, ("spread_bps", "tick_volume", "liquidity_state")
    )
    micro = {
        "specialist": SPECIALISTS[3], "status": "EVIDENCE_PENDING" if not micro_ok else "INPUTS_PRESENT_UNVERIFIED",
        "directional_view": "UNKNOWN", "evidence": [],
        "reason": micro_reason,
        "required_inputs": ["spread", "tick volume or traded volume", "liquidity state",
                            "slippage observations"],
    }

    returns = [closes[i] / closes[i-1] - 1 for i in range(1, len(closes))]
    recent = returns[-20:]
    quant = {
        "specialist": SPECIALISTS[4], "status": "AVAILABLE",
        "directional_view": direction,
        "realized_volatility": round(pstdev(recent), 10) if len(recent) > 1 else 0.0,
        "mean_return": round(mean(recent), 10) if recent else 0.0,
        "atr_fraction": context.atr_fraction,
        "directional_efficiency": context.directional_efficiency,
        "evidence": ["OHLC-derived return distribution", "ATR-normalized movement",
                     "directional efficiency"],
        "caution": "Descriptive statistics only; no calibrated probability or significance claim.",
    }

    pressure_state = (
        "PANIC_OR_SHOCK_PROXY" if context.market_stress >= 80 else
        "FAILED_CHASE_OR_SWEEP_PROXY" if context.behavior == "EXPANSION_WITH_REJECTION" else
        "TREND_FOLLOWING_PRESSURE" if context.behavior == "DIRECTIONAL_IMPULSE" else
        "COMPRESSION_AND_WAIT" if context.behavior == "RANGE_COMPRESSION" else
        "INDECISION_OR_ROTATION"
    )
    adaptive = {
        "specialist": SPECIALISTS[5], "status": "AVAILABLE",
        "regime": context.regime, "behavior": context.behavior,
        "market_stress": context.market_stress,
        "market_pressure_state": pressure_state,
        "adaptation": (
            "REDUCE_EXPOSURE_AND_REQUIRE_STRONGER_EVIDENCE" if context.market_stress >= 65 else
            "PREFER_BREAKOUT_CONFIRMATION" if context.behavior == "RANGE_COMPRESSION" else
            "CHECK_REJECTION_BEFORE_CONTINUATION" if context.behavior == "EXPANSION_WITH_REJECTION" else
            "TRACK_TREND_PERSISTENCE" if context.behavior == "DIRECTIONAL_IMPULSE" else
            "MAINTAIN_MULTI_SCENARIO_MONITORING"
        ),
        "evidence": ["volatility regime", "range expansion/compression",
                     "momentum change", "wick rejection"],
        "caution": "Market-pressure proxy inferred from OHLC only; not a direct measure of trader emotions, positioning or order flow.",
    }
    return [price_structure, macro, news, micro, quant, adaptive]
