"""Persisted, source-labelled BiQuote economic calendar API.

The provider's actual/forecast/previous fields remain null when unpublished.
Coverage is provider-claimed and not independently audited; this module never
turns missing values into estimates or event rows into trading signals.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Header, HTTPException, Query

from app.data.biquote_context import (
    BIQUOTE_BASE, _request_json, _utc, BiQuoteContextContractError,
)
from app.research.paper_trading_api import _authorize

router = APIRouter()
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_PATH = DATA_DIR / "economic_calendar.sqlite3"
PROVIDER_ID = "BIQUOTE_PUBLIC_ECONOMIC_CALENDAR"
TERMS_URL = "https://api.biquote.io/terms.html"
ALLOWED_IMPORTANCE = {"low", "medium", "high"}
ALLOWED_TYPES = {"event", "indicator", "holiday"}
ALLOWED_CURRENCIES = {"USD","EUR","GBP","JPY","AUD","CAD","CHF","NZD","CNY","TRY","SEK","NOK","DKK","PLN","CZK","HUF","RON","BGN","HRK","ISK","ZAR","MXN","BRL","INR","KRW","SGD","HKD","THB","IDR","MYR","PHP","AED","SAR","ILS","ALL"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH, timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS economic_calendar_snapshots(
            snapshot_id TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, provider_id TEXT NOT NULL,
            event_count INTEGER NOT NULL, checksum_sha256 TEXT NOT NULL UNIQUE,
            payload_json TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_calendar_snapshots_fetched ON economic_calendar_snapshots(fetched_at DESC)")
        db.execute("""CREATE TRIGGER IF NOT EXISTS economic_calendar_no_update
            BEFORE UPDATE ON economic_calendar_snapshots BEGIN SELECT RAISE(ABORT,'economic calendar snapshots are append-only'); END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS economic_calendar_no_delete
            BEFORE DELETE ON economic_calendar_snapshots BEGIN SELECT RAISE(ABORT,'economic calendar snapshots are append-only'); END""")


def _validate_event(raw: Any, index: int, retrieved_at: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise BiQuoteContextContractError(f"calendar row {index} must be an object")
    required=("id","eventId","time","countryCode","currency","name","importance","type")
    if any(not isinstance(raw.get(k),str) or not raw[k].strip() for k in required):
        raise BiQuoteContextContractError(f"calendar row {index} is missing required identity fields")
    timestamp=_utc(raw["time"],f"calendar row {index} time")
    importance=raw["importance"].strip().lower()
    event_type=raw["type"].strip().lower()
    if importance not in ALLOWED_IMPORTANCE or event_type not in ALLOWED_TYPES:
        raise BiQuoteContextContractError(f"calendar row {index} has invalid importance/type")
    country=raw["countryCode"].strip().upper()
    currency=raw["currency"].strip().upper()
    if len(country)!=2 or not country.isalpha() or currency not in ALLOWED_CURRENCIES:
        raise BiQuoteContextContractError(f"calendar row {index} has invalid country/currency")
    values={}
    for key in ("actual","forecast","previous","revisedPrevious"):
        value=raw.get(key)
        if value is None or value=="":
            values[key]=None
        elif isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(float(value)):
            raise BiQuoteContextContractError(f"calendar row {index} {key} must be a finite number or null")
        else:
            values[key]=float(value)
    mode=str(raw.get("timeMode") or "tentative").lower()
    if mode not in {"exact","date","notime","tentative"}: mode="tentative"
    source_url=str(raw.get("sourceUrl") or "")
    if source_url:
        from urllib.parse import urlsplit
        parsed=urlsplit(source_url)
        if parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password:
            raise BiQuoteContextContractError(f"calendar row {index} sourceUrl must be HTTPS")
    return {
        "event_row_id":raw["id"], "event_id":raw["eventId"],
        "scheduled_at":timestamp.isoformat(), "country_code":country,
        "currency":currency, "title":raw["name"].strip()[:500],
        "importance":importance, "event_type":event_type,
        "sector":raw.get("sector"), "unit":raw.get("unit"),
        "multiplier":raw.get("multiplier"), "digits":raw.get("digits"),
        **values, "time_mode":mode, "time_is_exact":mode=="exact",
        "source_url":source_url or None, "provider_id":PROVIDER_ID,
        "retrieved_at":retrieved_at, "raw_source":str(raw.get("source") or "biquote"),
    }


def _persist(payload: dict[str, Any]) -> dict[str, Any]:
    _init()
    serialized=_canonical(payload)
    checksum=hashlib.sha256(serialized.encode()).hexdigest()
    snapshot_id="ECON-CALENDAR-"+checksum[:24].upper()
    with sqlite3.connect(DB_PATH, timeout=10) as db:
        db.execute("INSERT OR IGNORE INTO economic_calendar_snapshots VALUES(?,?,?,?,?,?)",
            (snapshot_id,payload["retrieved_at"],PROVIDER_ID,len(payload["items"]),checksum,serialized))
    return {**payload,"snapshot_id":snapshot_id,"checksum_sha256":checksum,
            "ledger_status":"PERSISTED_APPEND_ONLY"}


def _fetch_range(from_date: str, to_date: str, countries: str | None,
                 importance: str | None, event_type: str | None, limit: int) -> dict[str, Any]:
    try:
        start=date.fromisoformat(from_date)
        end=date.fromisoformat(to_date)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail="from_date and to_date must be ISO dates") from exc
    if end<start or (end-start).days>180:
        raise HTTPException(status_code=422,detail="Calendar date range must be ordered and no longer than 180 days")
    if importance and importance.lower() not in ALLOWED_IMPORTANCE:
        raise HTTPException(status_code=422,detail="importance must be low, medium or high")
    if event_type and event_type.lower() not in ALLOWED_TYPES:
        raise HTTPException(status_code=422,detail="type must be event, indicator or holiday")
    selected_countries=None
    if countries:
        values=[x.strip().upper() for x in countries.split(",") if x.strip()]
        if not values or len(values)>54 or any(len(x)!=2 or not x.isalpha() for x in values):
            raise HTTPException(status_code=422,detail="countries must be comma-separated ISO alpha-2 codes")
        selected_countries=",".join(dict.fromkeys(values))
    params={"from":start.isoformat(),"to":end.isoformat(),"limit":limit}
    if selected_countries: params["countries"]=selected_countries
    if importance: params["importance"]=importance.lower()
    if event_type: params["type"]=event_type.lower()
    try:
        with httpx.Client(timeout=15.0,follow_redirects=False) as client:
            raw=_request_json("/api/calendar",params,client)
        if not isinstance(raw,list): raise BiQuoteContextContractError("Calendar response must be a JSON array")
        retrieved=datetime.now(timezone.utc).isoformat()
        items=[_validate_event(item,i,retrieved) for i,item in enumerate(raw)]
        items.sort(key=lambda x:x["scheduled_at"])
        payload={
            "provider_id":PROVIDER_ID,"provider_url":f"{BIQUOTE_BASE}/docs/",
            "source_terms_url":TERMS_URL,"dataset_id":"BIQUOTE:CALENDAR:RANGE",
            "retrieved_at":retrieved,"from_date":start.isoformat(),"to_date":end.isoformat(),
            "requested_countries":selected_countries,"requested_importance":importance,
            "requested_type":event_type,"count":len(items),"items":items,
            "coverage_status":"PROVIDER_CLAIMED_54_COUNTRY_AGGREGATE_NOT_INDEPENDENTLY_AUDITED",
            "feed_completeness":"NOT_INDEPENDENTLY_VERIFIED",
            "data_status":"UPSTREAM_SCHEMA_VALIDATED_NOT_INDEPENDENTLY_AUDITED",
            "null_policy":"ACTUAL_FORECAST_PREVIOUS_NULLS_ARE_UNPUBLISHED_NOT_ZERO",
            "time_policy":"ONLY_TIME_MODE_EXACT_IS_DISPLAYED_AS_AN_EXACT_CLOCK_TIME",
            "signal_voting":"FORBIDDEN",
        }
        return _persist(payload)
    except BiQuoteContextContractError as exc:
        raise HTTPException(status_code=502,detail=f"BiQuote calendar contract failure: {exc}") from exc
    except (httpx.HTTPError,RuntimeError,ValueError) as exc:
        raise HTTPException(status_code=503,detail=f"BiQuote economic calendar unavailable: {type(exc).__name__}") from exc


@router.get("/api/economic-calendar")
def get_economic_calendar(
    from_date: str = Query(default_factory=lambda:(date.today()-timedelta(days=1)).isoformat(),max_length=10),
    to_date: str = Query(default_factory=lambda:(date.today()+timedelta(days=7)).isoformat(),max_length=10),
    countries: str | None = Query(default=None,max_length=200),
    importance: str | None = Query(default=None,max_length=10),
    event_type: str | None = Query(default=None,alias="type",max_length=12),
    limit: int = Query(default=200,ge=1,le=500),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    return _fetch_range(from_date,to_date,countries,importance,event_type,limit)


@router.get("/api/economic-calendar/countries")
def get_economic_calendar_countries(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    try:
        with httpx.Client(timeout=15.0,follow_redirects=False) as client:
            raw=_request_json("/api/calendar/countries",{},client)
        if not isinstance(raw,list): raise BiQuoteContextContractError("Country response must be a JSON array")
        items=[]
        for row in raw:
            if not isinstance(row,dict) or not isinstance(row.get("code"),str) or not isinstance(row.get("currency"),str):
                raise BiQuoteContextContractError("Country row is missing code or currency")
            if len(row["code"])!=2 or len(row["currency"]) not in (3,4):
                raise BiQuoteContextContractError("Country row has invalid code/currency")
            items.append({"code":row["code"].upper(),"name":str(row.get("name") or row["code"]),
                          "currency":row["currency"].upper()})
        return {"provider_id":PROVIDER_ID,"retrieved_at":datetime.now(timezone.utc).isoformat(),
                "count":len(items),"items":items,
                "coverage_status":"PROVIDER_CLAIMED_NOT_INDEPENDENTLY_AUDITED"}
    except (BiQuoteContextContractError,httpx.HTTPError,RuntimeError) as exc:
        raise HTTPException(status_code=503,detail=f"BiQuote country list unavailable: {type(exc).__name__}") from exc


@router.get("/api/economic-calendar/{event_id}/history")
def get_economic_event_history(event_id: str, limit: int = Query(default=24,ge=1,le=500),
                               authorization: str | None = Header(default=None)):
    _authorize(authorization)
    if not event_id or len(event_id)>160 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:-_" for c in event_id):
        raise HTTPException(status_code=422,detail="Invalid opaque eventId")
    try:
        with httpx.Client(timeout=15.0,follow_redirects=False) as client:
            raw=_request_json(f"/api/calendar/{quote(event_id,safe='')}/history",{"limit":limit},client)
        if not isinstance(raw,list): raise BiQuoteContextContractError("Event history response must be a JSON array")
        retrieved=datetime.now(timezone.utc).isoformat()
        items=[_validate_event(item,i,retrieved) for i,item in enumerate(raw)]
        return {"provider_id":PROVIDER_ID,"event_id":event_id,"retrieved_at":retrieved,
                "count":len(items),"items":items,
                "data_status":"UPSTREAM_SCHEMA_VALIDATED_NOT_INDEPENDENTLY_AUDITED"}
    except BiQuoteContextContractError as exc:
        raise HTTPException(status_code=502,detail=f"BiQuote event history contract failure: {exc}") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=404 if exc.response.status_code==404 else 503,
                            detail="BiQuote event history unavailable") from exc
    except (httpx.HTTPError,RuntimeError) as exc:
        raise HTTPException(status_code=503,detail=f"BiQuote event history unavailable: {type(exc).__name__}") from exc
