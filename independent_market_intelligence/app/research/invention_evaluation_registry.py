"""Append-only, replayable evidence ledger for invented hypotheses."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


class InventionAssessmentConflict(ValueError):
    """Raised when an assessment identity is reused with different evidence."""


class InventionEvaluationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS invention_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    invention_id TEXT NOT NULL,
                    assessed_at TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL,
                    assessment_json TEXT NOT NULL,
                    evidence_json TEXT
                )
            """)
            columns = {row["name"] for row in db.execute(
                "PRAGMA table_info(invention_assessments)"
            ).fetchall()}
            # Existing rows cannot be reconstructed: preserve them as explicitly
            # legacy/unverifiable rather than inventing evidence payloads.
            if "evidence_json" not in columns:
                db.execute("ALTER TABLE invention_assessments ADD COLUMN evidence_json TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS idx_invention_assessment_id ON invention_assessments(invention_id, assessed_at)")
            db.execute("""CREATE TRIGGER IF NOT EXISTS invention_assessments_no_update
                BEFORE UPDATE ON invention_assessments
                BEGIN SELECT RAISE(ABORT, 'append-only invention assessment registry'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS invention_assessments_no_delete
                BEFORE DELETE ON invention_assessments
                BEGIN SELECT RAISE(ABORT, 'append-only invention assessment registry'); END""")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _canonical(value: dict[str, Any]) -> str:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        )

    @classmethod
    def _assessment_identity(cls, assessment: dict[str, Any]) -> str:
        payload = dict(assessment)
        payload.pop("assessment_id", None)
        return hashlib.sha256(cls._canonical(payload).encode("utf-8")).hexdigest()

    @classmethod
    def _validate_assessment(cls, assessment: dict[str, Any], invention_id: str) -> None:
        if not isinstance(assessment, dict):
            raise ValueError("assessment must be an object")
        assessment_id = assessment.get("assessment_id")
        if not isinstance(assessment_id, str) or not re.fullmatch(r"[0-9a-f]{64}", assessment_id):
            raise ValueError("assessment_id must be a lowercase SHA-256 digest")
        if cls._assessment_identity(assessment) != assessment_id:
            raise ValueError("assessment_id does not match canonical assessment content")
        if assessment.get("invention_id") != invention_id:
            raise ValueError("assessment invention_id does not match the registry key")

    @staticmethod
    def _evidence_hash(evidence_json: str) -> str:
        return hashlib.sha256(evidence_json.encode("utf-8")).hexdigest()

    def record(self, invention_id: str, evidence: dict[str, Any],
               assessment: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(invention_id, str) or not re.fullmatch(r"[0-9a-f]{64}", invention_id):
            raise ValueError("invention_id must be a lowercase SHA-256 digest")
        if not isinstance(evidence, dict):
            raise ValueError("evidence must be an object")
        self._validate_assessment(assessment, invention_id)
        evidence_json = self._canonical(evidence)
        evidence_hash = self._evidence_hash(evidence_json)
        payload = self._canonical(assessment)
        assessment_id = assessment["assessment_id"]
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT invention_id, assessed_at, evidence_sha256, assessment_json, evidence_json "
                "FROM invention_assessments WHERE assessment_id=?", (assessment_id,)
            ).fetchone()
            if existing is not None:
                if (
                    existing["invention_id"] != invention_id
                    or existing["evidence_sha256"] != evidence_hash
                    or existing["assessment_json"] != payload
                ):
                    raise InventionAssessmentConflict(
                        "assessment_id already exists with different evidence or content"
                    )
                legacy = existing["evidence_json"] is None
                if not legacy and existing["evidence_json"] != evidence_json:
                    raise InventionAssessmentConflict(
                        "assessment_id already exists with different retained evidence"
                    )
                return {
                    "assessment_id": assessment_id,
                    "invention_id": invention_id,
                    "assessed_at": existing["assessed_at"],
                    "evidence_sha256": evidence_hash,
                    "evidence": None if legacy else evidence,
                    "evidence_integrity_status": "LEGACY_NOT_RETAINED" if legacy else "VERIFIED",
                    "assessment": assessment,
                    "idempotent_replay": True,
                }

            assessed_at = datetime.now(timezone.utc).isoformat()
            db.execute(
                "INSERT INTO invention_assessments "
                "(assessment_id, invention_id, assessed_at, evidence_sha256, assessment_json, evidence_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (assessment_id, invention_id, assessed_at, evidence_hash, payload, evidence_json),
            )
        return {
            "assessment_id": assessment_id,
            "invention_id": invention_id,
            "assessed_at": assessed_at,
            "evidence_sha256": evidence_hash,
            "evidence": evidence,
            "evidence_integrity_status": "VERIFIED",
            "assessment": assessment,
            "idempotent_replay": False,
        }

    def get(self, assessment_id: str) -> dict[str, Any] | None:
        if not isinstance(assessment_id, str) or not re.fullmatch(r"[0-9a-f]{64}", assessment_id):
            raise ValueError("assessment_id must be a lowercase SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT assessment_id,invention_id,assessed_at,evidence_sha256,assessment_json,evidence_json "
                "FROM invention_assessments WHERE assessment_id=?",
                (assessment_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            assessment = json.loads(row["assessment_json"])
            self._validate_assessment(assessment, row["invention_id"])
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("invention assessment ledger integrity check failed") from exc
        if assessment.get("assessment_id") != row["assessment_id"]:
            raise RuntimeError("invention assessment ledger indexed metadata mismatch")
        evidence = None
        evidence_status = "LEGACY_NOT_RETAINED"
        if row["evidence_json"] is not None:
            try:
                evidence = json.loads(row["evidence_json"])
                if not isinstance(evidence, dict):
                    raise ValueError("evidence payload must be an object")
                observed_hash = self._evidence_hash(self._canonical(evidence))
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise RuntimeError("invention assessment evidence integrity check failed") from exc
            if observed_hash != row["evidence_sha256"]:
                raise RuntimeError("invention assessment evidence digest mismatch")
            evidence_status = "VERIFIED"
        elif not re.fullmatch(r"[0-9a-f]{64}", row["evidence_sha256"] or ""):
            raise RuntimeError("legacy invention assessment evidence digest is invalid")
        return {
            "assessment_id": row["assessment_id"],
            "invention_id": row["invention_id"],
            "assessed_at": row["assessed_at"],
            "evidence_sha256": row["evidence_sha256"],
            "evidence": evidence,
            "evidence_integrity_status": evidence_status,
            "assessment": assessment,
        }

    def list(self, invention_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(invention_id, str) or not invention_id:
            raise ValueError("invention_id is required")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT assessment_id, invention_id, assessed_at, evidence_sha256, assessment_json, evidence_json "
                "FROM invention_assessments WHERE invention_id=? ORDER BY assessed_at DESC LIMIT ?",
                (invention_id, limit),
            ).fetchall()
        results = []
        for row in rows:
            try:
                assessment = json.loads(row["assessment_json"])
                self._validate_assessment(assessment, row["invention_id"])
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise RuntimeError("invention assessment ledger integrity check failed") from exc
            if (
                assessment["assessment_id"] != row["assessment_id"]
                or not re.fullmatch(r"[0-9a-f]{64}", row["evidence_sha256"] or "")
            ):
                raise RuntimeError("invention assessment ledger indexed metadata mismatch")
            evidence = None
            evidence_status = "LEGACY_NOT_RETAINED"
            if row["evidence_json"] is not None:
                try:
                    evidence = json.loads(row["evidence_json"])
                    if not isinstance(evidence, dict):
                        raise ValueError("evidence payload must be an object")
                    observed_hash = self._evidence_hash(self._canonical(evidence))
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise RuntimeError("invention assessment evidence integrity check failed") from exc
                if observed_hash != row["evidence_sha256"]:
                    raise RuntimeError("invention assessment evidence digest mismatch")
                evidence_status = "VERIFIED"
            results.append({
                "assessment_id": row["assessment_id"],
                "invention_id": row["invention_id"],
                "assessed_at": row["assessed_at"],
                "evidence_sha256": row["evidence_sha256"],
                "evidence": evidence,
                "evidence_integrity_status": evidence_status,
                "assessment": assessment,
            })
        return results
