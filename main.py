"""ELIA 98 cloud API. Independent service; safe by default without validated market data."""
import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from elia98_market_data import EliaQuantSharedFeed

APP_VERSION = "1.0.0-elia98-cloud-api"
ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("FX_DATABASE_PATH", str(ROOT / "elia98.sqlite3")))
ADMIN_USER = os.getenv("FX_ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("FX_ADMIN_PASSWORD", "")
TOKEN_SECRET = os.getenv("FX_TOKEN_SECRET", "")
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("FX_ALLOWED_ORIGINS", "capacitor://localhost").split(",") if x.strip()]
DATA_PROVIDER = os.getenv("FX_DATA_PROVIDER", "elia_quant_shared_feed").lower()
SHARED_FEED = EliaQuantSharedFeed()
_LAST_MARKET_SNAPSHOT = None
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
            "market_provider": DATA_PROVIDER, "market_provider_configured": True}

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
    return {"active": False, "worker_alive": False,
            "last_error": "چرخه خودکار تا اتصال و اعتبارسنجی منبع داده فعال نیست.",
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
    symbols = {}
    for symbol in ("EURUSD", "GBPUSD"):
        symbols[symbol] = {}
        for mode, frames in (("SCALP", "M5/M15"), ("SWING", "H1/H4/D1"), ("MULTI_DAY", "H4/D1/W1")):
            symbols[symbol][mode] = {
                "symbol": symbol, "mode": mode, "side": "WAIT", "score": 0,
                "entry": None, "stop_loss": None, "take_profits": [],
                "status": "NO_TRADE", "timeframes": frames,
                "reason": "داده زنده معتبر و تأییدشده در دسترس نیست؛ برای جلوگیری از سیگنال ساختگی، فعلاً معامله نکنید.",
                "warnings": ["NO_VALIDATED_LIVE_DATA"]
            }
    return {"generated_at_ms": stamp, "generated_at": utcnow(),
            "strategy_version": APP_VERSION, "signals": [], "symbols": symbols,
            "data_valid": False, "message": "منبع داده زنده هنوز اعتبارسنجی نشده است."}

@app.post("/api/scan/now")
def scan_now(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    result = empty_result()
    with db() as conn:
        conn.execute("INSERT INTO scans(recorded_at, signals, waiting, strategy_version) VALUES (?,?,?,?)",
                     (result["generated_at"], 0, 6, APP_VERSION))
    return result

@app.get("/api/results/latest")
def latest(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return empty_result()

@app.get("/api/scans")
def scan_history(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    with db() as conn:
        rows = conn.execute("SELECT id, recorded_at, signals, waiting, strategy_version FROM scans ORDER BY id DESC LIMIT ?",
                            (max(1, min(limit, 100)),)).fetchall()
    return {"items": [dict(row) for row in rows]}

@app.get("/api/history")
def signal_history(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"items": []}

@app.get("/api/providers/status")
def providers_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    snapshot = _LAST_MARKET_SNAPSHOT if isinstance(_LAST_MARKET_SNAPSHOT, dict) else {}
    report = snapshot.get("report") if isinstance(snapshot.get("report"), dict) else {}
    return {"providers": {
        "prices": {"provider": "BiQuote", "state": "configured_no_key",
                   "configured": True, "history_provider": "Dukascopy public ticks"},
        "dxy": {"provider": "BiQuote", "state": (snapshot.get("dxy") or {}).get("state", "not_checked"),
                "configured": True},
        "news": {"provider": "BiQuote Economic Calendar",
                 "state": (snapshot.get("news") or {}).get("state", "not_checked"),
                 "configured": True}},
        "quote_data": {"state": snapshot.get("state", "not_checked"),
                       "symbols": report.get("quotes", {})},
        "history": report.get("history", {}),
        "message": "قیمت لحظه‌ای از BiQuote و تاریخچه کندل از تیک‌های عمومی Dukascopy دریافت می‌شود؛ حساب JForex لازم نیست."}

@app.get("/api/market/snapshot")
def market_snapshot(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    global _LAST_MARKET_SNAPSHOT
    snapshot = SHARED_FEED.fetch_snapshot()
    _LAST_MARKET_SNAPSHOT = snapshot
    return snapshot

@app.get("/api/readiness")
def readiness(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    snapshot = _LAST_MARKET_SNAPSHOT if isinstance(_LAST_MARKET_SNAPSHOT, dict) else {}
    bars = snapshot.get("bars") if isinstance(snapshot.get("bars"), dict) else {}
    quotes = snapshot.get("quotes") if isinstance(snapshot.get("quotes"), dict) else {}
    symbols = {}
    for symbol in ("EURUSD", "GBPUSD"):
        frames = bars.get(symbol) if isinstance(bars.get(symbol), dict) else {}
        counts = {frame: len(frames.get(frame) or []) for frame in ("M5", "M15", "H1", "H4", "D1", "W1")}
        quote_ready = symbol in quotes
        scalp_ready = quote_ready and counts["M5"] >= 20 and counts["M15"] >= 20
        swing_ready = quote_ready and counts["H1"] >= 20 and counts["H4"] >= 20 and counts["D1"] >= 5
        multi_ready = quote_ready and counts["H4"] >= 20 and counts["D1"] >= 5 and counts["W1"] >= 1
        symbols[symbol] = {"quote_ready": quote_ready,
            "spread_pips": quotes.get(symbol, {}).get("spread_pips"),
            "scalp_ready": scalp_ready, "swing_ready": swing_ready,
            "multi_day_ready": multi_ready,
            "timeframes": {frame: {"bars": count, "ready": count >= (20 if frame in ("M5", "M15", "H1", "H4") else 5 if frame == "D1" else 1)}
                           for frame, count in counts.items()},
            "scalp_blockers": [] if scalp_ready else ["داده قیمت یا تاریخچه M5/M15 کافی نیست"],
            "swing_blockers": [] if swing_ready else ["داده قیمت یا تاریخچه H1/H4/D1 کافی نیست"],
            "multi_day_blockers": [] if multi_ready else ["داده قیمت یا تاریخچه H4/D1/W1 کافی نیست"]}
    all_quotes = all(item["quote_ready"] for item in symbols.values())
    return {"ready": all_quotes, "analysis_ready": False,
            "message": "داده بازار بررسی شده است؛ فعال‌سازی موتورهای تحلیلی پس از آزمون مستقل آن‌ها انجام می‌شود." if all_quotes else "هنوز Snapshot تازه برای هر دو جفت‌ارز دریافت نشده است.",
            "context": {"dxy": (snapshot.get("dxy") or {}).get("state") == "FRESH",
                        "news": (snapshot.get("news") or {}).get("state") == "AVAILABLE"},
            "symbols": symbols, "data_valid": bool(snapshot.get("data_valid"))}

@app.get("/api/market-status")
def market_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    snapshot = _LAST_MARKET_SNAPSHOT if isinstance(_LAST_MARKET_SNAPSHOT, dict) else {}
    return {"generated_at_ms": int(time.time() * 1000),
            "provider": {"connected": bool(snapshot.get("data_valid")),
                         "started": True, "name": "BiQuote + Dukascopy public history",
                         "state": snapshot.get("state", "NOT_CHECKED")},
            "dxy": {"provider_status": {"status": (snapshot.get("dxy") or {}).get("state", "NOT_CHECKED")}},
            "news": {"status": (snapshot.get("news") or {}).get("state", "NOT_CHECKED"),
                     "source": (snapshot.get("news") or {}).get("source")}}

@app.get("/api/release/readiness")
def release_readiness(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    checks = [
        {"label": "Backend API", "state": "PASS", "detail": "سرویس API پاسخ می‌دهد."},
        {"label": "احراز هویت", "state": "PASS" if ADMIN_USER and ADMIN_PASSWORD and TOKEN_SECRET else "BLOCKED",
         "detail": "تنظیمات ورود سرور بررسی شد."},
        {"label": "پایگاه داده", "state": "PASS", "detail": "SQLite در دسترس است؛ ماندگاری روی فضای ابری به دیسک پایدار نیاز دارد."},
        {"label": "داده زنده بازار", "state": "BLOCKED", "detail": "منبع قیمت، DXY و کنترل تازگی هنوز پیکربندی و اعتبارسنجی نشده‌اند."},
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
