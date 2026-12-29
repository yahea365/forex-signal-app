"""ELIA 98 cloud API. Independent service; safe by default without validated market data."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from elia98_market_data import BiQuoteMarketData, MarketDataError, SYMBOLS
from engine_contracts import (build_decisions, build_engine_outputs, engine_registry)

APP_VERSION = "1.0.0-elia98-cloud-api"
ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("FX_DATABASE_PATH", str(ROOT / "elia98.sqlite3")))
ADMIN_USER = os.getenv("FX_ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("FX_ADMIN_PASSWORD", "")
TOKEN_SECRET = os.getenv("FX_TOKEN_SECRET", "")
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("FX_ALLOWED_ORIGINS", "capacitor://localhost").split(",") if x.strip()]
DATA_PROVIDER = os.getenv("FX_DATA_PROVIDER", "biquote").lower()
MARKET_DATA = BiQuoteMarketData()
app = FastAPI(title="ELIA 98 API", version=APP_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])

def utcnow():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL,
            signals INTEGER NOT NULL DEFAULT 0, waiting INTEGER NOT NULL DEFAULT 4,
            strategy_version TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS revoked_tokens (
            token_hash TEXT PRIMARY KEY, expires_at INTEGER NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS scan_runs (
            run_id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, snapshot_id TEXT,
            data_valid INTEGER NOT NULL, engine_count INTEGER NOT NULL,
            engine_waiting INTEGER NOT NULL, waiting INTEGER NOT NULL,
            signals INTEGER NOT NULL, strategy_version TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS engine_run_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
            engine_id TEXT NOT NULL, symbol TEXT NOT NULL, horizon TEXT NOT NULL,
            status TEXT NOT NULL, side TEXT NOT NULL, reason_code TEXT NOT NULL,
            recorded_at TEXT NOT NULL, snapshot_id TEXT, payload_json TEXT NOT NULL,
            UNIQUE(run_id, engine_id, symbol, horizon))""")
        conn.execute("""CREATE INDEX IF NOT EXISTS idx_engine_run_records_run
            ON engine_run_records(run_id, engine_id, symbol, horizon)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS signal_lifecycle (
            signal_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            symbol TEXT NOT NULL, horizon TEXT NOT NULL, side TEXT NOT NULL,
            status TEXT NOT NULL, confidence REAL, entry REAL, stop_loss REAL,
            tp1 REAL, tp2 REAL, tp3 REAL, outcome TEXT, snapshot_id TEXT,
            method_ids_json TEXT NOT NULL, payload_json TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS signal_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id TEXT NOT NULL,
            event_type TEXT NOT NULL, occurred_at TEXT NOT NULL, payload_json TEXT NOT NULL)""")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
