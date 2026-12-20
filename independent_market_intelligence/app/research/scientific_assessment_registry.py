"""Append-only, content-addressed persistence for scientific assessment evidence."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


class ScientificAssessmentRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS scientific_assessments(
                assessment_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL, preregistration_sha256 TEXT NOT NULL,
                status TEXT NOT NULL, assessment_json TEXT NOT NULL,
                assessment_sha256 TEXT)""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(scientific_assessments)")}
            if "assessment_sha256" not in columns:
                db.execute("ALTER TABLE scientific_assessments ADD COLUMN assessment_sha256 TEXT")
            rows = db.execute(
                "SELECT assessment_id,assessment_json FROM scientific_assessments WHERE assessment_sha256 IS NULL"
            ).fetchall()
            for assessment_id, encoded in rows:
                try:
                    canonical = _canonical(json.loads(encoded))
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise RuntimeError("legacy scientific assessment cannot be canonicalized") from exc
                digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                db.execute(
                    "UPDATE scientific_assessments SET assessment_json=?,assessment_sha256=? WHERE assessment_id=?",
                    (canonical, digest, assessment_id),
                )
            db.execute("""CREATE TRIGGER IF NOT EXISTS scientific_assessments_no_update
                BEFORE UPDATE ON scientific_assessments
                BEGIN SELECT RAISE(ABORT, 'scientific assessment ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS scientific_assessments_no_delete
                BEFORE DELETE ON scientific_assessments
                BEGIN SELECT RAISE(ABORT, 'scientific assessment ledger is append-only'); END""")

    def append(self, assessment: dict) -> dict:
        if not isinstance(assessment, dict) or not assessment.get("artifact_sha256"):
            raise ValueError("a fingerprinted scientific assessment is required")
        assessment_id, created_at = str(uuid4()), datetime.now(timezone.utc).isoformat()
        stored = {**assessment, "assessment_id": assessment_id, "created_at": created_at}
        encoded = _canonical(stored)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.path) as db:
            db.execute("""INSERT INTO scientific_assessments(
                assessment_id,created_at,artifact_sha256,preregistration_sha256,
                status,assessment_json,assessment_sha256) VALUES(?,?,?,?,?,?,?)""", (
                assessment_id, created_at, assessment["artifact_sha256"],
                assessment["preregistration_sha256"], assessment["status"], encoded, digest))
        return {**stored, "assessment_sha256": digest}

    def list(self, limit: int = 100) -> list[dict]:
        bounded = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT assessment_id FROM scientific_assessments ORDER BY created_at DESC LIMIT ?",
                (bounded,),
            ).fetchall()
        return [self.get(row[0]) for row in rows]

    def get(self, assessment_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT assessment_id,created_at,assessment_json,assessment_sha256,artifact_sha256,preregistration_sha256,status "
                "FROM scientific_assessments WHERE assessment_id=?",
                (assessment_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            stored = json.loads(row[2])
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("scientific assessment ledger contains invalid JSON") from exc
        actual = hashlib.sha256(_canonical(stored).encode("utf-8")).hexdigest()
        if (stored.get("assessment_id") != row[0] or stored.get("created_at") != row[1]
                or actual != row[3] or stored.get("artifact_sha256") != row[4]
                or stored.get("preregistration_sha256") != row[5] or stored.get("status") != row[6]):
            raise RuntimeError("scientific assessment ledger indexed metadata or content integrity failure")
        return stored
