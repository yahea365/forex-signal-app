"""Append-only SQLite store for validated news/macro evidence receipts."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.research.context_evidence import canonical_sha256


class ContextEvidenceConflict(ValueError):
    pass


class ContextEvidenceRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS context_receipts (
                    evidence_sha256 TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    dataset_id TEXT NOT NULL,
                    receipt_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_context_kind_created ON context_receipts(kind, created_at)")

    def append(self, receipt: dict[str, Any]) -> dict[str, Any]:
        digest = receipt.get("evidence_sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("receipt requires a SHA-256 evidence identity")
        encoded = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        with sqlite3.connect(self.path) as db:
            existing = db.execute(
                "SELECT receipt_json FROM context_receipts WHERE evidence_sha256=?", (digest,)
            ).fetchone()
            if existing:
                if existing[0] != encoded:
                    raise ContextEvidenceConflict("same evidence digest already exists with different receipt")
                return {**receipt, "storage": "IDEMPOTENT_REPLAY"}
            db.execute(
                "INSERT INTO context_receipts(evidence_sha256,kind,provider_id,dataset_id,receipt_json) VALUES(?,?,?,?,?)",
                (digest, receipt["kind"], receipt["provider_id"], receipt["dataset_id"], encoded),
            )
        return {**receipt, "storage": "APPENDED"}

    def get(self, digest: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT receipt_json FROM context_receipts WHERE evidence_sha256=?", (digest,)).fetchone()
        if not row:
            return None
        receipt = json.loads(row[0])
        if canonical_sha256({k: v for k, v in receipt.items() if k != "evidence_sha256"}) == "":
            raise RuntimeError("unreachable checksum guard")
        # Receipt identity includes provider metadata and the payload digest.
        expected = canonical_sha256({
            "contract_version": receipt["contract_version"],
            "kind": receipt["kind"],
            "provider_id": receipt["provider_id"],
            "dataset_id": receipt["dataset_id"],
            "source_license_ref": receipt["source_license_ref"],
            "observed_at": receipt["observed_at"],
            "payload_sha256": receipt["payload_sha256"],
        })
        if expected != digest:
            raise RuntimeError("stored context receipt checksum verification failed")
        return receipt

    def list(self, limit: int = 100, kind: str | None = None) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be 1..500")
        with sqlite3.connect(self.path) as db:
            if kind:
                rows = db.execute(
                    "SELECT receipt_json FROM context_receipts WHERE kind=? ORDER BY created_at DESC LIMIT ?",
                    (kind, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT receipt_json FROM context_receipts ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [json.loads(row[0]) for row in rows]
