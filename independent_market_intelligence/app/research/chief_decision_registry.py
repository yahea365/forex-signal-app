"""Append-only decision ledger owned by the single IMI Chief Decision Engineer."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CHIEF_ID = "CHIEF-DECISION-ENGINEER-001"
DECISIONS = {"ACCEPT_FOR_RESEARCH", "REJECT", "DEFER", "ISSUE_CORRECTIVE_ACTION"}


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class ChiefDecisionRegistry:
    """Immutable, idempotent and tamper-evident record of Chief decisions."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS chief_decisions (
                decision_id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE,
                payload TEXT NOT NULL, recorded_at TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS chief_decisions_no_update
                BEFORE UPDATE ON chief_decisions
                BEGIN SELECT RAISE(ABORT, 'append-only Chief decision ledger'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS chief_decisions_no_delete
                BEFORE DELETE ON chief_decisions
                BEGIN SELECT RAISE(ABORT, 'append-only Chief decision ledger'); END""")

    def append(self, *, event_id: str, decision: str, rationale: str,
               corrective_action: str | None = None) -> dict[str, Any]:
        decision = str(decision).strip().upper()
        event_id = str(event_id).strip()
        rationale = str(rationale).strip()
        action = str(corrective_action or "").strip() or None
        if not event_id or len(event_id) > 160:
            raise ValueError("valid source event_id is required")
        if decision not in DECISIONS:
            raise ValueError("unsupported Chief decision")
        if len(rationale) < 10 or len(rationale) > 4000:
            raise ValueError("rationale must contain 10 to 4000 characters")
        if action is not None and len(action) > 4000:
            raise ValueError("corrective_action must not exceed 4000 characters")
        if decision == "ISSUE_CORRECTIVE_ACTION" and not action:
            raise ValueError("corrective_action is required for this decision")
        payload = {
            "chief_id": CHIEF_ID, "event_id": event_id, "decision": decision,
            "rationale": rationale, "corrective_action": action,
            "authority": "SINGLE_FINAL_ORGANIZATIONAL_AUTHORITY",
            "signal_emission": "NOT_AUTHORIZED_BY_THIS_RECORD",
            "broker_execution": "DISABLED",
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        encoded = _canonical(payload)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        decision_id = "IMI-CHIEF-DECISION-" + digest[:20].upper()
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT recorded_at,payload FROM chief_decisions WHERE digest=?", (digest,)
            ).fetchone()
            if existing:
                if existing[1] != encoded:
                    raise RuntimeError("Chief decision digest collision or ledger corruption")
                return {"decision_id": decision_id, "digest": digest,
                        "recorded_at": existing[0], "idempotent_replay": True, **payload}
            db.execute("INSERT INTO chief_decisions VALUES(?,?,?,?)",
                       (decision_id, digest, encoded, payload["recorded_at"]))
        return {"decision_id": decision_id, "digest": digest,
                "idempotent_replay": False, **payload}

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
            raise ValueError("limit must be between 1 and 2000")
        with sqlite3.connect(self.path, timeout=10) as db:
            rows = db.execute(
                "SELECT decision_id,digest,payload,recorded_at FROM chief_decisions "
                "ORDER BY recorded_at DESC LIMIT ?", (limit,)
            ).fetchall()
        items = []
        for decision_id, digest, encoded, recorded_at in rows:
            payload = json.loads(encoded)
            actual = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
            if actual != digest or decision_id != "IMI-CHIEF-DECISION-" + digest[:20].upper():
                raise RuntimeError("Chief decision ledger integrity check failed")
            items.append({**payload, "decision_id": decision_id, "digest": digest,
                          "recorded_at": recorded_at})
        return items
