"""Append-only audit ledger for deterministic mathematical verification receipts."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class MathematicalVerificationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS math_verification_receipts(
                receipt_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL, verifier_id TEXT NOT NULL,
                verifier_version TEXT NOT NULL, receipt_sha256 TEXT NOT NULL,
                receipt_json TEXT NOT NULL)""")
            unique_digest = False
            for index in db.execute("PRAGMA index_list(math_verification_receipts)").fetchall():
                if index[2]:
                    columns = [row[2] for row in db.execute(f"PRAGMA index_info({index[1]})").fetchall()]
                    if columns == ["receipt_sha256"]:
                        unique_digest = True
                        break
            if unique_digest:
                db.execute("DROP TRIGGER IF EXISTS math_receipts_no_update")
                db.execute("DROP TRIGGER IF EXISTS math_receipts_no_delete")
                db.execute("ALTER TABLE math_verification_receipts RENAME TO math_verification_receipts_legacy")
                db.execute("""CREATE TABLE math_verification_receipts(
                    receipt_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                    artifact_sha256 TEXT NOT NULL, verifier_id TEXT NOT NULL,
                    verifier_version TEXT NOT NULL, receipt_sha256 TEXT NOT NULL,
                    receipt_json TEXT NOT NULL)""")
                db.execute("""INSERT INTO math_verification_receipts
                    SELECT receipt_id,created_at,artifact_sha256,verifier_id,
                           verifier_version,receipt_sha256,receipt_json
                    FROM math_verification_receipts_legacy""")
                db.execute("DROP TABLE math_verification_receipts_legacy")
            db.execute("""CREATE TRIGGER IF NOT EXISTS math_receipts_no_update
                BEFORE UPDATE ON math_verification_receipts
                BEGIN SELECT RAISE(ABORT, 'mathematical verification ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS math_receipts_no_delete
                BEFORE DELETE ON math_verification_receipts
                BEGIN SELECT RAISE(ABORT, 'mathematical verification ledger is append-only'); END""")

    def append(self, artifact_sha256: str, receipt: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(artifact_sha256, str) or not _SHA256.fullmatch(artifact_sha256):
            raise ValueError("artifact SHA-256 must be a lowercase 64-character hexadecimal digest")
        if (not isinstance(receipt, dict) or
            not isinstance(receipt.get("verifier_id"), str) or not receipt["verifier_id"].strip() or
            not isinstance(receipt.get("verifier_version"), str) or not receipt["verifier_version"].strip()):
            raise ValueError("versioned verifier receipt is required")
        try:
            _canonical(receipt)
        except (TypeError, ValueError) as exc:
            raise ValueError("verifier receipt must be canonical JSON without NaN or Infinity") from exc
        encoded = _canonical(receipt)
        receipt_digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        receipt_id = str(uuid4())
        created = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO math_verification_receipts VALUES(?,?,?,?,?,?,?)",
                       (receipt_id, created, artifact_sha256, receipt["verifier_id"],
                        receipt["verifier_version"], receipt_digest, encoded))
        return {"receipt_id": receipt_id, "created_at": created,
                "artifact_sha256": artifact_sha256, "receipt_sha256": receipt_digest,
                "receipt": receipt, "immutable": True}

    def get(self, receipt_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT receipt_id,created_at,artifact_sha256,verifier_id,verifier_version,receipt_sha256,receipt_json FROM math_verification_receipts WHERE receipt_id=?",
                             (receipt_id,)).fetchone()
        if row is None:
            return None
        try:
            receipt = json.loads(row[6])
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("mathematical verification receipt JSON is corrupt") from exc
        if _digest(receipt) != row[5] or receipt.get("verifier_id") != row[3] or receipt.get("verifier_version") != row[4]:
            raise RuntimeError("mathematical verification receipt integrity failure")
        return {"receipt_id": row[0], "created_at": row[1],
                "artifact_sha256": row[2], "receipt_sha256": row[5],
                "receipt": receipt, "immutable": True}

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer in [1, 500]")
        with sqlite3.connect(self.path) as db:
            ids = db.execute("SELECT receipt_id FROM math_verification_receipts ORDER BY created_at DESC LIMIT ?",
                             (limit,)).fetchall()
        return [self.get(row[0]) for row in ids]
