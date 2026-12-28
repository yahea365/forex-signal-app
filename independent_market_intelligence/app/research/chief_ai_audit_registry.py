"""Append-only registry for AI system-audit reports routed to the Chief.

This is deliberately separate from signal candidates and Chief signal decisions:
an audit report is evidence for human review, never a signal approval or trade.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.research.organizational import canonical_sha256


AUDIT_SOURCES = {"QWEN_OLLAMA", "EXTERNAL_AI_TWO"}
AUDIT_STATUSES = {"COMPLETED", "PARTIAL"}
SEVERITY_KEYS = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}


def _validate_report(report: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(report, dict):
        raise ValueError("AI audit report must be an object")

    source = str(report.get("source", "")).strip().upper()
    if source not in AUDIT_SOURCES:
        raise ValueError("unsupported AI audit source")
    model = str(report.get("model", "")).strip()
    if not model or len(model) > 128:
        raise ValueError("AI audit model is required")
    runtime = str(report.get("runtime", "")).strip().upper()
    if runtime not in {"OLLAMA_LOCAL", "EXTERNAL_PROVIDER"}:
        raise ValueError("AI audit runtime is invalid")
    if source == "QWEN_OLLAMA" and (runtime != "OLLAMA_LOCAL" or not model.lower().startswith("qwen")):
        raise ValueError("QWEN_OLLAMA must identify a Qwen model running through local Ollama")
    if source == "EXTERNAL_AI_TWO" and runtime != "EXTERNAL_PROVIDER":
        raise ValueError("EXTERNAL_AI_TWO must identify an external provider runtime")

    audited_commit = str(report.get("audited_commit", "")).strip().lower()
    if not re.fullmatch(r"[0-9a-f]{40}", audited_commit):
        raise ValueError("audited_commit must be a full Git commit SHA")
    report_sha256 = str(report.get("report_sha256", "")).strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", report_sha256):
        raise ValueError("report_sha256 must be a SHA-256 digest")

    report_ref = str(report.get("report_ref", "")).strip()
    if not report_ref or len(report_ref) > 2048 or urlparse(report_ref).scheme != "https":
        raise ValueError("report_ref must be a valid HTTPS reference")
    summary = str(report.get("summary", "")).strip()
    if not summary or len(summary) > 16000:
        raise ValueError("audit summary is required and must be at most 16000 characters")

    status = str(report.get("status", "")).strip().upper()
    if status not in AUDIT_STATUSES:
        raise ValueError("AI audit status must be COMPLETED or PARTIAL")

    severity_counts_status = str(report.get("severity_counts_status", "NOT_COMPUTED")).upper()
    if severity_counts_status not in {"COMPUTED", "NOT_COMPUTED", "UNAVAILABLE"}:
        raise ValueError("severity_counts_status is invalid")
    severity_counts = report.get("severity_counts")
    if severity_counts is not None:
        if not isinstance(severity_counts, dict) or set(severity_counts) - SEVERITY_KEYS:
            raise ValueError("severity_counts must contain only known severity keys")
        normalized = {}
        for key, value in severity_counts.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("severity counts must be non-negative integers")
            normalized[key] = value
        severity_counts = normalized

    scope = str(report.get("scope", "")).strip().upper()
    if scope != "IMI_ONLY":
        raise ValueError("AI audit scope must be explicitly IMI_ONLY")
    if report.get("signal_emission") != "DISABLED":
        raise ValueError("AI audit cannot enable signal emission")
    if report.get("trading") != "DISABLED":
        raise ValueError("AI audit cannot enable trading")
    if report.get("code_changes") != "NONE":
        raise ValueError("AI audit registry accepts read-only reports only")
    if report.get("chief_review_required") is not True:
        raise ValueError("Chief review is mandatory for AI audit reports")

    return {
        "source": source,
        "model": model,
        "runtime": runtime,
        "audited_commit": audited_commit,
        "report_sha256": report_sha256,
        "report_ref": report_ref,
        "summary": summary,
        "status": status,
        "scope": scope,
        "severity_counts": severity_counts,
        "severity_counts_status": severity_counts_status,
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "code_changes": "NONE",
        "chief_review_required": True,
        "review_status": "PENDING_CHIEF_REVIEW",
    }


class ChiefAIAuditReportRegistry:
    """Append-only, digest-verified registry for independent AI audit receipts."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS chief_ai_audit_reports (
                    report_id TEXT PRIMARY KEY,
                    payload_sha256 TEXT NOT NULL UNIQUE,
                    report_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE TRIGGER IF NOT EXISTS chief_ai_audit_no_update
                BEFORE UPDATE ON chief_ai_audit_reports
                BEGIN SELECT RAISE(ABORT, 'Chief AI audit ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS chief_ai_audit_no_delete
                BEFORE DELETE ON chief_ai_audit_reports
                BEGIN SELECT RAISE(ABORT, 'Chief AI audit ledger is append-only'); END""")

    def append(self, report: dict[str, Any]) -> dict[str, Any]:
        payload = _validate_report(report)
        digest = canonical_sha256(payload)
        report_id = "IMI-AI-AUDIT-" + digest[:20].upper()
        record = {**payload, "report_id": report_id, "payload_sha256": digest}
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT report_id, recorded_at FROM chief_ai_audit_reports WHERE payload_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                return {
                    "report_id": existing[0],
                    "recorded_at": existing[1],
                    "idempotent_replay": True,
                    "review_status": "PENDING_CHIEF_REVIEW",
                }
            db.execute(
                "INSERT INTO chief_ai_audit_reports VALUES(?,?,?,?)",
                (report_id, digest, encoded, now),
            )
        return {
            "report_id": report_id,
            "payload_sha256": digest,
            "recorded_at": now,
            "idempotent_replay": False,
            "review_status": "PENDING_CHIEF_REVIEW",
        }

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT report_json, payload_sha256, recorded_at FROM chief_ai_audit_reports ORDER BY recorded_at DESC LIMIT ?",
                (min(limit, 2000),),
            ).fetchall()
        results = []
        for encoded, digest, recorded_at in rows:
            item = json.loads(encoded)
            item["recorded_at"] = recorded_at
            payload = {key: value for key, value in item.items() if key not in {"report_id", "payload_sha256", "recorded_at"}}
            if canonical_sha256(payload) != digest or item.get("payload_sha256") != digest:
                raise RuntimeError("Chief AI audit ledger integrity check failed")
            expected_id = "IMI-AI-AUDIT-" + digest[:20].upper()
            if item.get("report_id") != expected_id:
                raise RuntimeError("Chief AI audit report identity mismatch")
            results.append(item)
        return results
