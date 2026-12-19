"""Append-only SQLite ledger for constrained research inventions."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


class InventionRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS inventions (
                    invention_id TEXT PRIMARY KEY,
                    family TEXT NOT NULL,
                    grammar_version TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    specification_json TEXT NOT NULL
                )
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def add_many(self, specifications: list[dict[str, Any]]) -> list[dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        stored = []
        with self._connect() as db:
            for spec in specifications:
                payload = json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                db.execute(
                    "INSERT OR IGNORE INTO inventions "
                    "(invention_id, family, grammar_version, created_at, specification_json) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (spec["invention_id"], spec["family"], spec["grammar_version"], now, payload),
                )
                row = db.execute(
                    "SELECT * FROM inventions WHERE invention_id = ?", (spec["invention_id"],)
                ).fetchone()
                if row is None:
                    raise RuntimeError("invention persistence failed")
                stored.append(self._decode(row))
        return stored

    def list(self, family: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            if family:
                rows = db.execute(
                    "SELECT * FROM inventions WHERE family = ? ORDER BY created_at, invention_id LIMIT ?",
                    (family.upper(), limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM inventions ORDER BY created_at, invention_id LIMIT ?", (limit,)
                ).fetchall()
        return [self._decode(row) for row in rows]

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "invention_id": row["invention_id"],
            "family": row["family"],
            "grammar_version": row["grammar_version"],
            "created_at": row["created_at"],
            "specification": json.loads(row["specification_json"]),
        }
