"""Six independent market-domain specialist reports for the central brain.

All outputs are transparent evidence summaries. Missing external data is UNKNOWN,
never silently replaced by a guess. Scores are not probabilities.
"""
from __future__ import annotations

from datetime import datetime
from math import isfinite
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


def _validated_external(record: dict | None, required: tuple[str, ...],
                         as_of_timestamp: str | None = None) -> tuple[bool, str]:
    if not isinstance(record, dict):
        return False, "No independently validated source data was supplied."
    if not all(record.get(key) for key in ("source", "source_timestamp")):
        return False, "Source identity and timestamp are required."
    try:
        timestamp = datetime.fromisoformat(str(record["source_timestamp"]).replace("Z", "+00:00"))
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            return False, "Source timestamp must include a timezone."
        if as_of_timestamp is not None:
            as_of = datetime.fromisoformat(str(as_of_timestamp).replace("Z", "+00:00"))
            if as_of.tzinfo is None or as_of.utcoffset() is None:
                return False, "Market snapshot as-of timestamp must include a timezone."
            if timestamp > as_of:
                return False, "External evidence is newer than the market snapshot; rejected to prevent lookahead."
    except ValueError:
        return False, "Source and market as-of timestamps must be timezone-aware ISO-8601."
    if not all(key in record for key in required):
        return False, "Required fields are missing; specialist abstains."
    return True, "Source metadata and required fields are present; authenticity and domain-specific freshness still require verification."


def _finite_number(record: dict, key: str) -> float | None:
    value = record.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        return None
    return float(value)


def _macro_direction(record: dict, symbol: str) -> tuple[str, str]:
    policy = _finite_number(record, "policy_rate_differential")
    yields = _finite_number(record, "yield_differential")
    if policy is None or yields is None:
        return "UNKNOWN", "Rate differentials must be finite numeric values."
    if policy == 0 or yields == 0 or (policy > 0) != (yields > 0):
        return "NEUTRAL", "Policy-rate and yield differentials are neutral or divergent."
    return ("BUY" if policy > 0 else "SELL"), (
        "Base-minus-quote policy-rate and yield differentials point in the same direction."
    )


