"""Immutable, signature-aware independent reviewer and COI declaration ledger.

A verified signature authenticates a claim against an out-of-band reviewer key.
It does not establish professional competence, credential validity, or absence
of conflicts beyond the reviewer's own signed declaration.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

from app.data.provenance_attestation_registry import (
    INDEPENDENT_STATUS, PENDING_STATUS, _aware_timestamp, _verify_signature,
    canonical_json,
)


CONTRACT_VERSION = "imi-independent-review-v1"
CONFLICT_STATUS = "CONFLICT_DISCLOSED_OR_NOT_ASSESSED"
COI_NO_KNOWN_CONFLICT = "DECLARED_NO_KNOWN_CONFLICT"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REQUIRED = {
    "contract_version", "subject_type", "subject_id", "subject_sha256",
    "review_scope", "reviewer_id", "reviewer_role", "credential_reference",
    "credential_sha256", "coi_status", "coi_statement", "review_outcome",
    "review_statement", "limitations", "evidence_uri", "evidence_sha256",
    "reviewed_at", "key_id", "signature",
}
_SUBJECT_TYPES = {"SANDBOX_OOS_RUN", "MATHEMATICAL_RECEIPT", "PROVENANCE_ATTESTATION", "INVENTION_ASSESSMENT"}
_REVIEW_SCOPES = {
    "MATHEMATICAL_VALIDITY", "STATISTICAL_VALIDITY", "TEMPORAL_VALIDITY",
    "ECONOMIC_VALIDITY", "PROVENANCE_LICENSE", "METHOD_MAPPING", "FULL_CHAIN",
}
_OUTCOMES = {"PASS", "FAIL", "INCONCLUSIVE", "CONDITIONAL"}


def _validate_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(receipt, dict) or set(receipt) != _REQUIRED:
        raise ValueError("review receipt fields do not match the independent-review contract")
    if receipt["contract_version"] != CONTRACT_VERSION:
        raise ValueError("unsupported independent-review contract")
    if receipt["subject_type"] not in _SUBJECT_TYPES:
        raise ValueError("review subject_type is not supported")
    for field in ("subject_id", "subject_sha256", "credential_sha256", "evidence_sha256"):
        if not isinstance(receipt[field], str) or not _SHA256.fullmatch(receipt[field]):
            raise ValueError(f"{field} must be a lowercase SHA-256 digest")
    if receipt["subject_id"] != receipt["subject_sha256"]:
        raise ValueError("review subject ID and digest must match")
    if not isinstance(receipt["review_scope"], list) or not receipt["review_scope"]:
        raise ValueError("review_scope must be a non-empty list")
    if any(scope not in _REVIEW_SCOPES for scope in receipt["review_scope"]):
        raise ValueError("review_scope contains an unsupported scope")
    for field in ("reviewer_id", "reviewer_role", "credential_reference",
                  "coi_status", "coi_statement", "review_outcome",
                  "review_statement", "evidence_uri", "reviewed_at", "key_id"):
        if not isinstance(receipt[field], str) or not receipt[field].strip():
            raise ValueError(f"{field} is required")
    if receipt["reviewer_role"] != "INDEPENDENT_REVIEWER":
        raise ValueError("reviewer_role must be INDEPENDENT_REVIEWER")
    if receipt["coi_status"] not in {
        COI_NO_KNOWN_CONFLICT, "CONFLICT_DISCLOSED", "NOT_ASSESSED"
    }:
        raise ValueError("coi_status is unsupported")
    if receipt["review_outcome"] not in _OUTCOMES:
        raise ValueError("review_outcome must be PASS, FAIL, INCONCLUSIVE or CONDITIONAL")
    if not isinstance(receipt["limitations"], list) or not receipt["limitations"] or any(
        not isinstance(item, str) or not item.strip() for item in receipt["limitations"]
    ):
        raise ValueError("review limitations must be explicitly listed")
    for field in ("credential_reference", "evidence_uri"):
        parsed = urlsplit(receipt[field])
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError(f"{field} must be an HTTPS URL without embedded credentials")
    _aware_timestamp(receipt["reviewed_at"], "reviewed_at")
    try:
        signature = base64.b64decode(receipt["signature"], validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("review signature must be base64-encoded Ed25519 bytes") from exc
    if len(signature) != 64:
        raise ValueError("review Ed25519 signature must be 64 bytes")
    canonical_json(receipt)
    return dict(receipt)


class IndependentReviewRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS independent_reviews (
                    review_id TEXT PRIMARY KEY,
                    subject_type TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    review_outcome TEXT NOT NULL,
                    status_at_record TEXT NOT NULL,
                    trust_key_sha256 TEXT,
                    created_at TEXT NOT NULL,
                    receipt_json TEXT NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_independent_reviews_subject "
                "ON independent_reviews(subject_type,subject_id,created_at)"
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS independent_reviews_no_update
                BEFORE UPDATE ON independent_reviews
                BEGIN SELECT RAISE(ABORT, 'independent review ledger is append-only'); END"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS independent_reviews_no_delete
                BEFORE DELETE ON independent_reviews
                BEGIN SELECT RAISE(ABORT, 'independent review ledger is append-only'); END"""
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
    def _identity(receipt: dict[str, Any]) -> str:
        return hashlib.sha256(canonical_json(receipt).encode("utf-8")).hexdigest()

    @staticmethod
    def _status(receipt: dict[str, Any], trusted_keys: dict[str, dict[str, str]]) -> tuple[str, str | None]:
        status, key_digest = _verify_signature(receipt, trusted_keys)
        if status == PENDING_STATUS:
            return PENDING_STATUS, None
        if receipt["coi_status"] != COI_NO_KNOWN_CONFLICT:
            return CONFLICT_STATUS, key_digest
        return INDEPENDENT_STATUS, key_digest

    def append(self, receipt: dict[str, Any],
               trusted_keys: dict[str, dict[str, str]]) -> dict[str, Any]:
        normalized = _validate_receipt(receipt)
        status, key_digest = self._status(normalized, trusted_keys)
        encoded = canonical_json(normalized)
        review_id = self._identity(normalized)
        from datetime import datetime, timezone
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM independent_reviews WHERE review_id=?", (review_id,)
            ).fetchone()
            if existing is not None:
                if existing["receipt_json"] != encoded:
                    raise RuntimeError("independent review identity conflict")
                return self._decode(existing, trusted_keys)
            db.execute(
                """INSERT INTO independent_reviews
                (review_id,subject_type,subject_id,reviewer_id,review_outcome,
                 status_at_record,trust_key_sha256,created_at,receipt_json)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (review_id, normalized["subject_type"], normalized["subject_id"],
                 normalized["reviewer_id"], normalized["review_outcome"],
                 status, key_digest, created_at, encoded),
            )
            row = db.execute(
                "SELECT * FROM independent_reviews WHERE review_id=?", (review_id,)
            ).fetchone()
            return self._decode(row, trusted_keys)

    def _decode(self, row: sqlite3.Row,
                trusted_keys: dict[str, dict[str, str]]) -> dict[str, Any]:
        try:
            receipt = json.loads(row["receipt_json"])
            _validate_receipt(receipt)
            if self._identity(receipt) != row["review_id"]:
                raise ValueError("review content digest mismatch")
            status, key_digest = self._status(receipt, trusted_keys)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("independent review integrity verification failed") from exc
        if (
            receipt["subject_type"] != row["subject_type"]
            or receipt["subject_id"] != row["subject_id"]
            or receipt["reviewer_id"] != row["reviewer_id"]
            or receipt["review_outcome"] != row["review_outcome"]
        ):
            raise RuntimeError("independent review indexed metadata mismatch")
        if row["status_at_record"] == INDEPENDENT_STATUS:
            if status != INDEPENDENT_STATUS or key_digest != row["trust_key_sha256"]:
                raise RuntimeError("independent reviewer trust anchor changed or is unavailable")
        elif row["status_at_record"] == PENDING_STATUS:
            pass
        elif status != row["status_at_record"]:
            raise RuntimeError("independent review status changed")
        return {
            "review_id": row["review_id"],
            "subject_type": row["subject_type"],
            "subject_id": row["subject_id"],
            "reviewer_id": row["reviewer_id"],
            "review_outcome": row["review_outcome"],
            "status": status,
            "status_at_record": row["status_at_record"],
            "trust_key_sha256": key_digest or row["trust_key_sha256"],
            "created_at": row["created_at"],
            "receipt": receipt,
            "credential_content_status": "NOT_FETCHED_OR_VERIFIED",
            "review_evidence_content_status": "NOT_FETCHED_OR_VERIFIED",
            "coi_assessment_status": "REVIEWER_DECLARATION_ONLY",
            "promotion": "FORBIDDEN",
            "signal_emission": "DISABLED",
        }

    def get(self, review_id: str,
            trusted_keys: dict[str, dict[str, str]]) -> dict[str, Any] | None:
        if not isinstance(review_id, str) or not _SHA256.fullmatch(review_id):
            raise ValueError("review_id must be a lowercase SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM independent_reviews WHERE review_id=?", (review_id,)
            ).fetchone()
        return None if row is None else self._decode(row, trusted_keys)

    def list(self, subject_type: str, subject_id: str,
             trusted_keys: dict[str, dict[str, str]], limit: int = 100) -> list[dict[str, Any]]:
        if subject_type not in _SUBJECT_TYPES:
            raise ValueError("unsupported review subject_type")
        if not isinstance(subject_id, str) or not _SHA256.fullmatch(subject_id):
            raise ValueError("subject_id must be a lowercase SHA-256 digest")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM independent_reviews WHERE subject_type=? AND subject_id=? "
                "ORDER BY created_at DESC LIMIT ?", (subject_type, subject_id, limit)
            ).fetchall()
        return [self._decode(row, trusted_keys) for row in rows]