def token_for(username: str, expires: int) -> str:
    payload = base64.urlsafe_b64encode(f"{username}:{expires}:{secrets.token_urlsafe(8)}".encode()).decode().rstrip("=")
    signature = hmac.new(TOKEN_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature

def verify_token(authorization: Optional[str]):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "برای استفاده از این بخش وارد حساب شوید.")
    if not TOKEN_SECRET or not ADMIN_USER:
        raise HTTPException(503, "تنظیم امنیتی سرور کامل نشده است.")
    token = authorization[7:].strip()
    try:
        payload, signature = token.rsplit(".", 1)
        expected = hmac.new(TOKEN_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode()
        username, expires, _nonce = raw.rsplit(":", 2)
        expires = int(expires)
        if expires < int(time.time()) or not hmac.compare_digest(username, ADMIN_USER):
            raise ValueError()
        digest = hashlib.sha256(token.encode()).hexdigest()
        with db() as conn:
            if conn.execute("SELECT 1 FROM revoked_tokens WHERE token_hash=?", (digest,)).fetchone():
                raise ValueError()
        return username, token, expires
    except Exception:
        raise HTTPException(401, "نشست نامعتبر یا منقضی شده است.")

def require_auth(authorization: Optional[str]):
    return verify_token(authorization)

def require_market_data_auth(authorization: Optional[str], readonly_token: Optional[str]):
    """Allow a dedicated service token on exactly two market-data GET routes."""
    expected = os.getenv("ELIA_QUANT_READONLY_TOKEN", "")
    if expected and readonly_token and hmac.compare_digest(expected, readonly_token):
        return {"username": "elia-forex-research-agent", "role": "read_only"}
    return require_auth(authorization)

class LoginBody(BaseModel):
    username: str
    password: str

@app.get("/healthz")
@app.get("/api/health")
def health():
    return {"ok": True, "service": "elia-98-api", "version": APP_VERSION,
            "timestamp": utcnow(), "data_provider": DATA_PROVIDER,
            "backend_configured": bool(TOKEN_SECRET and ADMIN_USER and ADMIN_PASSWORD),
            "scan_active": False, "worker_alive": False,
            "market_provider": "BiQuote", "market_data_configured": MARKET_DATA.configured}

@app.post("/api/auth/login")
def login(body: LoginBody):
    if not ADMIN_USER or not ADMIN_PASSWORD or not TOKEN_SECRET:
        raise HTTPException(503, "ورود هنوز توسط مدیر سرور پیکربندی نشده است.")
    valid_user = hmac.compare_digest(body.username, ADMIN_USER)
    valid_password = hmac.compare_digest(body.password, ADMIN_PASSWORD)
    if not (valid_user and valid_password):
        raise HTTPException(401, "نام کاربری یا گذرواژه نادرست است.")
    expires = int(time.time()) + 8 * 3600
    return {"access_token": token_for(body.username, expires), "token_type": "bearer", "expires_in": 28800}

@app.post("/api/auth/logout")
def logout(authorization: Optional[str] = Header(default=None)):
    _, token, expires = require_auth(authorization)
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO revoked_tokens(token_hash, expires_at) VALUES (?,?)",
                     (hashlib.sha256(token.encode()).hexdigest(), expires))
        conn.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (int(time.time()),))
    return {"ok": True, "message": "از حساب خارج شدید."}

@app.get("/api/scan/status")
def scan_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    status = MARKET_DATA.status()
    has_snapshot = bool(status.get("quotes") or status.get("candles"))
    return {"active": False, "worker_alive": False,
            "interval_seconds": 5, "has_market_snapshot": has_snapshot,
            "last_error": "موتورهای تحلیل مستقل هنوز فعال نشده‌اند؛ فقط مسیر داده بازار آماده‌سازی شده است.",
            "error_count": 0, "last_scan": None}

@app.post("/api/scan/start")
def scan_start(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"ok": True, "active": False, "message": "موتور تحلیل هنوز فعال نیست؛ ابتدا منبع داده زنده باید متصل و اعتبارسنجی شود."}

@app.post("/api/scan/stop")
def scan_stop(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"ok": True, "active": False, "message": "درخواست توقف ثبت شد؛ چرخه پس‌زمینه‌ای فعال نبود."}

