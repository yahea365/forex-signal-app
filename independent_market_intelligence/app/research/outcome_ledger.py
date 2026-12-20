from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class OutcomeLedgerConflict(ValueError):
    """Raised when an immutable candidate or outcome already exists."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False)


def _aware_epoch(value: Any, field: str) -> float:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 string") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware and include a timezone")
    return parsed.timestamp()


def _epoch(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} is invalid")
    if isinstance(value, (int, float)):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError(f"{field} must be finite")
        return result
    return _aware_epoch(value, field)


def _event_hash(seq: int, event_id: str, event_type: str, candidate_id: str,
                created_at: str, payload_json: str, previous_hash: str) -> str:
    body = {
        "seq": seq, "event_id": event_id, "event_type": event_type,
        "candidate_id": candidate_id, "created_at": created_at,
        "payload_json": payload_json, "previous_hash": previous_hash,
    }
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


class OutcomeLedger:
    """Append-only, hash-chained ledger for preregistered candidates and realized outcomes."""

    GENESIS_HASH = "0" * 64

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS outcome_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL CHECK(event_type IN ('CANDIDATE_REGISTERED','OUTCOME_RESOLVED')),
                    candidate_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_outcome_candidate ON outcome_events(candidate_id, seq)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_outcome_type ON outcome_events(event_type, seq)")
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS outcome_events_no_update
                BEFORE UPDATE ON outcome_events BEGIN
                    SELECT RAISE(ABORT, 'outcome ledger is append-only');
                END
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS outcome_events_no_delete
                BEFORE DELETE ON outcome_events BEGIN
                    SELECT RAISE(ABORT, 'outcome ledger is append-only');
                END
            """)

    @staticmethod
    def _verify_rows(rows: list[tuple]) -> dict[str, Any]:
        previous_hash = OutcomeLedger.GENESIS_HASH
        checked = 0
        for expected_seq, row in enumerate(rows, start=1):
            seq,event_id,event_type,candidate_id,created_at,payload_json,stored_previous,stored_hash = row
            if seq != expected_seq or stored_previous != previous_hash:
                return {"valid": False, "checked": checked, "broken_at_seq": seq,
                        "reason": "sequence_or_previous_hash_mismatch"}
            try:
                payload = json.loads(payload_json)
                if not isinstance(payload, dict):
                    raise ValueError("event payload must be an object")
                if _canonical(payload) != payload_json or payload.get("candidate_id") != candidate_id:
                    raise ValueError("payload canonicalization or identity mismatch")
                expected_hash = _event_hash(seq,event_id,event_type,candidate_id,
                                            created_at,payload_json,stored_previous)
            except (TypeError, ValueError, json.JSONDecodeError):
                return {"valid": False, "checked": checked, "broken_at_seq": seq,
                        "reason": "invalid_payload"}
            if expected_hash != stored_hash:
                return {"valid": False, "checked": checked, "broken_at_seq": seq,
                        "reason": "entry_hash_mismatch"}
            previous_hash = stored_hash
            checked += 1
        return {"valid": True, "checked": checked, "head_hash": previous_hash}

    def append(self, event_type: str, candidate_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if event_type not in {"CANDIDATE_REGISTERED", "OUTCOME_RESOLVED"}:
            raise ValueError("unsupported outcome ledger event type")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("candidate_id is required")
        if not isinstance(payload, dict) or payload.get("candidate_id") != candidate_id:
            raise ValueError("event payload candidate_id mismatch")
        payload_json = _canonical(payload)
        event_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            prior_rows = db.execute(
                "SELECT seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash "
                "FROM outcome_events ORDER BY seq"
            ).fetchall()
            integrity = self._verify_rows(prior_rows)
            if not integrity["valid"]:
                db.rollback()
                raise RuntimeError("outcome ledger integrity verification failed")
            existing = db.execute(
                "SELECT seq,event_id,event_type,created_at,payload_json,entry_hash "
                "FROM outcome_events WHERE candidate_id=? AND event_type=? ORDER BY seq DESC LIMIT 1",
                (candidate_id, event_type),
            ).fetchone()
            if existing:
                prior = json.loads(existing[4])
                if prior == payload:
                    db.rollback()
                    return {
                        "seq": existing[0], "event_id": existing[1], "event_type": event_type,
                        "candidate_id": candidate_id, "created_at": existing[3],
                        "payload": prior, "entry_hash": existing[5], "status": "ALREADY_RECORDED",
                    }
                db.rollback()
                raise OutcomeLedgerConflict(
                    f"{event_type} already exists for candidate_id with different content"
                )
            last = db.execute(
                "SELECT seq,entry_hash FROM outcome_events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            previous_hash = last[1] if last else self.GENESIS_HASH
            seq = (last[0] + 1) if last else 1
            entry_hash = _event_hash(seq, event_id, event_type, candidate_id,
                                     created_at, payload_json, previous_hash)
            db.execute(
                "INSERT INTO outcome_events "
                "(seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash),
            )
            db.commit()
        return {
            "seq": seq, "event_id": event_id, "event_type": event_type,
            "candidate_id": candidate_id, "created_at": created_at,
            "payload": payload, "previous_hash": previous_hash,
            "entry_hash": entry_hash, "status": "RECORDED",
        }

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT seq,event_id,created_at,payload_json,entry_hash FROM outcome_events "
                "WHERE candidate_id=? AND event_type='CANDIDATE_REGISTERED' ORDER BY seq LIMIT 1",
                (candidate_id,),
            ).fetchone()
        if not row:
            return None
        return {"seq": row[0], "event_id": row[1], "created_at": row[2],
                "payload": json.loads(row[3]), "entry_hash": row[4]}

    def get_outcome(self, candidate_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT seq,event_id,created_at,payload_json,entry_hash FROM outcome_events "
                "WHERE candidate_id=? AND event_type='OUTCOME_RESOLVED' ORDER BY seq LIMIT 1",
                (candidate_id,),
            ).fetchone()
        if not row:
            return None
        return {"seq": row[0], "event_id": row[1], "created_at": row[2],
                "payload": json.loads(row[3]), "entry_hash": row[4]}

    def list(self, limit: int = 100, event_type: str | None = None) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if event_type is not None and event_type not in {"CANDIDATE_REGISTERED", "OUTCOME_RESOLVED"}:
            raise ValueError("unsupported event_type")
        with sqlite3.connect(self.path) as db:
            if event_type:
                rows = db.execute(
                    "SELECT seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash "
                    "FROM outcome_events WHERE event_type=? ORDER BY seq DESC LIMIT ?",
                    (event_type, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash "
                    "FROM outcome_events ORDER BY seq DESC LIMIT ?", (limit,)
                ).fetchall()
        return [{
            "seq": r[0], "event_id": r[1], "event_type": r[2], "candidate_id": r[3],
            "created_at": r[4], "payload": json.loads(r[5]), "previous_hash": r[6],
            "entry_hash": r[7],
        } for r in rows]

    def all_events(self, event_type: str | None = None) -> list[dict[str, Any]]:
        """Return the complete event history in append order for internal evaluation."""
        if event_type is not None and event_type not in {"CANDIDATE_REGISTERED", "OUTCOME_RESOLVED"}:
            raise ValueError("unsupported event_type")
        with sqlite3.connect(self.path) as db:
            if event_type:
                rows = db.execute(
                    "SELECT seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash "
                    "FROM outcome_events WHERE event_type=? ORDER BY seq ASC", (event_type,)
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash "
                    "FROM outcome_events ORDER BY seq ASC"
                ).fetchall()
        return [{
            "seq": r[0], "event_id": r[1], "event_type": r[2], "candidate_id": r[3],
            "created_at": r[4], "payload": json.loads(r[5]), "previous_hash": r[6],
            "entry_hash": r[7],
        } for r in rows]

    def candidate_outcome_events(self) -> list[dict[str, Any]]:
        """Fetch only correctly ordered candidate/outcome pairs using the candidate index."""
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT c.seq,c.event_id,c.event_type,c.candidate_id,c.created_at,c.payload_json,"
                "c.previous_hash,c.entry_hash,o.seq,o.event_id,o.event_type,o.candidate_id,"
                "o.created_at,o.payload_json,o.previous_hash,o.entry_hash "
                "FROM outcome_events AS c "
                "JOIN outcome_events AS o ON o.candidate_id=c.candidate_id "
                "WHERE c.event_type='CANDIDATE_REGISTERED' "
                "AND o.event_type='OUTCOME_RESOLVED' AND c.seq < o.seq "
                "ORDER BY c.seq ASC,o.seq ASC"
            ).fetchall()
        events = []
        for row in rows:
            for offset in (0, 8):
                events.append({
                    "seq": row[offset], "event_id": row[offset + 1],
                    "event_type": row[offset + 2], "candidate_id": row[offset + 3],
                    "created_at": row[offset + 4], "payload": json.loads(row[offset + 5]),
                    "previous_hash": row[offset + 6], "entry_hash": row[offset + 7],
                })
        return events

    def verify(self) -> dict[str, Any]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT seq,event_id,event_type,candidate_id,created_at,payload_json,previous_hash,entry_hash "
                "FROM outcome_events ORDER BY seq"
            ).fetchall()
        return self._verify_rows(rows)


