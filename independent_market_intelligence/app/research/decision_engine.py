"""Final evidence arbiter for four independent research families.

The arbiter is deliberately fail-closed: it never turns an evidence score into a
probability, never treats correlated OHLC specialists as independent votes, and
never authorizes live signal delivery or execution.
"""
from __future__ import annotations

from typing import Any
from math import isfinite

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
DIRECTIONS = {"BUY", "SELL", "WAIT"}
EXTERNAL_SPECIALISTS = ("MACROECONOMICS", "NEWS_AND_EVENTS", "LIQUIDITY_MICROSTRUCTURE")


def _specialist_map(reports: list[dict]) -> dict[str, dict]:
    mapped = {}
    for report in reports:
        if not isinstance(report, dict):
            continue
        name = str(report.get("specialist") or "").strip().upper()
        if name:
            mapped[name] = report
    return mapped


def arbitrate_family(
    assessment: dict,
    context: dict,
    specialist_reports: list[dict],
) -> dict:
    """Return one auditable final research disposition for exactly one family."""
    family = str(assessment.get("family") or "").upper()
    if family not in FAMILIES:
        raise ValueError("unknown signal family")
    direction = str(assessment.get("direction") or "WAIT").upper()
    if direction not in DIRECTIONS:
        raise ValueError("invalid family direction")
    raw_score = assessment.get("evidence_score", 0.0)
    raw_threshold = assessment.get("threshold", 100.0)
    if (isinstance(raw_score, bool) or not isinstance(raw_score, (int, float))
            or isinstance(raw_threshold, bool) or not isinstance(raw_threshold, (int, float))):
        raise ValueError("evidence score and threshold must be finite numeric values")
    score, threshold = float(raw_score), float(raw_threshold)
    if (not isfinite(score) or not isfinite(threshold)
            or not 0.0 <= score <= 100.0 or not 0.0 <= threshold <= 100.0):
        raise ValueError("evidence score and threshold must be between 0 and 100")

    specialists = _specialist_map(specialist_reports)
    price = specialists.get("PRICE_STRUCTURE", {})
    quant = specialists.get("QUANTITATIVE_STATISTICS", {})
    adaptive = specialists.get("ADAPTIVE_MARKET_BEHAVIOR", {})
    dxy = specialists.get("DXY_CONTEXT", {})
    dxy_context = {
        "status": str(dxy.get("status") or "EVIDENCE_PENDING").upper(),
        "usd_direction": str(dxy.get("usd_direction") or "UNKNOWN").upper(),
        "pair_context_direction": str(dxy.get("pair_context_direction") or "UNKNOWN").upper(),
        "snapshot_id": dxy.get("snapshot_id"),
        "timeframe": dxy.get("timeframe"),
        "as_of_timestamp": dxy.get("as_of_timestamp"),
        "timestamp_alignment": dxy.get("timestamp_alignment", "NOT_PROVIDED"),
        "used_as_directional_vote": False,
        "hard_veto": False,
        "policy": "CONTEXT_ONLY_NO_HARD_VETO",
    }
    price_view = str(price.get("directional_view") or "UNKNOWN").upper()
    quant_view = str(quant.get("directional_view") or "UNKNOWN").upper()
    if price_view not in {"BUY", "SELL", "NEUTRAL", "UNKNOWN"}:
        price_view = "UNKNOWN"
    if quant_view not in {"BUY", "SELL", "NEUTRAL", "UNKNOWN"}:
        quant_view = "UNKNOWN"

    # Price-structure and quantitative reports are both derived from the same
    # OHLC snapshot. They are checked for consistency, not counted as two votes.
    technical_conflict = price_view in {"BUY", "SELL"} and quant_view in {"BUY", "SELL"} and price_view != quant_view
    technical_direction = price_view if price_view in {"BUY", "SELL"} and price_view == quant_view else "UNKNOWN"
    reversal_evidence = assessment.get("reversal_evidence") if family == "FUTURE_TURNING_POINT" else None
    reversal_valid = False
    if isinstance(reversal_evidence, dict):
        values = [reversal_evidence.get(key) for key in
                  ("prior_impulse", "recent_impulse", "momentum_shift", "wick_rejection_ratio")]
        numeric = all(not isinstance(value, bool) and isinstance(value, (int, float))
                      and isfinite(float(value)) for value in values)
        if numeric:
            prior, recent, shift, rejection = map(float, values)
            reversal_valid = (
                rejection >= 0.45 and prior * recent < 0
                and shift * prior <= 0
                and reversal_evidence.get("turn_confirmed") is True
            )
    reasons = [
        "Family engine assessment is the primary family-specific hypothesis.",
        "Price and quantitative specialist views share OHLC provenance and are not double-counted.",
    ]
    if direction == "WAIT":
        verdict = "WAIT"
        reasons.append("Family engine did not establish a directional hypothesis.")
    elif technical_conflict:
        verdict = "CONFLICT"
        reasons.append("Price-structure and quantitative views disagree on the same OHLC source.")
    elif technical_direction == "UNKNOWN":
        verdict = "WATCHLIST"
        reasons.append("Independent technical consistency check is incomplete.")
    elif family == "FUTURE_TURNING_POINT" and not reversal_valid:
        verdict = "WATCHLIST"
        reasons.append("Reversal requires explicit opposite-impulse, momentum-turn and rejection evidence.")
    elif family != "FUTURE_TURNING_POINT" and technical_direction != direction:
        verdict = "CONFLICT"
        reasons.append("Continuation-family direction conflicts with the consistent technical specialist view.")
    elif assessment.get("disposition") != "RESEARCH_CANDIDATE" or score < threshold:
        verdict = "WATCHLIST"
        reasons.append("Family-specific evidence did not pass its own quality floor.")
    else:
        verdict = "RESEARCH_CANDIDATE"
        reasons.append("Family hypothesis and same-snapshot technical consistency check align.")

    external = {}
    for name in EXTERNAL_SPECIALISTS:
        report = specialists.get(name, {})
        status = str(report.get("status") or "EVIDENCE_PENDING").upper()
        external[name] = {
            "status": status,
            "directional_view": str(report.get("directional_view") or "UNKNOWN").upper(),
            "counts_as_directional_confirmation": False,
        }
    context_quality = {
        "session": context.get("session", "UNKNOWN"),
        "regime": context.get("regime", "UNKNOWN"),
        "behavior": context.get("behavior", "UNKNOWN"),
        "market_stress": context.get("market_stress"),
    }
    return {
        "family": family,
        "direction": direction if verdict == "RESEARCH_CANDIDATE" else "WAIT",
        "research_verdict": verdict,
        "evidence_score": round(score, 2),
        "quality_floor": round(threshold, 2),
        "evidence_margin": round(score - threshold, 2),
        "technical_consistency": {
            "price_structure": price_view,
            "quantitative_statistics": quant_view,
            "shared_provenance": "SAME_OHLC_SNAPSHOT",
            "conflict": technical_conflict,
            "consistent_direction": technical_direction,
            "directional_match_required": family != "FUTURE_TURNING_POINT",
        },
        "reversal_evidence": reversal_evidence,
        "adaptive_context": {
            "regime": adaptive.get("regime", context.get("regime", "UNKNOWN")),
            "behavior": adaptive.get("behavior", context.get("behavior", "UNKNOWN")),
            "adaptation_note": adaptive.get("adaptation", "NO_ADAPTATION_CONTEXT"),
            "used_as_directional_vote": False,
        },
        "external_evidence": external,
        "dxy_context": dxy_context,
        "market_context": context_quality,
        "reasons": reasons,
        "audit": {
            "decision_owner": "IMI_FINAL_EVIDENCE_ARBITER",
            "family_isolation": True,
            "cross_family_borrowing": False,
            "simple_majority_voting": False,
            "score_semantics": "UNCALIBRATED_EVIDENCE_SCORE_NOT_PROBABILITY",
            "missing_external_data_policy": "DISCLOSE_AND_ABSTAIN; NO_FABRICATION",
            "live_delivery_authorized": False,
            "trade_execution_authorized": False,
            "promotion": "DISABLED",
        },
    }


