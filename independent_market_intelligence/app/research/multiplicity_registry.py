"""Immutable preregistration ledger for complete multiple-testing families."""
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

class MultiplicityFamilyRegistry:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS multiplicity_families(
                family_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                spec_sha256 TEXT NOT NULL UNIQUE, spec_json TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS multiplicity_families_no_update
                BEFORE UPDATE ON multiplicity_families
                BEGIN SELECT RAISE(ABORT, 'multiplicity preregistration ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS multiplicity_families_no_delete
                BEFORE DELETE ON multiplicity_families
                BEGIN SELECT RAISE(ABORT, 'multiplicity preregistration ledger is append-only'); END""")

    @staticmethod
    def validate(spec):
        if not isinstance(spec, dict) or spec.get("contract_version") != "imi-multiplicity-prereg-v1":
            raise ValueError("versioned multiplicity family preregistration required")
        method = spec.get("correction_method")
        if method not in {"holm", "bonferroni", "benjamini-hochberg"}:
            raise ValueError("registered correction method must be Holm, Bonferroni or Benjamini-Hochberg")
        alpha = spec.get("alpha")
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 < alpha < 0.5:
            raise ValueError("family alpha must be in (0, 0.5)")
        ids = spec.get("hypothesis_ids")
        if not isinstance(ids, list) or len(ids) < 2 or any(
            not isinstance(item, str) or not item.strip() for item in ids
        ) or len(set(ids)) != len(ids):
            raise ValueError("at least two unique, named hypotheses must be preregistered")
        protocol = spec.get("selection_protocol")
        if not isinstance(protocol, str) or not protocol.strip() or len(protocol) > 2000:
            raise ValueError("pre-result family selection protocol is required")
        return spec

    def append(self, spec):
        spec = self.validate(spec)
        encoded = _canonical(spec)
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        record_id, created = str(uuid4()), datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            try:
                db.execute("INSERT INTO multiplicity_families VALUES(?,?,?,?)",
                           (record_id, created, digest, encoded))
            except sqlite3.IntegrityError as exc:
                raise ValueError("identical family preregistration already exists") from exc
        return {"family_id": record_id, "created_at": created, "spec_sha256": digest,
                "specification": spec, "immutable": True, "promotion": "FORBIDDEN"}

    def get(self, family_id):
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT family_id,created_at,spec_sha256,spec_json FROM multiplicity_families WHERE family_id=?",
                             (family_id,)).fetchone()
        if row is None:
            return None
        try:
            stored_spec = json.loads(row[3])
            actual = _digest(stored_spec)
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("multiplicity family schema or JSON integrity failure") from exc
        if actual != row[2]:
            raise RuntimeError("multiplicity family preregistration digest integrity failure")
        try:
            spec = self.validate(stored_spec)
        except (TypeError,ValueError) as exc:
            raise RuntimeError("multiplicity family schema integrity failure") from exc
        return {"family_id": row[0], "created_at": row[1], "spec_sha256": row[2],
                "specification": spec, "immutable": True}
