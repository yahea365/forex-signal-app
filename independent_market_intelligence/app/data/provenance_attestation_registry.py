"""Immutable, signature-aware source provenance and license-reference attestations.

A valid Ed25519 signature proves only that a configured trust-anchor key signed
the stated claim. It does not prove that the linked document bytes were fetched,
that the license is legally sufficient, or that the attestor is free of conflicts.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


CONTRACT_VERSION = "imi-source-license-attestation-v1"
SCOPE = "SNAPSHOT_SOURCE_AND_LICENSE_REFERENCE"
INDEPENDENT_STATUS = "INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY"
PENDING_STATUS = "PENDING_TRUST_ANCHOR"
NONINDEPENDENT_STATUS = "SIGNED_BY_PROVIDER_OR_LICENSOR_NOT_INDEPENDENT"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REQUIRED = {
    "contract_version", "attestation_scope", "snapshot_id",
    "snapshot_checksum_sha256", "provider_id", "dataset_id",
    "license_reference", "source_timestamp", "evidence_uri",
    "evidence_sha256", "issuer_id", "issuer_role", "issued_at",
    "key_id", "signature",
}


def canonical_json(value: dict[str, Any]) -> str:
    if not isinstance(value, dict):
        raise ValueError("attestation payload must be an object")
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("attestation payload must be finite canonical JSON") from exc


def load_trusted_ed25519_keys(raw: str | None) -> dict[str, str]:
    """Parse out-of-band key-id -> base64 raw Ed25519 public key configuration."""
    if not raw or not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("IMI_PROVENANCE_TRUSTED_ED25519_KEYS must be a JSON object") from exc
    if not isinstance(value, dict):
        raise ValueError("trusted provenance keys must be a JSON object")
    result: dict[str, dict[str, str]] = {}
    for key_id, entry in value.items():
        if not isinstance(key_id, str) or not key_id.strip() or not isinstance(entry, dict):
            raise ValueError("trusted provenance keys must map key IDs to identity-bound key objects")
        if set(entry) != {"public_key", "issuer_id", "issuer_role"}:
            raise ValueError(f"trusted key {key_id} must define public_key, issuer_id and issuer_role")
        encoded = entry["public_key"]
        issuer_id = entry["issuer_id"]
        issuer_role = entry["issuer_role"]
        if not isinstance(encoded, str) or not isinstance(issuer_id, str) or not issuer_id.strip():
            raise ValueError(f"trusted key {key_id} has invalid public key or issuer identity")
        if issuer_role not in {"INDEPENDENT_AUDITOR", "INDEPENDENT_REVIEWER", "PROVIDER", "LICENSOR"}:
            raise ValueError(f"trusted key {key_id} has an unsupported issuer role")
        try:
            key_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"trusted key {key_id} is not valid base64") from exc
        if len(key_bytes) != 32:
            raise ValueError(f"trusted Ed25519 public key {key_id} must be 32 bytes")
        result[key_id] = {
            "public_key": encoded, "issuer_id": issuer_id, "issuer_role": issuer_role,
        }
    return result


def _aware_timestamp(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError()
    except ValueError as exc:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp") from exc


def _validate_receipt(receipt: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(receipt, dict) or set(receipt) != _REQUIRED:
        raise ValueError("receipt fields do not match the versioned source/license attestation contract")
    if receipt["contract_version"] != CONTRACT_VERSION:
        raise ValueError("unsupported source/license attestation contract")
    if receipt["attestation_scope"] != SCOPE:
        raise ValueError("unsupported source/license attestation scope")
    for field in ("snapshot_id", "provider_id", "dataset_id", "license_reference",
                  "source_timestamp", "evidence_uri", "issuer_id", "issuer_role", "issued_at", "key_id"):
        if not isinstance(receipt[field], str) or not receipt[field].strip():
            raise ValueError(f"{field} is required")
    if receipt["issuer_role"] not in {"INDEPENDENT_AUDITOR", "INDEPENDENT_REVIEWER", "PROVIDER", "LICENSOR"}:
        raise ValueError("issuer_role must be INDEPENDENT_AUDITOR, INDEPENDENT_REVIEWER, PROVIDER or LICENSOR")
    for field in ("snapshot_checksum_sha256", "evidence_sha256"):
        if not isinstance(receipt[field], str) or not _SHA256.fullmatch(receipt[field]):
            raise ValueError(f"{field} must be a lowercase SHA-256 digest")
    _aware_timestamp(receipt["source_timestamp"], "source_timestamp")
    _aware_timestamp(receipt["issued_at"], "issued_at")
    uri = urlsplit(receipt["evidence_uri"])
    if uri.scheme != "https" or not uri.netloc or uri.username or uri.password:
        raise ValueError("evidence_uri must be an HTTPS URL without embedded credentials")
    expected = {
        "snapshot_id": snapshot.get("snapshot_id"),
        "snapshot_checksum_sha256": snapshot.get("checksum_sha256"),
        "provider_id": snapshot.get("source"),
        "dataset_id": snapshot.get("provider_dataset_id"),
        "license_reference": snapshot.get("source_license_ref"),
        "source_timestamp": snapshot.get("source_timestamp"),
    }
    for field, value in expected.items():
        if receipt.get(field) != value:
            raise ValueError(f"attestation {field} does not match the immutable snapshot")
    try:
        signature = base64.b64decode(receipt["signature"], validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("signature must be a base64-encoded Ed25519 signature") from exc
    if len(signature) != 64:
        raise ValueError("Ed25519 signature must be 64 bytes")
    return dict(receipt)


def _signed_payload(receipt: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in receipt.items() if key != "signature"}


def _verify_signature(receipt: dict[str, Any], trusted_keys: dict[str, dict[str, str]]) -> tuple[str, str | None]:
    trusted = trusted_keys.get(receipt["key_id"])
    if trusted is None:
        return PENDING_STATUS, None
    claimed_issuer_id=receipt.get("issuer_id",receipt.get("reviewer_id"))
    claimed_issuer_role=receipt.get("issuer_role",receipt.get("reviewer_role"))
    if (trusted.get("issuer_id") != claimed_issuer_id
            or trusted.get("issuer_role") != claimed_issuer_role):
        raise ValueError("attestation issuer identity or role does not match the configured trust anchor")
    try:
        public_bytes = base64.b64decode(trusted["public_key"], validate=True)
        public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
        signature = base64.b64decode(receipt["signature"], validate=True)
        public_key.verify(signature, canonical_json(_signed_payload(receipt)).encode("utf-8"))
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise ValueError("attestation signature does not verify against the configured trust anchor") from exc
    key_digest = hashlib.sha256(public_bytes).hexdigest()
    if receipt["issuer_role"] in {"INDEPENDENT_AUDITOR", "INDEPENDENT_REVIEWER"}:
        return INDEPENDENT_STATUS, key_digest
    return NONINDEPENDENT_STATUS, key_digest


class ProvenanceAttestationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS source_license_attestations (
                    attestation_id TEXT PRIMARY KEY,
                    snapshot_id TEXT NOT NULL,
                    snapshot_checksum_sha256 TEXT NOT NULL,
                    issuer_id TEXT NOT NULL,
                    issuer_role TEXT NOT NULL,
                    status_at_record TEXT NOT NULL,
                    trust_key_sha256 TEXT,
                    created_at TEXT NOT NULL,
                    receipt_json TEXT NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_source_attestation_snapshot "
                "ON source_license_attestations(snapshot_id, created_at)"
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS source_license_attestations_no_update
                BEFORE UPDATE ON source_license_attestations
                BEGIN SELECT RAISE(ABORT, 'source/license attestation ledger is append-only'); END"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS source_license_attestations_no_delete
                BEFORE DELETE ON source_license_attestations
                BEGIN SELECT RAISE(ABORT, 'source/license attestation ledger is append-only'); END"""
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

    def append(self, snapshot: dict[str, Any], receipt: dict[str, Any],
               trusted_keys: dict[str, dict[str, str]]) -> dict[str, Any]:
        normalized = _validate_receipt(receipt, snapshot)
        status, key_digest = _verify_signature(normalized, trusted_keys)
        receipt_json = canonical_json(normalized)
        attestation_id = self._identity(normalized)
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM source_license_attestations WHERE attestation_id=?",
                (attestation_id,),
            ).fetchone()
            if existing is not None:
                if existing["receipt_json"] != receipt_json:
                    raise RuntimeError("source/license attestation identity conflict")
                return self._decode(existing, trusted_keys)
            db.execute(
                """INSERT INTO source_license_attestations
                (attestation_id,snapshot_id,snapshot_checksum_sha256,issuer_id,
                 issuer_role,status_at_record,trust_key_sha256,created_at,receipt_json)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (attestation_id, normalized["snapshot_id"],
                 normalized["snapshot_checksum_sha256"], normalized["issuer_id"],
                 normalized["issuer_role"], status, key_digest, created_at, receipt_json),
            )
            row = db.execute(
                "SELECT * FROM source_license_attestations WHERE attestation_id=?",
                (attestation_id,),
            ).fetchone()
            return self._decode(row, trusted_keys)

    def _decode(self, row: sqlite3.Row, trusted_keys: dict[str, dict[str, str]]) -> dict[str, Any]:
        try:
            receipt = json.loads(row["receipt_json"])
            if self._identity(receipt) != row["attestation_id"]:
                raise ValueError("attestation content digest mismatch")
            status, key_digest = _verify_signature(receipt, trusted_keys)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("source/license attestation integrity verification failed") from exc
        if (
            receipt.get("snapshot_id") != row["snapshot_id"]
            or receipt.get("snapshot_checksum_sha256") != row["snapshot_checksum_sha256"]
            or receipt.get("issuer_id") != row["issuer_id"]
            or receipt.get("issuer_role") != row["issuer_role"]
        ):
            raise RuntimeError("source/license attestation indexed metadata mismatch")
        if row["status_at_record"] == INDEPENDENT_STATUS:
            if status != INDEPENDENT_STATUS or key_digest != row["trust_key_sha256"]:
                raise RuntimeError("source/license attestation trust anchor changed or is unavailable")
        elif row["status_at_record"] == PENDING_STATUS:
            if status == INDEPENDENT_STATUS:
                status = INDEPENDENT_STATUS
        elif status != row["status_at_record"]:
            raise RuntimeError("source/license attestation status changed")
        return {
            "attestation_id": row["attestation_id"],
            "snapshot_id": row["snapshot_id"],
            "snapshot_checksum_sha256": row["snapshot_checksum_sha256"],
            "issuer_id": row["issuer_id"],
            "issuer_role": row["issuer_role"],
            "status": status,
            "status_at_record": row["status_at_record"],
            "trust_key_sha256": key_digest or row["trust_key_sha256"],
            "created_at": row["created_at"],
            "receipt": receipt,
            "evidence_content_status": "NOT_FETCHED_OR_VERIFIED",
            "license_legal_status": "NOT_A_LEGAL_OPINION",
        }

    def get(self, attestation_id: str, trusted_keys: dict[str, dict[str, str]]) -> dict[str, Any] | None:
        if not isinstance(attestation_id, str) or not _SHA256.fullmatch(attestation_id):
            raise ValueError("attestation_id must be a lowercase SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM source_license_attestations WHERE attestation_id=?",
                (attestation_id,),
            ).fetchone()
        return None if row is None else self._decode(row, trusted_keys)

    def list(self, snapshot_id: str, trusted_keys: dict[str, dict[str, str]],
             limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(snapshot_id, str) or not snapshot_id.strip():
            raise ValueError("snapshot_id is required")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM source_license_attestations WHERE snapshot_id=? "
                "ORDER BY created_at DESC LIMIT ?", (snapshot_id, limit)
            ).fetchall()
        return [self._decode(row, trusted_keys) for row in rows]
