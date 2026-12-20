"""Single final decision authority with independent family lanes and specialist evidence."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.research.engines import ENGINES
from app.research.gates import acceptance_gates
from app.research.specialists import review_candidate
from app.research.scanner_suite import run_specialist_scanners
from app.research.multi_timeframe_imaging import scan_timeframe_stack
from app.research.risk_exit_engine import build_risk_exit_plan
from app.research.organizational import arbitrate_family_reports

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")


def _specialist(name: str, status: str, findings: list[str] | None = None) -> dict[str, Any]:
    return {"specialist": name, "status": status, "findings": findings or []}


def _asof_valid(item: dict[str, Any], snapshot_timestamp: str) -> bool:
    """Validate when information became knowable, not when a future event occurs.

    Legacy records use timestamp as publication time. Calendar records use
    published_at (must be <= snapshot) and scheduled_at (may be in the future).
    """
    try:
        published_raw = item.get("published_at", item.get("timestamp"))
        published = datetime.fromisoformat(str(published_raw).replace("Z", "+00:00"))
        snap = datetime.fromisoformat(snapshot_timestamp.replace("Z", "+00:00"))
        if published.tzinfo is None or snap.tzinfo is None or published > snap:
            return False
        if item.get("scheduled_at") is not None:
            scheduled = datetime.fromisoformat(str(item["scheduled_at"]).replace("Z", "+00:00"))
            if scheduled.tzinfo is None:
                return False
        return True
    except (KeyError, TypeError, ValueError):
        return False


def _high_impact_event_window(events: list[dict[str, Any]], snapshot_timestamp: str,
                              window_minutes: int = 30) -> list[dict[str, Any]]:
    try:
        snapshot_time = datetime.fromisoformat(snapshot_timestamp.replace("Z", "+00:00"))
        if snapshot_time.tzinfo is None:
            return []
    except (AttributeError, TypeError, ValueError):
        return []
    active = []
    for item in events:
        if str(item.get("impact", "")).upper() != "HIGH":
            continue
        raw = item.get("scheduled_at", item.get("timestamp"))
        try:
            event_time = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if event_time.tzinfo is None:
                continue
        except (TypeError, ValueError):
            continue
        minutes = (event_time - snapshot_time).total_seconds() / 60
        if -window_minutes <= minutes <= window_minutes:
            active.append({**item, "minutes_to_release": minutes})
    return active


def classify_session(timestamp: str) -> str:
    """Classify major FX clock sessions using IANA zones and daylight-saving rules.

    This is a clock-window approximation, not a broker/venue holiday calendar.
    """
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return "UNKNOWN"
        london = dt.astimezone(ZoneInfo("Europe/London"))
        new_york = dt.astimezone(ZoneInfo("America/New_York"))
        tokyo = dt.astimezone(ZoneInfo("Asia/Tokyo"))
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return "UNKNOWN"

    london_open = 8 <= london.hour < 17
    new_york_open = 8 <= new_york.hour < 17
    tokyo_open = 9 <= tokyo.hour < 18
    if london_open and new_york_open:
        return "OVERLAP"
    if london_open:
        return "LONDON"
    if new_york_open:
        return "NEW_YORK"
    if tokyo_open:
        return "ASIA"
    return "OFF_HOURS"


def _market_regime(snapshot: Any) -> str:
    closes = [float(c["close"]) for c in snapshot.candles[-60:]]
    if len(closes) < 30:
        return "UNKNOWN"
    returns = [(closes[i] / closes[i - 1]) - 1 for i in range(1, len(closes))]
    mean = sum(returns) / len(returns)
    variance = sum((x - mean) ** 2 for x in returns) / max(1, len(returns) - 1)
    vol = variance ** 0.5
    drift = abs(closes[-1] / closes[0] - 1)
    if vol > 0 and drift / (vol * (len(closes) ** 0.5)) > 1.5:
        return "TRENDING"
    if vol > 0 and vol > 0.002:
        return "HIGH_VOLATILITY"
    return "RANGING"


def _independent_lane(family: str, snapshot: Any, evidence: dict[str, Any]) -> dict[str, Any]:
    candidate = ENGINES[family](snapshot)
    gate = acceptance_gates(evidence)
    risk_exit_plan = build_risk_exit_plan(
        family=family, direction=candidate.direction,
        entry_price=candidate.reference_price, candles=list(snapshot.candles),
    )
    base_reviews = review_candidate({
        "family": family, "direction": candidate.direction,
        "data_status": candidate.data_status, "source": candidate.source,
        "source_timestamp": candidate.source_timestamp,
        "snapshot_id": candidate.snapshot_id, "rationale": candidate.rationale,
    }, evidence)
    specialists = [
        _specialist("Data Steward", "PASS", ["Snapshot provenance and checksum validated."]),
        _specialist("Technical Specialist", "PASS" if candidate.direction != "WAIT" else "NO_SETUP",
                    [candidate.rationale]),
        _specialist("Regime Scientist", "CONTEXT_ONLY", [evidence.get("regime", "UNKNOWN")]),
        _specialist("News Analyst",
                    "CONTEXT_VERIFIED" if evidence.get("news_asof_valid") is True else "CONTEXT_MISSING",
                    [] if evidence.get("news_asof_valid") is True else
                    ["News context is unavailable; this is not a blanket veto outside a verified event-risk window."]),
        _specialist("Macro Analyst",
                    "CONTEXT_VERIFIED" if evidence.get("macro_asof_valid") is True else "CONTEXT_MISSING",
                    [] if evidence.get("macro_asof_valid") is True else
                    ["Macro context is unavailable; family-specific research must quantify the missing context."]),
        _specialist("Cross-Asset Analyst",
                    "CONTEXT_VERIFIED" if evidence.get("cross_asset_asof_valid") is True else "CONTEXT_MISSING",
                    [] if evidence.get("cross_asset_asof_valid") is True else
                    ["Cross-asset context is unavailable; it is retained as uncertainty rather than a universal veto."]),
        _specialist("Microstructure Analyst",
                    "PASS" if evidence.get("microstructure_review") is True else "BLOCK",
                    [] if evidence.get("microstructure_review") is True else
                    ["Spread, liquidity and slippage evidence is missing."]),
        _specialist("Session Analyst",
                    "CONTEXT_VERIFIED" if evidence.get("session_evidence") is True else "CONTEXT_MISSING",
                    [] if evidence.get("session_evidence") is True else
                    ["Session-specific OOS evidence is missing; the candidate remains research-only until segmented evidence exists."]),
        _specialist("Quant Statistician",
                    "PASS" if evidence.get("statistical_validity") is True and evidence.get("temporal_oos") is True else "BLOCK",
                    [] if evidence.get("statistical_validity") is True and evidence.get("temporal_oos") is True else
                    ["Dependence-aware statistical and temporal OOS evidence is incomplete."]),
        _specialist("Risk & Execution Engineer",
                    "PASS" if evidence.get("net_economic_validity") is True and evidence.get("risk_review") is True else "BLOCK",
                    [] if evidence.get("net_economic_validity") is True and evidence.get("risk_review") is True else
                    ["Net-of-cost expectancy and risk controls are not demonstrated."]),
        _specialist("Risk & Exit Engineer",
                    "RESEARCH_PLAN_AVAILABLE" if risk_exit_plan["status"] == "RESEARCH_PLAN_AVAILABLE" else "GEOMETRY_UNAVAILABLE",
                    [risk_exit_plan.get("reason", "No risk/exit geometry.")]),
        _specialist("Performance Quality Auditor",
                    "PASS" if (
                        isinstance(evidence.get("oos_win_rate"), (int, float))
                        and isinstance(evidence.get("win_rate_target"), (int, float))
                        and 0 <= evidence.get("oos_win_rate") <= 1
                        and 0 < evidence.get("win_rate_target") <= 1
                        and evidence.get("oos_win_rate") >= evidence.get("win_rate_target")
                        and int(evidence.get("effective_oos_n", 0) or 0) >= 30
                        and int(evidence.get("independent_date_clusters", 0) or 0) >= 10
                        and float(evidence.get("net_expectancy_lcb_bps", 0) or 0) > 0
                    ) else "BLOCK",
                    [] if (
                        isinstance(evidence.get("oos_win_rate"), (int, float))
                        and isinstance(evidence.get("win_rate_target"), (int, float))
                        and 0 <= evidence.get("oos_win_rate") <= 1
                        and 0 < evidence.get("win_rate_target") <= 1
                        and evidence.get("oos_win_rate") >= evidence.get("win_rate_target")
                        and int(evidence.get("effective_oos_n", 0) or 0) >= 30
                        and int(evidence.get("independent_date_clusters", 0) or 0) >= 10
                        and float(evidence.get("net_expectancy_lcb_bps", 0) or 0) > 0
                    ) else ["Pre-registered win-rate target, effective sample, independent dates or positive net expectancy lower bound not demonstrated."]),
        _specialist("Adversarial Auditor",
                    "PASS" if evidence.get("adversarial_review") is True else "BLOCK",
                    [] if evidence.get("adversarial_review") is True else
                    ["Independent adversarial review is outstanding."]),
    ]
    # Context specialists inform the chief but do not vote or veto every
    # family. Only execution, statistical, risk and adversarial evidence are
    # universal gates. High-impact event windows add a dedicated event gate.
    critical = {
        "Data Steward", "Microstructure Analyst", "Quant Statistician",
        "Risk & Execution Engineer", "Performance Quality Auditor",
        "Adversarial Auditor",
    }
    specialists_pass = all(
        item["status"] == "PASS" for item in specialists
        if item["specialist"] in critical
    )
    event_window_active = evidence.get("high_impact_event_window_active") is True
    event_model_pass = (
        evidence.get("event_model_validated") is True
        and evidence.get("event_risk_assessed") is True
        and evidence.get("news_asof_valid") is True
    )
    event_gate = (not event_window_active) or event_model_pass
    approved = gate.approved and specialists_pass and event_gate and candidate.direction in ("BUY", "SELL")
    has_directional_opportunity = candidate.direction in ("BUY", "SELL")
    opportunity_status = (
        "SHADOW_APPROVED" if approved else
        "RESEARCH_CANDIDATE_GATE_INCOMPLETE" if has_directional_opportunity else
        "NO_SETUP"
    )
    failed_critical = [
        item["specialist"] for item in specialists
        if item["specialist"] in critical and item["status"] != "PASS"
    ]
    return {
        "family": family,
        "lane_id": family,
        "market_context": {
            "session": str(evidence.get("session", "UNKNOWN")).strip().upper(),
            "regime": str(evidence.get("regime", "UNKNOWN")).strip().upper(),
            "event_context": str(evidence.get("event_context", "UNKNOWN")).strip().upper(),
            "event_type": str(evidence.get("event_type", "UNKNOWN")).strip().upper(),
        },
        "candidate_direction": candidate.direction,
        "has_directional_opportunity": has_directional_opportunity,
        "opportunity_status": opportunity_status,
        "opportunity_retention": "RETAIN_FOR_AUDIT_AND_REASSESSMENT",
        "final_direction": candidate.direction if approved else "WAIT",
        "decision": "APPROVED_SHADOW_SIGNAL" if approved else "RESEARCH_CANDIDATE_RETAINED" if has_directional_opportunity else "BLOCKED_OR_WAIT",
        "failed_critical_specialists": failed_critical,
        "reference_price": candidate.reference_price,
        "risk_exit_plan": risk_exit_plan,
        "horizon": candidate.horizon,
        "specialists": specialists,
        "legacy_reviews": [{"specialist": x.specialist, "verdict": x.verdict,
                            "findings": list(x.findings)} for x in base_reviews],
        "gate_result": {"approved": gate.approved, "failed": list(gate.reasons)},
        "critical_specialists_passed": specialists_pass,
        "event_window_active": event_window_active,
        "event_model_gate": {"required": event_window_active, "passed": event_gate,
                             "failed_reasons": [] if event_gate else
                             ["High-impact event window requires validated pre-release/event model and event-risk assessment."]},
        "context_specialists_are_vetoes": False,
        "independence": "FAMILY_EVIDENCE_AND_HISTORY_MUST_BE_EVALUATED_SEPARATELY",
    }


class ChiefDecisionEngineer:
    """The sole final arbiter; specialist outputs are evidence, not votes."""

    def arbitrate_family_reports(self, reports: list[dict[str, Any]],
                                 super_trader_synthesis: dict[str, Any] | None = None) -> dict[str, Any]:
        """Review family-manager packets independently; synthesis is context, never a vote."""
        return arbitrate_family_reports(reports, super_trader_synthesis)

    def decide(self, snapshot: Any, evidence_by_family: dict[str, dict[str, Any]] | None = None,
               news: list[dict[str, Any]] | None = None,
               macro: list[dict[str, Any]] | None = None,
               news_feed_verified: bool = False,
               macro_feed_verified: bool = False,
               specialist_evidence: list[dict[str, Any]] | None = None,
               context_snapshots: list[Any] | None = None,
               expected_context_timeframes: list[str] | None = None,
               specialist_scans: dict[str, Any] | None = None) -> dict[str, Any]:
        snapshot.validate()
        evidence_by_family = evidence_by_family or {}
        snapshot_time = snapshot.source_timestamp
        news_records = news if isinstance(news, list) else []
        macro_records = macro if isinstance(macro, list) else []
        news_valid = news_feed_verified is True and bool(news_records) and all(
            _asof_valid(x, snapshot_time) for x in news_records
        )
        macro_valid = macro_feed_verified is True and bool(macro_records) and all(
            _asof_valid(x, snapshot_time) for x in macro_records
        )
        active_event_windows = _high_impact_event_window(news_records, snapshot_time) if news_valid else []
        if active_event_windows:
            nearest_minutes = min(abs(item["minutes_to_release"]) for item in active_event_windows)
            nearest = min(active_event_windows, key=lambda item: abs(item["minutes_to_release"]))
            if nearest_minutes <= 2:
                event_context = "RELEASE"
            elif nearest["minutes_to_release"] > 0:
                event_context = "PRE_RELEASE"
            else:
                event_context = "POST_RELEASE"
            raw_event_type = (
                nearest.get("event_type")
                or nearest.get("indicator_code")
                or nearest.get("title")
                or "UNKNOWN"
            )
            event_type = (
                " ".join(raw_event_type.strip().upper().split())[:64]
                if isinstance(raw_event_type, str) and raw_event_type.strip()
                else "UNKNOWN"
            )
        else:
            event_context = "NO_EVENT" if news_valid else "UNKNOWN"
            event_type = "NO_EVENT" if news_valid else "UNKNOWN"
        if specialist_scans is None:
            specialist_scans = run_specialist_scanners(snapshot)
        elif (
            not isinstance(specialist_scans, dict)
            or specialist_scans.get("snapshot_id") != snapshot.snapshot_id
        ):
            raise ValueError("family-manager scanner suite must match the exact decision snapshot")
        multi_timeframe_scan = scan_timeframe_stack(
            snapshot, context_snapshots, expected_timeframes=expected_context_timeframes
        )
        market_scan = specialist_scans["scanners"][0].get("result", {
            "scanner_id": "IMI-CANDLE-IMAGING-001", "status": specialist_scans["scanners"][0]["status"]
        })
        regime = _market_regime(snapshot)
        session = classify_session(snapshot_time)
        lanes = {}
        for family in FAMILIES:
            evidence = dict(evidence_by_family.get(family, {}))
            evidence["regime"] = regime
            evidence["session"] = session
            evidence["news_asof_valid"] = news_valid
            evidence["macro_asof_valid"] = macro_valid
            evidence["cross_asset_asof_valid"] = evidence.get("cross_asset_asof_valid") is True
            evidence["high_impact_event_window_active"] = bool(active_event_windows)
            evidence["event_context"] = event_context
            evidence["event_type"] = event_type
            lane = _independent_lane(family, snapshot, evidence)
            external = []
            for record in (specialist_evidence or []):
                output = record.get("output", {}) if isinstance(record, dict) else {}
                if output.get("family") == family:
                    external.append({
                        "role": output.get("role"),
                        "assessment": output.get("assessment"),
                        "calibration_status": output.get("calibration_status"),
                        "findings": output.get("findings", []),
                        "dissent": output.get("dissent", []),
                        "assumptions": output.get("assumptions", []),
                        "evidence_id": record.get("evidence_id"),
                        "response_sha256": record.get("response_sha256"),
                    })
            contradictions = [item for item in external if item["assessment"] == "CONTRADICT"]
            lane["external_specialist_evidence"] = external
            lane["external_specialist_count"] = len(external)
            lane["diagnostic_scanners"] = [
                {"scanner_id": item["scanner_id"], "status": item["status"]}
                for item in specialist_scans["scanners"]
            ]
            lane["multi_timeframe_context"] = multi_timeframe_scan
            attention_flags = []
            if contradictions:
                attention_flags.append("EXTERNAL_SPECIALIST_DISSENT_REQUIRES_CHIEF_REVIEW")
            if specialist_scans["suite_status"] != "COMPLETED":
                attention_flags.append("SPECIALIST_SCANNER_COVERAGE_PARTIAL")
            if multi_timeframe_scan["directional_context"] == "MIXED":
                attention_flags.append("MULTI_TIMEFRAME_DIRECTIONAL_DISAGREEMENT")
            if multi_timeframe_scan["status"] != "COMPLETED":
                attention_flags.append("MULTI_TIMEFRAME_CONTEXT_INCOMPLETE")
            lane["chief_attention_flags"] = attention_flags
            lane["external_specialist_semantics"] = "ADVISORY_CONTEXT_NOT_VOTES_OR_AUTOMATIC_VETOES"
            lanes[family] = lane
        approved = [name for name, lane in lanes.items() if lane["decision"] == "APPROVED_SHADOW_SIGNAL"]
        return {
            "mode": "CHIEF_ENGINEER_FINAL_ARBITRATION",
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "snapshot": {"symbol": snapshot.symbol, "timeframe": snapshot.timeframe,
                         "timestamp": snapshot_time, "snapshot_id": snapshot.snapshot_id},
            "market_scan": market_scan,
            "specialist_scans": specialist_scans,
            "multi_timeframe_scan": multi_timeframe_scan,
            "market_context": {"session_utc_approximation": session, "regime_diagnostic": regime,
                               "news_feed_verified": news_feed_verified,
                               "news_items_asof_valid": news_valid,
                               "macro_feed_verified": macro_feed_verified,
                               "macro_items_asof_valid": macro_valid,
                               "high_impact_event_window_active": bool(active_event_windows),
                               "active_high_impact_events": active_event_windows,
                               "event_context": event_context,
                               "event_type": event_type,
                               "event_policy": "EVENTS_ARE_CONTEXT_NOT_VOTES; A_HIGH_IMPACT_WINDOW_REQUIRES_VALIDATED_EVENT_MODEL_EVIDENCE"},
            "family_lanes": lanes,
            "approved_shadow_signal_families": approved,
            "final_count": len(approved),
            "directional_opportunity_families": [
                family for family, lane in lanes.items()
                if lane["has_directional_opportunity"]
            ],
            "directional_opportunity_count": sum(
                1 for lane in lanes.values() if lane["has_directional_opportunity"]
            ),
            "retained_research_candidate_count": sum(
                1 for lane in lanes.values()
                if lane["opportunity_status"] == "RESEARCH_CANDIDATE_GATE_INCOMPLETE"
            ),
            "candidate_retention_policy": "Do not discard directional candidates merely because evidence gates are incomplete; retain them for diagnosis and future re-evaluation. Retention does not make them approved signals.",
            "production_execution": "DISABLED",
            "cross_horizon_policy": "SCALP_SWING_AND_MULTI_DAY_ARE_SEPARATE_HORIZON_HYPOTHESES; OPPOSING_DIRECTIONS_ARE_ALLOWED_AND_MUST_BE_RECORDED_AS_HORIZON_CONFLICT_CONTEXT_NOT_UNIVERSAL_VETOES",
            "decision_rule": "No majority vote. Each family independently passes all five scientific gates and critical execution/statistical/risk/adversarial checks. Context specialists do not impose universal vetoes. A verified high-impact event window adds a dedicated validated event-model gate.",
            "evidence_warning": "Evidence supplied to this preview endpoint is not independently attested by the API. Do not treat caller-supplied booleans as verified proof.",
        }
