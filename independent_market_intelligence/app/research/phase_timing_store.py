"""Immutable research-only persistence for forecast phase timing outcomes."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from app.research.phase_timing_ledger import validate_phase_levels, evaluate_phase_timing


class PhaseTimingStore:
    """Append-only SQLite store; forecast levels are frozen at issue time."""
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS phase_forecasts(
                forecast_id TEXT PRIMARY KEY, issued_at TEXT NOT NULL, record_json TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS phase_outcomes(
                outcome_id TEXT PRIMARY KEY, forecast_id TEXT UNIQUE NOT NULL,
                evaluated_through TEXT NOT NULL, record_json TEXT NOT NULL)""")

    def add_forecast(self, record: dict) -> dict:
        validate_phase_levels(record)
        if not str(record.get("forecast_id", "")).strip():
            raise ValueError("forecast_id cannot be blank")
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
        issued = validate_phase_levels(record)["issued_at"].isoformat()
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT record_json FROM phase_forecasts WHERE forecast_id=?",
                             (str(record["forecast_id"]),)).fetchone()
            if row:
                if row[0] != encoded:
                    raise ValueError("forecast_id already exists with different immutable content")
                return {"forecast_id": str(record["forecast_id"]), "inserted": False,
                        "duplicate_ignored": True, "immutable_match": True}
            db.execute("INSERT INTO phase_forecasts VALUES(?,?,?)",
                       (str(record["forecast_id"]), issued, encoded))
        return {"forecast_id": str(record["forecast_id"]), "inserted": True,
                "duplicate_ignored": False, "immutable_match": False}

    def evaluate(self, forecast_id: str, future_candles: list[dict]) -> dict:
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT record_json FROM phase_forecasts WHERE forecast_id=?",
                             (forecast_id,)).fetchone()
            prior = db.execute("SELECT record_json FROM phase_outcomes WHERE forecast_id=?",
                               (forecast_id,)).fetchone()
        if row is None:
            raise ValueError("unknown forecast_id")
        if prior:
            return {"forecast_id": forecast_id, "inserted": False,
                    "duplicate_ignored": True, "already_evaluated": True,
                    "outcome": json.loads(prior[0])}
        outcome = evaluate_phase_timing(json.loads(row[0]), future_candles)
        encoded = json.dumps(outcome, sort_keys=True, separators=(",", ":"), allow_nan=False)
        identity = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.path) as db:
            cur = db.execute("INSERT OR IGNORE INTO phase_outcomes VALUES(?,?,?,?)",
                             (identity, forecast_id, outcome["evaluated_through"], encoded))
        return {"forecast_id": forecast_id, "inserted": cur.rowcount == 1,
                "duplicate_ignored": cur.rowcount == 0, "outcome": outcome}

    def list_forecasts(self, limit: int = 1000) -> list[dict]:
        bounded = min(max(int(limit), 1), 10000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT record_json FROM phase_forecasts ORDER BY issued_at LIMIT ?",
                              (bounded,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def list_outcomes(self, limit: int = 1000) -> list[dict]:
        bounded = min(max(int(limit), 1), 10000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT record_json FROM phase_outcomes ORDER BY evaluated_through LIMIT ?",
                              (bounded,)).fetchall()
        return [json.loads(row[0]) for row in rows]
