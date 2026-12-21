"""Closed-loop diagnostics, targeted invention and invention-readiness evaluation.

This is a research governance loop. It never emits live orders or promotes a
strategy. Missing evidence is represented explicitly and fails closed.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Any
from app.research.experiment_lab import propose_experiment
from app.research.engines import ENGINES
from app.research.invention_registry import InventionRegistry
from app.research.invention_evaluation_registry import InventionEvaluationRegistry
from app.research.research_calendar import inventor_status

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
EVENT_CONTEXTS = ("PRE_RELEASE", "RELEASE", "POST_RELEASE", "NO_EVENT", "UNKNOWN")
SESSIONS = ("ASIA", "LONDON", "NEW_YORK", "OVERLAP", "OFF_HOURS", "UNKNOWN")
REGIMES = ("TRENDING", "RANGING", "HIGH_VOLATILITY", "LOW_VOLATILITY", "TRANSITION", "UNKNOWN")
NEED_CATALOG = {
    "NEWS_INTELLIGENCE": ("news_event_parser", "Economic-news surprise and release-time intelligence"),
    "MACRO_CONTEXT": ("macro_factor_model", "Timestamp-safe macro and rates context"),
    "CROSS_ASSET_CONTEXT": ("cross_asset_network", "Cross-asset dependency and USD/index context"),
    "LIQUIDITY_MICROSTRUCTURE": ("liquidity_microstructure", "Spread, liquidity and execution-cost state"),
    "REGIME_ADAPTATION": ("regime_specialist", "Regime classification and change-point uncertainty"),
    "TURNING_POINT_UNCERTAINTY": ("turning_point_probability", "Calibrated turning-window probabilities and uncertainty"),
    "SESSION_SPECIALIZATION": ("session_specialist", "Session-specific edge and stability"),
    "TAIL_RISK": ("tail_risk_model", "Tail-event and discontinuity risk"),
    "STATISTICAL_VALIDATION": ("dependence_aware_validation", "Dependence-aware OOS inference and power"),
}
NEED_EXPRESSIONS = {
    "NEWS_INTELLIGENCE": "ASOF_JOIN(PRICE_FEATURES, NEWS_SURPRISE, EVENT_AGE_LIMIT) AND RELEASE_WINDOW_RISK",
    "MACRO_CONTEXT": "ASOF_JOIN(PRICE_TREND, RATES_SPREAD_CHANGE, MACRO_SURPRISE) AND MACRO_REVISION_GUARD",
    "CROSS_ASSET_CONTEXT": "DYNAMIC_DEPENDENCE(ASSET_RETURN, DXY_RETURN, RELATED_CURRENCY_RETURNS) AND CORRELATION_BREAK_ALERT",
    "LIQUIDITY_MICROSTRUCTURE": "NET_EDGE = EXPECTED_MOVE - SPREAD - COMMISSION - SLIPPAGE - SWAP; REQUIRE LIQUIDITY_FLOOR",
    "REGIME_ADAPTATION": "REGIME_CONDITIONAL_MODEL(PRICE_FEATURES, FILTERED_REGIME_PROBABILITY) AND CHANGEPOINT_UNCERTAINTY",
    "TURNING_POINT_UNCERTAINTY": "P(TURN_WITHIN(H)) AND CALIBRATED_PREDICTION_INTERVAL AND FALSE_ALARM_COST",
    "SESSION_SPECIALIZATION": "SESSION_CONDITIONAL_EDGE(PRICE_FEATURES, SESSION) AND PURGED_SESSION_HOLDOUT",
    "TAIL_RISK": "TAIL_HAZARD(RETURN_DISTRIBUTION, GAP_RISK, VOLATILITY_STATE) AND DRAWDOWN_CONSTRAINT",
    "STATISTICAL_VALIDATION": "DEPENDENCE_AWARE_OOS_TEST(HAC, CLUSTER_BOOTSTRAP, MULTIPLE_TESTING_CONTROL)",
}
FAMILY_NEEDS = {
    "SCALP": ("LIQUIDITY_MICROSTRUCTURE", "SESSION_SPECIALIZATION", "REGIME_ADAPTATION", "NEWS_INTELLIGENCE"),
    "SWING": ("REGIME_ADAPTATION", "CROSS_ASSET_CONTEXT", "NEWS_INTELLIGENCE", "STATISTICAL_VALIDATION"),
    "MULTI_DAY": ("MACRO_CONTEXT", "CROSS_ASSET_CONTEXT", "TAIL_RISK", "STATISTICAL_VALIDATION"),
    "FUTURE_TURNING_POINT": ("TURNING_POINT_UNCERTAINTY", "REGIME_ADAPTATION", "TAIL_RISK", "STATISTICAL_VALIDATION"),
}


def _fingerprint(value: dict[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def diagnose_research_needs(family: str, session: str = "UNKNOWN",
                            regime: str = "UNKNOWN",
                            observed: dict[str, Any] | None = None,
                            available_tools: list[str] | None = None,
                            event_context: str = "UNKNOWN",
                            event_type: str = "UNKNOWN") -> dict[str, Any]:
    family, session, regime = family.upper(), session.upper(), regime.upper()
    event_context = event_context.upper()
    if not isinstance(event_type, str) or not event_type.strip() or len(event_type) > 64:
        raise ValueError("event_type must be a non-empty identifier of at most 64 characters")
    event_type = " ".join(event_type.strip().upper().split())
    if family not in FAMILIES:
        raise ValueError("unknown research family")
    if session not in SESSIONS or regime not in REGIMES or event_context not in EVENT_CONTEXTS:
        raise ValueError("unknown session, regime or event context")
    observed = observed or {}
    available = set(available_tools or [])
    outcomes = observed.get("outcomes", {})
    resolved = int(outcomes.get("resolved", 0) or 0)
    losses = int(outcomes.get("losses", 0) or 0)
    effective_n = float(observed.get("effective_n", 0) or 0)
    win_rate = observed.get("win_rate")
    needs: list[dict[str, str]] = []
    for code in FAMILY_NEEDS[family]:
        tool, description = NEED_CATALOG[code]
        if tool not in available:
            needs.append({"code": code, "tool": tool,
                          "reason": description + " is not currently connected."})
    if regime in ("TRANSITION", "UNKNOWN") and "regime_specialist" not in available:
        if not any(n["code"] == "REGIME_ADAPTATION" for n in needs):
            needs.append({"code": "REGIME_ADAPTATION", "tool": "regime_specialist",
                          "reason": "Market regime is transitional or unknown; regime uncertainty needs specialist analysis."})
    if session == "UNKNOWN" and "session_specialist" not in available:
        if not any(n["code"] == "SESSION_SPECIALIZATION" for n in needs):
            needs.append({"code": "SESSION_SPECIALIZATION", "tool": "session_specialist",
                          "reason": "Session attribution is unavailable; session-specific edge cannot be inferred."})
    if resolved < 30 or effective_n < 30:
        if not any(n["code"] == "STATISTICAL_VALIDATION" for n in needs):
            needs.append({"code": "STATISTICAL_VALIDATION", "tool": NEED_CATALOG["STATISTICAL_VALIDATION"][0],
                          "reason": "Fewer than 30 resolved/effective observations; performance claims are underpowered."})
    if losses > 0 and resolved >= 10:
        needs.append({"code": "TAIL_RISK", "tool": NEED_CATALOG["TAIL_RISK"][0],
                      "reason": "Observed losses require a tail-loss and adverse-regime diagnosis."})
    if win_rate is not None and not 0 <= float(win_rate) <= 1:
        raise ValueError("win_rate must be between zero and one")
    diagnostic = {
        "family": family, "session": session, "regime": regime,
        "event_context": event_context, "event_type": event_type,
        "resolved_observations": resolved, "effective_observations": effective_n,
        "observed_win_rate": win_rate, "needs": needs,
        "status": "RESEARCH_GAPS_IDENTIFIED" if needs else "NO_GAP_DETECTED_WITH_SUPPLIED_CONTEXT",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    diagnostic["diagnostic_id"] = _fingerprint(diagnostic)
    return diagnostic


def evaluate_invention_readiness(specification: dict[str, Any],
                                 evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate sandbox eligibility from a supplied evidence packet, never production."""
    evidence = evidence or {}
    gates = ("mathematical_validity", "statistical_validity", "data_sufficiency",
             "temporal_oos", "net_economic_validity")
    failed = [gate for gate in gates if evidence.get(gate) is not True]
    required_artifacts = (
        "immutable_dataset_fingerprint", "baseline_comparison",
        "purged_walk_forward_report", "untouched_holdout_report",
        "all_in_cost_model", "multiple_testing_report", "adversarial_review",
    )
    missing_artifacts = [key for key in required_artifacts if not evidence.get(key)]
    sample_n = int(evidence.get("effective_oos_n", 0) or 0)
    independent_dates = int(evidence.get("independent_date_clusters", 0) or 0)
    actual_win = evidence.get("oos_win_rate")
    target_win = evidence.get("pre_registered_win_rate_target")
    lcb = evidence.get("net_expectancy_lcb_bps")
    if sample_n < 30:
        failed.append("minimum_effective_oos_sample")
    if independent_dates < 10:
        failed.append("minimum_independent_date_clusters")
    if (not isinstance(actual_win, (int, float)) or not math.isfinite(actual_win)
            or not isinstance(target_win, (int, float)) or not math.isfinite(target_win)
            or not (0 <= actual_win <= 1 and 0 < target_win <= 1 and actual_win >= target_win)):
        failed.append("pre_registered_win_rate_target_not_met")
    if not isinstance(lcb, (int, float)) or not math.isfinite(lcb) or lcb <= 0:
        failed.append("positive_net_expectancy_lower_bound_not_demonstrated")
    status = "READY_FOR_SANDBOX_EXPERIMENT" if not failed and not missing_artifacts else "BLOCKED_INSUFFICIENT_EVIDENCE"
    result = {
        "invention_id": specification.get("invention_id"),
        "family": specification.get("family"), "status": status,
        "evaluator_role": "INVENTION-EVALUATOR-001",
        "assessment_type": "PRELIMINARY_EVIDENCE_INTAKE_SCREEN",
        "evidence_source_status": "CALLER_SUPPLIED_REFERENCES_NOT_RESOLVED",
        "independent_review_required": True,
        "final_scientific_certification": "NOT_GRANTED",
        "failed_gates": failed, "missing_artifacts": missing_artifacts,
        "effective_oos_n": sample_n, "independent_date_clusters": independent_dates,
        "production_promotion": "FORBIDDEN",
        "note": "This is a preliminary evidence-intake screen only. Artifact references and gate claims are not independently resolved here; only the separate final-chain and independent-review process can certify research evidence. Sandbox eligibility is not production approval.",
        "assessed_at": datetime.now(timezone.utc).isoformat(),
    }
    result["assessment_id"] = _fingerprint(result)
    return result


