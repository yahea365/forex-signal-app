import hmac, os, json
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from app.signals import SignalStore
from app.research.director import ResearchDirector
from app.research.evaluation import evaluate_walk_forward
from app.research.registry import ExperimentRegistry
from app.data.snapshot_registry import SnapshotRegistry, SnapshotConflict
from app.research.optimizer import next_parameter_generation
from app.research.specialists import review_research_case
from app.research.central_brain import run_central_brain
from app.research.central_brain import behavioral_path_projection
from app.research.performance_memory import PerformanceMemoryStore, summarize_performance
from app.research.adaptive_memory import summarize_adaptive_memory
from app.research.session_tool_audit import audit_session_tools
from app.research.forecast_outcome_ledger import ForecastOutcomeLedger, propose_research_from_path_errors
from app.research.directional_audit import summarize_directional_outcomes
from app.research.phase_timing_store import PhaseTimingStore
from app.audit.daily import build_daily_audit
from app.core.scheduler import start_daily_audit, stop_scheduler

BASE=Path(__file__).resolve().parents[1]
load_dotenv(BASE/".env")
DATA_DIR=BASE/"data"
DATA_DIR.mkdir(parents=True,exist_ok=True)
DB_PATH=DATA_DIR/"signals.sqlite3"
STORE=SignalStore(str(DB_PATH))
EXPERIMENTS=ExperimentRegistry(str(DATA_DIR/"experiments.sqlite3"))
SNAPSHOTS=SnapshotRegistry(str(DATA_DIR/"snapshots.sqlite3"))
PERFORMANCE_MEMORY=PerformanceMemoryStore(str(DATA_DIR/"performance_memory.sqlite3"))
FORECAST_LEDGER=ForecastOutcomeLedger(str(DATA_DIR/"forecast_outcomes.sqlite3"))
PHASE_TIMING=PhaseTimingStore(str(DATA_DIR/"phase_timing.sqlite3"))
DIRECTOR=ResearchDirector()
API_TOKEN=os.getenv("IMI_API_TOKEN","")
ENV=os.getenv("IMI_ENV","development")

def authorize(authorization: str | None):
    if ENV=="development" and not API_TOKEN:return
    supplied=(authorization or "").removeprefix("Bearer ").strip()
    if not API_TOKEN or not hmac.compare_digest(supplied,API_TOKEN):
        raise HTTPException(status_code=401,detail="Unauthorized")

@asynccontextmanager
async def lifespan(app):
    start_daily_audit(STORE,EXPERIMENTS,SNAPSHOTS)
    yield
    stop_scheduler()

app=FastAPI(title="Independent Market Intelligence",version="0.5.0",
    description="Independent shadow research. No broker connection and no trade execution.",
    lifespan=lifespan)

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

class SnapshotInput(BaseModel):
    symbol:str
    timeframe:str
    source:str
    source_timestamp:str
    snapshot_id:str
    candles:list[dict]=Field(min_length=120,max_length=200000)

class CentralBrainInput(BaseModel):
    snapshots:dict[str,list[dict]]
    max_candidates:int=Field(default=12,ge=1,le=12)
    specialist_inputs:dict[str,dict]=Field(default_factory=dict)

class PerformanceMemoryInput(BaseModel):
    observations:list[dict]=Field(default_factory=list,max_length=50000)
    min_sample:int=Field(default=100,ge=30,le=10000)

class ForecastSnapshotInput(BaseModel):
    record:dict

class SpecialistForecastBatchInput(BaseModel):
    records:list[dict]=Field(min_length=1,max_length=500)

class ForecastOutcomeInput(BaseModel):
    forecast_id:str
    future_candles:list[dict]=Field(min_length=1,max_length=10000)

class PhaseForecastInput(BaseModel):
    record:dict

class PhaseTimingEvaluationInput(BaseModel):
    forecast_id:str
    future_candles:list[dict]=Field(min_length=1,max_length=10000)

