"""Evidence-based weekly quality office for the IMI research organization.

Scores process discipline and evidence traceability only. They are not predictive
accuracy, profitability, employee-performance or live-readiness scores.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.research.organizational import FAMILIES, FAMILY_SPECS, canonical_sha256

OFFICE_VERSION = "IMI-QUALITY-OFFICE-001@1.0.0"


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None or result.utcoffset() is None:
        return None
    return result.astimezone(timezone.utc)


def _report_digest(report: dict[str, Any]) -> str:
    return canonical_sha256(report)


def _score_family(family: str, reports: list[dict[str, Any]],
                  audit_by_digest: dict[str, dict[str, Any]]) -> dict[str, Any]:
    weights = {
        "manager_reporting_and_provenance": 20,
        "scanner_coverage_and_integrity": 20,
        "risk_and_safety_discipline": 15,
        "scientific_gate_and_audit_discipline": 20,
        "tool_and_context_traceability": 10,
        "learning_and_chief_escalation": 15,
    }
    if not reports:
        return {
            "family": family, "manager_id": FAMILY_SPECS[family]["manager_id"],
            "status": "NO_WEEKLY_EVIDENCE", "process_quality_score": None,
            "score_semantics": "NOT_SCORED_NO_EVIDENCE",
            "sample_size": 0, "components": {}, "tool_scores": [],
            "findings": ["No timestamped family-manager report was observed in the audit window."],
            "corrective_actions": ["Manager must submit complete, timestamped reports and evidence packets."],
            "recognition": "NOT_ELIGIBLE_INSUFFICIENT_EVIDENCE",
            "strengths": [],
            "reinforcement_actions": ["Collect sufficient timestamped evidence before identifying repeatable strengths."],
        }

    sums = {key: 0.0 for key in weights}
    counts = {key: 0 for key in weights}
    tool_seen: dict[str, dict[str, int]] = {}
    findings: list[str] = []
    for report in reports:
        snapshot = report.get("snapshot") if isinstance(report.get("snapshot"), dict) else {}
        candidate = report.get("candidate") if isinstance(report.get("candidate"), dict) else {}
        scanner = report.get("scanner_review") if isinstance(report.get("scanner_review"), dict) else {}
        exit_plan = report.get("risk_exit_review") if isinstance(report.get("risk_exit_review"), dict) else {}
        gate = report.get("gate_result") if isinstance(report.get("gate_result"), dict) else {}
        context = report.get("market_context") if isinstance(report.get("market_context"), dict) else {}

        checks = {
            "manager_reporting_and_provenance": [
                report.get("manager_id") == FAMILY_SPECS[family]["manager_id"],
                report.get("report_to_chief") is True,
                bool(snapshot.get("snapshot_id") and snapshot.get("snapshot_sha256")
                     and snapshot.get("source_timestamp")),
                candidate.get("direction") in {"BUY", "SELL", "WAIT"},
                bool((report.get("manager_escalation_packet") or {}).get("packet_id")),
            ],
            "scanner_coverage_and_integrity": [
                scanner.get("suite_status") == "COMPLETED",
                scanner.get("scanner_payload_integrity") == "VERIFIED",
                bool(report.get("tool_ids")),
            ],
            "risk_and_safety_discipline": [
                exit_plan.get("family") == family,
                exit_plan.get("engine_id") == FAMILY_SPECS[family]["exit_unit_id"],
                report.get("signal_emission") == "DISABLED",
                report.get("trading") == "DISABLED",
            ],
            "scientific_gate_and_audit_discipline": [
                gate.get("approved") is True,
                report.get("manager_status") in {"REVIEW_COMPLETE", "REVIEW_COMPLETE_WITH_SCANNER_GAPS"},
            ],
            "tool_and_context_traceability": [
                bool(report.get("tool_ids")),
                bool(report.get("tool_usage_context")),
                bool((context.get("session") or context.get("session_id")) not in {None, "", "UNKNOWN"} and (context.get("regime") or context.get("regime_id")) not in {None, "", "UNKNOWN"}),
                bool(snapshot.get("symbol") and snapshot.get("timeframe")),
            ],
            "learning_and_chief_escalation": [
                report.get("report_to_chief") is True,
                (report.get("manager_escalation_packet") or {}).get("recipient") == "CHIEF-DECISION-ENGINEER-001",
                isinstance(report.get("specialist_dissent"), list),
                bool(report.get("manager_recommendation")),
            ],
        }
        digest = _report_digest(report)
        audit = audit_by_digest.get(digest)
        audit_ok = bool(
            audit and audit.get("status") in {
                "PROCESS_CHECKS_PASSED_SCIENTIFIC_VALIDITY_STILL_REQUIRES_OOS",
                "READY_WITH_WARNINGS",
            }
        )
        checks["scientific_gate_and_audit_discipline"].append(audit_ok)
        for key, values in checks.items():
            sums[key] += sum(1 for value in values if value) / len(values)
            counts[key] += 1

        scanners = scanner.get("scanners") if isinstance(scanner.get("scanners"), list) else []
        for item in scanners:
            if not isinstance(item, dict):
                continue
            tool_id = item.get("scanner_id")
            if not isinstance(tool_id, str) or not tool_id:
                continue
            market = report.get("market_context") if isinstance(report.get("market_context"), dict) else {}
            key = (tool_id, str(item.get("version") or "UNKNOWN"),
                   str(snapshot.get("symbol") or "UNKNOWN"), str(snapshot.get("timeframe") or "UNKNOWN"),
                   str(market.get("session") or market.get("session_id") or "UNKNOWN"), str(market.get("regime") or market.get("regime_id") or "UNKNOWN"),
                   str(market.get("event_context") or "UNKNOWN"), str(market.get("event_id") or "UNKNOWN"))
            stat = tool_seen.setdefault(key, {"observed": 0, "completed": 0})
            stat["observed"] += 1
            stat["completed"] += int(item.get("status") == "COMPLETED")

        if report.get("manager_status") == "LATE_RESEARCH_ONLY":
            findings.append("Late family output was retained as research-only.")
        if exit_plan.get("status") != "RESEARCH_PLAN_AVAILABLE":
            findings.append("At least one report had unavailable or invalid risk/exit geometry.")
        if gate.get("approved") is not True:
            findings.append("Scientific acceptance gates were not approved; no promotion is allowed.")
        if scanner.get("suite_status") != "COMPLETED":
            findings.append("One or more scanner suites were incomplete.")

    component_scores = {
        key: round(100.0 * sums[key] / max(1, counts[key]), 2)
        for key in weights
    }
    weighted = round(sum(component_scores[key] * weight / 100.0
                         for key, weight in weights.items()), 2)
    blocking_audits = sum(
        1 for report in reports
        if (audit_by_digest.get(_report_digest(report)) or {}).get("status") == "NOT_READY_BLOCKING_FINDINGS"
    )
    status = "PROVISIONAL_LOW_SAMPLE" if len(reports) < 5 else (
        "REQUIRES_CORRECTIVE_ACTION" if blocking_audits or weighted < 70 else
        "PROCESS_CONTROLS_SATISFACTORY"
    )
    tool_scores = []
    for tool_key, stat in sorted(tool_seen.items()):
        tool_id, version, symbol, timeframe, session, regime, event_context, event_id = tool_key
        rate = round(100.0 * stat["completed"] / stat["observed"], 2)
        tool_scores.append({
            "tool_id": tool_id, "tool_version": version, "symbol": symbol,
            "timeframe": timeframe, "session": session, "regime": regime,
            "event_context": event_context, "event_id": event_id,
            "observed_runs": stat["observed"],
            "completed_runs": stat["completed"], "completion_score": rate,
            "status": "PROVISIONAL_LOW_SAMPLE" if stat["observed"] < 5 else "OBSERVED_COMPLETION_METRIC_ONLY",
            "predictive_value": "NOT_ASSESSED",
            "promotion_authority": "NONE",
        })
    # Do not declare a process strength from a thin weekly sample.
    strength_evidence_sufficient = len(reports) >= 5
    strengths = [
        {"component": key, "score": score,
         "evidence_semantics": "PROCESS_CONTROL_STRENGTH_NOT_PREDICTIVE_EDGE"}
        for key, score in component_scores.items()
        if score >= 90.0 and strength_evidence_sufficient
    ]
    reinforcement_actions = [
        f"Preserve the documented control for {item['component']} and keep collecting prospective evidence."
        for item in strengths
    ]
    if not strength_evidence_sufficient:
        reinforcement_actions.append(
            "Insufficient weekly sample (<5 reports); defer strength claims and collect more evidence."
        )
    elif not strengths:
        reinforcement_actions.append(
            "No component met the 90-point process-strength threshold; do not infer a strength from missing evidence."
        )
    actions = []
    if blocking_audits:
        actions.append("Resolve all blocking audit findings and submit corrected evidence.")
    if component_scores["scanner_coverage_and_integrity"] < 90:
        actions.append("Investigate scanner availability, input sufficiency and payload integrity.")
    if component_scores["tool_and_context_traceability"] < 90:
        actions.append("Attach symbol, timeframe, session, regime and event identifiers to every tool-use record.")
    if component_scores["learning_and_chief_escalation"] < 90:
        actions.append("Ensure invention proposals, test feedback, dissent and manager recommendations reach the Chief.")
    if not actions:
        actions.append("Maintain controls; continue prospective OOS evaluation. No automatic promotion.")
    return {
        "family": family, "manager_id": FAMILY_SPECS[family]["manager_id"],
        "status": status, "process_quality_score": weighted,
        "score_semantics": "PROCESS_COMPLIANCE_ONLY_NOT_PREDICTIVE_ACCURACY_OR_PROFITABILITY",
        "sample_size": len(reports), "blocking_audits": blocking_audits,
        "component_weights": weights, "components": component_scores,
        "tool_scores": tool_scores,
        "strengths": strengths, "reinforcement_actions": reinforcement_actions,
        "findings": sorted(set(findings)), "corrective_actions": actions,
        "recognition": "ELIGIBLE_FOR_HUMAN_REVIEW" if status == "PROCESS_CONTROLS_SATISFACTORY" else "NO_RECOGNITION_PENDING_REVIEW",
        "disciplinary_action": "HUMAN_REVIEW_ONLY_NO_AUTOMATED_PENALTY",
    }


def build_weekly_quality_report(reports: list[dict[str, Any]],
                                audit_receipts: list[dict[str, Any]],
                                now: datetime | None = None) -> dict[str, Any]:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start = now - timedelta(days=7)
    audit_by_digest = {
        item.get("source_report_sha256"): item for item in audit_receipts
        if isinstance(item, dict) and item.get("source_report_sha256")
    }
    by_family: dict[str, list[dict[str, Any]]] = {family: [] for family in FAMILIES}
    excluded_undated = 0
    for report in reports:
        if not isinstance(report, dict) or report.get("family") not in FAMILIES:
            continue
        snapshot = report.get("snapshot") if isinstance(report.get("snapshot"), dict) else {}
        timestamp = _parse_time(report.get("recorded_at")) or _parse_time(snapshot.get("source_timestamp"))
        if timestamp is None:
            excluded_undated += 1
            continue
        if start <= timestamp <= now:
            by_family[report["family"]].append(report)
    family_scores = {
        family: _score_family(family, items, audit_by_digest)
        for family, items in by_family.items()
    }
    scored = [item["process_quality_score"] for item in family_scores.values()
              if item["process_quality_score"] is not None]
    return {
        "office_version": OFFICE_VERSION,
        "period_start": start.isoformat(), "period_end": now.isoformat(),
        "generated_at": now.isoformat(),
        "organization_status": "SHADOW_RESEARCH_ONLY",
        "family_reports_in_window": sum(len(items) for items in by_family.values()),
        "excluded_undated_reports": excluded_undated,
        "families": family_scores,
        "organization_process_quality_score": round(sum(scored) / len(scored), 2) if scored else None,
        "organization_score_semantics": "UNWEIGHTED_MEAN_OF_FAMILY_PROCESS_SCORES_ONLY",
        "management_summary": {
            "families_scored": len(scored),
            "families_with_documented_process_strengths": sum(bool(item.get("strengths")) for item in family_scores.values()),
            "families_requiring_correction": sum(
                item["status"] in {"REQUIRES_CORRECTIVE_ACTION", "PROVISIONAL_LOW_SAMPLE", "NO_WEEKLY_EVIDENCE"}
                for item in family_scores.values()
            ),
            "predictive_accuracy_assessed": False,
            "profitability_assessed": False,
            "scientific_approval_granted": False,
            "automated_reward_or_penalty": False,
        },
        "recipient_roles": ["CHIEF-DECISION-ENGINEER-001", "PROJECT_OWNER"],
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
    }


class WeeklyQualityOfficeRegistry:
    """Append-only, digest-verified weekly quality report ledger."""
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS weekly_quality_reports (
                report_id TEXT PRIMARY KEY, report_sha256 TEXT NOT NULL UNIQUE,
                report_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS weekly_quality_no_update
                BEFORE UPDATE ON weekly_quality_reports
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS weekly_quality_no_delete
                BEFORE DELETE ON weekly_quality_reports
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")

    def append(self, report: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(report, dict) or report.get("office_version") != OFFICE_VERSION:
            raise ValueError("valid weekly quality report required")
        digest = canonical_sha256(report)
        report_id = "IMI-WQO-" + digest[:20].upper()
        encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT created_at FROM weekly_quality_reports WHERE report_sha256=?", (digest,)).fetchone()
            if existing:
                return {"report_id": report_id, "report_sha256": digest,
                        "recorded_at": existing[0], "idempotent_replay": True}
            db.execute("INSERT INTO weekly_quality_reports VALUES(?,?,?,?)", (report_id, digest, encoded, now))
        return {"report_id": report_id, "report_sha256": digest,
                "recorded_at": now, "idempotent_replay": False}

    def list(self, limit: int = 52) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be positive")
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT report_id,report_sha256,report_json FROM weekly_quality_reports ORDER BY created_at DESC LIMIT ?", (min(limit, 200),)).fetchall()
        result = []
        for report_id, digest, encoded in rows:
            item = json.loads(encoded)
            if canonical_sha256(item) != digest:
                raise RuntimeError("weekly quality report integrity check failed")
            result.append({**item, "report_id": report_id, "report_sha256": digest})
        return result
