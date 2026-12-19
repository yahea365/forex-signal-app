"""Single final decision authority with independent family lanes and specialist evidence."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.research.engines import ENGINES
from app.research.gates import acceptance_gates
from app.research.specialists import review_candidate

FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")


def _specialist(name: str, status: str, findings: list[str] | None = None) -> dict[str, Any]:
    return {"specialist": name, "status": status, "findings": findings or []}


def _asof_valid(item: dict[str, Any], snapshot_timestamp: str) -> bool:
    try:
        event = datetime.fromisoformat(str(item["timestamp"]).replace("Z", "+00:00"))
        snap = datetime.fromisoformat(snapshot_timestamp.replace("Z", "+00:00"))
        if event.tzinfo is None or snap.tzinfo is None:
            return False
        return event <= snap
    except (KeyError, TypeError, ValueError):
        return False


def classify_session(timestamp: str) -> str:
    """Approximate UTC session buckets; broker/venue calendars and DST are not inferred."""
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return "UNKNOWN"
        hour = dt.hour
    except (TypeError, ValueError):
        return "UNKNOWN"
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 16:
        return "OVERLAP"
    if 16 <= hour < 21:
        return "NEW_YORK"
    if 0 <= hour < 7:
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
                    "PASS" if evidence.get("news_asof_valid") is True else "BLOCK",
                    [] if evidence.get("news_asof_valid") is True else
                    ["A complete, timestamp-safe economic-news feed is not verified."]),
        _specialist("Macro Analyst",
                    "PASS" if evidence.get("macro_asof_valid") is True else "BLOCK",
                    [] if evidence.get("macro_asof_valid") is True else
                    ["A complete, timestamp-safe macro/rates feed is not verified."]),
        _specialist("Cross-Asset Analyst",
                    "PASS" if evidence.get("cross_asset_asof_valid") is True else "BLOCK",
                    [] if evidence.get("cross_asset_asof_valid") is True else
                    ["Cross-asset/index context is not available or not as-of validated."]),
        _specialist("Microstructure Analyst",
                    "PASS" if evidence.get("microstructure_review") is True else "BLOCK",
                    [] if evidence.get("microstructure_review") is True else
                    ["Spread, liquidity and slippage evidence is missing."]),
        _specialist("Session Analyst",
                    "PASS" if evidence.get("session_evidence") is True else "BLOCK",
                    [] if evidence.get("session_evidence") is True else
                    ["Session-specific OOS evidence is missing."]),
        _specialist("Quant Statistician",
                    "PASS" if evidence.get("statistical_validity") is True and evidence.get("temporal_oos") is True else "BLOCK",
                    [] if evidence.get("statistical_validity") is True and evidence.get("temporal_oos") is True else
                    ["Dependence-aware statistical and temporal OOS evidence is incomplete."]),
        _specialist("Risk & Execution Engineer",
                    "PASS" if evidence.get("net_economic_validity") is True and evidence.get("risk_review") is True else "BLOCK",
                    [] if evidence.get("net_economic_validity") is True and evidence.get("risk_review") is True else
                    ["Net-of-cost expectancy and risk controls are not demonstrated."]),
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
    critical = {
        "News Analyst", "Macro Analyst", "Cross-Asset Analyst",
        "Microstructure Analyst", "Session Analyst", "Quant Statistician",
        "Risk & Execution Engineer", "Performance Quality Auditor",
        "Adversarial Auditor",
    }
    specialists_pass = all(
        item["status"] == "PASS" for item in specialists
        if item["specialist"] in critical
    )
    approved = gate.approved and specialists_pass and candidate.direction in ("BUY", "SELL")
    return {
        "family": family,
        "lane_id": family,
        "candidate_direction": candidate.direction,
        "final_direction": candidate.direction if approved else "WAIT",
        "decision": "APPROVED_SHADOW_SIGNAL" if approved else "BLOCKED_OR_WAIT",
        "reference_price": candidate.reference_price,
        "horizon": candidate.horizon,
        "specialists": specialists,
        "legacy_reviews": [{"specialist": x.specialist, "verdict": x.verdict,
                            "findings": list(x.findings)} for x in base_reviews],
        "gate_result": {"approved": gate.approved, "failed": list(gate.reasons)},
        "critical_specialists_passed": specialists_pass,
        "independence": "FAMILY_EVIDENCE_AND_HISTORY_MUST_BE_EVALUATED_SEPARATELY",
    }


class ChiefDecisionEngineer:
    """The sole final arbiter; specialist outputs are evidence, not votes."""

    def decide(self, snapshot: Any, evidence_by_family: dict[str, dict[str, Any]] | None = None,
               news: list[dict[str, Any]] | None = None,
               macro: list[dict[str, Any]] | None = None,
               news_feed_verified: bool = False,
               macro_feed_verified: bool = False) -> dict[str, Any]:
        snapshot.validate()
        evidence_by_family = evidence_by_family or {}
        snapshot_time = snapshot.source_timestamp
        news_valid = news_feed_verified and all(_asof_valid(x, snapshot_time) for x in (news or []))
        macro_valid = macro_feed_verified and all(_asof_valid(x, snapshot_time) for x in (macro or []))
        regime = _market_regime(snapshot)
        session = classify_session(snapshot_time)
        lanes = {}
        for family in FAMILIES:
            evidence = dict(evidence_by_family.get(family, {}))
            evidence["regime"] = regime
            evidence["news_asof_valid"] = news_valid
            evidence["macro_asof_valid"] = macro_valid
            evidence["cross_asset_asof_valid"] = evidence.get("cross_asset_asof_valid") is True
            lanes[family] = _independent_lane(family, snapshot, evidence)
        approved = [name for name, lane in lanes.items() if lane["decision"] == "APPROVED_SHADOW_SIGNAL"]
        return {
            "mode": "CHIEF_ENGINEER_FINAL_ARBITRATION",
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "snapshot": {"symbol": snapshot.symbol, "timeframe": snapshot.timeframe,
                         "timestamp": snapshot_time, "snapshot_id": snapshot.snapshot_id},
            "market_context": {"session_utc_approximation": session, "regime_diagnostic": regime,
                               "news_feed_verified": news_feed_verified,
                               "news_items_asof_valid": news_valid,
                               "macro_feed_verified": macro_feed_verified,
                               "macro_items_asof_valid": macro_valid},
            "family_lanes": lanes,
            "approved_shadow_signal_families": approved,
            "final_count": len(approved),
            "production_execution": "DISABLED",
            "decision_rule": "No majority vote. Each family independently passes all five gates, all critical specialists and its pre-registered performance target; missing critical evidence blocks that family's directional output.",
            "evidence_warning": "Evidence supplied to this preview endpoint is not independently attested by the API. Do not treat caller-supplied booleans as verified proof.",
        }
