"""Append-only persistence for evidence-based five-gate scientific assessments."""
from __future__ import annotations
import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

class ScientificAssessmentRegistry:
    def __init__(self, path: str):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS scientific_assessments(
                assessment_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL, preregistration_sha256 TEXT NOT NULL,
                status TEXT NOT NULL, assessment_json TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS scientific_assessments_artifact_idx ON scientific_assessments(artifact_sha256)")

    def append(self, assessment: dict) -> dict:
        if not isinstance(assessment, dict) or not assessment.get("artifact_sha256"):
            raise ValueError("a fingerprinted scientific assessment is required")
        assessment_id, created_at = str(uuid4()), datetime.now(timezone.utc).isoformat()
        stored = {**assessment, "assessment_id": assessment_id, "created_at": created_at}
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO scientific_assessments VALUES(?,?,?,?,?,?)", (
                assessment_id, created_at, assessment["artifact_sha256"],
                assessment["preregistration_sha256"], assessment["status"],
                json.dumps(stored, sort_keys=True, ensure_ascii=False, allow_nan=False)))
        return stored

    def list(self, limit: int = 100) -> list[dict]:
        bounded = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT assessment_json FROM scientific_assessments ORDER BY created_at DESC LIMIT ?", (bounded,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get(self, assessment_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT assessment_json FROM scientific_assessments WHERE assessment_id=?", (assessment_id,)).fetchone()
        return json.loads(row[0]) if row else None