def build_autonomous_research_cycle(family: str, session: str = "UNKNOWN",
                                    regime: str = "UNKNOWN",
                                    observed: dict[str, Any] | None = None,
                                    available_tools: list[str] | None = None,
                                    proposals: list[dict[str, Any]] | None = None,
                                    now: datetime | None = None,
                                    event_context: str = "UNKNOWN",
                                    event_type: str = "UNKNOWN",
                                    invention_limit: int = 8) -> dict[str, Any]:
    """Connect diagnostic -> targeted inventor -> evidence evaluator.

    The invention pause never disables observation or evaluation.
    """
    from app.research.invention import generate_inventions
    if isinstance(invention_limit, bool) or not isinstance(invention_limit, int) or not 0 <= invention_limit <= 8:
        raise ValueError("invention_limit must be an integer between 0 and 8")
    calendar = inventor_status(now=now)
    diagnostic = diagnose_research_needs(
        family, session, regime, observed, available_tools,
        event_context=event_context, event_type=event_type,
    )
    if not calendar["inventor_enabled"]:
        return {
            "mode": "AUTONOMOUS_RESEARCH_GOVERNANCE",
            "cycle_status": "INVENTION_PAUSED_BY_RESEARCH_CALENDAR",
            "diagnostic": diagnostic,
            "invention_status": calendar,
            "inventions_generated": 0,
            "inventions": [],
            "invention_evaluations": [],
            "interaction": ["DIAGNOSTICS_CONTINUE", "MARKET_AND_EXISTING_EVIDENCE_EVALUATION_CONTINUE",
                            "NEW_HYPOTHESIS_INVENTION_PAUSED"],
        }
    if invention_limit == 0:
        return {
            "mode": "AUTONOMOUS_RESEARCH_GOVERNANCE",
            "cycle_status": "DIAGNOSTIC_ONLY_SEGMENT_BUDGET",
            "invention_status": calendar,
            "diagnostic": diagnostic,
            "inventions_generated": 0,
            "inventions": [],
            "invention_evaluations": [],
            "interaction": ["SEGMENT_DIAGNOSTICS_CONTINUE", "INVENTION_BUDGET_RESERVED_FOR_PRIORITY_SEGMENTS"],
        }
    generated = generate_inventions(family, limit=invention_limit)
    needs = diagnostic["needs"]
    routed = []
    for index, spec in enumerate(generated):
        need = needs[index % len(needs)] if needs else {
            "code": "GENERAL_RESEARCH", "tool": "baseline_comparison",
            "reason": "No specific gap was supplied; generate a baseline research hypothesis.",
        }
        augmented = dict(spec)
        augmented["diagnostic_id"] = diagnostic["diagnostic_id"]
        augmented["target_need"] = need["code"]
        augmented["target_tool"] = need["tool"]
        augmented["expression_dsl"] = (
            "(" + augmented["expression_dsl"] + ") AND GAP_MODULE["
            + need["code"] + "]: " + NEED_EXPRESSIONS.get(
                need["code"], "BASELINE_COMPARISON_WITH_PREDECLARED_CONTROLS")
        )
        augmented["falsifiable_hypothesis"] = (
            augmented["falsifiable_hypothesis"] + " Additional target: " + need["reason"]
        )
        augmented["invention_id"] = _fingerprint({k: v for k, v in augmented.items() if k != "invention_id"})
        routed.append(augmented)
    proposal_map = {p.get("invention_id"): p for p in (proposals or [])}
    evaluations = [evaluate_invention_readiness(spec, proposal_map.get(spec["invention_id"], {}))
                   for spec in routed]
    return {
        "mode": "AUTONOMOUS_RESEARCH_GOVERNANCE",
        "cycle_status": "RESEARCH_ONLY_NO_PRODUCTION_PROMOTION",
        "invention_status": calendar,
        "diagnostic": diagnostic, "inventions_generated": len(routed),
        "inventions": routed, "invention_evaluations": evaluations,
        "interaction": [
            "DIAGNOSTIC_IDENTIFIES_GAP", "INVENTOR_GENERATES_TARGETED_HYPOTHESIS",
            "EVALUATOR_CHECKS_PREREQUISITES_AND_EVIDENCE",
            "ONLY_READY_PROPOSALS_MAY_ENTER_ISOLATED_SANDBOX",
            "INDEPENDENT_REVIEW_REQUIRED_BEFORE_ANY_PROMOTION",
        ],
    }