class StoredEvaluationInput(BaseModel):
    spread_bps:float=Field(ge=0,le=100)
    commission_bps:float=Field(ge=0,le=100)
    slippage_bps:float=Field(ge=0,le=100)
    swap_bps:float=Field(ge=0,le=100)
    folds:int=Field(default=3,ge=2,le=8)
    min_oos_trades:int=Field(default=30,ge=1,le=10000)

class EvaluationInput(BaseModel):
    symbol:str
    timeframe:str
    source:str
    source_timestamp:str
    snapshot_id:str
    candles:list[dict]=Field(min_length=120,max_length=200000)
    spread_bps:float=Field(ge=0,le=100)
    commission_bps:float=Field(ge=0,le=100)
    slippage_bps:float=Field(ge=0,le=100)
    swap_bps:float=Field(ge=0,le=100)
    folds:int=Field(default=3,ge=2,le=8)
    min_oos_trades:int=Field(default=30,ge=1,le=10000)

@app.get("/health")
def health():
    return {"status":"ok","mode":"shadow_research","trading":"DISABLED",
            "market_data_provider":"NOT_CONFIGURED","walk_forward_evaluator":"AVAILABLE"}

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
    return DIRECTOR.run()

@app.post("/api/research/central-brain")
def run_central_market_brain(body:CentralBrainInput,authorization:str|None=Header(default=None)):
    """Adaptive multi-pair, four-family shadow analysis with future-path scenarios."""
    authorize(authorization)
    try:
        result=run_central_brain(body.snapshots,body.max_candidates,body.specialist_inputs)
        # Read-only historical memory is exposed to the central brain for review;
        # it never changes candidate scores, thresholds, or selection.
        result["adaptive_memory_context"]=summarize_adaptive_memory(
            FORECAST_LEDGER.list_outcomes(10000),min_sample=30)
        result["adaptive_memory_policy"]="READ_ONLY_CONTEXT; NO_AUTOMATIC_DECISION_OR_POLICY_UPDATE"
        result["session_tool_audit_context"]=audit_session_tools(
            PERFORMANCE_MEMORY.list(50000), min_sample=100)
        result["tool_selection_policy"]="READ_ONLY_RESEARCH_ADVISORY; NO_AUTOMATIC_TOOL_SWITCH"
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/performance-memory")
def performance_memory(body:PerformanceMemoryInput,authorization:str|None=Header(default=None)):
    """Append closed outcomes to the isolated ledger and return the submitted batch summary."""
    authorize(authorization)
    try:
        write_result=PERFORMANCE_MEMORY.add_many(body.observations)
        batch_summary=summarize_performance(body.observations,body.min_sample)
        return {"storage":write_result,"batch_summary":batch_summary,
                "persistence":"APPEND_ONLY_SQLITE","promotion":"DISABLED"}
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/research/performance-memory")
def read_performance_memory(min_sample:int=Query(default=100,ge=30,le=10000),
                            limit:int=Query(default=50000,ge=1,le=50000),
                            authorization:str|None=Header(default=None)):
    """Read the persistent descriptive ledger; no automatic policy adaptation."""
    authorize(authorization)
    try:
        observations=PERFORMANCE_MEMORY.list(limit)
        return summarize_performance(observations,min_sample)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/session-tool-audit")
def read_session_tool_audit(
        min_sample:int=Query(default=100,ge=30,le=10000),
        limit:int=Query(default=50000,ge=1,le=50000),
        authorization:str|None=Header(default=None)):
    """Audit supplied closed-trade tool performance by family/session/regime; never auto-switch."""
    authorize(authorization)
    try:
        observations=PERFORMANCE_MEMORY.list(limit)
        return audit_session_tools(observations,min_sample)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/adaptive-memory")
def read_adaptive_memory(
        min_sample:int=Query(default=30,ge=30,le=10000),
        limit:int=Query(default=10000,ge=1,le=10000),
        authorization:str|None=Header(default=None)):
    """Read context-isolated directional memory from closed forecasts only."""
    authorize(authorization)
    try:
        outcomes=FORECAST_LEDGER.list_outcomes(limit)
        return summarize_adaptive_memory(outcomes,min_sample)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/forecast-ledger")
