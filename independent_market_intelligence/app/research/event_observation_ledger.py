"""Append-only, point-in-time ledger for economic-calendar observations.

Every provider fetch is an observation, not proof of publication. Revisions are
preserved; queries only return observations that were knowable by the requested
as-of time. No inference from scheduled time or actual-value presence is made.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.research.publication_evidence import publication_attestation_error


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be timezone-aware ISO-8601")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware ISO-8601")
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=str)


class EventObservationLedger:
    """SQLite append-only event observation store with immutable revisions."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS event_observations (
                    observation_id TEXT PRIMARY KEY,
                    event_key TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    scheduled_at TEXT,
                    actual_published_at TEXT,
                    payload_json TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    inserted_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE INDEX IF NOT EXISTS idx_event_observations_asof
                          ON event_observations(provider_id, observed_at, event_key)""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_event_observations_event
                          ON event_observations(event_key, observed_at)""")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def _connection(self):
        db = self._connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _event_key(provider: str, row: dict) -> str:
        # Event identity must remain stable across provider revisions.
        revision = str(row.get("event_id") or row.get("evidence_id") or "").strip()
        if not revision:
            identity = {
                "event_name": row.get("event_name"),
                "currency": row.get("currency"),
                "country": row.get("country"),
                "scheduled_at": row.get("scheduled_at"),
            }
            revision = hashlib.sha256(_canonical(identity).encode()).hexdigest()
        raw = f"{provider.upper()}|{revision}"
        return hashlib.sha256(raw.encode()).hexdigest()

    def record_batch(self, provider_id: str, records: list[dict],
                     observed_at: str) -> dict:
        provider = str(provider_id or "").strip().upper()
        if not provider:
            raise ValueError("provider_id is required")
        observed = _timestamp(observed_at, "observed_at")
        if not isinstance(records, list):
            raise ValueError("records must be a list")
        inserted = duplicate = 0
        with self._connection() as db:
            for index, row in enumerate(records):
                if not isinstance(row, dict):
                    raise ValueError(f"records[{index}] must be an object")
                row_provider = str(row.get("provider_id") or row.get("source") or provider).strip().upper()
                if row_provider != provider:
                    raise ValueError(f"records[{index}] provider does not match batch provider")
                scheduled = row.get("scheduled_at")
                if scheduled:
                    scheduled = _iso(_timestamp(str(scheduled), f"records[{index}].scheduled_at"))
                published = row.get("actual_published_at")
                if published:
                    published = _iso(_timestamp(str(published), f"records[{index}].actual_published_at"))
                    if published > _iso(observed):
                        raise ValueError(f"records[{index}].actual_published_at is after observation time")
                    candidate = dict(row)
                    candidate["provider_id"] = provider
                    candidate["actual_published_at"] = published
                    provenance_error = publication_attestation_error(candidate, _iso(observed))
                    if provenance_error:
                        raise ValueError(f"records[{index}] publication evidence rejected: {provenance_error}")
                payload = dict(row)
                payload["provider_id"] = provider
                payload["observed_at"] = _iso(observed)
                payload["scheduled_at"] = scheduled
                payload["actual_published_at"] = published
                payload["timestamp_semantics"] = (
                    "ACTUAL_PUBLICATION_TIME_EXPLICITLY_SUPPLIED"
                    if published else "SCHEDULED_TIME_ONLY"
                )
                encoded = _canonical(payload)
                digest = hashlib.sha256(encoded.encode()).hexdigest()
                event_key = self._event_key(provider, payload)
                observation_id = hashlib.sha256(
                    f"{event_key}|{_iso(observed)}|{digest}".encode()
                ).hexdigest()
                cursor = db.execute("""
                    INSERT OR IGNORE INTO event_observations
                    (observation_id,event_key,provider_id,revision_id,observed_at,
                     scheduled_at,actual_published_at,payload_json,payload_hash,inserted_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                """, (
                    observation_id, event_key, provider,
                    str(payload.get("revision_id") or payload.get("evidence_id") or ""),
                    _iso(observed), scheduled, published, encoded, digest, _iso(datetime.now(timezone.utc)),
                ))
                if cursor.rowcount:
                    inserted += 1
                else:
                    duplicate += 1
        return {
            "inserted": inserted, "duplicates": duplicate,
            "provider_id": provider, "observed_at": _iso(observed),
            "append_only": True, "publication_time_inferred": False,
        }

    def list_as_of(self, as_of: str, provider_id: str | None = None,
                   event_key: str | None = None) -> list[dict]:
        cutoff = _iso(_timestamp(as_of, "as_of"))
        clauses = ["observed_at <= ?"]
        params: list[Any] = [cutoff]
        if provider_id:
            clauses.append("provider_id = ?")
            params.append(provider_id.strip().upper())
        if event_key:
            clauses.append("event_key = ?")
            params.append(event_key)
        query = ("SELECT * FROM event_observations WHERE " + " AND ".join(clauses)
                 + " ORDER BY observed_at ASC, event_key ASC, observation_id ASC")
        with self._connection() as db:
            rows = db.execute(query, params).fetchall()
        # For each event, expose the latest observation available at the cutoff.
        latest: dict[str, sqlite3.Row] = {}
        for row in rows:
            latest[row["event_key"]] = row
        result = []
        for key, row in sorted(latest.items()):
            payload = json.loads(row["payload_json"])
            payload.update({
                "event_key": key,
                "observation_id": row["observation_id"],
                "observed_at": row["observed_at"],
                "payload_hash": row["payload_hash"],
                "ledger_semantics": "LATEST_KNOWN_OBSERVATION_AT_AS_OF",
            })
            result.append(payload)
        return result

    def audit(self) -> dict:
        with self._connection() as db:
            count = db.execute("SELECT COUNT(*) FROM event_observations").fetchone()[0]
            providers = db.execute(
                "SELECT provider_id, COUNT(*) AS n FROM event_observations GROUP BY provider_id ORDER BY provider_id"
            ).fetchall()
            missing_publication = db.execute(
                "SELECT COUNT(*) FROM event_observations WHERE actual_published_at IS NULL"
            ).fetchone()[0]
        return {
            "observation_count": count,
            "provider_counts": {row["provider_id"]: row["n"] for row in providers},
            "without_verified_publication_time": missing_publication,
            "append_only": True,
            "revision_history_preserved": True,
            "operational_promotion": "DISABLED",
        }
