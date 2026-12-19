"""Deterministic, evidence-led diagnostics for the independent research lab.

The detector identifies where more research may be useful. It does not invent code,
change thresholds, select tools, issue forecasts, or authorize operational changes.
Only explicit, attributable observations are considered; absent evidence stays absent.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
from statistics import mean
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}
FEATURES = {
    "EMA_ALIGNMENT", "MOMENTUM_Z", "ATR_PCT", "RSI", "RANGE_COMPRESSION",
    "WICK_REJECTION", "SESSION_VOLATILITY_PERCENTILE", "DXY_RETURN_Z", "SPREAD_BPS",
}
OUTCOMES = {"WIN", "LOSS", "BREAKEVEN", "REJECTED_TP", "REJECTED_SL"}


def _finite_number(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(float(value)))


def _identity(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "NEED-" + sha256(canonical.encode("utf-8")).hexdigest()[:20].upper()


def detect_research_needs(
    observations: list[dict[str, Any]],
    diagnostics: list[dict[str, Any]] | None = None,
    min_sample: int = 100,
    max_needs: int = 100,
) -> dict:
    """Create context-isolated research needs from closed outcomes and explicit diagnostics.

    Observation contract matches PerformanceMemoryStore: family, symbol, session,
    accepted, outcome, net_return_bps. Optional diagnostic rows can add explicit
    evidence such as Brier score, false-break counts, reversal misses, drawdown,
    and missing feature names. No metric is inferred from a missing field.
    """
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    if isinstance(min_sample, bool) or not isinstance(min_sample, int) or min_sample < 30:
        raise ValueError("min_sample must be an integer of at least 30")
    if isinstance(max_needs, bool) or not isinstance(max_needs, int) or not 1 <= max_needs <= 500:
        raise ValueError("max_needs must be between 1 and 500")
    if diagnostics is None:
        diagnostics = []
    if not isinstance(diagnostics, list):
        raise ValueError("diagnostics must be a list")

    groups: dict[tuple[str, str, str, str, str], list[dict]] = defaultdict(list)
    for index, row in enumerate(observations):
        if not isinstance(row, dict):
            raise ValueError(f"observation {index} must be an object")
        family = str(row.get("family", "")).upper()
        symbol = str(row.get("symbol", "")).upper()
        session = str(row.get("session", "")).upper()
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"observation {index} has unsupported family, symbol or session")
        accepted = row.get("accepted")
        outcome = str(row.get("outcome", "")).upper()
        net = row.get("net_return_bps")
        if type(accepted) is not bool or outcome not in OUTCOMES or not _finite_number(net):
            raise ValueError(f"observation {index} violates the closed-outcome evidence contract")
        if accepted and outcome not in {"WIN", "LOSS", "BREAKEVEN"}:
            raise ValueError(f"observation {index}: accepted row needs a closed trade outcome")
        if not accepted and outcome not in {"REJECTED_TP", "REJECTED_SL"}:
            raise ValueError(f"observation {index}: rejected row needs REJECTED_TP or REJECTED_SL")
        regime = str(row.get("market_regime_at_issue") or "UNKNOWN").upper()
        timeframe = str(row.get("timeframe") or "UNKNOWN").upper()
        groups[(family, symbol, session, regime, timeframe)].append(row)

    diagnostic_groups: dict[tuple[str, str, str, str, str], list[dict]] = defaultdict(list)
    for index, row in enumerate(diagnostics):
        if not isinstance(row, dict):
            raise ValueError(f"diagnostic {index} must be an object")
        family = str(row.get("family", "")).upper()
        symbol = str(row.get("symbol", "")).upper()
        session = str(row.get("session", "")).upper()
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"diagnostic {index} has unsupported family, symbol or session")
        diagnostic_groups[(family, symbol, session,
            str(row.get("market_regime_at_issue") or "UNKNOWN").upper(),
            str(row.get("timeframe") or "UNKNOWN").upper())].append(row)

    needs: list[dict] = []
    all_contexts = sorted(set(groups) | set(diagnostic_groups))
    for context in all_contexts:
        family, symbol, session, regime, timeframe = context
        rows = groups.get(context, [])
        diag = diagnostic_groups.get(context, [])
        accepted_rows = [r for r in rows if r["accepted"]]
        rejected_rows = [r for r in rows if not r["accepted"]]
        accepted_n = len(accepted_rows)
        rejected_tp = sum(str(r["outcome"]).upper() == "REJECTED_TP" for r in rejected_rows)
        rejected_sl = sum(str(r["outcome"]).upper() == "REJECTED_SL" for r in rejected_rows)
        accepted_nets = [float(r["net_return_bps"]) for r in accepted_rows]
        mean_net = mean(accepted_nets) if accepted_nets else None
        context_key = {"family": family, "symbol": symbol, "session": session,
                       "market_regime": regime, "timeframe": timeframe}
        common = {
            "context": context_key,
            "evidence": {
                "accepted_closed_trades": accepted_n,
                "rejected_candidates": len(rejected_rows),
                "rejected_to_tp": rejected_tp,
                "rejected_to_sl": rejected_sl,
                "mean_net_return_bps": round(mean_net, 4) if mean_net is not None else None,
            },
        }

        if accepted_n < min_sample:
            need = {
                **common, "need_type": "EVIDENCE_GAP",
                "severity": "INFO",
                "status": "INSUFFICIENT_EVIDENCE",
                "research_question": "Collect a larger, attributable and cost-complete sample before judging this context.",
                "required_features": [],
                "inventor_action": "DO_NOT_INVENT_OR_TUNE_FROM_THIS_SAMPLE",
                "reason": f"Only {accepted_n} accepted closed trades; minimum review sample is {min_sample}.",
            }
            need["need_id"] = _identity({"type": need["need_type"], **context_key})
            needs.append(need)
            # Explicit diagnostic evidence is still examined below; only performance
            # triggers derived from accepted trades are blocked by this sample gate.

        if accepted_n >= min_sample and rejected_tp >= 5 and rejected_tp > rejected_sl:
            need = {
                **common, "need_type": "MISSED_OPPORTUNITY",
                "severity": "HIGH" if rejected_tp >= 20 else "MEDIUM",
                "status": "RESEARCH_NEEDED",
                "research_question": "Why were rejected candidates followed by their recorded take-profit outcome?",
                "required_features": ["MOMENTUM_Z", "ATR_PCT", "RANGE_COMPRESSION"],
                "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                "reason": "Rejected-to-TP observations outnumber rejected-to-SL observations in this context.",
            }
            need["need_id"] = _identity({"type": need["need_type"], **context_key})
            needs.append(need)

        if accepted_n >= min_sample and mean_net is not None and mean_net < 0:
            need = {
                **common, "need_type": "NEGATIVE_NET_ECONOMICS",
                "severity": "HIGH", "status": "RESEARCH_NEEDED",
                "research_question": "Which setup or context conditions explain negative net expectancy after recorded costs?",
                "required_features": ["ATR_PCT", "SPREAD_BPS", "SESSION_VOLATILITY_PERCENTILE"],
                "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                "reason": "The supplied accepted outcomes have negative mean net return.",
            }
            need["need_id"] = _identity({"type": need["need_type"], **context_key})
            needs.append(need)

        for metric in diag:
            brier = metric.get("brier_score")
            if brier is not None:
                brier_sample = metric.get("brier_sample_size")
                if (not _finite_number(brier) or not 0 <= float(brier) <= 1
                    or isinstance(brier_sample, bool) or not isinstance(brier_sample, int)
                    or brier_sample < 100):
                    raise ValueError("brier_score requires a finite score and brier_sample_size >= 100")
                if float(brier) > 0.25:
                    need = {
                        **common, "need_type": "CALIBRATION_WEAKNESS",
                        "severity": "HIGH" if float(brier) > 0.30 else "MEDIUM",
                        "status": "RESEARCH_NEEDED",
                        "research_question": "Can point-in-time features improve probability calibration in this context?",
                        "required_features": ["MOMENTUM_Z", "ATR_PCT", "EMA_ALIGNMENT"],
                        "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                        "reason": "An explicitly supplied Brier score exceeds the detector's review threshold.",
                        "diagnostic_evidence": {"brier_score": float(brier), "brier_sample_size": brier_sample},
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key})
                    needs.append(need)

            false_n = metric.get("false_breakout_count")
            false_total = metric.get("breakout_evaluation_count")
            if false_n is not None or false_total is not None:
                if (isinstance(false_n, bool) or not isinstance(false_n, int) or false_n < 0
                    or isinstance(false_total, bool) or not isinstance(false_total, int)
                    or false_total < 1 or false_n > false_total):
                    raise ValueError("false-breakout counts must be valid non-negative integers with a positive denominator")
                if false_n >= 5 and false_total >= 20 and false_n / false_total >= 0.30:
                    need = {
                        **common, "need_type": "FALSE_BREAKOUTS",
                        "severity": "HIGH" if false_n / false_total >= 0.5 else "MEDIUM",
                        "status": "RESEARCH_NEEDED",
                        "research_question": "Can a point-in-time confirmation reduce false breakouts without excessive coverage loss?",
                        "required_features": ["RANGE_COMPRESSION", "ATR_PCT", "WICK_REJECTION"],
                        "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                        "reason": "Explicit false-breakout rate meets the review trigger.",
                        "diagnostic_evidence": {"false_breakout_count": false_n,
                            "breakout_evaluation_count": false_total,
                            "false_breakout_rate": round(false_n / false_total, 4)},
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key})
                    needs.append(need)

            reversal_misses = metric.get("reversal_miss_count")
            reversal_total = metric.get("reversal_evaluation_count")
            if reversal_misses is not None or reversal_total is not None:
                if (isinstance(reversal_misses, bool) or not isinstance(reversal_misses, int)
                    or reversal_misses < 0 or isinstance(reversal_total, bool)
                    or not isinstance(reversal_total, int) or reversal_total < 1
                    or reversal_misses > reversal_total):
                    raise ValueError("reversal-miss counts must be valid non-negative integers with a positive denominator")
                if reversal_misses >= 5 and reversal_total >= 25 and reversal_misses / reversal_total >= 0.20:
                    need = {
                        **common, "need_type": "REVERSAL_DETECTION_GAP",
                        "severity": "HIGH" if reversal_misses / reversal_total >= 0.4 else "MEDIUM",
                        "status": "RESEARCH_NEEDED",
                        "research_question": "Which observable precursors were present before missed turning points?",
                        "required_features": ["WICK_REJECTION", "MOMENTUM_Z", "RSI"],
                        "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                        "reason": "Explicit reversal-miss rate meets the review trigger.",
                        "diagnostic_evidence": {"reversal_miss_count": reversal_misses,
                            "reversal_evaluation_count": reversal_total,
                            "reversal_miss_rate": round(reversal_misses / reversal_total, 4)},
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key})
                    needs.append(need)

            drawdown = metric.get("drawdown_pct")
            if drawdown is not None:
                drawdown_trades = metric.get("drawdown_trade_count")
                if (not _finite_number(drawdown) or not 0 <= float(drawdown) <= 100
                    or isinstance(drawdown_trades, bool) or not isinstance(drawdown_trades, int)
                    or drawdown_trades < 30):
                    raise ValueError("drawdown_pct requires drawdown_trade_count >= 30")
                if float(drawdown) >= 15:
                    need = {
                        **common, "need_type": "DRAWDOWN_CONTROL",
                        "severity": "HIGH" if float(drawdown) >= 20 else "MEDIUM",
                        "status": "RESEARCH_NEEDED",
                        "research_question": "Can adverse-regime exposure be reduced without destroying opportunity coverage?",
                        "required_features": ["ATR_PCT", "SESSION_VOLATILITY_PERCENTILE", "EMA_ALIGNMENT"],
                        "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                        "reason": "Explicit drawdown evidence meets the review trigger.",
                        "diagnostic_evidence": {"drawdown_pct": float(drawdown), "drawdown_trade_count": drawdown_trades},
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key})
                    needs.append(need)

            candidate_coverage = metric.get("candidate_coverage_pct")
            incumbent_coverage = metric.get("incumbent_coverage_pct")
            if candidate_coverage is not None or incumbent_coverage is not None:
                coverage_sample = metric.get("coverage_sample_size")
                if (not _finite_number(candidate_coverage) or not _finite_number(incumbent_coverage)
                    or not 0 <= float(candidate_coverage) <= 100
                    or not 0 < float(incumbent_coverage) <= 100
                    or isinstance(coverage_sample, bool) or not isinstance(coverage_sample, int)
                    or coverage_sample < 100):
                    raise ValueError("coverage percentages require coverage_sample_size >= 100 and positive incumbent coverage")
                retention = float(candidate_coverage) / float(incumbent_coverage)
                if retention < 0.60:
                    need = {
                        **common, "need_type": "OVER_FILTERING_COVERAGE_LOSS",
                        "severity": "HIGH" if retention < 0.40 else "MEDIUM",
                        "status": "RESEARCH_NEEDED",
                        "research_question": "Can the candidate recover opportunity coverage relative to the incumbent without sacrificing net expectancy or calibration?",
                        "required_features": ["ATR_PCT", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS"],
                        "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                        "reason": "Explicit candidate-to-incumbent opportunity coverage retention is below the review trigger.",
                        "diagnostic_evidence": {
                            "candidate_coverage_pct": float(candidate_coverage),
                            "incumbent_coverage_pct": float(incumbent_coverage),
                            "coverage_retention_ratio": round(retention, 4),
                            "coverage_sample_size": coverage_sample,
                        },
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key})
                    needs.append(need)

            forecast_misses = metric.get("directional_forecast_miss_count")
            forecast_total = metric.get("directional_forecast_evaluation_count")
            if forecast_misses is not None or forecast_total is not None:
                if (isinstance(forecast_misses, bool) or not isinstance(forecast_misses, int)
                    or forecast_misses < 0 or isinstance(forecast_total, bool)
                    or not isinstance(forecast_total, int) or forecast_total < 1
                    or forecast_misses > forecast_total):
                    raise ValueError("directional forecast miss counts require valid integer numerator and denominator")
                if forecast_misses >= 5 and forecast_total >= 25 and forecast_misses / forecast_total >= 0.20:
                    reversal_family = family == "FUTURE_TURNING_POINT"
                    need = {
                        **common, "need_type": "DIRECTIONAL_FORECAST_ERROR",
                        "severity": "HIGH" if forecast_misses / forecast_total >= 0.40 else "MEDIUM",
                        "status": "RESEARCH_NEEDED",
                        "research_question": "Which point-in-time market features explain repeated directional forecast misses in this isolated context?",
                        "required_features": (["WICK_REJECTION", "MOMENTUM_Z", "RSI"] if reversal_family
                                              else ["EMA_ALIGNMENT", "MOMENTUM_Z", "ATR_PCT"]),
                        "inventor_action": "PROPOSE_BOUNDED_HYPOTHESES_ONLY",
                        "reason": "Closed forecast path labels show a repeated directional error cluster; this is descriptive, not a trade win-rate claim.",
                        "diagnostic_evidence": {
                            "directional_forecast_miss_count": forecast_misses,
                            "directional_forecast_evaluation_count": forecast_total,
                            "directional_forecast_miss_rate": round(forecast_misses / forecast_total, 4),
                        },
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key})
                    needs.append(need)

            missing = metric.get("missing_features")
            if missing is not None:
                if not isinstance(missing, list):
                    raise ValueError("missing_features must be a list")
                unknown = {str(x).upper() for x in missing} - FEATURES
                if unknown:
                    raise ValueError("missing_features contains unsupported features")
                if missing:
                    need = {
                        **common, "need_type": "DATA_FEATURE_GAP",
                        "severity": "MEDIUM", "status": "BLOCKED_MISSING_DATA",
                        "research_question": "Obtain licensed, time-aligned source data for required features before testing dependent hypotheses.",
                        "required_features": sorted({str(x).upper() for x in missing}),
                        "inventor_action": "WAIT_FOR_VERIFIED_FEATURE_DATA",
                        "reason": "The diagnostic explicitly reports unavailable allow-listed features.",
                    }
                    need["need_id"] = _identity({"type": need["need_type"], **context_key,
                                                "features": need["required_features"]})
                    needs.append(need)

    # Deduplicate identical needs across repeated diagnostic rows, preserving strongest severity.
    severity_rank = {"INFO": 0, "MEDIUM": 1, "HIGH": 2}
    deduped = {}
    for need in needs:
        prior = deduped.get(need["need_id"])
        if prior is None or severity_rank.get(need["severity"], 0) > severity_rank.get(prior["severity"], 0):
            deduped[need["need_id"]] = need
    ordered = sorted(deduped.values(), key=lambda n: (
        -severity_rank.get(n["severity"], 0), n["context"]["family"],
        n["context"]["symbol"], n["context"]["session"], n["need_type"]))
    ordered = ordered[:max_needs]
    return {
        "mode": "DETERMINISTIC_RESEARCH_NEED_DETECTION",
        "needs": ordered,
        "need_count": len(ordered),
        "contexts_examined": len(all_contexts),
        "evidence_observation_count": len(observations),
        "diagnostic_record_count": len(diagnostics),
        "policy": {
            "scope": "FAMILY_SYMBOL_SESSION_REGIME_TIMEFRAME_ISOLATED",
            "invention": "HYPOTHESIS_ONLY_AFTER_EXPLICIT_NEED",
            "automatic_threshold_changes": False,
            "automatic_tool_selection": False,
            "automatic_promotion": False,
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        },
        "limitations": [
            "The detector only evaluates supplied closed outcomes and explicit diagnostic fields.",
            "A caller-supplied diagnostic metric is not independently authenticated by this module.",
            "Thresholds are review triggers, not statistically validated performance guarantees.",
            "Insufficient evidence blocks performance-driven invention rather than relaxing gates.",
        ],
    }