def empty_result():
    stamp = int(time.time() * 1000)
    provider_status = MARKET_DATA.status()
    quote_report = provider_status.get("quotes") if isinstance(provider_status.get("quotes"), dict) else {}
    candle_report = provider_status.get("candles") if isinstance(provider_status.get("candles"), dict) else {}
    quote_ready = all(
        (quote_report.get(symbol) or {}).get("state") == "FRESH"
        and 0 <= int((quote_report.get(symbol) or {}).get("age_ms", 99_999)) <= 10_000
        for symbol in SYMBOLS
    )
    candle_ready = all(
        int((((candle_report.get(symbol) or {}).get(frame) or {}).get("count")) or 0) >= 60
        for symbol in SYMBOLS for frame in ("M5", "M15", "H1", "H4", "D1")
    )
    data_valid = bool(quote_ready and candle_ready and provider_status.get("snapshot_id"))
    snapshot_id = provider_status.get("snapshot_id")
    engine_outputs = build_engine_outputs(data_valid=data_valid, snapshot_id=snapshot_id,
                                          created_at_ms=stamp)
    run_id = engine_outputs[0]["run_id"] if engine_outputs else uuid.uuid4().hex
    decisions = build_decisions(engine_outputs=engine_outputs, data_valid=data_valid)
    symbols = {}
    for symbol in SYMBOLS:
        symbols[symbol] = {}
        for mode, frames in (("SCALP", "M5/M15"), ("SWING", "H1/H4/D1"),
                             ("MULTI_DAY", "H4/D1")):
            reason_code = ("ENGINE_SPEC_UNRESOLVED" if data_valid else
                           "MARKET_DATA_NOT_VALIDATED")
            symbols[symbol][mode] = {
                "symbol": symbol, "mode": mode, "side": "WAIT", "score": 0,
                "entry": None, "stop_loss": None, "take_profits": [],
                "status": "NO_TRADE", "timeframes": frames,
                "reason": ("هویت و نگاشت مستند موتورهای مستقل هنوز تعیین نشده است."
                           if data_valid else
                           "داده زنده معتبر و تازه در دسترس نیست؛ برای جلوگیری از سیگنال ساختگی، فعلاً معامله نکنید."),
                "warnings": [reason_code],
            }
    return {
        "run_id": run_id,
        "snapshot_id": snapshot_id,
        "generated_at_ms": stamp,
        "generated_at": utcnow(),
        "strategy_version": APP_VERSION,
        "signals": [],
        "symbols": symbols,
        "engine_registry": engine_registry(),
        "engine_outputs": engine_outputs,
        "decisions": decisions,
        "engine_count": len(engine_registry()),
        "engine_waiting": len(engine_outputs),
        "data_valid": data_valid,
        "analysis_ready": False,
        "execution_enabled": False,
        "message": ("داده معتبر است؛ هشت موتور مستقل تا تکمیل هویت تاریخی، نگاشت روش‌ها و پیاده‌سازی معتبر در WAIT باقی می‌مانند."
                    if data_valid else
                    "داده بازار هنوز معتبر نیست؛ هشت موتور مستقل و شش افق/جفت‌ارز در WAIT باقی می‌مانند."),
    }


