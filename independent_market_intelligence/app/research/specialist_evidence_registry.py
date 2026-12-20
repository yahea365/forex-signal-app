"""Append-only registry for external specialist evidence responses."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.research.specialist_contract import canonical_sha256


class SpecialistEvidenceRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS specialist_evidence(
                evidence_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                snapshot_id TEXT NOT NULL,
                family TEXT NOT NULL,
                role TEXT NOT NULL,
                request_sha256 TEXT NOT NULL,
                response_sha256 TEXT NOT NULL,
                evidence_json TEXT NOT NULL,
                UNIQUE(request_sha256, role, response_sha256))""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS specialist_evidence_no_update
                BEFORE UPDATE ON specialist_evidence
                BEGIN SELECT RAISE(ABORT, 'specialist evidence ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS specialist_evidence_no_delete
                BEFORE DELETE ON specialist_evidence
                BEGIN SELECT RAISE(ABORT, 'specialist evidence ledger is append-only'); END""")

    def append(self, manifest: dict, output: dict) -> dict:
        if not isinstance(manifest, dict) or not isinstance(output, dict):
            raise ValueError("specialist manifest and output are required")
        if output.get("request_sha256") != manifest.get("request_sha256"):
            raise ValueError("specialist response is not bound to the input manifest")
        record = {"manifest": manifest, "output": output}
        digest = canonical_sha256(record)
        evidence_id, created_at = str(uuid4()), datetime.now(timezone.utc).isoformat()
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        with sqlite3.connect(self.path) as db:
            existing = db.execute(
                "SELECT evidence_id,created_at,response_sha256 FROM specialist_evidence "
                "WHERE request_sha256=? AND role=? AND response_sha256=?",
                (manifest["request_sha256"], output["role"], digest),
            ).fetchone()
            if existing:
                return self.get(existing[0])
            db.execute("INSERT INTO specialist_evidence VALUES(?,?,?,?,?,?,?,?)", (
                evidence_id, created_at, manifest["snapshot_id"], manifest["family"],
                output["role"], manifest["request_sha256"], digest, encoded,
            ))
        return self._public(evidence_id, created_at, digest, record)

    @staticmethod
    def _public(evidence_id: str, created_at: str, digest: str, record: dict) -> dict:
        return {
            "evidence_id": evidence_id,
            "created_at": created_at,
            "response_sha256": digest,
            "manifest": record["manifest"],
            "output": record["output"],
            "source_trust": "EXTERNAL_MODEL_OUTPUT_UNVERIFIED",
            "decision_authority": "ADVISORY_EVIDENCE_NOT_A_VOTE",
            "promotion": "FORBIDDEN",
            "signal_emission": "DISABLED",
        }

    def get(self, evidence_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT created_at,response_sha256,evidence_json FROM specialist_evidence WHERE evidence_id=?",
                (evidence_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            record = json.loads(row[2])
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("specialist evidence ledger contains invalid JSON") from exc
        if canonical_sha256(record) != row[1]:
            raise RuntimeError("specialist evidence ledger integrity failure")
        return self._public(evidence_id, row[0], row[1], record)

    def list(self, snapshot_id: str | None = None, family: str | None = None,
             role: str | None = None, limit: int = 100) -> list[dict]:
        clauses, params = [], []
        for field, value in (("snapshot_id", snapshot_id), ("family", family), ("role", role)):
            if value:
                clauses.append(f"{field}=?")
                params.append(value.upper() if field != "snapshot_id" else value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        bounded = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT evidence_id FROM specialist_evidence" + where +
                " ORDER BY created_at DESC LIMIT ?", (*params, bounded),
            ).fetchall()
        result = [self.get(row[0]) for row in rows]
        if any(item is None for item in result):
            raise RuntimeError("specialist evidence ledger changed during verified listing")
        return result
