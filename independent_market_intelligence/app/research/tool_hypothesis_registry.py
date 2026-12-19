"""Append-only registry of immutable hypothesis proposals and their lineage."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from app.research.walk_forward_replay import _validate_spec


class ToolHypothesisRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tool_hypothesis_events(
                proposal_event_id TEXT PRIMARY KEY,
                tool_id TEXT NOT NULL,
                need_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                proposal_json TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_hypothesis_tool ON tool_hypothesis_events(tool_id,created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_hypothesis_need ON tool_hypothesis_events(need_id,created_at)")

    @staticmethod
    def _validate(proposal: dict) -> dict:
        if not isinstance(proposal, dict):
            raise ValueError("each hypothesis proposal must be an object")
        _validate_spec(proposal, "hypothesis_proposal")
        if not isinstance(proposal.get("need_id"), str) or not proposal["need_id"].strip():
            raise ValueError("hypothesis proposal requires a need_id")
        if proposal.get("status") != "HYPOTHESIS_ONLY":
            raise ValueError("only HYPOTHESIS_ONLY proposals can be registered")
        if proposal.get("operational_eligibility") != "NOT_ELIGIBLE":
            raise ValueError("hypothesis must remain NOT_ELIGIBLE")
        if proposal.get("execution") != "DISABLED":
            raise ValueError("hypothesis execution must be DISABLED")
        lineage = proposal.get("version_lineage")
        if not isinstance(lineage, dict) or lineage.get("content_identity") != proposal["tool_id"]:
            raise ValueError("hypothesis proposal requires matching immutable version lineage")
        return proposal

    def add_many(self, proposals: list[dict]) -> dict:
        if not isinstance(proposals, list) or len(proposals) > 500:
            raise ValueError("proposals must be a list of at most 500 records")
        normalized = [self._validate(item) for item in proposals]
        inserted = 0
        with sqlite3.connect(self.path) as db:
            for proposal in normalized:
                canonical = json.dumps(proposal, sort_keys=True, separators=(",", ":"),
                                       ensure_ascii=False, allow_nan=False)
                event_id = sha256(canonical.encode("utf-8")).hexdigest()
                cursor = db.execute(
                    "INSERT OR IGNORE INTO tool_hypothesis_events VALUES(?,?,?,?,?)",
                    (event_id, proposal["tool_id"], proposal["need_id"],
                     datetime.now(timezone.utc).isoformat(), canonical),
                )
                inserted += cursor.rowcount
        return {"received": len(normalized), "inserted": inserted,
                "duplicates_ignored": len(normalized) - inserted,
                "persistence": "APPEND_ONLY_IMMUTABLE_HYPOTHESIS_EVENTS"}

    def list(self, limit: int = 1000, tool_id: str | None = None,
             need_id: str | None = None) -> list[dict]:
        bounded = min(max(int(limit), 1), 10000)
        query = "SELECT proposal_json FROM tool_hypothesis_events"
        clauses = []
        params = []
        if tool_id:
            clauses.append("tool_id=?")
            params.append(tool_id)
        if need_id:
            clauses.append("need_id=?")
            params.append(need_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(bounded)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(query, tuple(params)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def count(self) -> int:
        with sqlite3.connect(self.path) as db:
            return int(db.execute("SELECT COUNT(*) FROM tool_hypothesis_events").fetchone()[0])
