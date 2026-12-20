"""Append-only, content-addressed SQLite ledger for constrained inventions."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


class InventionConflict(ValueError):
    """Raised when an invention identity is reused with different content."""


class InventionRegistry:
    """Persist immutable invention specifications and verify them on every read.

    The SHA-256 identity is the hash of the canonical specification *without*
    its invention_id field, matching generate_inventions(). SQLite triggers
    protect against ordinary UPDATE/DELETE statements; digest verification
    detects out-of-band edits that bypass those triggers.
    """

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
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
            db.execute("""CREATE TRIGGER IF NOT EXISTS inventions_no_update
                BEFORE UPDATE ON inventions
                BEGIN SELECT RAISE(ABORT, 'append-only invention registry'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS inventions_no_delete
                BEFORE DELETE ON inventions
                BEGIN SELECT RAISE(ABORT, 'append-only invention registry'); END""")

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
    def _canonical(specification: dict[str, Any]) -> str:
        return json.dumps(
            specification, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        )

    @classmethod
    def _identity(cls, specification: dict[str, Any]) -> str:
        payload = dict(specification)
        payload.pop("invention_id", None)
        return hashlib.sha256(cls._canonical(payload).encode("utf-8")).hexdigest()

    @classmethod
    def _validate_specification(cls, spec: dict[str, Any]) -> None:
        if not isinstance(spec, dict):
            raise ValueError("each invention specification must be an object")
        required = ("invention_id", "family", "grammar_version", "name", "expression_dsl")
        if any(not isinstance(spec.get(key), str) or not spec[key].strip() for key in required):
            raise ValueError("invention identity, family, grammar, name and DSL are required")
        if not re.fullmatch(r"[0-9a-f]{64}", spec["invention_id"]):
            raise ValueError("invention_id must be a lowercase SHA-256 digest")
        if cls._identity(spec) != spec["invention_id"]:
            raise ValueError("invention_id does not match canonical specification content")
        # Reject non-JSON and non-finite values before touching the database.
        cls._canonical(spec)

    def add_many(self, specifications: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not isinstance(specifications, list):
            raise ValueError("specifications must be a list")
        for spec in specifications:
            self._validate_specification(spec)

        now = datetime.now(timezone.utc).isoformat()
        stored = []
        with self._connect() as db:
            for spec in specifications:
                payload = self._canonical(spec)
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
                decoded = self._decode(row)
                if decoded["specification"] != spec:
                    raise InventionConflict("invention_id already exists with different content")
                stored.append(decoded)
        return stored

    def get(self, invention_id: str) -> dict[str, Any] | None:
        if not isinstance(invention_id, str) or not re.fullmatch(r"[0-9a-f]{64}", invention_id):
            raise ValueError("invention_id must be a lowercase SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM inventions WHERE invention_id = ?", (invention_id,)
            ).fetchone()
        return None if row is None else self._decode(row)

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

    @classmethod
    def _decode(cls, row: sqlite3.Row) -> dict[str, Any]:
        try:
            specification = json.loads(row["specification_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("invention registry contains invalid JSON") from exc
        if not isinstance(specification, dict):
            raise RuntimeError("invention registry contains a non-object specification")
        try:
            cls._validate_specification(specification)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("invention registry content integrity check failed") from exc
        if (
            specification["invention_id"] != row["invention_id"]
            or specification["family"] != row["family"]
            or specification["grammar_version"] != row["grammar_version"]
        ):
            raise RuntimeError("invention registry indexed metadata mismatch")
        return {
            "invention_id": row["invention_id"],
            "family": row["family"],
            "grammar_version": row["grammar_version"],
            "created_at": row["created_at"],
            "specification": specification,
        }
