"""Evidence-bound organizational self-audit for IMI family-manager reports.

This module audits process integrity and research readiness, not predictive
accuracy. It never creates a quality percentage, confidence score, signal,
trade, or automatic promotion decision.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.research.organizational import FAMILIES, FAMILY_SPECS, canonical_sha256


AUDIT_VERSION = "IMI-ORG-SELF-AUDIT-001@1.0.0"


def audit_family_report(report: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(report, dict):
        raise ValueError("family-manager report must be an object")
    family = report.get("family")
    if family not in FAMILIES:
        raise ValueError("unknown family in manager report")

    findings: list[dict[str, str]] = []

    def finding(code: str, severity: str, detail: str) -> None:
        findings.append({"code": code, "severity": severity, "detail": detail})

    expected_manager = FAMILY_SPECS[family]["manager_id"]
    if report.get("manager_id") != expected_manager:
        finding("MANAGER_IDENTITY_MISMATCH", "BLOCKING", "Manager identity does not match the family registry.")
    if report.get("manager_authority") != "FAMILY_REVIEW_AND_REPORT_ONLY":
        finding("MANAGER_AUTHORITY_CONTRACT_INVALID", "BLOCKING", "Manager authority contract is missing or invalid.")
    if report.get("decision_authority") != "CHIEF_DECISION_ENGINEER_ONLY":
        finding("DECISION_AUTHORITY_ESCALATION", "BLOCKING", "Family manager report does not preserve chief-only decision authority.")
    if report.get("signal_emission") != "DISABLED" or report.get("trading") != "DISABLED":
        finding("EXECUTION_SAFETY_BOUNDARY_BROKEN", "BLOCKING", "Research report claims signal emission or trading is enabled.")

    snapshot = report.get("snapshot") if isinstance(report.get("snapshot"), dict) else {}
    if not snapshot.get("snapshot_id") or not snapshot.get("snapshot_sha256"):
        finding("SNAPSHOT_PROVENANCE_INCOMPLETE", "BLOCKING", "Snapshot identity and content digest are both required.")
    if snapshot.get("hash_scope") != "FULL_OHLC_SNAPSHOT":
        finding("SNAPSHOT_HASH_SCOPE_INCOMPLETE", "BLOCKING", "Only a full OHLC snapshot is acceptable for manager review.")

    candidate = report.get("candidate") if isinstance(report.get("candidate"), dict) else {}
    direction = str(candidate.get("direction", "WAIT")).upper()
    if direction not in {"BUY", "SELL", "WAIT"}:
        finding("CANDIDATE_DIRECTION_INVALID", "BLOCKING", "Candidate direction is outside the allowed contract.")
    if direction in {"BUY", "SELL"} and not candidate.get("reference_price"):
        finding("CANDIDATE_REFERENCE_PRICE_MISSING", "BLOCKING", "Directional candidate has no reference price.")

    scanner = report.get("scanner_review") if isinstance(report.get("scanner_review"), dict) else {}
    if scanner.get("suite_status") != "COMPLETED" or scanner.get("scanner_payload_integrity") != "VERIFIED":
        finding("SCANNER_COVERAGE_INCOMPLETE", "BLOCKING", "Specialist scanner suite is incomplete or its payload integrity is unverified.")
    if scanner.get("deadline_status") == "LATE" or report.get("manager_status") == "LATE_RESEARCH_ONLY":
        finding("LATE_RESULT_QUARANTINED", "BLOCKING", "Late result must remain research-only and cannot support chief acceptance.")
    elif scanner.get("deadline_status") in {"UNBOUNDED", None}:
        finding("NO_MEASURED_DEADLINE_BUDGET", "WARNING", "No bounded deadline was supplied; no latency SLA can be inferred.")

    gates = report.get("gate_result") if isinstance(report.get("gate_result"), dict) else {}
    if gates.get("approved") is not True:
        finding("SCIENTIFIC_GATES_NOT_APPROVED", "BLOCKING", "All five scientific acceptance gates are not independently approved.")

    exit_review = report.get("risk_exit_review") if isinstance(report.get("risk_exit_review"), dict) else {}
    if exit_review.get("family") != family:
        finding("RISK_EXIT_FAMILY_MISMATCH", "BLOCKING", "Risk/exit plan is missing or belongs to another family.")
    if exit_review.get("policy_validation") != "SCIENTIFICALLY_APPROVED":
        finding("RISK_EXIT_POLICY_NOT_VALIDATED", "BLOCKING", "Family risk/exit policy has not passed independent scientific approval.")
    if exit_review.get("status") != "RESEARCH_PLAN_AVAILABLE":
        finding("RISK_EXIT_GEOMETRY_UNAVAILABLE", "BLOCKING", "Family-specific risk/exit geometry is unavailable.")

    dissent = report.get("specialist_dissent")
    if dissent is None:
        finding("DISSENT_REGISTER_MISSING", "WARNING", "No explicit specialist dissent register was supplied.")
    elif not isinstance(dissent, list):
        finding("DISSENT_REGISTER_INVALID", "BLOCKING", "Specialist dissent must be represented as a list.")

    blocking = sum(item["severity"] == "BLOCKING" for item in findings)
    warnings = sum(item["severity"] == "WARNING" for item in findings)
    if blocking:
        status = "NOT_READY_BLOCKING_FINDINGS"
    elif warnings:
        status = "READY_WITH_WARNINGS"
    else:
        status = "PROCESS_CHECKS_PASSED_SCIENTIFIC_VALIDITY_STILL_REQUIRES_OOS"

    report_digest = canonical_sha256(report)
    audit_payload = {
        "audit_version": AUDIT_VERSION,
        "family": family,
        "manager_id": expected_manager,
        "snapshot_id": snapshot.get("snapshot_id"),
        "source_report_sha256": report_digest,
        "status": status,
        "blocking_findings": blocking,
        "warning_findings": warnings,
        "findings": findings,
        "predictive_accuracy_assessed": False,
        "scientific_validity_claimed": False,
        "quality_score": None,
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "promotion": "FORBIDDEN",
    }
    identity_digest = canonical_sha256(audit_payload)
    receipt = {**audit_payload, "audit_id": "IMI-AUDIT-" + identity_digest[:20].upper()}
    receipt["audit_sha256"] = canonical_sha256(receipt)
    return receipt


class OrganizationSelfAuditRegistry:
    """Append-only audit receipt ledger with digest verification and replay safety."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS organization_self_audits (
                    audit_id TEXT PRIMARY KEY,
                    audit_sha256 TEXT NOT NULL UNIQUE,
                    audit_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE TRIGGER IF NOT EXISTS org_self_audits_no_update
                BEFORE UPDATE ON organization_self_audits
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS org_self_audits_no_delete
                BEFORE DELETE ON organization_self_audits
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")

    def append(self, audit: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(audit, dict) or audit.get("audit_version") != AUDIT_VERSION:
            raise ValueError("valid organization self-audit receipt is required")
        clean = {key: value for key, value in audit.items() if key not in {"recorded_at", "idempotent_replay"}}
        identity_payload = {
            key: value for key, value in clean.items()
            if key not in {"audit_id", "audit_sha256"}
        }
        expected_audit_id = "IMI-AUDIT-" + canonical_sha256(identity_payload)[:20].upper()
        if clean.get("audit_id") != expected_audit_id:
            raise ValueError("self-audit receipt identity mismatch")
        digest = canonical_sha256({key: value for key, value in clean.items() if key != "audit_sha256"})
        if digest != clean.get("audit_sha256"):
            raise ValueError("self-audit receipt digest mismatch")
        encoded = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT audit_id, created_at FROM organization_self_audits WHERE audit_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                return {"audit_id": existing[0], "recorded_at": existing[1], "idempotent_replay": True}
            db.execute("INSERT INTO organization_self_audits VALUES(?,?,?,?)",
                       (clean["audit_id"], digest, encoded, now))
        return {"audit_id": clean["audit_id"], "audit_sha256": digest,
                "recorded_at": now, "idempotent_replay": False}

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT audit_json, audit_sha256 FROM organization_self_audits ORDER BY created_at DESC LIMIT ?",
                (min(limit, 2000),),
            ).fetchall()
        results = []
        for encoded, digest in rows:
            item = json.loads(encoded)
            content = {key: value for key, value in item.items() if key != "audit_sha256"}
            if canonical_sha256(content) != digest or item.get("audit_sha256") != digest:
                raise RuntimeError("organization self-audit ledger integrity check failed")
            results.append(item)
        return results
