"""Persistent event-sourced paper portfolio. Research only; never routes broker orders."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.data.snapshot_registry import SnapshotRegistry
from app.data.biquote_live import fetch_biquote_live_quotes, BiQuoteUnavailable
from app.data.biquote_context import fetch_biquote_economic_calendar
from app.research.trading_signal_api import _economic_calendar_context
from app.research.paper_simulator import ExecutionCosts, SimulationInputError, mark_to_market
from app.research.paper_trading_api import (
    _authorize, _stored_signal, _require_family_manager_approval,
    _require_chief_approval, _aware_timestamp,
)

router = APIRouter()
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_PATH = DATA_DIR / "paper_portfolio.sqlite3"
STARTING_BALANCE_USD = 100.0
FIXED_LOT = 0.01
MAX_SNAPSHOT_AGE_SECONDS = 300


class OpenPositionInput(BaseModel):
    signal_id: str = Field(min_length=1, max_length=160)
    quote_to_usd_rate: float = Field(gt=0, allow_inf_nan=False)
    conversion_source: str = Field(min_length=1, max_length=160)
    costs: dict[str, Any]


class PositionSnapshotInput(BaseModel):
    snapshot_id: str = Field(min_length=1, max_length=160)
    quote_to_usd_rate: float = Field(gt=0, allow_inf_nan=False)
    conversion_source: str = Field(min_length=1, max_length=160)
    costs: dict[str, Any]


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH, timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS paper_position_events(
            event_id TEXT PRIMARY KEY, position_id TEXT NOT NULL, signal_id TEXT NOT NULL,
            event_type TEXT NOT NULL CHECK(event_type IN ('OPEN','MARK','CLOSE')),
            snapshot_id TEXT NOT NULL, event_at TEXT NOT NULL,
            payload_json TEXT NOT NULL, checksum_sha256 TEXT NOT NULL UNIQUE)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_paper_position_events_position ON paper_position_events(position_id,event_at)")
        db.execute("""CREATE TRIGGER IF NOT EXISTS paper_position_events_no_update
            BEFORE UPDATE ON paper_position_events BEGIN SELECT RAISE(ABORT,'paper position event ledger is append-only'); END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS paper_position_events_no_delete
            BEFORE DELETE ON paper_position_events BEGIN SELECT RAISE(ABORT,'paper position event ledger is append-only'); END""")


def _append(position_id: str, signal_id: str, event_type: str, snapshot_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    _init()
    event_key = f"{event_type}:{position_id}:{snapshot_id}"
    event_id = "PAPER-EVENT-" + hashlib.sha256(event_key.encode()).hexdigest()[:24].upper()
    event_at = datetime.now(timezone.utc).isoformat()
    stored = {"event_id": event_id, "position_id": position_id, "signal_id": signal_id,
              "event_type": event_type, "snapshot_id": snapshot_id, "event_at": event_at, **payload}
    serialized = _canonical(stored)
    checksum = hashlib.sha256(serialized.encode()).hexdigest()
    with sqlite3.connect(DB_PATH, timeout=10) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload_json,checksum_sha256 FROM paper_position_events WHERE event_id=?", (event_id,)).fetchone()
        if row:
            existing = json.loads(row[0])
            if hashlib.sha256(_canonical(existing).encode()).hexdigest() != row[1] or existing != stored:
                # A retry may differ only in event_at; return the first committed event if the business payload matches.
                comparable = {k:v for k,v in existing.items() if k != "event_at"}
                candidate = {k:v for k,v in stored.items() if k != "event_at"}
                if comparable != candidate:
                    raise HTTPException(status_code=409, detail="Idempotency key already exists with different event data")
                return existing
            return existing
        db.execute("INSERT INTO paper_position_events VALUES(?,?,?,?,?,?,?,?)",
                   (event_id, position_id, signal_id, event_type, snapshot_id, event_at, serialized, checksum))
    return stored


def _all_events(position_id: str | None = None) -> list[dict[str, Any]]:
    _init()
    with sqlite3.connect(DB_PATH) as db:
        if position_id:
            rows = db.execute("SELECT payload_json,checksum_sha256 FROM paper_position_events WHERE position_id=? ORDER BY rowid", (position_id,)).fetchall()
        else:
            rows = db.execute("SELECT payload_json,checksum_sha256 FROM paper_position_events ORDER BY rowid").fetchall()
    result=[]
    for raw, checksum in rows:
        try:
            item=json.loads(raw)
            actual=hashlib.sha256(_canonical(item).encode()).hexdigest()
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=500, detail="Paper portfolio ledger integrity failure") from exc
        if actual != checksum:
            raise HTTPException(status_code=500, detail="Paper portfolio ledger checksum mismatch")
        result.append(item)
    return result


def _state(position_id: str) -> dict[str, Any] | None:
    events=_all_events(position_id)
    if not events:
        return None
    opened=next((e for e in events if e["event_type"]=="OPEN"),None)
    if opened is None:
        raise HTTPException(status_code=500, detail="Paper position event sequence has no OPEN event")
    state={"open":opened,"marks":[],"close":None}
    for event in events:
        if event["event_type"]=="MARK": state["marks"].append(event)
        elif event["event_type"]=="CLOSE": state["close"]=event
    return state


def _snapshot(snapshot_id: str, symbol: str, source_identity: dict[str, Any] | None = None) -> dict[str, Any]:
    snap=SnapshotRegistry(str(DATA_DIR/"snapshots.sqlite3")).get(snapshot_id)
    if snap is None: raise HTTPException(status_code=409, detail="Immutable market snapshot not found")
    if snap.get("symbol") != symbol: raise HTTPException(status_code=409, detail="Snapshot symbol does not match the position")
    for key in ("source","source_license_ref","provider_dataset_id"):
        if not snap.get(key): raise HTTPException(status_code=409, detail=f"Snapshot is missing {key} provenance")
    if source_identity and any(snap.get(k) != source_identity.get(k) for k in ("symbol","timeframe","source","source_license_ref","provider_dataset_id")):
        raise HTTPException(status_code=409, detail="Snapshot data identity differs from the original position source")
    allowed={v.strip().casefold() for v in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if v.strip()}
    if snap["source"].casefold() not in allowed: raise HTTPException(status_code=409, detail="Market data source is not on IMI_APPROVED_DATA_SOURCES allowlist")
    observed=_aware_timestamp(snap["source_timestamp"],"snapshot source_timestamp")
    age=(datetime.now(timezone.utc)-observed.astimezone(timezone.utc)).total_seconds()
    if age < -30 or age > MAX_SNAPSHOT_AGE_SECONDS:
        raise HTTPException(status_code=409, detail="Paper position requires a fresh market snapshot (maximum age 300 seconds)")
    candles=snap.get("candles")
    if not isinstance(candles,list) or not candles: raise HTTPException(status_code=409, detail="Snapshot has no real OHLC candles")
    return snap


def _live_quote(symbol: str) -> dict[str, Any]:
    try:
        payload=fetch_biquote_live_quotes(symbols=(symbol,))
    except (BiQuoteUnavailable,ValueError) as exc:
        raise HTTPException(status_code=503,detail="Fresh BiQuote quote unavailable; paper operation blocked") from exc
    quote=next((item for item in payload.get("quotes",[]) if item.get("symbol")==symbol),None)
    if quote is None or quote.get("freshness")!="FRESH":
        raise HTTPException(status_code=409,detail="Paper operation requires a fresh, open-market Bid/Ask quote")
    return quote


def _costs(raw: dict[str, Any], symbol: str, entry_spread: float | None = None) -> ExecutionCosts:
    try:
        quote=_live_quote(symbol)
        live_spread=float(quote["spread"])
        effective_spread=live_spread if entry_spread is None else (float(entry_spread)+live_spread)/2.0
        costs=ExecutionCosts(
            spread_price=effective_spread,
            slippage_price_per_side=raw["slippage_price_per_side"],
            commission_usd_round_turn=raw["commission_usd_round_turn"],
            swap_usd=raw["swap_usd"],
        )
        costs.validate()
        return costs
    except HTTPException:
        raise
    except (TypeError, ValueError, KeyError, SimulationInputError) as exc:
        raise HTTPException(status_code=422, detail=f"Explicit slippage, round-turn commission and accrued swap costs are required; spread is read from the live provider: {exc}") from exc


def _conversion(value: float, source: str) -> float:
    if isinstance(value,bool) or not math.isfinite(value) or value <= 0 or not source.strip():
        raise HTTPException(status_code=422, detail="A finite positive quote-to-USD conversion and its source are required")
    return float(value)


def _last_close(snapshot: dict[str, Any]) -> float:
    try: value=float(snapshot["candles"][-1]["close"])
    except (KeyError,TypeError,ValueError,IndexError) as exc: raise HTTPException(status_code=409, detail="Snapshot latest candle has no valid close") from exc
    if not math.isfinite(value) or value <= 0: raise HTTPException(status_code=409, detail="Snapshot latest close is invalid")
    return value


def _position_view(state: dict[str, Any]) -> dict[str, Any]:
    opened=state["open"]
    latest=state["marks"][-1] if state["marks"] else None
    close=state["close"]
    return {
        "position_id": opened["position_id"], "signal_id": opened["signal_id"],
        "symbol": opened["symbol"], "family": opened["family"], "direction": opened["direction"],
        "status": "CLOSED" if close else "OPEN",
        "lot_size": FIXED_LOT, "entry_price": opened["entry_price"],
        "stop_loss": opened["stop_loss"], "take_profit": opened["take_profit"],
        "opened_at": opened["event_at"], "open_snapshot_id": opened["snapshot_id"],
        "latest_mark": latest, "close": close,
    }


@router.get("/api/paper-trading/market-snapshot")
def refresh_paper_market_snapshot(
    symbol: str = "EURUSD", timeframe: str = "M5",
    authorization: str | None = Header(default=None),
):
    """Fetch and persist a fresh, source-labelled BiQuote OHLC snapshot for paper marking."""
    _authorize(authorization)
    from app.data.provider_client import fetch_biquote_snapshot, ProviderNotConfigured, ProviderContractError
    try:
        snapshot=fetch_biquote_snapshot(symbol,timeframe,require_fresh=True)
        receipt=SnapshotRegistry(str(DATA_DIR/"snapshots.sqlite3")).save(snapshot)
        return {
            "snapshot_id":receipt["snapshot_id"],"checksum_sha256":receipt["checksum_sha256"],
            "symbol":snapshot["symbol"],"timeframe":snapshot["timeframe"],
            "source":snapshot["source"],"source_timestamp":snapshot["source_timestamp"],
            "source_license_ref":snapshot["source_license_ref"],
            "provider_dataset_id":snapshot["provider_dataset_id"],
            "candle_count":receipt["candle_count"],"status":"FRESH_SNAPSHOT_PERSISTED",
        }
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail="BiQuote market snapshot unavailable") from exc
    except ProviderContractError as exc:
        raise HTTPException(status_code=502,detail="BiQuote market snapshot failed validation") from exc


@router.get("/api/paper-trading/account")
def paper_account(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    events=_all_events()
    ids=list(dict.fromkeys(e["position_id"] for e in events))
    states=[_state(pid) for pid in ids]
    realized=sum(float(s["close"].get("net_pnl_usd",0)) for s in states if s and s["close"])
    open_states=[s for s in states if s and not s["close"]]
    unrealized=sum(float(s["marks"][-1].get("mark",{}).get("estimated_net_liquidation_pnl_usd",0)) for s in open_states if s["marks"])
    return {
        "account_id":"IMI-PAPER-USD-001", "currency":"USD",
        "starting_balance_usd":STARTING_BALANCE_USD, "fixed_lot_size":FIXED_LOT,
        "realized_net_pnl_usd":round(realized,8), "unrealized_net_pnl_usd":round(unrealized,8),
        "balance_usd":round(STARTING_BALANCE_USD+realized,8),
        "equity_usd":round(STARTING_BALANCE_USD+realized+unrealized,8),
        "open_positions":[_position_view(s) for s in open_states],
        "closed_positions":[_position_view(s) for s in states if s and s["close"]],
        "ledger_events":len(events), "ledger":"APPEND_ONLY_SHA256",
        "broker_execution":"DISABLED",
    }


@router.post("/api/paper-trading/positions/open")
def open_paper_position(body: OpenPositionInput, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    signal=_stored_signal(body.signal_id)
    if signal is None: raise HTTPException(status_code=404, detail="Signal not found")
    if signal.get("family") not in {"SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"} or signal.get("direction") not in {"BUY","SELL"} or signal.get("status") not in {"ACTIVE","ACTIVE_RULE_BASED_SIGNAL"}:
        raise HTTPException(status_code=409, detail="Only active directional candidates from the four signal families can enter Paper Trading")
    snapshot_id=signal.get("snapshot_id")
    if not snapshot_id: raise HTTPException(status_code=409, detail="Signal has no immutable source snapshot")
    snap=_snapshot(snapshot_id,str(signal.get("symbol","")).upper())
    if signal.get("snapshot_sha256") and signal["snapshot_sha256"] != snap.get("checksum_sha256"):
        raise HTTPException(status_code=409, detail="Signal snapshot checksum mismatch")
    issued=_aware_timestamp(signal.get("created_at"),"signal created_at")
    if _aware_timestamp(snap["source_timestamp"],"signal snapshot timestamp") > issued:
        raise HTTPException(status_code=409, detail="Signal snapshot is newer than the signal creation time")
    try:
        _require_family_manager_approval(body.signal_id,signal,snap)
        chief_decision=_require_chief_approval(body.signal_id,signal)
    except SimulationInputError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    try:
        calendar_payload=fetch_biquote_economic_calendar(limit=200,countries=None,importance="high")
    except Exception as exc:
        raise HTTPException(status_code=503,detail="Economic calendar unavailable; paper entry blocked until event risk can be checked") from exc
    calendar_context=_economic_calendar_context(str(signal["symbol"]).upper(),calendar_payload)
    if calendar_context["block_new_signal"]:
        raise HTTPException(status_code=409,detail="High-impact exact-time economic event is within the paper-entry risk window")
    quote=_live_quote(str(signal.get("symbol","")).upper())
    entry=float(quote["mid"])
    planned=signal.get("entry",signal.get("reference_price"))
    if planned is None and signal.get("entry_low") is not None and signal.get("entry_high") is not None:
        low_zone=float(signal["entry_low"]); high_zone=float(signal["entry_high"])
        if not low_zone <= entry <= high_zone:
            raise HTTPException(status_code=409,detail="Fresh mid quote is outside the approved signal entry zone")
    elif planned is not None:
        planned=float(planned)
        stop=float(signal.get("stop_loss") or 0)
        risk=abs(planned-stop)
        tolerance=max(float(quote["spread"])*2.0,risk*0.02)
        if abs(entry-planned)>tolerance:
            raise HTTPException(status_code=409,detail="Fresh mid quote has moved outside the approved entry tolerance")
    stop=float(signal.get("stop_loss") or 0)
    targets=signal.get("targets") or signal.get("take_profits") or []
    if not targets: raise HTTPException(status_code=422,detail="Signal take-profit target is missing")
    target=float(targets[0])
    direction=signal["direction"]
    if not math.isfinite(entry) or entry<=0 or not math.isfinite(stop) or not math.isfinite(target) or (direction=="BUY" and not stop<entry<target) or (direction=="SELL" and not target<entry<stop):
        raise HTTPException(status_code=422,detail="Fresh quote is not between the approved stop and target")
    costs=_costs(body.costs,str(signal["symbol"]).upper())
    conversion=_conversion(body.quote_to_usd_rate,body.conversion_source)
    position_id="PAPER-POSITION-"+hashlib.sha256(body.signal_id.encode()).hexdigest()[:24].upper()
    existing=_state(position_id)
    if existing: raise HTTPException(status_code=409,detail="This signal has already been used by the paper portfolio")
    payload={"position_id":position_id,"symbol":signal["symbol"].upper(),"family":signal["family"],
        "direction":direction,"entry_price":entry,"stop_loss":stop,"take_profit":target,
        "lot_size":FIXED_LOT,"contract_units":FIXED_LOT*100000,
        "quote_to_usd_rate_at_open":conversion,"conversion_source_at_open":body.conversion_source,
        "entry_bid":quote["bid"],"entry_ask":quote["ask"],"entry_quote_timestamp":quote["timestamp"],"entry_spread":quote["spread"],
        "entry_quote_source":quote["upstream_source"],"entry_quote_age_seconds":quote["quote_age_seconds"],
        "costs_at_open":costs.__dict__,"signal_snapshot_sha256":snap["checksum_sha256"],
        "chief_decision_id":chief_decision["decision_id"],
        "family_manager_decision_id":_require_family_manager_approval(body.signal_id,signal,snap)["decision_id"],
        "source":snap["source"],"source_license_ref":snap["source_license_ref"],
        "provider_dataset_id":snap["provider_dataset_id"],"timeframe":snap["timeframe"],
        "economic_calendar_context":calendar_context}
    return _append(position_id,body.signal_id,"OPEN",snapshot_id,payload)


@router.post("/api/paper-trading/positions/{position_id}/mark")
def mark_paper_position(position_id: str, body: PositionSnapshotInput, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    state=_state(position_id)
    if state is None: raise HTTPException(status_code=404,detail="Paper position not found")
    if state["close"]: raise HTTPException(status_code=409,detail="Closed paper positions cannot be marked")
    opened=state["open"]
    snap=_snapshot(body.snapshot_id,opened["symbol"],opened)
    if _aware_timestamp(snap["source_timestamp"],"mark timestamp") <= _aware_timestamp(opened["event_at"],"position opened_at"):
        raise HTTPException(status_code=409,detail="Mark snapshot must be later than position opening")
    mark=_last_close(snap)
    costs=_costs(body.costs,opened["symbol"],float(opened["entry_spread"]))
    conversion=_conversion(body.quote_to_usd_rate,body.conversion_source)
    result=mark_to_market(entry_price=opened["entry_price"],mark_price=mark,direction=opened["direction"],
        quote_to_usd_rate=conversion,costs=costs,lot_size=FIXED_LOT)
    candle=snap["candles"][-1]
    high=float(candle["high"]); low=float(candle["low"]); candle_open=float(candle["open"])
    if opened["direction"]=="BUY":
        stop_hit=low<=float(opened["stop_loss"]); target_hit=high>=float(opened["take_profit"])
        exit_reason="STOP_LOSS" if stop_hit else ("TAKE_PROFIT_1" if target_hit else None)
        exit_price=(min(candle_open,float(opened["stop_loss"])) if stop_hit else
                    max(candle_open,float(opened["take_profit"])) if target_hit else None)
    else:
        stop_hit=high>=float(opened["stop_loss"]); target_hit=low<=float(opened["take_profit"])
        exit_reason="STOP_LOSS" if stop_hit else ("TAKE_PROFIT_1" if target_hit else None)
        exit_price=(max(candle_open,float(opened["stop_loss"])) if stop_hit else
                    min(candle_open,float(opened["take_profit"])) if target_hit else None)
    marked=_append(position_id,opened["signal_id"],"MARK",body.snapshot_id,
        {"mark_price":mark,"mark":result,"conversion_source":body.conversion_source,
         "source":snap["source"],"snapshot_sha256":snap["checksum_sha256"]})
    if exit_price is not None:
        exit_result=mark_to_market(entry_price=opened["entry_price"],mark_price=exit_price,
            direction=opened["direction"],quote_to_usd_rate=conversion,costs=costs,lot_size=FIXED_LOT)
        close_payload={"exit_price":exit_price,"exit_reason":exit_reason,
            "net_pnl_usd":exit_result["estimated_net_liquidation_pnl_usd"],
            "gross_unrealized_pnl_usd":exit_result["gross_unrealized_pnl_usd"],
            "costs_usd":exit_result["estimated_liquidation_costs_usd"],
            "quote_to_usd_rate":conversion,"conversion_source":body.conversion_source,
            "mark":exit_result,"source":snap["source"],"source_license_ref":snap["source_license_ref"],
            "provider_dataset_id":snap["provider_dataset_id"],"snapshot_sha256":snap["checksum_sha256"]}
        close_event=_append(position_id,opened["signal_id"],"CLOSE",body.snapshot_id,close_payload)
        return {"mark_event":marked,"automatic_close":close_event}
    return marked


@router.post("/api/paper-trading/positions/{position_id}/close")
def close_paper_position(position_id: str, body: PositionSnapshotInput, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    state=_state(position_id)
    if state is None: raise HTTPException(status_code=404,detail="Paper position not found")
    if state["close"]: raise HTTPException(status_code=409,detail="Paper position is already closed")
    opened=state["open"]
    snap=_snapshot(body.snapshot_id,opened["symbol"],opened)
    if _aware_timestamp(snap["source_timestamp"],"close timestamp") <= _aware_timestamp(opened["event_at"],"position opened_at"):
        raise HTTPException(status_code=409,detail="Close snapshot must be later than position opening")
    if body.snapshot_id == opened["snapshot_id"]: raise HTTPException(status_code=409,detail="Cannot close against the entry snapshot")
    exit_price=_last_close(snap)
    costs=_costs(body.costs,opened["symbol"])
    conversion=_conversion(body.quote_to_usd_rate,body.conversion_source)
    result=mark_to_market(entry_price=opened["entry_price"],mark_price=exit_price,direction=opened["direction"],
        quote_to_usd_rate=conversion,costs=costs,lot_size=FIXED_LOT)
    net=float(result["estimated_net_liquidation_pnl_usd"])
    payload={"exit_price":exit_price,"exit_reason":"MANUAL_PAPER_CLOSE",
        "net_pnl_usd":round(net,8),"gross_unrealized_pnl_usd":result["gross_unrealized_pnl_usd"],
        "costs_usd":result["estimated_liquidation_costs_usd"],"quote_to_usd_rate":conversion,
        "conversion_source":body.conversion_source,"mark":result,
        "source":snap["source"],"source_license_ref":snap["source_license_ref"],
        "provider_dataset_id":snap["provider_dataset_id"],"snapshot_sha256":snap["checksum_sha256"]}
    return _append(position_id,opened["signal_id"],"CLOSE",body.snapshot_id,payload)


def monitor_open_paper_positions() -> dict[str, Any]:
    """Server-side paper mark/SL/TP monitor. No broker execution is possible."""
    token=os.getenv("IMI_API_TOKEN","").strip()
    authorization=f"Bearer {token}" if token else None
    account=paper_account(authorization)
    positions=account["open_positions"]
    if not positions:
        return {"status":"NO_OPEN_POSITIONS","checked":0,"closed":0,"items":[],"broker_execution":"DISABLED"}
    from app.data.provider_client import fetch_biquote_snapshot, ProviderNotConfigured, ProviderContractError
    items=[]
    for position in positions:
        position_id=position["position_id"]
        try:
            state=_state(position_id)
            if state is None or state["close"]:
                continue
            opened=state["open"]
            symbol=opened["symbol"]
            if symbol.endswith("USD"):
                conversion=1.0
                conversion_source="USD quote currency; conversion=1"
            elif symbol.startswith("USD"):
                q=_live_quote(symbol)
                conversion=1.0/float(q["mid"])
                conversion_source=f"BiQuote {symbol} live mid; inverse conversion"
            else:
                raise HTTPException(status_code=409,detail="No verified quote-to-USD conversion for this cross pair")
            snapshot=fetch_biquote_snapshot(symbol,"M5",require_fresh=True)
            receipt=SnapshotRegistry(str(DATA_DIR/"snapshots.sqlite3")).save(snapshot)
            opening_costs=opened["costs_at_open"]
            body=PositionSnapshotInput(
                snapshot_id=receipt["snapshot_id"],quote_to_usd_rate=conversion,
                conversion_source=conversion_source,
                costs={
                    "slippage_price_per_side":opening_costs["slippage_price_per_side"],
                    "commission_usd_round_turn":opening_costs["commission_usd_round_turn"],
                    "swap_usd":opening_costs["swap_usd"],
                },
            )
            result=mark_paper_position(position_id,body,authorization)
            items.append({"position_id":position_id,"symbol":symbol,"status":"MARKED",
                          "snapshot_id":receipt["snapshot_id"],"result":result})
        except Exception as exc:
            items.append({"position_id":position_id,"symbol":position["symbol"],
                          "status":"BLOCKED","error_type":type(exc).__name__,
                          "reason":str(exc)[:300]})
    blocked=sum(item["status"]=="BLOCKED" for item in items)
    closed=sum(bool(item.get("result",{}).get("automatic_close")) for item in items)
    return {
        "status":"PARTIAL" if blocked else "COMPLETED",
        "checked":len(items),"blocked":blocked,"automatically_closed":closed,
        "items":items,"broker_execution":"DISABLED",
        "swap_note":"Uses the explicitly stored accrued swap amount; no broker-specific overnight rate is invented.",
    }


@router.get("/api/paper-trading/positions")
def list_paper_positions(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    events=_all_events()
    ids=list(dict.fromkeys(e["position_id"] for e in events))
    return {"items":[_position_view(s) for s in (_state(pid) for pid in ids) if s],
            "account":"IMI-PAPER-USD-001","broker_execution":"DISABLED"}
