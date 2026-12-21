"""Append-only executive ledger for completed nightly IMI audit cycles."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from typing import Any


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class NightlyExecutiveReportRegistry:
    """Stores immutable nightly reports and verifies both payload and identity."""
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS nightly_executive_reports (
                report_id TEXT PRIMARY KEY, report_sha256 TEXT NOT NULL UNIQUE,
                report_json TEXT NOT NULL, recorded_at TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS nightly_reports_no_update
                BEFORE UPDATE ON nightly_executive_reports
                BEGIN SELECT RAISE(ABORT, 'append-only nightly executive ledger'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS nightly_reports_no_delete
                BEFORE DELETE ON nightly_executive_reports
                BEGIN SELECT RAISE(ABORT, 'append-only nightly executive ledger'); END""")

    def append(self, report: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(report, dict) or report.get("mode") != "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT":
            raise ValueError("valid nightly executive report required")
        digest = hashlib.sha256(_canonical(report).encode("utf-8")).hexdigest()
        report_id = "IMI-NIGHTLY-" + digest[:20].upper()
        encoded = _canonical(report)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT recorded_at, report_json FROM nightly_executive_reports WHERE report_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                if existing[1] != encoded:
                    raise RuntimeError("nightly report digest collision or ledger corruption")
                return {"report_id": report_id, "report_sha256": digest,
                        "recorded_at": existing[0], "idempotent_replay": True}
            db.execute("INSERT INTO nightly_executive_reports VALUES(?,?,?,?)",
                       (report_id, digest, encoded, now))
        return {"report_id": report_id, "report_sha256": digest,
                "recorded_at": now, "idempotent_replay": False}

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
            raise ValueError("limit must be between 1 and 2000")
        with sqlite3.connect(self.path, timeout=10) as db:
            rows = db.execute(
                "SELECT report_id,report_sha256,report_json,recorded_at "
                "FROM nightly_executive_reports ORDER BY recorded_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for report_id, digest, encoded, recorded_at in rows:
            payload = json.loads(encoded)
            actual = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
            if actual != digest or report_id != "IMI-NIGHTLY-" + digest[:20].upper():
                raise RuntimeError("nightly executive report ledger integrity check failed")
            items.append({**payload, "report_id": report_id, "report_sha256": digest,
                          "recorded_at": recorded_at})
        return items