def arbitrate_all_families(
    assessments: list[dict],
    contexts: dict[str, dict],
    specialist_reports_by_symbol: dict[str, list[dict]],
) -> dict:
    """Arbitrate every supplied symbol/family independently and retain full audit."""
    decisions = []
    seen = set()
    for assessment in assessments:
        symbol = str(assessment.get("symbol") or "").upper()
        family = str(assessment.get("family") or "").upper()
        if family not in FAMILIES or symbol not in contexts:
            raise ValueError("assessment references an unsupported symbol or family")
        identity = (symbol, family)
        if identity in seen:
            raise ValueError("duplicate symbol/family assessment")
        seen.add(identity)
        decisions.append({
            "symbol": symbol,
            **arbitrate_family(
                assessment,
                contexts[symbol],
                specialist_reports_by_symbol.get(symbol, []),
            ),
        })
    expected = {(symbol, family) for symbol in contexts for family in FAMILIES}
    if seen != expected:
        raise ValueError("each supplied symbol must have exactly one assessment per family")
    counts = {
        family: sum(1 for item in decisions if item["family"] == family and
                    item["research_verdict"] == "RESEARCH_CANDIDATE")
        for family in FAMILIES
    }
    return {
        "decision_engine": "IMI_FINAL_EVIDENCE_ARBITER",
        "decisions": decisions,
        "family_candidate_counts": counts,
        "decision_count": len(decisions),
        "delivery": "DISABLED",
        "execution": "DISABLED",
        "policy": "ONE_FINAL_AUDITABLE_DECISION_PER_SYMBOL_AND_FAMILY; NO_CROSS_FAMILY_VETO",
    }
