"""Append-only evidence-assessment ledger for invented research hypotheses."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


class InventionEvaluationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS invention_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    invention_id TEXT NOT NULL,
                    assessed_at TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL,
                    assessment_json TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_invention_assessment_id ON invention_assessments(invention_id, assessed_at)")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def record(self, invention_id: str, evidence: dict[str, Any],
               assessment: dict[str, Any]) -> dict[str, Any]:
        if not invention_id:
            raise ValueError("invention_id is required")
        evidence_json = json.dumps(evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        evidence_hash = hashlib.sha256(evidence_json.encode("utf-8")).hexdigest()
        item = {
            "assessment_id": assessment["assessment_id"],
            "invention_id": invention_id,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
            "evidence_sha256": evidence_hash,
            "assessment": assessment,
        }
        payload = json.dumps(assessment, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        with self._connect() as db:
            db.execute(
                "INSERT INTO invention_assessments VALUES (?, ?, ?, ?, ?)",
                (item["assessment_id"], invention_id, item["assessed_at"], evidence_hash, payload),
            )
        return item

    def list(self, invention_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT assessment_id, invention_id, assessed_at, evidence_sha256, assessment_json "
                "FROM invention_assessments WHERE invention_id=? ORDER BY assessed_at DESC LIMIT ?",
                (invention_id, limit),
            ).fetchall()
        return [{
            "assessment_id": row["assessment_id"], "invention_id": row["invention_id"],
            "assessed_at": row["assessed_at"], "evidence_sha256": row["evidence_sha256"],
            "assessment": json.loads(row["assessment_json"]),
        } for row in rows]
