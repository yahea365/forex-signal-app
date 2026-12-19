from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


class PowerRegistry:
    """Append-only pre-registration and assessment ledger."""

    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS power_preregistrations (
                analysis_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                assumptions_json TEXT NOT NULL,
                plan_json TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS power_assessments (
                assessment_id TEXT PRIMARY KEY,
                analysis_id TEXT NOT NULL,
                assessed_at TEXT NOT NULL,
                assessment_json TEXT NOT NULL,
                FOREIGN KEY(analysis_id) REFERENCES power_preregistrations(analysis_id)
            )""")

    def preregister(self, assumptions: dict, plan: dict) -> dict:
        item = {
            "analysis_id": str(uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "assumptions": assumptions,
            "initial_plan": plan,
            "status": "PREREGISTERED_BEFORE_FINAL_OOS_ASSESSMENT",
        }
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO power_preregistrations VALUES (?, ?, ?, ?)",
                (item["analysis_id"], item["created_at"],
                 json.dumps(assumptions, sort_keys=True),
                 json.dumps(plan, sort_keys=True)),
            )
        return item

    def get(self, analysis_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT created_at, assumptions_json, plan_json FROM power_preregistrations WHERE analysis_id=?",
                (analysis_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "analysis_id": analysis_id,
            "created_at": row[0],
            "assumptions": json.loads(row[1]),
            "initial_plan": json.loads(row[2]),
            "status": "PREREGISTERED_BEFORE_FINAL_OOS_ASSESSMENT",
        }

    def record_assessment(self, analysis_id: str, assessment: dict) -> dict:
        if self.get(analysis_id) is None:
            raise ValueError("unknown power preregistration")
        item = {
            "assessment_id": str(uuid4()),
            "analysis_id": analysis_id,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
            "assessment": assessment,
        }
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO power_assessments VALUES (?, ?, ?, ?)",
                (item["assessment_id"], analysis_id, item["assessed_at"],
                 json.dumps(assessment, sort_keys=True)),
            )
        return item

    def list(self, limit: int = 100) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT analysis_id, created_at, assumptions_json, plan_json "
                "FROM power_preregistrations ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{
            "analysis_id": row[0], "created_at": row[1],
            "assumptions": json.loads(row[2]), "initial_plan": json.loads(row[3]),
            "status": "PREREGISTERED_BEFORE_FINAL_OOS_ASSESSMENT",
        } for row in rows]