def _news_direction(record: dict, symbol: str, as_of_timestamp: str | None = None) -> tuple[str, float, list[str]]:
    events = record.get("events")
    if not isinstance(events, list):
        return "UNKNOWN", 0.0, ["events must be a list."]
    base, quote = symbol[:3], symbol[3:]
    source_time = datetime.fromisoformat(str(record["source_timestamp"]).replace("Z", "+00:00"))
    as_of = (datetime.fromisoformat(str(as_of_timestamp).replace("Z", "+00:00"))
             if as_of_timestamp is not None else source_time)
    cutoff = min(source_time, as_of)
    weighted_surprise = 0.0
    used = []
    for event in events:
        if not isinstance(event, dict):
            continue
        currency = str(event.get("currency") or "").upper()
        impact = str(event.get("impact") or "").upper()
        actual = _finite_number(event, "actual")
        consensus = _finite_number(event, "consensus")
        try:
            event_time = datetime.fromisoformat(str(event.get("actual_published_at") or "").replace("Z", "+00:00"))
            if event_time.tzinfo is None or event_time.utcoffset() is None:
                continue
        except ValueError:
            continue
        if event_time > cutoff or currency not in {base, quote} or impact not in {"HIGH", "MEDIUM"}:
            continue
        if actual is None or consensus is None:
            continue
        surprise = actual - consensus
        weight = 2.0 if impact == "HIGH" else 1.0
        surprise_sign = 1.0 if surprise > 0 else -1.0 if surprise < 0 else 0.0
        weighted_surprise += (1.0 if currency == base else -1.0) * surprise_sign * weight
        used.append(f"{currency}_{impact}_SURPRISE_{'POSITIVE' if surprise > 0 else 'NEGATIVE' if surprise < 0 else 'FLAT'}")
    if not used:
        return "UNKNOWN", 0.0, ["No released HIGH/MEDIUM event with numeric actual and consensus for either pair currency."]
    return ("BUY" if weighted_surprise > 0 else "SELL" if weighted_surprise < 0 else "NEUTRAL"), weighted_surprise, used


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

    as_of_timestamp = features.get("as_of_timestamp")
    macro_ok, macro_reason = _validated_external(
        macro_context, ("policy_rate_differential", "yield_differential", "next_central_bank_event"),
        as_of_timestamp,
    )
    macro_view, macro_view_reason = _macro_direction(macro_context or {}, context.symbol) if macro_ok else ("UNKNOWN", macro_reason)
    macro = {
        "specialist": SPECIALISTS[1], "status": "EVIDENCE_PENDING" if not macro_ok else "INPUTS_PRESENT_UNVERIFIED",
        "directional_view": macro_view,
        "evidence": ["base-minus-quote policy-rate differential", "base-minus-quote yield differential"] if macro_ok else [],
        "reason": macro_view_reason if macro_ok else macro_reason,
        "source": (macro_context or {}).get("source") if macro_ok else None,
        "source_timestamp": (macro_context or {}).get("source_timestamp") if macro_ok else None,
        "required_inputs": ["policy_rate_differential", "yield_differential",
                            "central-bank guidance", "rates repricing"],
        "caution": "Provisional sign analysis only; source authenticity, freshness, revisions and causal market repricing remain unverified.",
    }

    news_ok, news_reason = _validated_external(
        news_context, ("events",), as_of_timestamp
    )
    news_view, news_score, news_evidence = _news_direction(
        news_context or {}, context.symbol, as_of_timestamp
    ) if news_ok else ("UNKNOWN", 0.0, [])
    news = {
        "specialist": SPECIALISTS[2], "status": "EVIDENCE_PENDING" if not news_ok else "INPUTS_PRESENT_UNVERIFIED",
        "directional_view": news_view, "weighted_surprise_proxy": round(news_score, 8),
        "evidence": news_evidence,
        "reason": news_reason if news_view == "UNKNOWN" else "Released event surprises were mapped to base/quote currency exposure.",
        "source": (news_context or {}).get("source") if news_ok else None,
        "source_timestamp": (news_context or {}).get("source_timestamp") if news_ok else None,
        "required_inputs": ["event timestamp", "currency", "impact", "consensus",
                            "actual", "surprise", "post-release price reaction"],
        "event_state": (news_context or {}).get("event_state", {"state": "UNKNOWN"}),
        "news_tool_policy": ((news_context or {}).get("event_state") or {}).get("news_tool_policy", "BLOCKED"),
        "normal_market_tool_policy": ((news_context or {}).get("event_state") or {}).get("normal_market_tool_policy", "BLOCKED"),
        "caution": "Unstandardized surprise sign proxy; no historical surprise normalization or causal post-release attribution.",
    }

    micro_ok, micro_reason = _validated_external(
        microstructure_context, ("spread_bps", "tick_volume", "liquidity_state"),
        as_of_timestamp,
    )
    spread = _finite_number(microstructure_context or {}, "spread_bps") if micro_ok else None
    tick_volume = _finite_number(microstructure_context or {}, "tick_volume") if micro_ok else None
    imbalance = _finite_number(microstructure_context or {}, "order_flow_imbalance") if micro_ok else None
    liquidity_state = (microstructure_context or {}).get("liquidity_state")
    micro_valid = (micro_ok and spread is not None and spread >= 0 and
                   tick_volume is not None and tick_volume >= 0 and
                   isinstance(liquidity_state, str) and bool(liquidity_state.strip()) and
                   (imbalance is None or -1.0 <= imbalance <= 1.0))
    micro_view = ("BUY" if imbalance > 0.02 else "SELL" if imbalance < -0.02 else "NEUTRAL") if micro_valid and imbalance is not None else "UNKNOWN"
    micro = {
        "specialist": SPECIALISTS[3], "status": "EVIDENCE_PENDING" if not micro_valid else "INPUTS_PRESENT_UNVERIFIED",
        "directional_view": micro_view, "spread_bps": spread, "tick_volume": tick_volume,
        "liquidity_state": (microstructure_context or {}).get("liquidity_state") if micro_valid else None,
        "order_flow_imbalance": imbalance,
        "evidence": ["spread and tick-volume quality context"] + (["supplied order-flow imbalance sign"] if imbalance is not None else []) if micro_valid else [],
        "reason": ("Order-flow imbalance is absent; the specialist abstains directionally." if micro_valid and imbalance is None
                   else micro_reason if not micro_valid else "Supplied microstructure fields passed basic numeric validation."),
        "source": (microstructure_context or {}).get("source") if micro_valid else None,
        "source_timestamp": (microstructure_context or {}).get("source_timestamp") if micro_valid else None,
        "required_inputs": ["spread", "tick volume or traded volume", "liquidity state",
                            "slippage observations", "optional signed order-flow imbalance"],
        "caution": "Inputs are unverified and broker-specific; tick volume alone is not order-book depth or executable liquidity.",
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