def resolve_fixed_horizon_outcome(candidate: dict[str, Any],
                                  outcome_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Resolve a preregistered directional candidate from later immutable OHLC data."""
    if not isinstance(candidate, dict) or not isinstance(outcome_snapshot, dict):
        raise ValueError("candidate and outcome snapshot must be objects")
    if candidate.get("symbol") != outcome_snapshot.get("symbol") or        candidate.get("timeframe") != outcome_snapshot.get("timeframe"):
        raise ValueError("outcome snapshot symbol/timeframe does not match candidate")
    decision_epoch = _aware_epoch(candidate.get("decision_time"), "decision_time")
    source_epoch = _aware_epoch(outcome_snapshot.get("source_timestamp"), "outcome source_timestamp")
    candles = outcome_snapshot.get("candles")
    if not isinstance(candles, list) or not candles:
        raise ValueError("outcome snapshot must contain candles")
    indexed = []
    previous = None
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError("outcome candle must be an object")
        timestamp = _epoch(candle.get("timestamp"), f"outcome candle {index} timestamp")
        if previous is not None and timestamp <= previous:
            raise ValueError("outcome candle timestamps must be strictly increasing")
        previous = timestamp
        indexed.append((timestamp, candle))
    entry_index = next((i for i,(ts,_) in enumerate(indexed) if ts > decision_epoch), None)
    if entry_index is None:
        raise ValueError("outcome snapshot contains no market observation after decision_time")
    horizon = candidate.get("horizon_bars")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 100000:
        raise ValueError("candidate horizon_bars is invalid")
    exit_index = entry_index + horizon - 1
    if exit_index >= len(indexed):
        raise ValueError("outcome horizon has not elapsed; candidate remains pending")
    entry_time, entry_candle = indexed[entry_index]
    exit_time, exit_candle = indexed[exit_index]
    if source_epoch < exit_time:
        raise ValueError("outcome source_timestamp precedes the final evaluation candle")
    entry_price = entry_candle.get("open")
    exit_price = exit_candle.get("close")
    for value, name in ((entry_price, "entry open"), (exit_price, "exit close")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math_is_finite_positive(value):
            raise ValueError(f"outcome {name} must be a finite positive number")
    direction = (candidate.get("prediction") or {}).get("direction")
    if direction not in {"BUY", "SELL", "ABSTAIN"}:
        raise ValueError("candidate prediction direction is invalid")
    market_return_bps = (float(exit_price) / float(entry_price) - 1.0) * 10000.0
    costs = candidate.get("cost_model_bps")
    required_costs = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")
    if not isinstance(costs, dict) or any(
        key not in costs or isinstance(costs[key], bool) or
        not isinstance(costs[key], (int, float)) or not math_is_finite_nonnegative(costs[key])
        for key in required_costs
    ):
        raise ValueError("candidate must contain a complete non-negative cost model")
    total_cost_bps = sum(float(costs[key]) for key in required_costs)
    if direction == "ABSTAIN":
        gross_return_bps = None
        net_return_bps = None
        direction_correct = None
        status = "ABSTENTION_OUTCOME_RECORDED"
    else:
        gross_return_bps = market_return_bps * (1.0 if direction == "BUY" else -1.0)
        net_return_bps = gross_return_bps - total_cost_bps
        direction_correct = (market_return_bps > 0) if direction == "BUY" else (market_return_bps < 0)
        status = "RESOLVED"
    return {
        "candidate_id": candidate["candidate_id"],
        "outcome_snapshot_id": outcome_snapshot.get("snapshot_id"),
        "outcome_snapshot_sha256": outcome_snapshot.get("checksum_sha256"),
        "entry_timestamp": datetime.fromtimestamp(entry_time, timezone.utc).isoformat(),
        "exit_timestamp": datetime.fromtimestamp(exit_time, timezone.utc).isoformat(),
        "entry_price": float(entry_price),
        "exit_price": float(exit_price),
        "horizon_bars": horizon,
        "prediction_direction": direction,
        "market_return_bps": market_return_bps,
        "gross_return_bps": gross_return_bps,
        "cost_model_bps": {key: float(costs[key]) for key in required_costs},
        "total_cost_bps": total_cost_bps,
        "net_return_bps": net_return_bps,
        "direction_correct": direction_correct,
        "status": status,
        "resolution_method": "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE",
        "performance_claim": "NOT_A_SCIENTIFIC_APPROVAL_OR_PROFITABILITY_CLAIM",
    }


def math_is_finite_positive(value: float) -> bool:
    import math
    return math.isfinite(float(value)) and float(value) > 0


def math_is_finite_nonnegative(value: float) -> bool:
    import math
    return math.isfinite(float(value)) and float(value) >= 0