def _candidate_observations_for_nightly_review(audit: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert immutable candidate outcomes into cost-aware diagnostic rows."""
    if not isinstance(audit, dict) or not isinstance(audit.get("observations"), list):
        return []
    rows = []
    for item in audit["observations"]:
        if not isinstance(item, dict):
            continue
        direction = item.get("prediction_direction")
        status = item.get("outcome_status")
        net = item.get("net_return_bps")
        if direction == "ABSTAIN":
            outcome_status = "WAIT"
        elif status == "PENDING":
            outcome_status = "ACTIVE"
        elif direction in {"BUY", "SELL"} and isinstance(net, (int, float)) and not isinstance(net, bool):
            outcome_status = "HIT_TP" if net > 0 else "HIT_SL" if net < 0 else "EXPIRED"
        else:
            outcome_status = "WAIT"
        rows.append({
            "candidate_id": item.get("candidate_id"),
            "family": item.get("family", "UNKNOWN"),
            "status": outcome_status,
            "created_at": item.get("created_at"),
            "session": item.get("session", "UNKNOWN"),
            "regime": item.get("regime", "UNKNOWN"),
            "event_context": item.get("event_context", "UNKNOWN"),
            "event_type": item.get("event_type", "UNKNOWN"),
            "symbol": item.get("symbol", "UNKNOWN"),
            "tool_id": item.get("tool_id", "UNKNOWN"),
            "net_return_bps": net,
            "source": "IMMUTABLE_CANDIDATE_OUTCOME_LEDGER",
        })
    return rows


def run_autonomous_review(signal_store, experiment_store, output_dir, now=None,
                          invention_registry=None, assessment_registry=None):
    """Daily outcome diagnosis and isolated research proposal generation.

    Retains the scheduler contract; proposals are not strategy updates.
    """
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(ZoneInfo("Europe/Berlin"))
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    daily_path = target / ("autonomous-review-" + local.date().isoformat() + ".json")
    if daily_path.exists():
        return json.loads(daily_path.read_text(encoding="utf-8"))

    signal_rows = signal_store.list(limit=500)
    outcome_ledger_audit = {
        "status": "NOT_CONFIGURED",
        "registered_candidates": 0,
        "resolved_outcomes": 0,
        "pending_candidates": 0,
        "observations": [],
    }
    ledger_path = Path(__file__).resolve().parents[2] / "data" / "outcome_ledger.sqlite3"
    if ledger_path.exists():
        from app.audit.outcome_ledger_audit import build_outcome_ledger_audit
        from app.research.outcome_ledger import OutcomeLedger
        outcome_ledger_audit = build_outcome_ledger_audit(OutcomeLedger(str(ledger_path)))
    candidate_rows = _candidate_observations_for_nightly_review(outcome_ledger_audit)
    # Candidate outcomes are preferred for strategy diagnosis because their
    # returns are net of the preregistered cost model. Legacy SignalStore rows
    # remain a separate fallback and are never pooled into that win-rate.
    experiments = experiment_store.list(limit=500) if experiment_store else []
    proposals = []
    family_reviews = {}
    autonomy_cycles = []
    calendar = inventor_status(now=now)
    invention_ledger = invention_registry or InventionRegistry(str(target / "inventions.sqlite3"))
    assessment_ledger = assessment_registry or InventionEvaluationRegistry(str(target / "invention_assessments.sqlite3"))
    for family in ENGINES:
        signal_items = [row for row in signal_rows if row.get("family") == family]
        candidate_items = [row for row in candidate_rows if row.get("family") == family]
        items = candidate_items if candidate_items else signal_items
        tp = sum(1 for row in items if row.get("status") == "HIT_TP")
        sl = sum(1 for row in items if row.get("status") == "HIT_SL")
        resolved = tp + sl
        prior = [item for item in experiments if item.get("family") == family]
        if sl:
            weakness = str(sl) + " stop-loss outcomes among " + str(resolved) + " resolved signals"
        elif resolved < 30:
            weakness = "insufficient resolved outcomes for a reliable family/session/regime assessment"
        else:
            weakness = "reassess stability, costs, session segmentation and untouched holdout performance"
        proposal = None
        if calendar["inventor_enabled"]:
            proposal = propose_experiment(family, weakness, str(target / "proposals"))
            proposals.append(proposal)

        # Inventor diagnostics follow observed segments instead of pooling
        # evidence across sessions, regimes, or economic-event contexts.
        segment_rows: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
        for row in items:
            session_value = row.get("session")
            if not session_value and row.get("created_at"):
                try:
                    stamp = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
                    session_hour = stamp.astimezone(timezone.utc).hour
                    session_value = (
                        "LONDON" if 7 <= session_hour < 12 else
                        "OVERLAP" if 12 <= session_hour < 16 else
                        "NEW_YORK" if 16 <= session_hour < 21 else
                        "ASIA" if 0 <= session_hour < 7 else "OFF_HOURS"
                    )
                except (TypeError, ValueError):
                    session_value = "UNKNOWN"
            key = (
                str(session_value or "UNKNOWN").upper(),
                str(row.get("regime") or "UNKNOWN").upper(),
                str(row.get("event_context") or "UNKNOWN").upper(),
                str(row.get("event_type") or "UNKNOWN").strip().upper()[:64] or "UNKNOWN",
            )
            segment_rows.setdefault(key, []).append(row)
        if not segment_rows:
            segment_rows[("UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN")] = []

        # Keep full segment diagnostics, but bound nightly invention volume.
        # One priority segment per family receives the eight-hypothesis budget;
        # every other segment is still diagnosed and reported without creating
        # duplicate hypotheses for sparse/noisy slices.
        priority = sorted(
            segment_rows.items(),
            key=lambda entry: (
                sum(1 for row in entry[1] if row.get("status") in {"HIT_TP", "HIT_SL"}),
                len(entry[1]),
                entry[0],
            ),
            reverse=True,
        )[0][0]
        family_segment_reviews = []
        for (session, regime, event_context, event_type), segment_items in sorted(segment_rows.items()):
            segment_tp = sum(1 for row in segment_items if row.get("status") == "HIT_TP")
            segment_sl = sum(1 for row in segment_items if row.get("status") == "HIT_SL")
            segment_resolved = segment_tp + segment_sl
            receives_invention_budget = (session, regime, event_context, event_type) == priority
            cycle = build_autonomous_research_cycle(
                family=family, session=session, regime=regime,
                event_context=event_context, event_type=event_type,
                observed={
                    "outcomes": {"resolved": segment_resolved, "losses": segment_sl},
                    "win_rate": segment_tp / segment_resolved if segment_resolved else None,
                    # Effective sample size is deliberately not inferred from raw n.
                    "effective_n": 0,
                },
                available_tools=[], now=now,
                invention_limit=8 if receives_invention_budget else 0,
            )
            cycle["segment"] = {
                "family": family, "session": session, "regime": regime,
                "event_context": event_context, "event_type": event_type,
                "signals": len(segment_items), "resolved": segment_resolved,
                "take_profits": segment_tp, "stop_losses": segment_sl,
            }
            autonomy_cycles.append(cycle)
            invention_ledger.add_many(cycle["inventions"])
            for spec, assessment in zip(cycle["inventions"], cycle["invention_evaluations"]):
                assessment_ledger.record(spec["invention_id"], {
                    "evidence_source": "AUTONOMOUS_NIGHTLY_REVIEW",
                    "evidence_status": "NO_VERIFIED_OOS_EVIDENCE_SUPPLIED",
                    "diagnostic_id": cycle.get("diagnostic", {}).get("diagnostic_id"),
                    "segment": cycle.get("segment"),
                }, assessment)
            family_segment_reviews.append({
                **cycle["segment"],
                "diagnostic_id": cycle["diagnostic"]["diagnostic_id"],
                "research_gaps": cycle["diagnostic"]["needs"],
                "inventions_generated": cycle["inventions_generated"],
                "inventor_budget_allocated": receives_invention_budget and calendar["inventor_enabled"],
                "cycle_status": cycle["cycle_status"],
            })
        family_reviews[family] = {
            "signals": len(items),
            "candidate_records": len(candidate_items),
            "signal_store_records": len(signal_items),
            "metrics_source": "COST_AWARE_CANDIDATE_OUTCOMES" if candidate_items else "LEGACY_SIGNAL_STORE_FALLBACK",
            "take_profits": tp, "stop_losses": sl,
            "resolved": resolved,
            "descriptive_win_rate": tp / resolved if resolved else None,
            "prior_experiments": len(prior),
            "research_action": proposal["experiment_id"] if proposal else "INVENTION_PAUSED_BY_RESEARCH_CALENDAR",
            "segment_reviews": family_segment_reviews,
        }
    report = {
        "audit_date": local.date().isoformat(),
        "generated_at": now.isoformat(),
        "timezone": "Europe/Berlin",
        "mode": "AUTONOMOUS_RESEARCH_REVIEW_ONLY",
        "invention_status": calendar,
        "family_reviews": family_reviews,
        "candidate_outcome_audit": {
            key: value for key, value in outcome_ledger_audit.items()
            if key != "observations"
        },
        "candidate_rows_included_in_segment_diagnosis": len(candidate_rows),
        "signal_store_rows_included": len(signal_rows),
        "proposals": proposals,
        "autonomous_research_cycles": autonomy_cycles,
        "inventions_persisted": sum(x["inventions_generated"] for x in autonomy_cycles),
        "promotion": "DISABLED",
        "limitations": [
            "Win rate is descriptive and not a calibrated forecast.",
            "No live market data or external specialist feeds are assumed.",
            "The review creates research proposals only; it does not change any engine.",
        ],
    }
    daily_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
