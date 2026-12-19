import hmac, os, json
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from app.signals import SignalStore
from app.research.director import ResearchDirector
from app.audit.daily import build_daily_audit
from app.core.scheduler import start_daily_audit, stop_scheduler

BASE=Path(__file__).resolve().parents[1]
load_dotenv(BASE/".env")
DB_PATH=BASE/"data"/"signals.sqlite3"
DB_PATH.parent.mkdir(parents=True,exist_ok=True)
STORE=SignalStore(str(DB_PATH))
DIRECTOR=ResearchDirector()
API_TOKEN=os.getenv("IMI_API_TOKEN","")
ENV=os.getenv("IMI_ENV","development")

def authorize(authorization: str | None):
    if ENV=="development" and not API_TOKEN:return
    supplied=(authorization or "").removeprefix("Bearer ").strip()
    if not API_TOKEN or not hmac.compare_digest(supplied,API_TOKEN):
        raise HTTPException(status_code=401,detail="Unauthorized")

app=FastAPI(title="Independent Market Intelligence",version="0.4.0",
    description="Independent shadow research. No broker connection and no trade execution.")

class SignalInput(BaseModel):
    family:str
    symbol:str
    direction:str
    reference_price:float|None=None
    entry_low:float|None=None
    entry_high:float|None=None
    stop_loss:float|None=None
    targets:list[float]=Field(default_factory=list)
    horizon:str="unspecified"
    probability:float|None=None
    data_status:str="UNVERIFIED"
    rationale:str=""
    source:str|None=None
    source_timestamp:str|None=None
    snapshot_id:str|None=None

@app.on_event("startup")
def startup():
    start_daily_audit(STORE)

@app.on_event("shutdown")
def shutdown():
    stop_scheduler()

@app.get("/health")
def health():
    return {"status":"ok","mode":"shadow_research","trading":"DISABLED",
            "market_data_provider":"NOT_CONFIGURED"}

@app.get("/",response_class=HTMLResponse)
def dashboard():
    return (BASE/"app"/"dashboard.html").read_text(encoding="utf-8")

@app.get("/api/signals")
def list_signals(family:str|None=Query(default=None),limit:int=Query(default=200,ge=1,le=500),
                 authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":STORE.list(family,limit)}

@app.post("/api/signals")
def create_signal(body:SignalInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:return STORE.add(body.model_dump())
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/run")
def run_research(authorization:str|None=Header(default=None)):
    authorize(authorization)
    # Research candidates are shadow-only; no automated directional promotion.
    return DIRECTOR.run()

@app.get("/api/audit/latest")
def latest_audit(authorization:str|None=Header(default=None)):
    authorize(authorization)
    report=build_daily_audit(STORE)
    audit_dir=BASE/"data"/"audits"
    audit_dir.mkdir(parents=True,exist_ok=True)
    (audit_dir/f'{report["audit_date"]}.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report

@app.patch("/api/signals/{signal_id}/status")
def update_signal(signal_id:str,status:str,note:str="",authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:result=STORE.update_status(signal_id,status,note)
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))
    if result is None:raise HTTPException(status_code=404,detail="Signal not found")
    return result
