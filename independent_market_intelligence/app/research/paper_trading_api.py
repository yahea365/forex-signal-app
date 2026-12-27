"""Authenticated, append-only paper trading replay API; never connects to a broker."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.research.paper_simulator import (
    ExecutionCosts, SimulationInputError, simulate_sequence,
)
from app.data.snapshot_registry import SnapshotRegistry
from app.research.chief_decision_registry import ChiefDecisionRegistry

router = APIRouter()
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_PATH = DATA_DIR / "paper_trading.sqlite3"


class PaperReplayInput(BaseModel):
    trades: list[dict[str, Any]] = Field(min_length=1, max_length=500)


class ChiefDecisionInput(BaseModel):
    signal_id: str = Field(min_length=1, max_length=160)
    decision: Literal["APPROVE", "REJECT", "REQUEST_EVIDENCE"]
    rationale: str = Field(min_length=1, max_length=4000)
    evidence_refs: list[str] = Field(min_length=1, max_length=20)


def _chief_registry() -> ChiefDecisionRegistry:
    return ChiefDecisionRegistry(str(DATA_DIR / "chief_decisions.sqlite3"))


def _registered_signal(signal_id: str) -> dict[str, Any] | None:
    # Read the research Director store first, then the separate BiQuote signal ledger.
    try:
        from app.main import STORE
        signal = STORE.get(signal_id)
        if signal is not None:
            return signal
    except Exception:
        pass
    try:
        from app.research.trading_signal_api import DB as ACTIVE_SIGNAL_DB
        if ACTIVE_SIGNAL_DB.exists():
            with sqlite3.connect(ACTIVE_SIGNAL_DB) as db:
                row = db.execute("SELECT payload FROM signals WHERE signal_id=?", (signal_id,)).fetchone()
            if row:
                payload = json.loads(row[0])
                return payload if isinstance(payload, dict) else None
    except (sqlite3.Error, OSError, ValueError, json.JSONDecodeError):
        return None
    return None


def _require_chief_approval(signal_id: str, signal: dict[str, Any]) -> dict[str, Any]:
    decision = _chief_registry().latest(signal_id)
    if decision is None or decision.get("decision") != "APPROVE":
        raise SimulationInputError("Chief approval is required before paper replay")
    if decision.get("origin_family") != str(signal.get("family", "")).upper():
        raise SimulationInputError("Chief approval origin family does not match the stored signal")
    return decision


def _aware_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise SimulationInputError(f"{label} must be timezone-aware ISO-8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SimulationInputError(f"{label} must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SimulationInputError(f"{label} must be timezone-aware ISO-8601")
    return parsed


def _authorize(authorization: str | None) -> None:
    token = os.getenv("IMI_API_TOKEN", "")
    environment = os.getenv("IMI_ENV", "production")
    if environment == "development" and not token:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Unauthorized")


def _registry_init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS paper_replays(
            run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
            trade_count INTEGER NOT NULL, starting_capital_usd REAL NOT NULL,
            ending_equity_usd REAL NOT NULL, checksum_sha256 TEXT NOT NULL,
            result_json TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_paper_replays_created ON paper_replays(created_at DESC)")
        db.execute("""CREATE TRIGGER IF NOT EXISTS paper_replays_no_update
            BEFORE UPDATE ON paper_replays
            BEGIN SELECT RAISE(ABORT, 'paper replay ledger is append-only'); END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS paper_replays_no_delete
            BEFORE DELETE ON paper_replays
            BEGIN SELECT RAISE(ABORT, 'paper replay ledger is append-only'); END""")


def _store(result: dict[str, Any]) -> dict[str, Any]:
    _registry_init()
    run_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    stored = {**result, "run_id": run_id, "created_at": created_at}
    serialized = json.dumps(stored, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    checksum = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    with sqlite3.connect(DB_PATH) as db:
        db.execute("INSERT INTO paper_replays VALUES(?,?,?,?,?,?,?)", (
            run_id, created_at, result["trades_received"], result["starting_capital_usd"],
            result["ending_equity_usd"], checksum, serialized,
        ))
    return stored


def _load(run_id: str) -> dict[str, Any] | None:
    _registry_init()
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute("SELECT checksum_sha256,result_json FROM paper_replays WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return None
    try:
        payload = json.loads(row[1])
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="Paper replay ledger integrity failure") from exc
    if hashlib.sha256(serialized.encode("utf-8")).hexdigest() != row[0]:
        raise HTTPException(status_code=500, detail="Paper replay ledger checksum mismatch")
    return payload


@router.post("/api/paper-trading/replays")
def create_paper_replay(body: PaperReplayInput, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    prepared = []
    try:
        for index, item in enumerate(body.trades):
            if not isinstance(item, dict):
                raise SimulationInputError(f"trade {index} must be an object")
            data = dict(item)
            if "candles" in data:
                raise SimulationInputError("caller-supplied candles are forbidden; reference a stored, provenance-checked snapshot_id")
            signal_id = data.pop("signal_id", None)
            if not isinstance(signal_id, str) or not signal_id.strip():
                raise SimulationInputError(f"trade {index} must reference a stored Chief-reviewed signal_id")
            signal = _registered_signal(signal_id)
            if signal is None:
                raise SimulationInputError(f"trade {index} references an unknown signal")
            if signal.get("status") not in {"ACTIVE", "ACTIVE_RULE_BASED_SIGNAL"} or signal.get("direction") not in {"BUY", "SELL"}:
                raise SimulationInputError(f"trade {index} signal is not a directional research candidate")
            _require_chief_approval(signal_id, signal)
            snapshot_id = data.pop("snapshot_id", None)
            if not isinstance(snapshot_id, str) or not snapshot_id.strip():
                raise SimulationInputError(f"trade {index} must reference a stored snapshot_id")
            if snapshot_id != signal.get("snapshot_id"):
                raise SimulationInputError(f"trade {index} snapshot_id does not match the Chief-reviewed signal")
            expected_entry = signal.get("entry", signal.get("reference_price"))
            expected_targets = signal.get("take_profits") or signal.get("targets") or []
            try:
                matches = (
                    str(data.get("symbol", "")).upper() == str(signal.get("symbol", "")).upper()
                    and data.get("direction") == signal.get("direction")
                    and abs(float(data.get("entry_price")) - float(expected_entry)) <= 1e-8
                    and abs(float(data.get("stop_loss")) - float(signal.get("stop_loss"))) <= 1e-8
                    and bool(expected_targets)
                    and abs(float(data.get("take_profit")) - float(expected_targets[0])) <= 1e-8
                    and data.get("issued_at") == signal.get("created_at")
                )
            except (TypeError, ValueError):
                matches = False
            if not matches:
                raise SimulationInputError(f"trade {index} prices, direction, symbol or issue time do not match the approved signal")
            snapshot = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3")).get(snapshot_id)
            if snapshot is None:
                raise SimulationInputError(f"trade {index} references an unknown market snapshot")
            if str(data.get("symbol", "")).upper() != snapshot["symbol"]:
                raise SimulationInputError(f"trade {index} symbol does not match the stored snapshot")
            approved_sources = {value.strip().casefold() for value in
                                os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if value.strip()}
            if snapshot["source"].casefold() not in approved_sources:
                raise SimulationInputError(f"trade {index} source is not on IMI_APPROVED_DATA_SOURCES allowlist")
            for provenance_key in ("source_license_ref", "provider_dataset_id"):
                if not snapshot.get(provenance_key):
                    raise SimulationInputError(f"stored snapshot is missing required {provenance_key}")
            data["source_snapshot_id"] = snapshot["snapshot_id"]
            data["source"] = snapshot["source"]
            data["source_license_ref"] = snapshot["source_license_ref"]
            data["provider_dataset_id"] = snapshot["provider_dataset_id"]
            data["candles"] = snapshot["candles"]
            raw_costs = data.pop("costs", None)
            if not isinstance(raw_costs, dict):
                raise SimulationInputError(f"trade {index} must provide explicit spread/slippage/commission/swap costs")
            data["costs"] = ExecutionCosts(**raw_costs)
            prepared.append(data)
        result = simulate_sequence(prepared)
        return _store(result)
    except (SimulationInputError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/api/paper-trading/replays")
def list_paper_replays(limit: int = Query(default=50, ge=1, le=200),
                       authorization: str | None = Header(default=None)):
    _authorize(authorization)
    _registry_init()
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute("""SELECT run_id,created_at,trade_count,starting_capital_usd,
            ending_equity_usd,checksum_sha256 FROM paper_replays
            ORDER BY created_at DESC LIMIT ?""", (limit,)).fetchall()
    return {"items": [
        {"run_id": r[0], "created_at": r[1], "trade_count": r[2],
         "starting_capital_usd": r[3], "ending_equity_usd": r[4], "checksum_sha256": r[5]}
        for r in rows
    ]}


@router.get("/api/paper-trading/replays/{run_id}")
def get_paper_replay(run_id: str, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    result = _load(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Paper replay not found")
    return result


class SignalPortfolioReplayInput(BaseModel):
    # Each item links an existing research signal to a later immutable outcome snapshot.
    trades: list[dict[str, Any]] = Field(min_length=1, max_length=200)


def _stored_signal(signal_id: str) -> dict[str, Any] | None:
    return _registered_signal(signal_id)


@router.post("/api/chief/signal-decisions")
def record_chief_signal_decision(body: ChiefDecisionInput,
                                 authorization: str | None = Header(default=None)):
    _authorize(authorization)
    signal = _registered_signal(body.signal_id)
    if signal is None:
        raise HTTPException(status_code=404, detail="Signal not found")
    family = str(signal.get("family", "")).upper()
    if family not in {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}:
        raise HTTPException(status_code=422, detail="Only one of the four research families can be reviewed; AI cannot originate signals")
    if signal.get("status") not in {"ACTIVE", "ACTIVE_RULE_BASED_SIGNAL"} or signal.get("direction") not in {"BUY", "SELL"}:
        raise HTTPException(status_code=409, detail="Signal is not an eligible directional research candidate")
    snapshot_id = signal.get("snapshot_id")
    snapshot = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3")).get(snapshot_id) if snapshot_id else None
    if snapshot is None or snapshot.get("symbol") != str(signal.get("symbol", "")).upper():
        raise HTTPException(status_code=409, detail="Verified source snapshot is missing or does not match the signal")
    required_refs = {
        str(snapshot_id), str(snapshot.get("checksum_sha256") or ""),
        str(snapshot.get("source_license_ref") or ""),
        str(snapshot.get("provider_dataset_id") or ""),
    }
    if "" in required_refs or not required_refs.issubset(set(body.evidence_refs)):
        raise HTTPException(status_code=422, detail="Decision evidence must include snapshot ID, checksum, licence and dataset references")
    try:
        return _chief_registry().append(
            signal_id=body.signal_id, origin_family=family, decision=body.decision,
            rationale=body.rationale, evidence_refs=body.evidence_refs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/api/chief/signal-decisions")
def list_chief_signal_decisions(signal_id: str | None = Query(default=None, max_length=160),
                                limit: int = Query(default=100, ge=1, le=2000),
                                authorization: str | None = Header(default=None)):
    _authorize(authorization)
    items = _chief_registry().list(limit)
    if signal_id:
        items = [item for item in items if item["signal_id"] == signal_id]
    return {"items": items, "authority": "CHIEF_DECISION_ENGINEER",
            "signal_emission": "DISABLED", "broker_execution": "DISABLED"}


def _prepare_signal_replay(item: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise SimulationInputError(f"trade {index} must be an object")
    signal_id = item.get("signal_id")
    outcome_snapshot_id = item.get("outcome_snapshot_id")
    if not isinstance(signal_id, str) or not signal_id.strip():
        raise SimulationInputError(f"trade {index} requires signal_id")
    if not isinstance(outcome_snapshot_id, str) or not outcome_snapshot_id.strip():
        raise SimulationInputError(f"trade {index} requires outcome_snapshot_id")
    signal = _stored_signal(signal_id)
    if signal is None:
        raise SimulationInputError(f"trade {index} references an unknown signal")
    if signal.get("direction") not in {"BUY", "SELL"} or signal.get("status") not in {"ACTIVE", "ACTIVE_RULE_BASED_SIGNAL"}:
        raise SimulationInputError(f"trade {index} is not an active directional signal")
    if signal.get("data_status") not in {"VALID", None} or not signal.get("snapshot_id"):
        raise SimulationInputError(f"trade {index} does not have verified signal data provenance")
    _require_chief_approval(signal_id, signal)
    initial_snapshot = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3")).get(signal["snapshot_id"])
    outcome_snapshot = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3")).get(outcome_snapshot_id)
    if initial_snapshot is None or outcome_snapshot is None:
        raise SimulationInputError(f"trade {index} references a missing immutable snapshot")
    for snapshot, label in ((initial_snapshot, "signal"), (outcome_snapshot, "outcome")):
        for key in ("source", "source_license_ref", "provider_dataset_id"):
            if not snapshot.get(key):
                raise SimulationInputError(f"trade {index} {label} snapshot lacks {key}")
    identity = ("symbol", "timeframe", "source", "source_license_ref", "provider_dataset_id")
    if any(initial_snapshot.get(key) != outcome_snapshot.get(key) for key in identity):
        raise SimulationInputError(f"trade {index} signal and outcome snapshots have different data identity/provenance")
    approved_sources = {value.strip().casefold() for value in
                        os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if value.strip()}
    if outcome_snapshot["source"].casefold() not in approved_sources:
        raise SimulationInputError(f"trade {index} source is not on IMI_APPROVED_DATA_SOURCES allowlist")
    if signal.get("source") and signal["source"] != initial_snapshot["source"]:
        raise SimulationInputError(f"trade {index} signal source does not match its stored snapshot")
    if str(signal.get("symbol", "")).upper() != outcome_snapshot["symbol"]:
        raise SimulationInputError(f"trade {index} signal symbol differs from outcome snapshot")
    issued = _aware_timestamp(signal["created_at"], "signal created_at")
    initial_observed = _aware_timestamp(initial_snapshot["source_timestamp"], "signal snapshot source_timestamp")
    observed = _aware_timestamp(outcome_snapshot["source_timestamp"], "outcome source_timestamp")
    if initial_observed > issued:
        raise SimulationInputError(f"trade {index} signal snapshot contains data newer than signal creation")
    if observed <= issued:
        raise SimulationInputError(f"trade {index} outcome snapshot is not later than signal creation")
    entry = signal.get("reference_price")
    if entry is None and signal.get("entry_low") is not None and signal.get("entry_high") is not None:
        entry = (float(signal["entry_low"]) + float(signal["entry_high"])) / 2.0
    if entry is None:
        raise SimulationInputError(f"trade {index} signal has no executable entry reference")
    targets = signal.get("targets") or []
    if not targets:
        raise SimulationInputError(f"trade {index} signal has no take-profit target")
    raw_costs = item.get("costs")
    if not isinstance(raw_costs, dict):
        raise SimulationInputError(f"trade {index} requires explicit spread/slippage/commission/swap costs")
    return {
        "trade_id": f"{signal_id}:{outcome_snapshot_id}",
        "symbol": signal["symbol"],
        "source_snapshot_id": outcome_snapshot["snapshot_id"],
        "source": outcome_snapshot["source"],
        "source_license_ref": outcome_snapshot["source_license_ref"],
        "provider_dataset_id": outcome_snapshot["provider_dataset_id"],
        "direction": signal["direction"],
        "entry_price": entry,
        "stop_loss": signal.get("stop_loss"),
        "take_profit": targets[0],
        "issued_at": signal["created_at"],
        "candles": outcome_snapshot["candles"],
        "quote_to_usd_rate_at_exit": item.get("quote_to_usd_rate_at_exit"),
        "costs": ExecutionCosts(**raw_costs),
    }


@router.post("/api/paper-trading/portfolio/replay-signals")
def replay_registered_signals(body: SignalPortfolioReplayInput,
                              authorization: str | None = Header(default=None)):
    """Sequentially replay recorded signals against later snapshots; no broker or order execution."""
    _authorize(authorization)
    try:
        prepared = [_prepare_signal_replay(item, index) for index, item in enumerate(body.trades)]
        issued_times = [_aware_timestamp(item["issued_at"], "issued_at") for item in prepared]
        if issued_times != sorted(issued_times) or len(set(issued_times)) != len(issued_times):
            raise SimulationInputError("portfolio signals must be unique and ordered by issued_at")
        # A previous replay of the exact signal/snapshot pair is rejected to keep the ledger auditable.
        _registry_init()
        with sqlite3.connect(DB_PATH) as db:
            prior = [json.loads(row[0]) for row in db.execute("SELECT result_json FROM paper_replays")]
        seen = {
            (trade.get("trade_id"), trade.get("source_snapshot_id"))
            for replay in prior for trade in replay.get("results", [])
        }
        duplicates = [item["trade_id"] for item in prepared
                      if (item["trade_id"], item["source_snapshot_id"]) in seen]
        if duplicates:
            raise SimulationInputError("signal/outcome snapshot pair already replayed: " + ", ".join(duplicates))
        result = simulate_sequence(prepared, starting_equity_usd=100.0)
        # This version models one position at a time; do not silently advance the
        # equity curve beyond an unresolved position or overlapping signal.
        if result["open_unresolved_trades"]:
            raise SimulationInputError("portfolio replay contains unresolved positions; supply later outcome snapshots before continuing the equity curve")
        exit_times = [_aware_timestamp(item["exit_time"], "exit_time") for item in result["results"]]
        if any(exit_times[i] >= issued_times[i + 1] for i in range(len(exit_times) - 1)):
            raise SimulationInputError("overlapping trades are not supported by this sequential simulator")
        result["portfolio_model"] = "SEQUENTIAL_FIXED_0_01_LOT"
        result["signal_ids"] = [item["trade_id"].split(":", 1)[0] for item in prepared]
        result["limitations"].append("Every signal is replayed once, in chronological order, against a later snapshot with identical source/dataset/license identity.")
        return _store(result)
    except (SimulationInputError, TypeError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
