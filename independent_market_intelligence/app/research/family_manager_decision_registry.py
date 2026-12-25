"""Append-only family-manager sign-off ledger for candidate-specific escalation.

This records an authenticated operator's explicit sign-off in the named family-manager
role. It does not claim separate human identity or separate credentials unless those
are configured outside this module.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ALLOWED_FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
ALLOWED_DECISIONS = {"APPROVE", "REJECT", "REQUEST_EVIDENCE"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class FamilyManagerDecisionRegistry:
    """Immutable, candidate-bound family-manager decisions."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS family_manager_decisions (
                    decision_id TEXT PRIMARY KEY,
                    signal_id TEXT NOT NULL,
                    family TEXT NOT NULL,
                    manager_role_id TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT','REQUEST_EVIDENCE')),
                    rationale TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    snapshot_sha256 TEXT NOT NULL,
                    decided_at TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL UNIQUE
                )
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS family_manager_no_update
                BEFORE UPDATE ON family_manager_decisions BEGIN
                    SELECT RAISE(ABORT, 'Family manager decision ledger is append-only');
                END
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS family_manager_no_delete
                BEFORE DELETE ON family_manager_decisions BEGIN
                    SELECT RAISE(ABORT, 'Family manager decision ledger is append-only');
                END
            """)

    def append(
        self, *, signal_id: str, family: str, manager_role_id: str, decision: str,
        rationale: str, evidence_refs: list[str], snapshot_id: str, snapshot_sha256: str,
    ) -> dict[str, Any]:
        signal_id = str(signal_id).strip()
        family = str(family).strip().upper()
        decision = str(decision).strip().upper()
        rationale = str(rationale).strip()
        snapshot_id = str(snapshot_id).strip()
        snapshot_sha256 = str(snapshot_sha256).strip().lower()
        manager_role_id = str(manager_role_id).strip()
        if not signal_id or len(signal_id) > 160:
            raise ValueError("signal_id is required and must be <=160 characters")
        if family not in ALLOWED_FAMILIES:
            raise ValueError("family must be one of the four research families")
        if not manager_role_id or len(manager_role_id) > 120:
            raise ValueError("manager_role_id is required")
        if decision not in ALLOWED_DECISIONS:
            raise ValueError("unsupported family-manager decision")
        if not rationale or len(rationale) > 4000:
            raise ValueError("rationale is required and must be <=4000 characters")
        if not snapshot_id or len(snapshot_id) > 160:
            raise ValueError("candidate snapshot_id is required")
        if len(snapshot_sha256) != 64 or any(c not in "0123456789abcdef" for c in snapshot_sha256):
            raise ValueError("candidate snapshot SHA-256 must be a 64-character hexadecimal digest")
        if not isinstance(evidence_refs, list) or not evidence_refs or any(
            not isinstance(ref, str) or not ref.strip() or len(ref) > 256 for ref in evidence_refs
        ):
            raise ValueError("manager decision requires non-empty evidence reference IDs")
        evidence = sorted(set(ref.strip() for ref in evidence_refs))
        required = {snapshot_id, snapshot_sha256}
        if not required.issubset(set(evidence)):
            raise ValueError("manager decision evidence must include candidate snapshot ID and checksum")

        payload = {
            "signal_id": signal_id, "family": family, "manager_role_id": manager_role_id,
            "decision": decision, "rationale": rationale, "evidence_refs": evidence,
            "snapshot_id": snapshot_id, "snapshot_sha256": snapshot_sha256,
        }
        digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
        decision_id = "FAMILY-MANAGER-" + digest[:24].upper()
        decided_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute(
                "INSERT OR IGNORE INTO family_manager_decisions VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    decision_id, signal_id, family, manager_role_id, decision, rationale,
                    _canonical(evidence), snapshot_id, snapshot_sha256, decided_at, digest,
                ),
            )
            row = db.execute(
                "SELECT decision_id,signal_id,family,manager_role_id,decision,rationale,"
                "evidence_refs_json,snapshot_id,snapshot_sha256,decided_at,payload_sha256 "
                "FROM family_manager_decisions WHERE decision_id=?",
                (decision_id,),
            ).fetchone()
        return self._row(row)

    @staticmethod
    def _row(row: tuple) -> dict[str, Any]:
        return {
            "decision_id": row[0], "signal_id": row[1], "family": row[2],
            "manager_role_id": row[3], "decision": row[4], "rationale": row[5],
            "evidence_refs": json.loads(row[6]), "snapshot_id": row[7],
            "snapshot_sha256": row[8], "decided_at": row[9], "payload_sha256": row[10],
            "decision_authority": "AUTHENTICATED_OPERATOR_SIGNOFF_FOR_NAMED_FAMILY_MANAGER_ROLE",
            "identity_note": "A distinct human identity is not asserted unless separately configured.",
            "broker_execution": "DISABLED",
        }

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
            raise ValueError("limit must be between 1 and 2000")
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT decision_id,signal_id,family,manager_role_id,decision,rationale,"
                "evidence_refs_json,snapshot_id,snapshot_sha256,decided_at,payload_sha256 "
                "FROM family_manager_decisions ORDER BY decided_at DESC, decision_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row(row) for row in rows]

    def latest_for_signal(self, signal_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT decision_id,signal_id,family,manager_role_id,decision,rationale,"
                "evidence_refs_json,snapshot_id,snapshot_sha256,decided_at,payload_sha256 "
                "FROM family_manager_decisions WHERE signal_id=? "
                "ORDER BY decided_at DESC, decision_id DESC LIMIT 1",
                (str(signal_id),),
            ).fetchone()
        return self._row(row) if row else None

    def for_family(self, family: str, limit: int = 100) -> list[dict[str, Any]]:
        key = str(family).strip().upper()
        if key not in ALLOWED_FAMILIES:
            raise ValueError("unknown research family")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
            raise ValueError("limit must be between 1 and 2000")
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT decision_id,signal_id,family,manager_role_id,decision,rationale,"
                "evidence_refs_json,snapshot_id,snapshot_sha256,decided_at,payload_sha256 "
                "FROM family_manager_decisions WHERE family=? "
                "ORDER BY decided_at DESC, decision_id DESC LIMIT ?",
                (key, limit),
            ).fetchall()
        return [self._row(row) for row in rows]