def record_forecast(body:ForecastSnapshotInput,authorization:str|None=Header(default=None)):
    """Record an immutable point-in-time forecast snapshot for later path review."""
    authorize(authorization)
    try:
        return FORECAST_LEDGER.add_forecast(body.record)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/specialist-forecasts")
def record_independent_specialist_forecasts(body:SpecialistForecastBatchInput,
                                             authorization:str|None=Header(default=None)):
    """Persist only genuinely supplied per-specialist views; neutral/unknown views are abstentions."""
    authorize(authorization)
    registered={"PRICE_STRUCTURE","MACROECONOMICS","NEWS_AND_EVENTS",
                "LIQUIDITY_MICROSTRUCTURE","QUANTITATIVE_STATISTICS",
                "ADAPTIVE_MARKET_BEHAVIOR"}
    prepared=[]
    try:
        # Validate the entire batch before writing any row, avoiding partial batches.
        for supplied in body.records:
            if not isinstance(supplied,dict):
                raise ValueError("each specialist record must be an object")
            record=dict(supplied)
            specialist=str(record.get("specialist_id") or "").strip().upper()
            view=str(record.get("directional_view") or "UNKNOWN").strip().upper()
            if specialist not in registered:
                raise ValueError("each record must identify one registered specialist")
            if view not in {"BUY","SELL","NEUTRAL","UNKNOWN"}:
                raise ValueError("directional_view must be BUY, SELL, NEUTRAL or UNKNOWN")
            record["specialist_id"]=specialist
            record["specialist_directional_view"]=view
            record["specialist_abstained"]=view in {"NEUTRAL","UNKNOWN"}
            record["expected_path_direction"]=("UP" if view=="BUY" else
                "DOWN" if view=="SELL" else None)
            record.pop("directional_view",None)
            prepared.append(record)
        results=FORECAST_LEDGER.add_forecasts(prepared)
        return {"mode":"INDEPENDENT_SPECIALIST_FORECAST_LEDGER",
                "submitted":len(results),"inserted":sum(x["inserted"] for x in results),
                "records":results,
                "attribution_policy":"ONE_RECORD_ONE_ORIGINATING_SPECIALIST; NO_SHARED_OUTPUT_ATTRIBUTION",
                "abstentions_are_directionally_unscored":True,"promotion":"DISABLED"}
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/forecast-ledger/close")
def close_forecast_path(body:ForecastOutcomeInput,authorization:str|None=Header(default=None)):
    """Close/evaluate a forecast only after its full future OHLC horizon is available."""
    authorize(authorization)
    try:
        return FORECAST_LEDGER.close_forecast(body.forecast_id,body.future_candles)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/research/forecast-ledger")
def read_forecast_ledger(limit:int=Query(default=1000,ge=1,le=10000),
                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    outcomes=FORECAST_LEDGER.list_outcomes(limit)
    return {"forecasts":FORECAST_LEDGER.list_forecasts(limit),
            "outcomes":outcomes,
            "error_hypotheses":propose_research_from_path_errors(outcomes),
            "mode":"DELAYED_PATH_RESEARCH_ONLY","promotion":"DISABLED"}

@app.get("/api/research/forecast-ledger/directional-audit")
def read_forecast_directional_audit(
        min_sample:int=Query(default=100,ge=30,le=10000),
        limit:int=Query(default=10000,ge=1,le=10000),
        authorization:str|None=Header(default=None)):
    """Audit closed forecast direction labels with uncertainty; not trade win-rate."""
    authorize(authorization)
    try:
        outcomes=FORECAST_LEDGER.list_outcomes(limit)
        return summarize_directional_outcomes(outcomes,min_sample)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))



@app.post("/api/research/phase-timing/forecasts")
def record_phase_forecast(body:PhaseForecastInput,authorization:str|None=Header(default=None)):
    """Store explicit issue-time target/invalidation geometry immutably."""
    authorize(authorization)
    try:
        return PHASE_TIMING.add_forecast(body.record)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/phase-timing/evaluate")
