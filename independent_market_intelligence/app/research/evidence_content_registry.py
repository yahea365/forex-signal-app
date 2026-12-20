"""Append-only verification of uploaded evidence bytes against signed SHA-256 claims.

Raw evidence bytes are never retained. A match proves byte equality with the
signed digest claim, not origin authenticity, credential validity, or legal status.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


_ALLOWED = {
    "PROVENANCE_ATTESTATION": {"SOURCE_LICENSE_DOCUMENT"},
    "INDEPENDENT_REVIEW": {"REVIEWER_CREDENTIAL", "REVIEW_EVIDENCE"},
}
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _canonical(value: dict[str, Any]) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("evidence verification record must be canonical finite JSON") from exc


class EvidenceContentVerificationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS evidence_content_verifications (
                    verification_id TEXT PRIMARY KEY,
                    attestation_type TEXT NOT NULL,
                    attestation_id TEXT NOT NULL,
                    evidence_role TEXT NOT NULL,
                    expected_sha256 TEXT NOT NULL,
                    observed_sha256 TEXT NOT NULL,
                    content_size_bytes INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    UNIQUE(attestation_type,attestation_id,evidence_role)
                )"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS evidence_content_verifications_no_update
                BEFORE UPDATE ON evidence_content_verifications
                BEGIN SELECT RAISE(ABORT, 'evidence content verification ledger is append-only'); END"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS evidence_content_verifications_no_delete
                BEFORE DELETE ON evidence_content_verifications
                BEGIN SELECT RAISE(ABORT, 'evidence content verification ledger is append-only'); END"""
            )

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
    def _identity(record: dict[str, Any]) -> str:
        return hashlib.sha256(_canonical(record).encode("utf-8")).hexdigest()

    def append(self, attestation_type: str, attestation_id: str, evidence_role: str,
               expected_sha256: str, content: bytes) -> dict[str, Any]:
        if attestation_type not in _ALLOWED or evidence_role not in _ALLOWED[attestation_type]:
            raise ValueError("unsupported evidence attestation type or role")
        if not isinstance(attestation_id, str) or not _SHA256.fullmatch(attestation_id):
            raise ValueError("attestation_id must be a SHA-256 content address")
        if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
                or any(ch not in "0123456789abcdef" for ch in expected_sha256)):
            raise ValueError("expected evidence digest must be lowercase SHA-256")
        if not isinstance(content, bytes) or not content:
            raise ValueError("evidence content must be non-empty bytes")
        if len(content) > MAX_EVIDENCE_BYTES:
            raise ValueError("evidence content exceeds the 10 MiB verification limit")
        observed_sha256 = hashlib.sha256(content).hexdigest()
        if observed_sha256 != expected_sha256:
            raise ValueError("uploaded evidence bytes do not match the signed SHA-256 claim")
        created_at = datetime.now(timezone.utc).isoformat()
        record = {
            "contract_version": "imi-evidence-content-verification-v1",
            "attestation_type": attestation_type,
            "attestation_id": attestation_id,
            "evidence_role": evidence_role,
            "expected_sha256": expected_sha256,
            "observed_sha256": observed_sha256,
            "content_size_bytes": len(content),
            "status": "HASH_MATCHED_TO_SIGNED_CLAIM",
            "raw_content_retained": False,
        }
        verification_id = self._identity(record)
        encoded = _canonical(record)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM evidence_content_verifications WHERE attestation_type=? AND attestation_id=? AND evidence_role=?",
                (attestation_type, attestation_id, evidence_role),
            ).fetchone()
            if existing is not None:
                if existing["record_json"] != encoded:
                    raise RuntimeError("evidence content verification already exists with different content")
                return self._decode(existing, idempotent_replay=True)
            db.execute(
                """INSERT INTO evidence_content_verifications
                (verification_id,attestation_type,attestation_id,evidence_role,
                 expected_sha256,observed_sha256,content_size_bytes,created_at,record_json)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (verification_id,attestation_type,attestation_id,evidence_role,
                 expected_sha256,observed_sha256,len(content),created_at,encoded),
            )
            row = db.execute(
                "SELECT * FROM evidence_content_verifications WHERE verification_id=?",
                (verification_id,),
            ).fetchone()
            return self._decode(row, idempotent_replay=False)

    def _decode(self, row: sqlite3.Row, idempotent_replay: bool = False) -> dict[str, Any]:
        try:
            record = json.loads(row["record_json"])
            if self._identity(record) != row["verification_id"]:
                raise ValueError("evidence verification content digest mismatch")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("evidence content verification integrity failure") from exc
        size=record.get("content_size_bytes")
        attestation_type=record.get("attestation_type")
        evidence_role=record.get("evidence_role")
        if (
            record.get("expected_sha256") != record.get("observed_sha256")
            or not isinstance(record.get("expected_sha256"),str)
            or not _SHA256.fullmatch(record["expected_sha256"])
            or record.get("status") != "HASH_MATCHED_TO_SIGNED_CLAIM"
            or record.get("raw_content_retained") is not False
            or isinstance(size,bool) or not isinstance(size,int)
            or not 1 <= size <= MAX_EVIDENCE_BYTES
            or attestation_type not in _ALLOWED
            or evidence_role not in _ALLOWED.get(attestation_type,set())
        ):
            raise RuntimeError("evidence content verification semantic integrity mismatch")
        if (
            record.get("attestation_type") != row["attestation_type"]
            or record.get("attestation_id") != row["attestation_id"]
            or record.get("evidence_role") != row["evidence_role"]
            or record.get("expected_sha256") != row["expected_sha256"]
            or record.get("observed_sha256") != row["observed_sha256"]
            or record.get("content_size_bytes") != row["content_size_bytes"]
        ):
            raise RuntimeError("evidence content verification indexed metadata mismatch")
        return {
            "verification_id": row["verification_id"],
            "created_at": row["created_at"],
            **record,
            "integrity_status": "VERIFIED",
            "idempotent_replay": idempotent_replay,
        }

    def get_for_attestation(self, attestation_type: str, attestation_id: str,
                            evidence_role: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM evidence_content_verifications WHERE attestation_type=? AND attestation_id=? AND evidence_role=?",
                (attestation_type,attestation_id,evidence_role),
            ).fetchone()
        return None if row is None else self._decode(row)

    def get(self, verification_id: str) -> dict[str, Any] | None:
        if not isinstance(verification_id, str) or not _SHA256.fullmatch(verification_id):
            raise ValueError("verification_id must be a SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM evidence_content_verifications WHERE verification_id=?",
                (verification_id,),
            ).fetchone()
        return None if row is None else self._decode(row)
