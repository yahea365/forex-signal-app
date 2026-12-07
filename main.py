import base64, hashlib, hmac, json, os, secrets, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

APP_VERSION = "0.1.0-cloud-bootstrap"
ROOT = Path(__file__).resolve().parent
ADMIN_USER = os.getenv("FX_ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("FX_ADMIN_PASSWORD", "")
TOKEN_SECRET = os.getenv("FX_TOKEN_SECRET", "")
DATA_PROVIDER = os.getenv("FX_DATA_PROVIDER", "disabled").lower()
app = FastAPI(title="Elia Trade API", version=APP_VERSION)
state = {"active": False, "started_at": None, "last_scan": None}
scans = []
signals = []

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def token_for(username: str, expires: int) -> str:
    payload = base64.urlsafe_b64encode(f"{username}:{expires}".encode()).decode().rstrip("=")
    signature = hmac.new(TOKEN_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature

def verify_token(authorization: Optional[str]):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "برای استفاده از این بخش وارد حساب شوید.")
    if not TOKEN_SECRET:
        raise HTTPException(503, "تنظیم امنیتی سرور کامل نشده است.")
    token = authorization[7:].strip()
    try:
        payload, signature = token.rsplit(".", 1)
        expected = hmac.new(TOKEN_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode()
        username, expires = raw.rsplit(":", 1)
        if int(expires) < int(time.time()) or username != ADMIN_USER:
            raise ValueError()
        return username
    except Exception:
        raise HTTPException(401, "نشست نامعتبر یا منقضی شده است.")

def require_auth(authorization: Optional[str]):
    return verify_token(authorization)

class LoginBody(BaseModel):
    username: str
    password: str

@app.get("/api/health")
def health():
    return {"ok": True, "service": "elia-trade-api", "version": APP_VERSION, "timestamp": utcnow(),
            "data_provider": DATA_PROVIDER, "backend_configured": bool(TOKEN_SECRET)}

@app.post("/api/auth/login")
def login(body: LoginBody):
    if not ADMIN_USER or not ADMIN_PASSWORD or not TOKEN_SECRET:
        raise HTTPException(503, "ورود هنوز توسط مدیر سرور پیکربندی نشده است.")
    valid_user = hmac.compare_digest(body.username, ADMIN_USER)
    valid_password = hmac.compare_digest(body.password, ADMIN_PASSWORD)
    if not (valid_user and valid_password):
        raise HTTPException(401, "نام کاربری یا گذرواژه نادرست است.")
    return {"access_token": token_for(body.username, int(time.time()) + 8 * 3600), "token_type": "bearer", "expires_in": 28800}

@app.post("/api/auth/logout")
def logout(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    # Tokens are short-lived and stateless; the client discards its token on logout.
    return {"ok": True, "message": "از حساب خارج شدید."}

@app.get("/api/scan/status")
def scan_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"active": state["active"], "started_at": state["started_at"], "last_scan": state["last_scan"]}

@app.post("/api/scan/start")
def scan_start(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    state["active"] = True
    state["started_at"] = utcnow()
    return {"ok": True, "message": "چرخه بررسی فعال شد؛ تا زمان تأیید منبع داده، هیچ سیگنالی صادر نمی‌شود."}

@app.post("/api/scan/stop")
def scan_stop(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    state["active"] = False
    return {"ok": True, "message": "چرخه بررسی متوقف شد."}

def empty_result():
    stamp = int(time.time() * 1000)
    symbols = {}
    for symbol in ("EURUSD", "GBPUSD"):
        for mode, frames in (("SCALP", "M5/M15"), ("SWING", "H1/H4/D1")):
            key = f"{symbol}_{mode}"
            symbols[key] = {"symbol": symbol, "mode": mode, "side": "WAIT", "score": 0,
                            "entry": None, "stop_loss": None, "take_profit": None,
                            "status": "NO_TRADE", "timeframes": frames,
                            "reason": "منبع داده زنده معتبر و تأییدشده پیکربندی نشده است؛ برای جلوگیری از سیگنال ساختگی، فعلاً معامله نکنید."}
    return {"generated_at_ms": stamp, "generated_at": utcnow(), "strategy_version": APP_VERSION,
            "signals": [], "symbols": symbols, "data_valid": False}

@app.post("/api/scan/now")
def scan_now(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    result = empty_result()
    state["last_scan"] = result["generated_at"]
    scans.insert(0, {"id": len(scans) + 1, "recorded_at": result["generated_at"], "signals": 0,
                     "waiting": 4, "strategy_version": APP_VERSION})
    del scans[100:]
    return result

@app.get("/api/results/latest")
def latest(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return empty_result()

@app.get("/api/scans")
def scan_history(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"items": scans[:max(1, min(limit, 100))]}

@app.get("/api/history")
def signal_history(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"items": signals[:max(1, min(limit, 100))]}

@app.get("/api/providers/status")
def providers_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    configured = DATA_PROVIDER not in ("", "disabled", "none")
    return {"providers": [{"name": DATA_PROVIDER, "configured": configured, "healthy": False,
                           "status": "NOT_VALIDATED" if configured else "NOT_CONFIGURED",
                           "detail": "تا دریافت داده زنده، کنترل تازگی، اسپرد و آزمون پیوسته، منبع برای صدور سیگنال تأیید نمی‌شود."}],
            "ready": False}

@app.get("/api/readiness")
def readiness(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"ready": False, "checks": [{"name": "live_market_data", "passed": False,
            "detail": "منبع داده زنده هنوز پیکربندی و اعتبارسنجی نشده است."}]}

@app.get("/api/market-status")
def market_status(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    return {"generated_at_ms": int(time.time()*1000), "symbols": {},
            "detail": "وضعیت بازار تا اتصال منبع داده قابل تأیید نیست."}

@app.get("/api/release/readiness")
def release_readiness(authorization: Optional[str] = Header(default=None)):
    require_auth(authorization)
    checks = [
        {"label": "Backend API", "state": "PASS", "detail": "سرویس API پاسخ می‌دهد."},
        {"label": "احراز هویت", "state": "PASS" if ADMIN_USER and ADMIN_PASSWORD and TOKEN_SECRET else "BLOCKED",
         "detail": "تنظیمات ورود سرور بررسی شد."},
        {"label": "داده زنده بازار", "state": "BLOCKED", "detail": "منبع داده باید پیکربندی و با داده واقعی آزمایش شود."},
        {"label": "آزمون خارجی HTTPS", "state": "EXTERNAL", "detail": "پس از استقرار روی دامنه عمومی باید بررسی شود."},
        {"label": "اعلان Push", "state": "BLOCKED", "detail": "زیرساخت Push هنوز پیاده‌سازی نشده است."},
        {"label": "APK آنلاین", "state": "BLOCKED", "detail": "باید API origin واقعی HTTPS به ساخت اندروید تزریق و APK آزمون شود."},
    ]
    passed = sum(x["state"] == "PASS" for x in checks)
    return {"release_ready": False, "summary": {"passed": passed, "total": len(checks),
            "blocked": sum(x["state"] == "BLOCKED" for x in checks),
            "external_verification": sum(x["state"] == "EXTERNAL" for x in checks)}, "checks": checks}

# Serve the same-origin web app after API routes are registered.
static_dir = ROOT / "app" / "static"
if static_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="web")
