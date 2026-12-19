"""Append-only event store for deterministic research-need reports."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3


class ResearchNeedStore:
    """Persist immutable need observations; repeated updates become new evidence events."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS research_need_events(
                event_id TEXT PRIMARY KEY,
                need_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                record_json TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_need_events_need ON research_need_events(need_id,created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_need_events_created ON research_need_events(created_at)")

    def add_report(self, report: dict) -> dict:
        if not isinstance(report, dict) or report.get("mode") != "DETERMINISTIC_RESEARCH_NEED_DETECTION":
            raise ValueError("a deterministic research need report is required")
        needs = report.get("needs")
        if not isinstance(needs, list) or len(needs) > 500:
            raise ValueError("report needs must be a list of at most 500 records")
        inserted = 0
        with sqlite3.connect(self.path) as db:
            for need in needs:
                if not isinstance(need, dict) or not isinstance(need.get("need_id"), str) or not need["need_id"]:
                    raise ValueError("each persisted need requires a non-empty need_id")
                canonical = json.dumps(need, sort_keys=True, separators=(",", ":"),
                                       ensure_ascii=False, allow_nan=False)
                event_id = sha256(canonical.encode("utf-8")).hexdigest()
                cursor = db.execute(
                    "INSERT OR IGNORE INTO research_need_events VALUES(?,?,?,?)",
                    (event_id, need["need_id"], datetime.now(timezone.utc).isoformat(), canonical),
                )
                inserted += cursor.rowcount
        return {"received": len(needs), "inserted": inserted,
                "duplicates_ignored": len(needs) - inserted,
                "persistence": "APPEND_ONLY_NEED_EVENTS"}

    def list(self, limit: int = 1000, need_id: str | None = None) -> list[dict]:
        bounded = min(max(int(limit), 1), 10000)
        with sqlite3.connect(self.path) as db:
            if need_id:
                rows = db.execute(
                    "SELECT record_json FROM research_need_events WHERE need_id=? ORDER BY created_at DESC LIMIT ?",
                    (need_id, bounded),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT record_json FROM research_need_events ORDER BY created_at DESC LIMIT ?",
                    (bounded,),
                ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def count(self) -> int:
        with sqlite3.connect(self.path) as db:
            return int(db.execute("SELECT COUNT(*) FROM research_need_events").fetchone()[0])
