"""Append-only audit ledger for registered multiplicity assessments."""
from __future__ import annotations
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _digest(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class MultiplicityAssessmentRegistry:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS multiplicity_assessments(
                assessment_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                family_id TEXT NOT NULL, family_spec_sha256 TEXT NOT NULL,
                input_sha256 TEXT NOT NULL, result_sha256 TEXT NOT NULL,
                input_json TEXT NOT NULL, result_json TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_multiplicity_assessment_family ON multiplicity_assessments(family_id, created_at)")
            db.execute("""CREATE TRIGGER IF NOT EXISTS multiplicity_assessments_no_update
                BEFORE UPDATE ON multiplicity_assessments
                BEGIN SELECT RAISE(ABORT, 'multiplicity assessment ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS multiplicity_assessments_no_delete
                BEFORE DELETE ON multiplicity_assessments
                BEGIN SELECT RAISE(ABORT, 'multiplicity assessment ledger is append-only'); END""")

    def append(self, family_id, family_spec_sha256, candidates, result):
        if not isinstance(family_id, str) or not family_id.strip() or len(family_id) > 128:
            raise ValueError("family preregistration ID must be a non-empty string of at most 128 characters")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError("assessment candidates must be a non-empty list")
        if not isinstance(result, dict):
            raise ValueError("assessment result must be an object")
        for value in (family_spec_sha256,):
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ValueError("family preregistration digest must be SHA-256")
        family_spec_sha256 = family_spec_sha256.lower()
        input_json, result_json = _canonical(candidates), _canonical(result)
        input_digest, result_digest = _digest(candidates), _digest(result)
        assessment_id, created = str(uuid4()), datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO multiplicity_assessments VALUES(?,?,?,?,?,?,?,?)",
                (assessment_id, created, family_id, family_spec_sha256, input_digest,
                 result_digest, input_json, result_json))
        return {"assessment_id": assessment_id, "created_at": created,
                "family_id": family_id, "family_spec_sha256": family_spec_sha256,
                "input_sha256": input_digest, "result_sha256": result_digest,
                "result": result, "immutable": True}

    def get(self, assessment_id):
        if not isinstance(assessment_id, str) or not assessment_id.strip():
            raise ValueError("assessment ID must be a non-empty string")
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT assessment_id,created_at,family_id,family_spec_sha256,input_sha256,result_sha256,input_json,result_json FROM multiplicity_assessments WHERE assessment_id=?",
                (assessment_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            candidates, result = json.loads(row[6]), json.loads(row[7])
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("multiplicity assessment ledger contains invalid JSON") from exc
        family_digest = row[3]
        if (not isinstance(family_digest, str) or len(family_digest) != 64 or
            any(char not in "0123456789abcdef" for char in family_digest)):
            raise RuntimeError("multiplicity assessment family digest integrity failure")
        if _digest(candidates) != row[4] or _digest(result) != row[5]:
            raise RuntimeError("multiplicity assessment ledger integrity failure")
        return {
            "assessment_id": row[0], "created_at": row[1], "family_id": row[2],
            "family_spec_sha256": row[3], "input_sha256": row[4],
            "result_sha256": row[5], "candidates": candidates, "result": result,
            "immutable": True,
        }

    def list(self, limit=100, family_id=None):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer in [1, 500]")
        with sqlite3.connect(self.path) as db:
            if family_id:
                rows = db.execute("SELECT assessment_id,created_at,family_id,family_spec_sha256,input_sha256,result_sha256,input_json,result_json FROM multiplicity_assessments WHERE family_id=? ORDER BY created_at DESC LIMIT ?", (family_id,limit)).fetchall()
            else:
                rows = db.execute("SELECT assessment_id,created_at,family_id,family_spec_sha256,input_sha256,result_sha256,input_json,result_json FROM multiplicity_assessments ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        items = []
        for row in rows:
            try:
                inputs, result = json.loads(row[6]), json.loads(row[7])
            except (TypeError, json.JSONDecodeError) as exc:
                raise RuntimeError("multiplicity assessment ledger contains invalid JSON") from exc
            family_digest = row[3]
            if (not isinstance(family_digest, str) or len(family_digest) != 64 or
                any(char not in "0123456789abcdef" for char in family_digest)):
                raise RuntimeError("multiplicity assessment family digest integrity failure")
            if _digest(inputs) != row[4] or _digest(result) != row[5]:
                raise RuntimeError("multiplicity assessment ledger integrity failure")
            items.append({"assessment_id":row[0],"created_at":row[1],"family_id":row[2],
                "family_spec_sha256":row[3],"input_sha256":row[4],"result_sha256":row[5],
                "result":result,"immutable":True})
        return items
