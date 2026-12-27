"""Append-only Chief signal review ledger; approvals remain research-only."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class ChiefDecisionRegistry:
    """Immutable decision records with deterministic payload hashes and signal identity."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS chief_signal_decisions (
                decision_id TEXT PRIMARY KEY,
                signal_id TEXT NOT NULL,
                origin_family TEXT NOT NULL,
                decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT','REQUEST_EVIDENCE')),
                rationale TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL,
                decided_at TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL UNIQUE,
                UNIQUE(signal_id, decision_id)
            )""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS chief_decisions_no_update
                BEFORE UPDATE ON chief_signal_decisions BEGIN
                SELECT RAISE(ABORT, 'Chief decision ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS chief_decisions_no_delete
                BEFORE DELETE ON chief_signal_decisions BEGIN
                SELECT RAISE(ABORT, 'Chief decision ledger is append-only'); END""")

    def append(self, *, signal_id: str, origin_family: str, decision: str,
               rationale: str, evidence_refs: list[str]) -> dict[str, Any]:
        signal_id = signal_id.strip()
        origin_family = origin_family.strip().upper()
        decision = decision.strip().upper()
        rationale = rationale.strip()
        if not signal_id or len(signal_id) > 160:
            raise ValueError("signal_id is required and must be <=160 characters")
        if origin_family not in {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}:
            raise ValueError("origin_family must be one of the four signal-producing research families; AI is advisory-only")
        if decision not in {"APPROVE", "REJECT", "REQUEST_EVIDENCE"}:
            raise ValueError("unsupported Chief decision")
        if not rationale or len(rationale) > 4000:
            raise ValueError("rationale is required and must be <=4000 characters")
        if not isinstance(evidence_refs, list) or not evidence_refs or any(
            not isinstance(ref, str) or not ref.strip() or len(ref) > 256 for ref in evidence_refs
        ):
            raise ValueError("decision requires non-empty evidence reference IDs")
        payload = {"signal_id": signal_id, "origin_family": origin_family,
                   "decision": decision, "rationale": rationale,
                   "evidence_refs": sorted(set(ref.strip() for ref in evidence_refs))}
        digest = hashlib.sha256(_canonical(payload).encode()).hexdigest()
        decision_id = "CHIEF-" + digest[:24].upper()
        decided_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("INSERT OR IGNORE INTO chief_signal_decisions VALUES(?,?,?,?,?,?,?,?)",
                       (decision_id, signal_id, origin_family, decision, rationale,
                        _canonical(payload["evidence_refs"]), decided_at, digest))
            row = db.execute("SELECT decision_id,signal_id,origin_family,decision,rationale,"
                             "evidence_refs_json,decided_at,payload_sha256 FROM chief_signal_decisions "
                             "WHERE decision_id=?", (decision_id,)).fetchone()
        return self._row(row)

    @staticmethod
    def _row(row: tuple) -> dict[str, Any]:
        return {"decision_id": row[0], "signal_id": row[1], "origin_family": row[2],
                "decision": row[3], "rationale": row[4], "evidence_refs": json.loads(row[5]),
                "decided_at": row[6], "payload_sha256": row[7],
                "authority": "CHIEF_DECISION_ENGINEER",
                "signal_output": "DISABLED_RESEARCH_ONLY",
                "broker_execution": "DISABLED"}

    def latest(self, signal_id: str) -> dict[str, Any] | None:
        if not isinstance(signal_id, str) or not signal_id.strip():
            raise ValueError("signal_id is required")
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT decision_id,signal_id,origin_family,decision,rationale,evidence_refs_json,decided_at,payload_sha256 "
                "FROM chief_signal_decisions WHERE signal_id=? ORDER BY decided_at DESC, rowid DESC LIMIT 1",
                (signal_id.strip(),),
            ).fetchone()
        return self._row(row) if row is not None else None

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
            raise ValueError("limit must be between 1 and 2000")
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT decision_id,signal_id,origin_family,decision,rationale,"
                              "evidence_refs_json,decided_at,payload_sha256 FROM chief_signal_decisions "
                              "ORDER BY decided_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._row(row) for row in rows]
