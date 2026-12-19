"""Central market-intelligence brain: adaptive context, family independence and path scenarios.

Research-only: scores are evidence scores, never calibrated probabilities. No execution.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from statistics import median
from math import isfinite
from typing import Any
from zoneinfo import ZoneInfo
from app.research.market_specialists import build_six_specialist_reports
from app.research.invention_lab import invent_hypotheses
from app.research.behavioral_invention import market_behavior_features, propose_adaptive_hypotheses
from app.research.decision_engine import arbitrate_all_families

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
SUPPORTED_SYMBOLS = ("EURUSD", "GBPUSD", "USDJPY")
SESSION_ZONES = {
    "ASIA": ("Asia/Tokyo", 9, 18),
    "LONDON": ("Europe/London", 8, 17),
    "NEW_YORK": ("America/New_York", 8, 17),
}


@dataclass(frozen=True)
class MarketContext:
    symbol: str
    session: str
    regime: str
    volatility_pct: float
    trend_strength: float
    directional_efficiency: float
    atr_fraction: float
    observations: int
    market_stress: float
    behavior: str


@dataclass(frozen=True)
class FamilyAssessment:
    family: str
    direction: str
    evidence_score: float
    threshold: float
    disposition: str
    reasons: tuple[str, ...]


def _timestamp(value: Any) -> datetime:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not isfinite(float(value)):
            raise ValueError("candle timestamp must be finite")
        try:
            return datetime.fromtimestamp(float(value), timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise ValueError("candle timestamp is outside the supported datetime range") from exc
    if not isinstance(value, str):
        raise ValueError("candle timestamp must be ISO-8601 or Unix seconds")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("candle timestamp must include timezone")
    return parsed


def market_session(timestamp: Any) -> str:
    """DST-aware session label; overlap is reported explicitly."""
    instant = _timestamp(timestamp)
    active = []
    for name, (zone_name, start, end) in SESSION_ZONES.items():
        local = instant.astimezone(ZoneInfo(zone_name))
        if start <= local.hour < end:
            active.append(name)
    if "LONDON" in active and "NEW_YORK" in active:
        return "LONDON_NEW_YORK_OVERLAP"
    if active:
        return active[0]
    return "ROLLOVER_OR_QUIET"


def _validated_closes(candles: list[dict]) -> tuple[list[float], list[float], list[float], list[float]]:
    if len(candles) < 60:
        raise ValueError("at least 60 candles are required for central-brain context")
    opens, highs, lows, closes = [], [], [], []
    previous = None
    for i, candle in enumerate(candles):
        values = [candle.get(k) for k in ("open", "high", "low", "close")]
        if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not isfinite(float(v)) or v <= 0 for v in values):
            raise ValueError(f"invalid OHLC values at candle {i}")
        o, h, l, c = map(float, values)
        if h < max(o, c, l) or l > min(o, c, h):
            raise ValueError(f"invalid OHLC range at candle {i}")
        ts = _timestamp(candle.get("timestamp"))
        if previous is not None and ts <= previous:
            raise ValueError("candle timestamps must be strictly increasing")
        previous = ts
        opens.append(o); highs.append(h); lows.append(l); closes.append(c)
    return opens, highs, lows, closes


def _atr(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> float:
    tr = []
    for i in range(1, len(closes)):
        tr.append(max(highs[i] - lows[i], abs(highs[i] - closes[i-1]), abs(lows[i] - closes[i-1])))
    return sum(tr[-period:]) / min(period, len(tr))


def analyze_context(symbol: str, candles: list[dict]) -> tuple[MarketContext, dict]:
    symbol = symbol.upper()
    if symbol not in SUPPORTED_SYMBOLS:
        raise ValueError(f"unsupported symbol: {symbol}")
    opens, highs, lows, closes = _validated_closes(candles)
    atr = _atr(highs, lows, closes)
    atr_fraction = atr / closes[-1]
    returns = [abs(closes[i] / closes[i-1] - 1) for i in range(1, len(closes))]
    recent_vol = median(returns[-14:])
    baseline_vol = median(returns[-50:-14])
    vol_pct = 500.0 if baseline_vol == 0 and recent_vol > 0 else (
        min(500.0, max(0.0, 100.0 * recent_vol / baseline_vol)) if baseline_vol else 0.0
    )
    drift = closes[-1] / closes[-21] - 1
    path = sum(abs(closes[i] / closes[i-1] - 1) for i in range(len(closes)-20, len(closes)))
    efficiency = min(1.0, abs(drift) / path) if path else 0.0
    trend_strength = min(1.0, abs(drift) / max(atr_fraction * 4, 1e-12))
    if vol_pct >= 160:
        regime = "HIGH_VOLATILITY"
    elif vol_pct <= 55:
        regime = "LOW_VOLATILITY"
    elif efficiency >= 0.55 and trend_strength >= 0.35:
        regime = "TRENDING"
    elif efficiency <= 0.22:
        regime = "RANGING"
    else:
        regime = "TRANSITIONAL"
    recent_ranges = [highs[i] - lows[i] for i in range(-10, 0)]
    prior_ranges = [highs[i] - lows[i] for i in range(-30, -10)]
    range_ratio = (median(recent_ranges) / max(median(prior_ranges), 1e-12))
    body = abs(closes[-1] - opens[-1])
    last_range = max(highs[-1] - lows[-1], 1e-12)
    body_ratio = body / last_range
    close_location = (closes[-1] - lows[-1]) / last_range
    upper_wick = highs[-1] - max(opens[-1], closes[-1])
    lower_wick = min(opens[-1], closes[-1]) - lows[-1]
    wick_rejection = max(upper_wick, lower_wick) / last_range
    prior_drift = closes[-6] / closes[-11] - 1
    momentum_shift = (closes[-1] / closes[-6] - 1) - prior_drift
    market_stress = min(100.0, max(0.0, (vol_pct - 100.0) * 0.5 + max(0.0, range_ratio - 1.0) * 25.0))
    if range_ratio >= 1.8 and body_ratio < 0.35:
        behavior = "EXPANSION_WITH_REJECTION"
    elif range_ratio <= 0.65:
        behavior = "RANGE_COMPRESSION"
    elif wick_rejection >= 0.62:
        behavior = "WICK_REJECTION"
    elif efficiency >= 0.55 and trend_strength >= 0.35:
        behavior = "DIRECTIONAL_IMPULSE"
    elif efficiency <= 0.22:
        behavior = "CHOPPY_ROTATION"
    else:
        behavior = "MIXED_TRANSITION"
    ctx = MarketContext(symbol, market_session(candles[-1]["timestamp"]), regime,
                        round(vol_pct, 3), round(trend_strength, 4),
                        round(efficiency, 4), round(atr_fraction, 8), len(candles),
                        round(market_stress, 2), behavior)
    features = {"closes": closes, "highs": highs, "lows": lows, "opens": opens,
                "as_of_timestamp": _timestamp(candles[-1]["timestamp"]).isoformat(),
                "atr": atr, "drift_5": closes[-1]/closes[-6]-1,
                "drift_20": drift, "prior_drift_5": prior_drift,
                "momentum_shift": momentum_shift, "range_ratio": range_ratio,
                "body_ratio": body_ratio, "close_location": close_location,
                "wick_rejection": wick_rejection, "efficiency": efficiency,
                "trend_strength": trend_strength}
    return ctx, features


def _family_assessment(family: str, context: MarketContext, f: dict) -> FamilyAssessment:
    d5, d20 = f["drift_5"], f["drift_20"]
    reasons = [f"regime={context.regime}", f"session={context.session}", f"behavior={context.behavior}", f"market_stress={context.market_stress}"]
    direction = "WAIT"
    score = 0.0
    if family == "SCALP":
        if d5 > 0 and d20 > 0: direction = "BUY"
        elif d5 < 0 and d20 < 0: direction = "SELL"
        score = 35 + min(35, abs(d5) / max(context.atr_fraction, 1e-12) * 12)
        if context.regime == "HIGH_VOLATILITY": score -= 12
        if context.behavior in ("CHOPPY_ROTATION", "EXPANSION_WITH_REJECTION"): score -= 10
        if context.behavior == "DIRECTIONAL_IMPULSE": score += 5
    elif family == "SWING":
        if d20 > 0 and f["efficiency"] >= 0.18: direction = "BUY"
        elif d20 < 0 and f["efficiency"] >= 0.18: direction = "SELL"
        score = 38 + 32 * f["trend_strength"] + 15 * f["efficiency"]
        if context.behavior == "DIRECTIONAL_IMPULSE": score += 5
        if context.behavior == "CHOPPY_ROTATION": score -= 8
    elif family == "MULTI_DAY":
        if d20 > 0 and f["efficiency"] >= 0.25: direction = "BUY"
        elif d20 < 0 and f["efficiency"] >= 0.25: direction = "SELL"
        score = 35 + 35 * f["trend_strength"] + 20 * f["efficiency"]
        if context.regime == "RANGING": score -= 10
        if context.behavior == "DIRECTIONAL_IMPULSE": score += 5
    else:
        # A reversal candidate requires a sign change between the recent and prior impulse.
        prior = f["closes"][-6] / f["closes"][-11] - 1
        if prior < 0 < d5: direction = "BUY"
        elif prior > 0 > d5: direction = "SELL"
        score = 40 + 25 * min(1.0, abs(prior-d5) / max(context.atr_fraction, 1e-12))
        if context.regime == "TRENDING": score -= 8
        # A reversal must show a genuine momentum change and rejection, not a single color flip.
        if f["momentum_shift"] * prior <= 0 and f["wick_rejection"] >= 0.45: score += 8
        else: score -= 8
    if direction == "WAIT":
        reasons.append("directional structure is not sufficiently aligned")
    else:
        reasons.append("directional evidence found; score is not a calibrated probability")
    threshold = 55.0
    if context.session == "ROLLOVER_OR_QUIET":
        threshold += 8
    if context.regime == "HIGH_VOLATILITY":
        threshold += 8
    if context.regime == "TRANSITIONAL":
        threshold += 3
    if context.market_stress >= 65:
        threshold += 6
    if family == "SCALP" and context.session == "LONDON_NEW_YORK_OVERLAP":
        threshold -= 3
    score = round(max(0.0, min(100.0, score)), 2)
    disposition = "RESEARCH_CANDIDATE" if direction != "WAIT" and score >= threshold else "WATCHLIST"
    return FamilyAssessment(family, direction, score, threshold, disposition, tuple(reasons))


def behavioral_path_projection(context: MarketContext, features: dict, horizon_bars: int = 12) -> dict:
    """Research-only forward path alternatives from observable behavior proxies.

    Outputs conditional scenario branches and invalidation markers, not an asserted
    market-maker intention, future price certainty, or calibrated probabilities.
    """
    if not 1 <= horizon_bars <= 48:
        raise ValueError("horizon_bars must be between 1 and 48")
    closes, highs, lows = features["closes"], features["highs"], features["lows"]
    last, atr = closes[-1], features["atr"]
    recent_high, recent_low = max(highs[-12:]), min(lows[-12:])
    prior_high, prior_low = max(highs[-36:-12]), min(lows[-36:-12])
    compression = context.behavior == "RANGE_COMPRESSION"
    rejection = context.behavior in ("EXPANSION_WITH_REJECTION", "WICK_REJECTION")
    impulse = context.behavior == "DIRECTIONAL_IMPULSE"
    drift = features["drift_5"]
    trend_dir = 1 if drift > 0 else -1 if drift < 0 else 0
    scenarios = [
        {"name": "CONTINUATION", "condition": "Trend structure persists and pullback remains inside ATR-scaled invalidation.",
         "path": [round(last + trend_dir * min(0.35, abs(drift) / max(context.atr_fraction, 1e-12)) * atr * 0.12 * i, 8)
                  for i in range(1, horizon_bars + 1)],
         "invalidated_by": "Close beyond opposing structure or directional efficiency collapses."},
        {"name": "FAILED_BREAKOUT_OR_SWEEP_RECLAIM", "condition": "Recent range extreme is breached but price closes back inside; OHLC proxy only.",
         "path": [round(last - trend_dir * atr * 0.08 * i, 8) for i in range(1, horizon_bars + 1)],
         "invalidated_by": "Price accepts beyond the breached extreme; requires tick/order-flow validation."},
        {"name": "COMPRESSION_RELEASE", "condition": "Range compression resolves with close confirmation and volatility expansion.",
         "path": [round(last + sign * atr * 0.10 * i, 8) for sign in (-1, 1) for i in range(1, horizon_bars + 1)],
         "invalidated_by": "Breakout closes back into compression range or spread/cost budget is exceeded."},
        {"name": "REVERSAL_AFTER_EXHAUSTION", "condition": "Expansion/rejection proxy plus momentum deceleration; not proof of market-maker intent.",
         "path": [round(last - trend_dir * atr * 0.10 * i, 8) for i in range(1, horizon_bars + 1)],
         "invalidated_by": "New directional impulse accepts beyond rejection extreme."},
    ]
    available = []
    if impulse or context.trend_strength >= 0.35:
        available.append("CONTINUATION")
    if rejection:
        available.append("FAILED_BREAKOUT_OR_SWEEP_RECLAIM")
        available.append("REVERSAL_AFTER_EXHAUSTION")
    if compression:
        available.append("COMPRESSION_RELEASE")
    return {
        "status": "BEHAVIOR_CONDITIONED_SCENARIO_RESEARCH_ONLY",
        "reference_price": last,
        "horizon_bars": horizon_bars,
        "recent_range": [recent_low, recent_high],
        "prior_range": [prior_low, prior_high],
        "observed_behavior": context.behavior,
        "candidate_scenarios": [x for x in scenarios if x["name"] in available],
        "not_claimed": ["market-maker identity or intent", "order-book liquidity without order-book data",
                        "directional probability", "validated future path"],
        "validation_needed": ["historical event labeling", "causal leakage audit", "walk-forward path error",
                              "scenario calibration", "net economic value after execution costs"],
    }


def forecast_path(context: MarketContext, features: dict, steps: int = 3) -> dict:
    """Three bounded scenarios, explicitly not a point-price guarantee."""
    if not 1 <= steps <= 8:
        raise ValueError("steps must be between 1 and 8")
    last = features["closes"][-1]
    atr = features["atr"]
    drift = features["drift_5"]
    # Bound extrapolation so a single shock cannot create an unbounded forecast.
    impulse = max(-0.35, min(0.35, drift / max(context.atr_fraction, 1e-12))) * 0.18
    base = []
    for i in range(1, steps + 1):
        base.append(round(last + (impulse * atr * i), 8))
    return {
        "method": "ATR_BOUNDED_SCENARIO_PATH",
        "status": "RESEARCH_ONLY_UNVALIDATED",
        "reference_price": last,
        "horizon_steps": steps,
        "central_path": base,
        "upside_scenario": [round(last + atr * 0.6 * i, 8) for i in range(1, steps + 1)],
        "downside_scenario": [round(last - atr * 0.6 * i, 8) for i in range(1, steps + 1)],
        "invalidation_band": [round(last - atr * 1.5, 8), round(last + atr * 1.5, 8)],
        "warning": "Scenario geometry only; calibrate against historical, out-of-sample path error before operational use.",
    }


def _cross_pair_context(contexts: dict[str, MarketContext], features_by_symbol: dict[str, dict]) -> dict:
    # EURUSD/GBPUSD quote USD; USDJPY has USD as base. Convert pair drift to common USD direction.
    votes = []
    for symbol, features in features_by_symbol.items():
        drift = features["drift_20"]
        if abs(drift) < 0.0002:
            continue
        usd_direction = ("USD_WEAK" if drift > 0 else "USD_STRONG") if symbol in ("EURUSD", "GBPUSD") else (
            "USD_STRONG" if drift > 0 else "USD_WEAK"
        )
        votes.append({"symbol": symbol, "usd_direction": usd_direction,
                      "trend_strength": contexts[symbol].trend_strength})
    strong = sum(1 for vote in votes if vote["usd_direction"] == "USD_STRONG")
    weak = sum(1 for vote in votes if vote["usd_direction"] == "USD_WEAK")
    consensus = "MIXED_OR_INSUFFICIENT" if strong == weak else (
        "USD_STRONG" if strong > weak else "USD_WEAK"
    )
    return {
        "available_symbols": sorted(contexts),
        "usd_direction_votes": votes,
        "consensus": consensus,
        "agreement_ratio": round(max(strong, weak) / len(votes), 3) if votes else None,
        "policy": "CONTEXT_ONLY_NO_HARD_VETO",
    }


def run_central_brain(snapshots: dict[str, list[dict]], max_candidates: int = 12,
                     specialist_inputs: dict[str, dict] | None = None) -> dict:
    """Analyze up to three FX pairs; preserve family independence and candidate volume."""
    if not isinstance(snapshots, dict) or not snapshots:
        raise ValueError("snapshots must map symbols to candle arrays")
    if not 1 <= max_candidates <= 12:
        raise ValueError("max_candidates must be between 1 and 12")
    unknown = set(s.upper() for s in snapshots) - set(SUPPORTED_SYMBOLS)
    if unknown:
        raise ValueError("unsupported symbols: " + ", ".join(sorted(unknown)))
    contexts, features_by_symbol, assessments, paths, specialist_reports = {}, {}, [], {}, {}
    behavior_invention_reports = {}
    for symbol, candles in snapshots.items():
        key = symbol.upper()
        context, features = analyze_context(key, candles)
        behavior_report = market_behavior_features(candles)
        behavior_invention_reports[key] = propose_adaptive_hypotheses(
            key, behavior_report, context.session, context.regime
        )
        contexts[key] = context
        features_by_symbol[key] = features
        paths[key] = forecast_path(context, features)
        supplied = (specialist_inputs or {}).get(key, {})
        specialist_reports[key] = build_six_specialist_reports(
            context, features,
            macro_context=supplied.get("macro"),
            news_context=supplied.get("news"),
            microstructure_context=supplied.get("microstructure"),
        )
        for family in FAMILIES:
            item = _family_assessment(family, context, features)
            assessment = {"symbol": key, **asdict(item)}
            if family == "FUTURE_TURNING_POINT":
                prior_impulse = features["prior_drift_5"]
                recent_impulse = features["drift_5"]
                momentum_shift = features["momentum_shift"]
                rejection_ratio = features["wick_rejection"]
                assessment["reversal_evidence"] = {
                    "prior_impulse": prior_impulse,
                    "recent_impulse": recent_impulse,
                    "momentum_shift": momentum_shift,
                    "wick_rejection_ratio": rejection_ratio,
                    "turn_confirmed": (
                        prior_impulse * recent_impulse < 0
                        and momentum_shift * prior_impulse <= 0
                        and rejection_ratio >= 0.45
                    ),
                    "provenance": "SAME_POINT_IN_TIME_OHLC_SNAPSHOT",
                    "status": "OBSERVED_PROXY_NOT_VALIDATED_REVERSAL",
                }
            assessments.append(assessment)
    candidates = [x for x in assessments if x["disposition"] == "RESEARCH_CANDIDATE"]
    candidates.sort(key=lambda x: (x["evidence_score"] - x["threshold"], x["evidence_score"]), reverse=True)
    # Reserve one best available slot per family before filling the remaining budget.
    # This prevents a high-scoring family from monopolizing the candidate list.
    selected = []
    for family in FAMILIES:
        family_best = next((x for x in candidates if x["family"] == family), None)
        if family_best is not None and len(selected) < max_candidates:
            selected.append(family_best)
    selected_ids = {(x["symbol"], x["family"]) for x in selected}
    for candidate in candidates:
        identity = (candidate["symbol"], candidate["family"])
        if identity not in selected_ids and len(selected) < max_candidates:
            selected.append(candidate)
            selected_ids.add(identity)
    selected.sort(key=lambda x: (x["evidence_score"] - x["threshold"], x["evidence_score"]), reverse=True)
    # No family is disabled because another family underperforms; empty means no candidate passed its floor.
    family_counts = {family: sum(1 for x in selected if x["family"] == family) for family in FAMILIES}
    # Explicit supply/quality diagnostics: count all passed-floor opportunities before
    # the output budget, so a cap or weak market is never mistaken for low engine skill.
    candidate_supply = {
        "assessed_combinations": len(assessments),
        "passed_quality_floor_before_budget": len(candidates),
        "selected_after_budget": len(selected),
        "not_selected_due_to_budget": max(0, len(candidates) - len(selected)),
        "by_symbol_family": {
            f"{symbol}:{family}": {
                "assessed": 1,
                "passed_floor": any(x["symbol"] == symbol and x["family"] == family for x in candidates),
                "selected": any(x["symbol"] == symbol and x["family"] == family for x in selected),
                "session": contexts[symbol].session,
                "regime": contexts[symbol].regime,
                "behavior": contexts[symbol].behavior,
                "evidence_margin": next((round(x["evidence_score"] - x["threshold"], 2)
                    for x in assessments if x["symbol"] == symbol and x["family"] == family), None),
            } for symbol in contexts for family in FAMILIES
        },
        "volume_policy": "REPORT_REAL_OPPORTUNITIES; NEVER_LOWER_QUALITY_FLOOR_OR_FORCE_SIGNAL",
        "quality_semantics": "Pass-floor counts are rule-based research candidates, not validated signals or win-rate forecasts.",
        "adaptive_review_triggers": [
            "low opportunity count despite adequate data: review feature sensitivity and regime/session coverage",
            "high candidate count with poor shadow outcomes: tighten or redesign hypotheses after OOS validation",
            "strong outcomes concentrated by pair/family/session: test specialization in a separate untouched holdout",
            "candidate budget truncation: report capacity loss rather than suppressing independent families",
        ],
    }
    cross_pair = _cross_pair_context(contexts, features_by_symbol)
    hypotheses = invent_hypotheses(contexts, features_by_symbol, cross_pair)
    final_decisions = arbitrate_all_families(
        assessments,
        {key: asdict(value) for key, value in contexts.items()},
        specialist_reports,
    )
    # The final arbiter, not the preliminary family screen, owns the candidate list.
    pre_arbiter_selected = selected
    final_candidates = [
        item for item in final_decisions["decisions"]
        if item["research_verdict"] == "RESEARCH_CANDIDATE"
    ]
    final_candidates.sort(key=lambda item: (
        item["evidence_margin"], item["evidence_score"]
    ), reverse=True)
    final_selected = []
    for family in FAMILIES:
        family_best = next((item for item in final_candidates
                            if item["family"] == family), None)
        if family_best is not None and len(final_selected) < max_candidates:
            final_selected.append(family_best)
    final_selected_ids = {(item["symbol"], item["family"]) for item in final_selected}
    for item in final_candidates:
        identity = (item["symbol"], item["family"])
        if identity not in final_selected_ids and len(final_selected) < max_candidates:
            final_selected.append(item)
            final_selected_ids.add(identity)
    final_selected.sort(key=lambda item: (
        item["evidence_margin"], item["evidence_score"]
    ), reverse=True)
    final_family_counts = {
        family: sum(1 for item in final_selected if item["family"] == family)
        for family in FAMILIES
    }
    candidate_supply["passed_final_arbiter_before_budget"] = len(final_candidates)
    candidate_supply["selected_after_budget"] = len(final_selected)
    candidate_supply["not_selected_due_to_budget"] = max(
        0, len(final_candidates) - len(final_selected)
    )
    for key, row in candidate_supply["by_symbol_family"].items():
        symbol, family = key.split(":", 1)
        row["passed_final_arbiter"] = any(
            item["symbol"] == symbol and item["family"] == family
            for item in final_candidates
        )
        row["selected"] = (symbol, family) in final_selected_ids
    final_decisions["selected_symbol_families"] = [
        {"symbol": item["symbol"], "family": item["family"]}
        for item in final_selected
    ]
    return {
        "brain": "IMI_CENTRAL_MARKET_INTELLIGENCE",
        "mode": "SHADOW_RESEARCH",
        "trading": "DISABLED",
        "contexts": {k: asdict(v) for k, v in contexts.items()},
        "cross_pair_context": cross_pair,
        "behavioral_invention_lab": behavior_invention_reports,
        "research_invention_lab": {"status": "HYPOTHESIS_GENERATION_ONLY",
            "proposal_count": len(hypotheses), "proposals": hypotheses,
            "policy": "No generated hypothesis can alter a live strategy or enter execution."},
        "specialist_reports": specialist_reports,
        "specialist_policy": "Six market-domain specialists report independently; unavailable macro/news/liquidity data abstains and is never fabricated.",
        "behavioral_profiles": {k: {"behavior": v.behavior, "market_stress": v.market_stress,
            "volatility_ratio_pct": v.volatility_pct, "trend_strength": v.trend_strength,
            "directional_efficiency": v.directional_efficiency,
            "momentum_shift": round(features_by_symbol[k]["momentum_shift"], 8),
            "range_expansion_ratio": round(features_by_symbol[k]["range_ratio"], 4),
            "wick_rejection_ratio": round(features_by_symbol[k]["wick_rejection"], 4)}
            for k, v in contexts.items()},
        "family_assessments": assessments,
        "final_decision_engine": final_decisions,
        "pre_arbiter_research_candidates": pre_arbiter_selected,
        "selected_research_candidates": final_selected,
        "candidate_budget": {"requested_maximum": max_candidates, "selected": len(final_selected),
                             "policy": "FINAL_ARBITER_THEN_QUALITY_RANK; NEVER_FORCE_A_SIGNAL"},
        "candidate_supply_quality_monitor": candidate_supply,
        "family_counts": final_family_counts,
        "future_path_scenarios": paths,
        "behavior_conditioned_future_paths": {k: behavioral_path_projection(v, features_by_symbol[k]) for k, v in contexts.items()},
        "confidence_semantics": "Evidence score 0-100; not probability and not calibrated confidence.",
        "promotion": "DISABLED",
    }