def evaluate_phase_forecast(body:PhaseTimingEvaluationInput,authorization:str|None=Header(default=None)):
    """Evaluate target/invalidation touch timing after the complete OHLC horizon."""
    authorize(authorization)
    try:
        return PHASE_TIMING.evaluate(body.forecast_id,body.future_candles)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/research/phase-timing")
def read_phase_timing(limit:int=Query(default=1000,ge=1,le=10000),
                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"forecasts":PHASE_TIMING.list_forecasts(limit),
            "outcomes":PHASE_TIMING.list_outcomes(limit),
            "mode":"PHASE_TIMING_DESCRIPTIVE_RESEARCH_ONLY",
            "probabilities":None,"operational_update":"DISABLED"}

@app.post("/api/research/specialists/review")
def review_with_specialists(case:dict,authorization:str|None=Header(default=None)):
    """Run six independent evidence reviewers; passing never enables deployment."""
    authorize(authorization)
    try:
        return review_research_case(case)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/snapshots")
def save_market_snapshot(body:SnapshotInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:return SNAPSHOTS.save(body.model_dump())
    except SnapshotConflict as exc:raise HTTPException(status_code=409,detail=str(exc))
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/research/snapshots")
def list_market_snapshots(limit:int=Query(default=100,ge=1,le=500),
                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":SNAPSHOTS.list(limit)}

@app.get("/api/research/snapshots/{snapshot_id}")
def get_market_snapshot(snapshot_id:str,authorization:str|None=Header(default=None)):
    authorize(authorization)
    item=SNAPSHOTS.get(snapshot_id)
    if item is None:raise HTTPException(status_code=404,detail="Snapshot not found")
    return item

@app.post("/api/research/snapshots/{snapshot_id}/evaluate")
def evaluate_stored_snapshot(snapshot_id:str,body:StoredEvaluationInput,
                             authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:raise HTTPException(status_code=404,detail="Snapshot not found")
    results=[]
    history=EXPERIMENTS.list(limit=500)
    try:
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
            candidates=next_parameter_generation(family,history)
            costs={"spread_bps":body.spread_bps,"commission_bps":body.commission_bps,
                   "slippage_bps":body.slippage_bps,"swap_bps":body.swap_bps}
            result=evaluate_walk_forward(snapshot,family,cost_bps=sum(costs.values()),
                min_oos_trades=body.min_oos_trades,folds=body.folds,cost_components=costs,
                parameter_candidates=candidates)
            results.append(EXPERIMENTS.save(result))
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))
    return {"mode":"stored_snapshot_walk_forward_research","snapshot_id":snapshot_id,
            "checksum_sha256":snapshot["checksum_sha256"],"promotion":"DISABLED","results":results}

@app.post("/api/research/evaluate")
def evaluate_research(body:EvaluationInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=body.model_dump()
    results=[]
    history=EXPERIMENTS.list(limit=500)
    try:
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
            candidates=next_parameter_generation(family,history)
            costs={"spread_bps":body.spread_bps,"commission_bps":body.commission_bps,
                   "slippage_bps":body.slippage_bps,"swap_bps":body.swap_bps}
            total_cost=sum(costs.values())
            result=evaluate_walk_forward(snapshot,family,cost_bps=total_cost,
                min_oos_trades=body.min_oos_trades,folds=body.folds,cost_components=costs,
                parameter_candidates=candidates)
            results.append(EXPERIMENTS.save(result))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    return {"mode":"isolated_walk_forward_research","promotion":"DISABLED",
            "results":results}

@app.get("/api/research/experiments")
def list_experiments(limit:int=Query(default=100,ge=1,le=500),
                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":EXPERIMENTS.list(limit)}

@app.get("/api/audit/latest")
def latest_audit(authorization:str|None=Header(default=None)):
    authorize(authorization)
    report=build_daily_audit(STORE,experiment_store=EXPERIMENTS)
    audit_dir=DATA_DIR/"audits"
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
