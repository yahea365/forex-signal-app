"""Append-only, content-addressed ledger for versioned mathematical receipts."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RECEIPT_CONTRACT_VERSION = "imi-math-verification-receipt-v1"
VERIFIER_ID = "imi-restricted-math-verifier"
VERIFIER_VERSION = "1.0.0"
PROOF_CONTRACT_VERSION = "imi-math-proof-v1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REQUIRED_VERIFIER_FIELDS = {
    "verifier_id", "verifier_version", "proof_contract_version", "verified",
    "theorem_id", "method_sha256", "proof_sha256", "observations",
    "max_absolute_error", "absolute_tolerance", "limitations", "reason",
}


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("mathematical receipt must be finite canonical JSON") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class MathematicalVerificationConflict(ValueError):
    """Raised when a content-addressed mathematical receipt conflicts."""


class MathematicalVerificationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS math_verification_receipts(
                receipt_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL, verifier_id TEXT NOT NULL,
                verifier_version TEXT NOT NULL, receipt_sha256 TEXT NOT NULL,
                receipt_json TEXT NOT NULL)""")
            unique_digest = False
            for index in db.execute("PRAGMA index_list(math_verification_receipts)").fetchall():
                if index[2]:
                    columns = [row[2] for row in db.execute(
                        f"PRAGMA index_info({index[1]})").fetchall()]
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

    @staticmethod
    def _validate_verifier_receipt(receipt: dict[str, Any]) -> None:
        if not isinstance(receipt, dict) or not _REQUIRED_VERIFIER_FIELDS.issubset(receipt):
            raise ValueError("complete restricted mathematical verifier receipt is required")
        if (receipt["verifier_id"] != VERIFIER_ID
                or receipt["verifier_version"] != VERIFIER_VERSION
                or receipt["proof_contract_version"] != PROOF_CONTRACT_VERSION):
            raise ValueError("receipt verifier identity or proof contract is not allow-listed")
        if receipt["theorem_id"] is not None and not isinstance(receipt["theorem_id"], str):
            raise ValueError("theorem_id must be null or a string")
        if not isinstance(receipt["verified"], bool):
            raise ValueError("verifier verified field must be boolean")
        if isinstance(receipt["observations"], bool) or not isinstance(receipt["observations"], int) or receipt["observations"] < 0:
            raise ValueError("verifier observation count must be a non-negative integer")
        if (isinstance(receipt["absolute_tolerance"], bool)
                or not isinstance(receipt["absolute_tolerance"], (int, float))
                or not math.isfinite(receipt["absolute_tolerance"])
                or receipt["absolute_tolerance"] <= 0):
            raise ValueError("fixed verifier tolerance must be finite, positive and numeric")
        error=receipt["max_absolute_error"]
        if error is not None and (
            isinstance(error,bool) or not isinstance(error,(int,float))
            or not math.isfinite(error) or error < 0
        ):
            raise ValueError("max_absolute_error must be null or a finite non-negative number")
        if receipt["verified"] and (
            not isinstance(receipt["theorem_id"],str)
            or receipt["method_sha256"] is None
            or receipt["proof_sha256"] is None
            or receipt["observations"] < 2
            or error is None
            or error > receipt["absolute_tolerance"]
        ):
            raise ValueError("a verified mathematical receipt lacks complete theorem and proof evidence")
        if receipt.get("promotion") not in (None,"FORBIDDEN"):
            raise ValueError("mathematical receipt cannot enable promotion")
        if receipt.get("signal_emission") not in (None,"DISABLED"):
            raise ValueError("mathematical receipt cannot enable signal emission")
        if receipt["method_sha256"] is not None and (
            not isinstance(receipt["method_sha256"], str)
            or not _SHA256.fullmatch(receipt["method_sha256"])
        ):
            raise ValueError("method_sha256 must be null or a lowercase SHA-256 digest")
        if receipt["proof_sha256"] is not None and (
            not isinstance(receipt["proof_sha256"], str)
            or not _SHA256.fullmatch(receipt["proof_sha256"])
        ):
            raise ValueError("proof_sha256 must be null or a lowercase SHA-256 digest")
        if not isinstance(receipt["limitations"], list) or any(
            not isinstance(item, str) or not item.strip() for item in receipt["limitations"]
        ):
            raise ValueError("verifier limitations must be a list of non-empty strings")
        if receipt["reason"] is not None and not isinstance(receipt["reason"], str):
            raise ValueError("verifier reason must be null or a string")
        _canonical(receipt)

    @staticmethod
    def _receipt_id(artifact_sha256: str, receipt_envelope: dict[str, Any]) -> str:
        return _digest({"artifact_sha256": artifact_sha256, "receipt": receipt_envelope})

    def append(self, artifact_sha256: str, receipt: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(artifact_sha256, str) or not _SHA256.fullmatch(artifact_sha256):
            raise ValueError("artifact SHA-256 must be a lowercase 64-character hexadecimal digest")
        self._validate_verifier_receipt(receipt)
        envelope = {
            "receipt_contract_version": RECEIPT_CONTRACT_VERSION,
            "artifact_sha256": artifact_sha256,
            "verifier_receipt": receipt,
        }
        encoded = _canonical(envelope)
        receipt_digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        receipt_id = self._receipt_id(artifact_sha256, envelope)
        created = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT receipt_id,created_at,artifact_sha256,verifier_id,verifier_version,receipt_sha256,receipt_json "
                "FROM math_verification_receipts WHERE receipt_id=?", (receipt_id,)
            ).fetchone()
            if existing is not None:
                if existing[6] != encoded or existing[5] != receipt_digest:
                    raise MathematicalVerificationConflict("mathematical receipt identity conflicts with stored content")
                return {**self._decode(existing), "idempotent_replay": True}
            db.execute(
                "INSERT INTO math_verification_receipts VALUES(?,?,?,?,?,?,?)",
                (receipt_id, created, artifact_sha256, receipt["verifier_id"],
                 receipt["verifier_version"], receipt_digest, encoded),
            )
        return {
            "receipt_id": receipt_id, "created_at": created,
            "artifact_sha256": artifact_sha256, "receipt_sha256": receipt_digest,
            "receipt_contract_version": RECEIPT_CONTRACT_VERSION,
            "receipt": envelope, "verifier_receipt": receipt,
            "status": "VERIFIED" if receipt["verified"] else "NOT_VERIFIED",
            "immutable": True, "idempotent_replay": False,
        }

    def _decode(self, row: tuple[Any, ...]) -> dict[str, Any]:
        try:
            stored = json.loads(row[6])
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("mathematical verification receipt JSON is corrupt") from exc
        if _digest(stored) != row[5]:
            raise RuntimeError("mathematical verification receipt integrity failure")
        if not isinstance(stored, dict) or stored.get("receipt_contract_version") != RECEIPT_CONTRACT_VERSION:
            # Historical receipts remain visible but are never upgraded into the new contract.
            verifier_receipt = stored if isinstance(stored, dict) else {}
            if (verifier_receipt.get("verifier_id") != row[3]
                    or verifier_receipt.get("verifier_version") != row[4]):
                raise RuntimeError("legacy mathematical receipt indexed metadata mismatch")
            return {
                "receipt_id": row[0], "created_at": row[1],
                "artifact_sha256": row[2], "receipt_sha256": row[5],
                "receipt_contract_version": "LEGACY_UNVERSIONED",
                "receipt": stored, "verifier_receipt": stored,
                "status": "LEGACY_UNVERSIONED", "immutable": True,
            }
        if stored.get("artifact_sha256") != row[2] or not isinstance(stored.get("verifier_receipt"), dict):
            raise RuntimeError("mathematical receipt artifact binding mismatch")
        verifier_receipt = stored["verifier_receipt"]
        try:
            self._validate_verifier_receipt(verifier_receipt)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("mathematical verifier receipt schema integrity failure") from exc
        if (verifier_receipt["verifier_id"] != row[3]
                or verifier_receipt["verifier_version"] != row[4]
                or self._receipt_id(row[2], stored) != row[0]):
            raise RuntimeError("mathematical verification receipt identity or indexed metadata mismatch")
        return {
            "receipt_id": row[0], "created_at": row[1],
            "artifact_sha256": row[2], "receipt_sha256": row[5],
            "receipt_contract_version": RECEIPT_CONTRACT_VERSION,
            "receipt": stored, "verifier_receipt": verifier_receipt,
            "status": "VERIFIED" if verifier_receipt["verified"] else "NOT_VERIFIED",
            "immutable": True,
        }

    def get(self, receipt_id: str) -> dict[str, Any] | None:
        if not isinstance(receipt_id, str) or not receipt_id:
            raise ValueError("receipt_id is required")
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT receipt_id,created_at,artifact_sha256,verifier_id,verifier_version,receipt_sha256,receipt_json "
                "FROM math_verification_receipts WHERE receipt_id=?", (receipt_id,)
            ).fetchone()
        if row is None:
            return None
        return self._decode(row)

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer in [1, 500]")
        with sqlite3.connect(self.path) as db:
            ids = db.execute(
                "SELECT receipt_id FROM math_verification_receipts ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self.get(row[0]) for row in ids]