@app.post("/api/scan/now")
def scan_now(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    result = empty_result()
    recorded = result["generated_at"]
    with db() as conn:
        conn.execute("INSERT INTO scans(recorded_at, signals, waiting, strategy_version) VALUES (?,?,?,?)",
                     (recorded, 0, 6, APP_VERSION))
        conn.execute("""INSERT OR REPLACE INTO scan_runs
            (run_id, recorded_at, snapshot_id, data_valid, engine_count,
             engine_waiting, waiting, signals, strategy_version)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (result["run_id"], recorded, result.get("snapshot_id"),
             int(result["data_valid"]), result["engine_count"],
             result["engine_waiting"], len(result["decisions"]), 0, APP_VERSION))
        for item in result["engine_outputs"]:
            conn.execute("""INSERT OR REPLACE INTO engine_run_records
                (run_id, engine_id, symbol, horizon, status, side, reason_code,
                 recorded_at, snapshot_id, payload_json)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (result["run_id"], item["engine_id"], item["symbol"], item["horizon"],
                 item["status"], item["side"], item["reason_code"], recorded,
                 item.get("snapshot_id"), json.dumps(item, ensure_ascii=False)))
    return result

@app.get("/api/results/latest")
def latest(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return empty_result()

@app.get("/api/scans")
def scan_history(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    with db() as conn:
        rows = conn.execute("""SELECT run_id, recorded_at, snapshot_id, data_valid,
            engine_count, engine_waiting, waiting, signals, strategy_version
            FROM scan_runs ORDER BY recorded_at DESC LIMIT ?""",
            (max(1, min(limit, 100)),)).fetchall()
    return {"items": [dict(row) for row in rows]}

@app.get("/api/history")
def signal_history(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    with db() as conn:
        rows = conn.execute("""SELECT signal_id, created_at, updated_at, symbol,
            horizon, side, status, confidence, entry, stop_loss, tp1, tp2, tp3,
            outcome, snapshot_id, method_ids_json, payload_json
            FROM signal_lifecycle ORDER BY created_at DESC LIMIT ?""",
            (max(1, min(limit, 100)),)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item["method_ids"] = json.loads(item.pop("method_ids_json") or "[]")
            item["details"] = json.loads(item.pop("payload_json") or "{}")
        except (TypeError, ValueError):
            item["method_ids"], item["details"] = [], {}
        items.append(item)
    return {"items": items, "count": len(items),
            "message": "فقط سیگنال‌های تأییدشده در تاریخچه ثبت می‌شوند؛ موتورهای در حال توسعه سیگنال ساختگی تولید نمی‌کنند."}


@app.get("/api/engines/status")
def engines_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"engines": engine_registry(), "engine_count": 8,
            "independent": True, "horizons": ["SCALP", "SWING", "MULTI_DAY"],
            "method_mapping_policy": "Do not infer historical METHOD assignments.",
            "analysis_ready": False, "execution_enabled": False}


@app.get("/api/engine-runs")
def engine_runs(run_id: Optional[str] = None, limit: int = 100,
                authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    with db() as conn:
        if run_id:
            rows = conn.execute("""SELECT payload_json FROM engine_run_records
                WHERE run_id=? ORDER BY symbol, horizon, engine_id LIMIT ?""",
                (run_id, max(1, min(limit, 500)))).fetchall()
        else:
            rows = conn.execute("""SELECT payload_json FROM engine_run_records
                ORDER BY id DESC LIMIT ?""", (max(1, min(limit, 500)),)).fetchall()
    items = []
    for row in rows:
        try:
            items.append(json.loads(row["payload_json"]))
        except (TypeError, ValueError):
            continue
    return {"items": items, "count": len(items)}

@app.get("/api/providers/status")
def providers_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    status = MARKET_DATA.status()
    quotes = status.get("quotes") if isinstance(status.get("quotes"), dict) else {}
    fresh = sum(1 for symbol in SYMBOLS
                if quotes.get(symbol, {}).get("state") == "FRESH")
    return {
        "providers": {
            "prices": {"provider": "BiQuote", "state": status.get("state", "not_checked"),
                       "configured": True, "read_only": True},
            "dxy": {"provider": "BiQuote DXY", "state": status.get("dxy", "not_checked"),
                    "configured": True},
            "news": {"provider": "BiQuote Economic Calendar",
                     "state": status.get("news", "not_checked"), "configured": True},
        },
        "quote_data": {"state": "all_pairs_fresh" if fresh == len(SYMBOLS) else
                       "two_pairs_fresh" if fresh == 2 else
                       "one_pair_fresh" if fresh == 1 else "no_fresh_quotes",
                       "symbols": quotes},
        "snapshot_id": status.get("snapshot_id"),
        "last_success_ms": status.get("last_success_ms"),
        "read_only": True,
        "execution_enabled": False,
        "message": "داده‌ها مستقیماً از endpointهای فقط‌خواندنی BiQuote دریافت می‌شوند؛ سلامت زنده فقط پس از دریافت Snapshot تأیید می‌شود."
    }


@app.get("/api/market/snapshot")
def market_snapshot(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    try:
        return MARKET_DATA.fetch_snapshot()
    except MarketDataError as exc:
        raise HTTPException(503, str(exc))


@app.get("/api/market-candles")
def market_candles(symbol: str, timeframe: str,
                   authorization: Optional[str] = Header(default=None),
                   readonly_token: Optional[str] = Header(default=None, alias="X-Elia-Quant-Readonly")):
    require_market_data_auth(authorization, readonly_token)
    try:
        candles = MARKET_DATA.fetch_candles(symbol, timeframe)
    except MarketDataError as exc:
        raise HTTPException(503, str(exc))
    return {"valid": True, "symbol": symbol.upper(), "timeframe": timeframe.upper(),
            "candles": candles, "source": "BiQuote OHLC",
            "message": "کندل‌های بسته و اعتبارسنجی‌شده دریافت شدند."}


@app.get("/api/market-structure")
def market_structure(symbol: str, timeframe: str,
                     authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    try:
        candles = MARKET_DATA.fetch_candles(symbol, timeframe)
    except MarketDataError as exc:
        raise HTTPException(503, str(exc))
    closes = [float(row["close"]) for row in candles]
    highs = [float(row["high"]) for row in candles]
    lows = [float(row["low"]) for row in candles]
    true_ranges = []
    for index, row in enumerate(candles):
        previous = closes[index - 1] if index else closes[index]
        true_ranges.append(max(highs[index] - lows[index],
                               abs(highs[index] - previous),
                               abs(lows[index] - previous)))
    atr = sum(true_ranges[-14:]) / min(14, len(true_ranges))
    last_close = closes[-1]
    def ema(values, period):
        alpha = 2.0 / (period + 1.0)
        value = values[0]
        for item in values[1:]:
            value = item * alpha + value * (1.0 - alpha)
        return value
    fast, slow = ema(closes[-min(100, len(closes)):], 20), ema(closes[-min(150, len(closes)):], 50)
    slope = closes[-1] - closes[-min(7, len(closes))]
    state = ("UPTREND" if fast > slow and slope > 0 else
             "DOWNTREND" if fast < slow and slope < 0 else "RANGE")
    pivot_lows, pivot_highs = [], []
    for index in range(2, len(candles) - 2):
        window_low = [float(x["low"]) for x in candles[index-2:index+3]]
        window_high = [float(x["high"]) for x in candles[index-2:index+3]]
        if lows[index] <= min(window_low) and lows[index] < last_close:
            pivot_lows.append(lows[index])
        if highs[index] >= max(window_high) and highs[index] > last_close:
            pivot_highs.append(highs[index])
    tolerance = max(atr * 0.18, last_close * 0.00002)
    def zones(levels, support):
        clusters = []
        for level in sorted(levels):
            if clusters and level - clusters[-1]["upper"] <= tolerance:
                clusters[-1]["levels"].append(level)
                clusters[-1]["upper"] = max(clusters[-1]["upper"], level)
            else:
                clusters.append({"levels": [level], "lower": level, "upper": level})
        output = []
        for cluster in clusters:
            center = sum(cluster["levels"]) / len(cluster["levels"])
            if (support and center >= last_close) or (not support and center <= last_close):
                continue
            distance = abs(last_close - center) / atr if atr > 0 else None
            output.append({"lower": cluster["lower"] - tolerance / 2,
                           "upper": cluster["upper"] + tolerance / 2,
                           "strength": "strong" if len(cluster["levels"]) >= 3 else "moderate",
                           "touches": len(cluster["levels"]),
                           "distance_atr": round(distance, 2) if distance is not None else None})
        return output
    support_zones = sorted(zones(pivot_lows, True), key=lambda x: x["upper"], reverse=True)[:5]
    resistance_zones = sorted(zones(pivot_highs, False), key=lambda x: x["lower"])[:5]
    return {"valid": True, "symbol": symbol.upper(), "timeframe": timeframe.upper(),
            "source": "BiQuote OHLC · pivots + ATR14 + EMA20/EMA50",
            "last_close": last_close, "atr": atr,
            "support": support_zones[0]["upper"] if support_zones else min(lows[-20:]),
            "resistance": resistance_zones[0]["lower"] if resistance_zones else max(highs[-20:]),
            "support_zones": support_zones, "resistance_zones": resistance_zones,
            "state": state, "candles_used": len(candles), "execution_enabled": False}


@app.get("/api/market-context")
def market_context(authorization: Optional[str] = Header(default=None),
                   readonly_token: Optional[str] = Header(default=None, alias="X-Elia-Quant-Readonly")):
    require_market_data_auth(authorization, readonly_token)
    return MARKET_DATA.fetch_market_context()


@app.get("/api/readiness")
def readiness(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    status = MARKET_DATA.status()
    quote_report = status.get("quotes") if isinstance(status.get("quotes"), dict) else {}
    candle_report = status.get("candles") if isinstance(status.get("candles"), dict) else {}
    symbols = {}
    for symbol in SYMBOLS:
        quote = quote_report.get(symbol) if isinstance(quote_report.get(symbol), dict) else {}
        frames = candle_report.get(symbol) if isinstance(candle_report.get(symbol), dict) else {}
        counts = {frame: int((frames.get(frame) or {}).get("count") or 0)
                  for frame in ("M5", "M15", "H1", "H4", "D1")}
        quote_ready = quote.get("state") == "FRESH"
        scalp_ready = quote_ready and counts["M5"] >= 60 and counts["M15"] >= 60
        swing_ready = quote_ready and counts["H1"] >= 60 and counts["H4"] >= 60 and counts["D1"] >= 60
        multi_day_ready = quote_ready and counts["H4"] >= 60 and counts["D1"] >= 60
        symbols[symbol] = {
            "quote_ready": quote_ready,
            "spread_pips": quote.get("spread_pips"),
            "scalp_ready": scalp_ready,
            "swing_ready": swing_ready,
            "multi_day_ready": multi_day_ready,
            "timeframes": {frame: {"bars": count, "closed_valid": count, "ready": count >= 60}
                           for frame, count in counts.items()},
            "scalp_blockers": [] if scalp_ready else ["قیمت تازه یا تاریخچه M5/M15 کافی نیست"],
            "swing_blockers": [] if swing_ready else ["قیمت تازه یا تاریخچه H1/H4/D1 کافی نیست"],
            "multi_day_blockers": [] if multi_day_ready else ["قیمت تازه یا تاریخچه H4/D1 کافی نیست"],
        }
    ready = status.get("state") == "READY" and all(x["quote_ready"] for x in symbols.values())
    return {
        "ready": ready,
        "analysis_ready": False,
        "message": ("داده بازار معتبر دریافت شده؛ موتورهای تحلیلی هنوز باید مستقل فعال و آزموده شوند."
                    if ready else "داده کامل و تازه برای هر سه جفت‌ارز هنوز تأیید نشده است."),
        "context": {"dxy": status.get("dxy") in ("FRESH", "PARTIAL"),
                    "news": status.get("news") == "READY"},
        "symbols": symbols,
        "data_valid": ready,
        "provider": "BiQuote",
        "execution_enabled": False,
    }

@app.get("/api/market-status")
def market_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    MARKET_DATA.fetch_quotes()
    status = MARKET_DATA.status()
    quotes = status.get("quotes") if isinstance(status.get("quotes"), dict) else {}
    fresh_quotes = sum(1 for symbol in SYMBOLS
                       if (quotes.get(symbol) or {}).get("state") == "FRESH")
    return {
        "generated_at_ms": int(time.time() * 1000),
        "provider": {"connected": fresh_quotes == len(SYMBOLS),
                     "started": True, "name": "BiQuote",
                     "state": status.get("state", "NOT_CHECKED")},
        "dxy": {"provider_status": {"status": status.get("dxy", "NOT_CHECKED")}},
        "news": {"status": status.get("news", "NOT_CHECKED"),
                 "source": "BiQuote Economic Calendar"},
        "quote_data": quotes,
        "read_only": True,
        "execution_enabled": False,
    }

@app.get("/api/release/readiness")
def release_readiness(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    checks = [
        {"label": "Backend API", "state": "PASS", "detail": "سرویس API پاسخ می‌دهد."},
        {"label": "احراز هویت", "state": "PASS" if ADMIN_USER and ADMIN_PASSWORD and TOKEN_SECRET else "BLOCKED",
         "detail": "تنظیمات ورود سرور بررسی شد."},
        {"label": "پایگاه داده", "state": "PASS", "detail": "SQLite در دسترس است؛ ماندگاری روی فضای ابری به دیسک پایدار نیاز دارد."},
        {"label": "داده زنده بازار", "state": "BLOCKED", "detail": "Adapter عمومی BiQuote پیاده‌سازی شده؛ Snapshot زنده، تازگی ۱۰ ثانیه‌ای و تاریخچه کندل باید در اجرای Railway تأیید شوند."},
        {"label": "هشت موتور مستقل", "state": "BLOCKED", "detail": "قرارداد هشت موتور ثبت شده؛ هویت تاریخی، نگاشت METHODها، پیاده‌سازی و سیاست تجمیع هنوز تأیید نشده‌اند."},
        {"label": "آزمون HTTPS عمومی", "state": "EXTERNAL", "detail": "پس از استقرار روی دامنه عمومی باید بررسی شود."},
        {"label": "اعلان Push", "state": "BLOCKED", "detail": "زیرساخت اعلان Push هنوز پیاده‌سازی نشده است."},
        {"label": "APK آنلاین", "state": "BLOCKED", "detail": "API origin واقعی HTTPS باید به ساخت اندروید تزریق و آزموده شود."},
    ]
    passed = sum(x["state"] == "PASS" for x in checks)
    return {"release_ready": False, "summary": {"passed": passed, "total": len(checks),
            "blocked": sum(x["state"] == "BLOCKED" for x in checks),
            "external_verification": sum(x["state"] == "EXTERNAL" for x in checks)}, "checks": checks}

static_dir = ROOT / "app" / "static"
if static_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="web")
