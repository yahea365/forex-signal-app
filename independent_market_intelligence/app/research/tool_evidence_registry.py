"""Append-only registry for segmented research-tool performance attestations.

Stores summaries and fingerprints only; it is not a trusted source of raw
market evidence and cannot approve live execution.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


class ToolEvidenceRegistry:
    def __init__(self, path: str):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS tool_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    recorded_at TEXT NOT NULL,
                    family TEXT NOT NULL,
                    session TEXT NOT NULL,
                    regime TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    evidence_fingerprint TEXT NOT NULL,
                    evidence_json TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_tool_evidence_segment
                ON tool_evidence(family, session, regime, recorded_at)
            """)

    @staticmethod
    def _validate(record: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(record, dict):
            raise ValueError("tool evidence must be an object")
        required = ("family", "session", "regime", "tool", "effective_oos_n",
                    "independent_date_clusters", "net_expectancy_lcb_bps")
        if any(key not in record for key in required):
            raise ValueError("missing required segmented tool evidence fields")
        clean = dict(record)
        clean.setdefault("event_context", "UNKNOWN")
        clean.setdefault("event_type", "UNKNOWN")
        if not isinstance(clean["event_context"], str):
            raise ValueError("event_context is invalid")
        clean["event_context"] = clean["event_context"].upper()
        if not isinstance(clean["event_type"], str) or not clean["event_type"].strip() or len(clean["event_type"]) > 64:
            raise ValueError("event_type is invalid")
        clean["event_type"] = clean["event_type"].strip().upper()
        if clean["event_context"] not in {"PRE_RELEASE", "RELEASE", "POST_RELEASE", "NO_EVENT", "UNKNOWN"}:
            raise ValueError("event_context is invalid")
        for key in ("family", "session", "regime", "tool"):
            if not isinstance(clean[key], str) or not clean[key].strip():
                raise ValueError(f"{key} must be a non-empty string")
            clean[key] = clean[key].strip().upper() if key != "tool" else clean[key].strip()
        for key in ("effective_oos_n", "independent_date_clusters"):
            value = clean[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{key} must be a non-negative integer")
        try:
            lcb = float(clean["net_expectancy_lcb_bps"])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("net_expectancy_lcb_bps must be numeric") from exc
        if not __import__("math").isfinite(lcb):
            raise ValueError("net_expectancy_lcb_bps must be finite")
        clean["net_expectancy_lcb_bps"] = lcb
        # Reject bulky/raw samples: registry is for evidence metadata and summary only.
        forbidden = {"returns", "trades", "candles", "prices", "aligned_samples", "raw_data"}
        if forbidden.intersection(clean):
            raise ValueError("raw market samples/trades must not be persisted in tool evidence")
        return clean

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        clean = self._validate(record)
        fingerprint = hashlib.sha256(
            json.dumps(clean, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()
        evidence_id = str(uuid4())
        recorded_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO tool_evidence VALUES(?,?,?,?,?,?,?,?)",
                (evidence_id, recorded_at, clean["family"], clean["session"],
                 clean["regime"], clean["tool"], fingerprint,
                 json.dumps(clean, sort_keys=True, separators=(",", ":"), allow_nan=False)),
            )
        return {"evidence_id": evidence_id, "recorded_at": recorded_at,
                "evidence_fingerprint": fingerprint, "evidence": clean,
                "source_trust": "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED",
                "promotion": "FORBIDDEN"}

    def list(self, family: str | None = None, session: str | None = None,
             regime: str | None = None, limit: int = 100,
             event_context: str | None = None,
             event_type: str | None = None) -> list[dict[str, Any]]:
        clauses, params = [], []
        for field, value in (("family", family), ("session", session), ("regime", regime)):
            if value:
                clauses.append(f"{field}=?")
                params.append(value.upper())
        if event_context:
            expected = event_context.upper()
            if expected not in {"PRE_RELEASE", "RELEASE", "POST_RELEASE", "NO_EVENT", "UNKNOWN"}:
                raise ValueError("event_context is invalid")
            clauses.append("COALESCE(json_extract(evidence_json, '$.event_context'), 'UNKNOWN')=?")
            params.append(expected)
        if event_type:
            expected_type = event_type.strip().upper()
            if not expected_type or len(expected_type) > 64:
                raise ValueError("event_type is invalid")
            clauses.append("COALESCE(json_extract(evidence_json, '$.event_type'), 'UNKNOWN')=?")
            params.append(expected_type)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        limit = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT evidence_id,recorded_at,evidence_fingerprint,evidence_json "
                "FROM tool_evidence" + where + " ORDER BY recorded_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [{"evidence_id": row[0], "recorded_at": row[1],
                 "evidence_fingerprint": row[2], "evidence": json.loads(row[3]),
                 "source_trust": "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED",
                 "promotion": "FORBIDDEN"} for row in rows]
