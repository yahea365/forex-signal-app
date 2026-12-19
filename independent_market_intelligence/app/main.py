import hmac, os, json, hashlib
from datetime import datetime, timezone, timedelta
from uuid import uuid4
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
from app.data.providers.adapters import (TwelveDataFxProvider, FinnhubCalendarNewsProvider, OfficialReleaseFeedProvider, FREDMacroRatesProvider, BrokerQuoteHttpProvider, ProviderNotConfigured, ProviderRequestError)
from app.research.optimizer import next_parameter_generation
from app.research.specialists import review_research_case
from app.research.central_brain import run_central_brain
from app.research.family_timeframe_router import run_family_timeframe_analysis
from app.research.central_brain import behavioral_path_projection
from app.research.forecast_horizons import build_family_horizons
from app.research.performance_memory import PerformanceMemoryStore, summarize_performance
from app.research.research_need_detector import detect_research_needs
from app.research.need_driven_inventor import invent_from_need_report
from app.research.evaluator_feedback import EvaluatorFeedbackStore
from app.research.shadow_review_queue import ShadowReviewQueue
from app.research.shadow_review_results import ShadowReviewResults
from app.research.research_need_store import ResearchNeedStore
from app.research.bounded_research_orchestrator import run_bounded_research_cycle
from app.research.forecast_error_diagnostics import build_forecast_error_diagnostics
from app.research.tool_hypothesis_registry import ToolHypothesisRegistry
from app.research.adaptive_memory import summarize_adaptive_memory
from app.research.session_tool_audit import audit_session_tools
from app.research.adaptive_tool_selection import recommend_session_tool_challengers
from app.research.tool_invention import invent_tool_candidates, evaluate_tool_spec
from app.research.tool_qualification_index import calculate_tool_qualification_index
from app.research.tool_evidence_evaluator import evaluate_tool_evidence
from app.research.walk_forward_replay import replay_tool_specs
from app.research.market_feature_extractor import build_feature_timeline
from app.research.snapshot_research_cycle import run_snapshot_research_cycle
from app.research.vigilance import start_research_vigilance, stop_research_vigilance
from app.research.tool_comparison_registry import ToolComparisonRegistry
from app.research.forecast_outcome_ledger import ForecastOutcomeLedger, propose_research_from_path_errors
from app.research.directional_audit import summarize_directional_outcomes
from app.research.evidence_provenance import verify_evidence_batch
from app.research.event_observation_ledger import EventObservationLedger
from app.research.publication_evidence import has_source_attested_publication
from app.research.publication_matching import attach_official_release_evidence
from app.research.event_reaction_study import study_event_reactions
from app.research.trade_execution_ledger import TradeExecutionLedger
from app.research.preregistration import PreregistrationRegistry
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
EXECUTION_LEDGER=TradeExecutionLedger(str(DATA_DIR/"execution_trades.sqlite3"))
PREREGISTRATIONS=PreregistrationRegistry(str(DATA_DIR/"preregistered_protocols.sqlite3"))
TOOL_COMPARISONS=ToolComparisonRegistry(str(DATA_DIR/"tool_comparisons.sqlite3"))
EVALUATOR_FEEDBACK=EvaluatorFeedbackStore(str(DATA_DIR/"evaluator_feedback.sqlite3"))
SHADOW_REVIEW_QUEUE=ShadowReviewQueue(str(DATA_DIR/"shadow_review_queue.sqlite3"))
SHADOW_REVIEW_RESULTS=ShadowReviewResults(str(DATA_DIR/"shadow_review_results.sqlite3"))
RESEARCH_NEEDS=ResearchNeedStore(str(DATA_DIR/"research_needs.sqlite3"))
TOOL_HYPOTHESES=ToolHypothesisRegistry(str(DATA_DIR/"tool_hypotheses.sqlite3"))
PHASE_TIMING=PhaseTimingStore(str(DATA_DIR/"phase_timing.sqlite3"))
EVENT_OBSERVATIONS=EventObservationLedger(str(DATA_DIR/"event_observations.sqlite3"))
TWELVE_DATA=TwelveDataFxProvider()
FINNHUB=FinnhubCalendarNewsProvider()
OFFICIAL_RELEASES=OfficialReleaseFeedProvider()
FRED_MACRO=FREDMacroRatesProvider()
BROKER_QUOTES=BrokerQuoteHttpProvider()
DIRECTOR=ResearchDirector()
API_TOKEN=os.getenv("IMI_API_TOKEN","")
ENV=os.getenv("IMI_ENV","development")

def authorize(authorization: str | None):
    if ENV=="development" and not API_TOKEN:return
    supplied=(authorization or "").removeprefix("Bearer ").strip()
    if not API_TOKEN or not hmac.compare_digest(supplied,API_TOKEN):
        raise HTTPException(status_code=401,detail="Unauthorized")

VIGILANCE_HANDLE=None

@asynccontextmanager
async def lifespan(app):
    global VIGILANCE_HANDLE
    start_daily_audit(STORE,EXPERIMENTS,SNAPSHOTS)
    VIGILANCE_HANDLE=start_research_vigilance(
        TWELVE_DATA,SNAPSHOTS,PERFORMANCE_MEMORY,RESEARCH_NEEDS,
        TOOL_HYPOTHESES,EVALUATOR_FEEDBACK,DATA_DIR,
    )
    yield
    stop_research_vigilance(VIGILANCE_HANDLE)
    VIGILANCE_HANDLE=None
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
    timestamp_semantics:str|None=None
    dxy_snapshot_id:str|None=None

class CentralBrainInput(BaseModel):
    snapshots:dict[str,list[dict]]
    max_candidates:int=Field(default=12,ge=1,le=12)
    specialist_inputs:dict[str,dict]=Field(default_factory=dict)

class CentralBrainIssueInput(CentralBrainInput):
    snapshot_metadata:dict[str,dict]
    max_source_age_seconds:int=Field(default=900,ge=1,le=86400)

class PerformanceMemoryInput(BaseModel):
    observations:list[dict]=Field(default_factory=list,max_length=50000)
    min_sample:int=Field(default=100,ge=30,le=10000)

class ForecastSnapshotInput(BaseModel):
    record:dict

class PreregistrationInput(BaseModel):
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

@app.post("/api/research/central-brain/family-timeframes")
def run_family_timeframe_brain(body:dict,authorization:str|None=Header(default=None)):
    """Analyze each family from its own immutable timeframe snapshot; shadow only."""
    authorize(authorization)
    try:
        return run_family_timeframe_analysis(
            family_snapshots=body.get("family_snapshots"),
            snapshot_metadata=body.get("snapshot_metadata"),
            max_candidates=body.get("max_candidates",12),
            specialist_inputs=body.get("specialist_inputs",{}),
            dxy_snapshots=body.get("dxy_snapshots"),
        )
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/central-brain")
def run_central_market_brain(body:CentralBrainInput,authorization:str|None=Header(default=None)):
    """Adaptive multi-pair, four-family shadow analysis with future-path scenarios."""
    authorize(authorization)
    try:
        result=run_central_brain(body.snapshots,body.max_candidates,body.specialist_inputs)
        # Read-only historical memory is exposed to the central brain for review;
        # it never changes candidate scores, thresholds, or selection.
        closed_outcomes=FORECAST_LEDGER.list_outcomes(10000)
        result["adaptive_memory_context"]=summarize_adaptive_memory(
            closed_outcomes,min_sample=30)
        final_decision_outcomes=[row for row in closed_outcomes
            if row.get("decision_owner")=="IMI_FINAL_EVIDENCE_ARBITER"]
        result["final_decision_self_audit"]=summarize_adaptive_memory(
            final_decision_outcomes,min_sample=30)
        result["final_decision_self_audit"]["scope"]="IMI_FINAL_EVIDENCE_ARBITER_ONLY"
        result["adaptive_memory_policy"]="READ_ONLY_CONTEXT; NO_AUTOMATIC_DECISION_OR_POLICY_UPDATE"
        result["session_tool_audit_context"]=audit_session_tools(
            PERFORMANCE_MEMORY.list(50000), min_sample=100)
        result["tool_selection_policy"]="READ_ONLY_RESEARCH_ADVISORY; NO_AUTOMATIC_TOOL_SWITCH"
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/central-brain/issue")
def issue_final_brain_decisions(body:CentralBrainIssueInput,
                                authorization:str|None=Header(default=None)):
    """Run the final arbiter and freeze all four family decisions for delayed self-audit."""
    authorize(authorization)
    try:
        analysis=run_central_brain(body.snapshots,body.max_candidates,body.specialist_inputs)
        now=datetime.now(timezone.utc)
        metadata_by_symbol={str(key).upper():value for key,value in body.snapshot_metadata.items()}
        if set(metadata_by_symbol) != {str(key).upper() for key in body.snapshots}:
            raise ValueError("snapshot_metadata must be supplied for every and only supplied symbol")
        horizons_by_symbol={}
        records=[]
        need_diagnostics=[]
        for raw_symbol,candles in body.snapshots.items():
            symbol=str(raw_symbol).upper()
            meta=metadata_by_symbol[symbol]
            required=("data_source","data_version","timeframe","source_timestamp","snapshot_id")
            if any(not isinstance(meta.get(key),str) or not meta[key].strip() for key in required):
                raise ValueError(f"{symbol} requires data_source, data_version, timeframe, source_timestamp and snapshot_id")
            source_time=datetime.fromisoformat(meta["source_timestamp"].replace("Z","+00:00"))
            if source_time.tzinfo is None or source_time.utcoffset() is None:
                raise ValueError(f"{symbol} source_timestamp must be timezone-aware")
            last_ts=candles[-1].get("timestamp")
            candle_time=(datetime.fromtimestamp(float(last_ts),timezone.utc)
                         if isinstance(last_ts,(int,float)) and not isinstance(last_ts,bool)
                         else datetime.fromisoformat(str(last_ts).replace("Z","+00:00")))
            if candle_time.tzinfo is None or candle_time.utcoffset() is None:
                raise ValueError(f"{symbol} latest candle timestamp must be timezone-aware")
            if abs((source_time-candle_time).total_seconds()) > 1:
                raise ValueError(f"{symbol} source_timestamp must match the latest candle timestamp")
            age=(now-source_time).total_seconds()
            if age < -60 or age > body.max_source_age_seconds:
                raise ValueError(f"{symbol} snapshot is stale or future-dated for signal issuance")
            context=analysis["contexts"][symbol]
            horizon_plan=build_family_horizons(meta["timeframe"])
            horizons_by_symbol[symbol]=horizon_plan
            for decision in analysis["final_decision_engine"]["decisions"]:
                if decision["symbol"] != symbol:
                    continue
                need_diagnostics.append({
                    "family":decision["family"],
                    "symbol":symbol,
                    "session":context["session"],
                    "market_regime_at_issue":context["regime"],
                    "timeframe":meta["timeframe"].strip().upper(),
                })
                direction=decision["direction"] if decision["research_verdict"]=="RESEARCH_CANDIDATE" else "WAIT"
                expected={"BUY":"UP","SELL":"DOWN"}.get(direction)
                decision_fingerprint=hashlib.sha256(
                    json.dumps(decision,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
                ).hexdigest()
                records.append({
                    "forecast_id":str(uuid4()),
                    "issued_at":now.isoformat(),
                    "symbol":symbol,
                    "family":decision["family"],
                    "session":context["session"],
                    "anchor_price":float(candles[-1]["close"]),
                    "horizon_bars":horizon_plan[decision["family"]]["horizon_bars"],
                    "timeframe":meta["timeframe"].strip().upper(),
                    "specialist_id":"IMI_FINAL_EVIDENCE_ARBITER",
                    "decision_owner":"IMI_FINAL_EVIDENCE_ARBITER",
                    "specialist_directional_view":direction if direction in {"BUY","SELL"} else "UNKNOWN",
                    "specialist_abstained":direction=="WAIT",
                    "expected_path_direction":expected,
                    "data_source":meta["data_source"].strip(),
                    "data_version":meta["data_version"].strip(),
                    "input_provenance":{
                        "snapshot_id":meta["snapshot_id"].strip(),
                        "source_timestamp":source_time.isoformat(),
                        "data_source":meta["data_source"].strip(),
                        "data_version":meta["data_version"].strip(),
                        "decision_engine":"IMI_FINAL_EVIDENCE_ARBITER",
                        "decision_fingerprint":decision_fingerprint,
                        "research_verdict":decision["research_verdict"],
                        "evidence_score":decision["evidence_score"],
                        "quality_floor":decision["quality_floor"],
                        "horizon_target_seconds":horizon_plan[decision["family"]]["target_seconds"],
                        "effective_horizon_seconds":horizon_plan[decision["family"]]["effective_horizon_seconds"],
                        "horizon_resolution_limited":horizon_plan[decision["family"]]["resolution_limited"],
                    },
                    "market_regime_at_issue":context["regime"],
                    "market_behavior_at_issue":context["behavior"],
                    "notes":"; ".join(decision["reasons"]),
                })
        # Repeated issue requests for the same immutable snapshot and identical
        # final decision must not inflate the self-audit sample with duplicates.
        existing_by_decision={}
        for prior in FORECAST_LEDGER.list_forecasts(10000):
            provenance=prior.get("input_provenance",{})
            key=(provenance.get("snapshot_id"),prior.get("symbol"),prior.get("family"),
                 provenance.get("decision_fingerprint"))
            if all(key):
                existing_by_decision[key]=prior
        idempotent_records=[]
        for record in records:
            provenance=record["input_provenance"]
            key=(provenance.get("snapshot_id"),record.get("symbol"),record.get("family"),
                 provenance.get("decision_fingerprint"))
            idempotent_records.append(existing_by_decision.get(key,record))
        records=idempotent_records
        stored=FORECAST_LEDGER.add_forecasts(records)
        need_report=detect_research_needs(
            PERFORMANCE_MEMORY.list(50000), diagnostics=need_diagnostics, min_sample=100)
        need_storage=RESEARCH_NEEDS.add_report(need_report)
        return {
            "analysis":analysis,
            "research_need_monitor":{
                "trigger":"MARKET_CONTEXT_FORECAST_ISSUANCE",
                "report":need_report,
                "event_storage":need_storage,
                "inventor":"NOT_RUN_UNTIL_REQUIRED_FEATURES_ARE_AVAILABLE",
                "automatic_promotion":"DISABLED",
            },
            "issued_forecasts":{"submitted":len(stored),
                "inserted":sum(item["inserted"] for item in stored),
                "records":stored,
                "decision_owner":"IMI_FINAL_EVIDENCE_ARBITER",
                "horizons_in_bars":{
                    symbol:{family:spec["horizon_bars"] for family,spec in plan.items()}
                    for symbol,plan in horizons_by_symbol.items()
                },
                "horizon_plan_by_symbol":horizons_by_symbol,
                "horizon_policy":"FAMILY_DURATION_TARGETS_NORMALIZED_TO_INPUT_TIMEFRAME",
                "automatic_outcome_evaluation":"DISABLED_UNTIL_FUTURE_BARS_ARRIVE",
            },
            "self_audit":"ENABLED_AFTER_OUTCOME_CLOSE",
            "signal_delivery":"DISABLED",
            "trade_execution":"DISABLED",
        }
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/performance-memory")
def performance_memory(body:PerformanceMemoryInput,authorization:str|None=Header(default=None)):
    """Append closed outcomes to the isolated ledger and return the submitted batch summary."""
    authorize(authorization)
    try:
        write_result=PERFORMANCE_MEMORY.add_many(body.observations)
        batch_summary=summarize_performance(body.observations,body.min_sample)
        # Event-driven detector: every newly submitted closed-outcome batch refreshes
        # the bounded research-needs queue from the complete persisted ledger.
        need_report=detect_research_needs(
            PERFORMANCE_MEMORY.list(50000), min_sample=body.min_sample)
        need_storage=RESEARCH_NEEDS.add_report(need_report)
        return {"storage":write_result,"batch_summary":batch_summary,
                "automatic_need_detection":need_report,
                "need_event_storage":need_storage,
                "persistence":"APPEND_ONLY_SQLITE","promotion":"DISABLED"}
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))




@app.post("/api/research/autonomous-cycle/from-snapshot")
def run_snapshot_driven_research_cycle(body:dict,
        authorization:str|None=Header(default=None)):
    """Derive available features from checksum-verified stored market snapshots."""
    authorize(authorization)
    try:
        if not isinstance(body,dict):
            raise ValueError("request body must be an object")
        snapshot_id=body.get("snapshot_id")
        if not isinstance(snapshot_id,str) or not snapshot_id.strip():
            raise ValueError("snapshot_id is required")
        snapshot=SNAPSHOTS.get(snapshot_id)
        if snapshot is None:
            raise HTTPException(status_code=404,detail="market snapshot not found")
        dxy_snapshot=None
        dxy_id=body.get("dxy_snapshot_id")
        if dxy_id:
            if not isinstance(dxy_id,str) or not dxy_id.strip():
                raise ValueError("dxy_snapshot_id must be a non-empty string")
            dxy_snapshot=SNAPSHOTS.get(dxy_id)
            if dxy_snapshot is None:
                raise HTTPException(status_code=404,detail="DXY snapshot not found")
        observations=PERFORMANCE_MEMORY.list(50000)
        cycle=run_snapshot_research_cycle(
            snapshot=snapshot,
            observations=observations,
            timestamp_semantics=body.get("timestamp_semantics"),
            prior_needs=RESEARCH_NEEDS.list(10000),
            dxy_snapshot=dxy_snapshot,
            spread_by_timestamp=body.get("spread_by_timestamp"),
            spread_source=body.get("spread_source"),
            spread_snapshot_id=body.get("spread_snapshot_id"),
            min_sample=body.get("min_sample",100),
            max_needs=body.get("max_needs",20),
            max_candidates_per_need=body.get("max_candidates_per_need",2),
            blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
        )
        cycle["need_event_storage"]=RESEARCH_NEEDS.add_report(cycle["need_report"])
        cycle["hypothesis_event_storage"]=TOOL_HYPOTHESES.add_many(cycle["invention"]["proposals"])
        cycle["observation_source"]="PERSISTED_APPEND_ONLY_PERFORMANCE_MEMORY"
        cycle["evaluation"]="NOT_RUN"
        cycle["promotion"]="DISABLED"
        cycle["signal_delivery"]="DISABLED"
        cycle["trade_execution"]="DISABLED"
        return cycle
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/autonomous-cycle")
def run_bounded_autonomous_research_cycle(body:dict,
        authorization:str|None=Header(default=None)):
    """Run one bounded detector-inventor cycle from persisted outcomes; no auto-evaluation."""
    authorize(authorization)
    try:
        if not isinstance(body,dict):
            raise ValueError("request body must be an object")
        diagnostics=body.get("diagnostics",[])
        available_features=body.get("available_features",[])
        if not isinstance(diagnostics,list) or len(diagnostics)>10000:
            raise ValueError("diagnostics must be a list of at most 10000 records")
        observations=PERFORMANCE_MEMORY.list(50000)
        cycle=run_bounded_research_cycle(
            observations=observations,
            diagnostics=diagnostics,
            available_features=available_features,
            min_sample=body.get("min_sample",100),
            max_needs=body.get("max_needs",20),
            max_candidates_per_need=body.get("max_candidates_per_need",2),
            blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
        )
        cycle["need_event_storage"]=RESEARCH_NEEDS.add_report(cycle["need_report"])
        cycle["hypothesis_event_storage"]=TOOL_HYPOTHESES.add_many(cycle["invention"]["proposals"])
        cycle["observation_source"]="PERSISTED_APPEND_ONLY_PERFORMANCE_MEMORY"
        cycle["diagnostic_source"]="CALLER_SUPPLIED_EXPLICIT_METRICS_NOT_INDEPENDENTLY_AUTHENTICATED"
        return cycle
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/need-detector")
def run_research_need_detector(body:dict,authorization:str|None=Header(default=None)):
    """Diagnose research gaps from persisted closed outcomes plus explicit diagnostic evidence."""
    authorize(authorization)
    try:
        if not isinstance(body,dict):
            raise ValueError("request body must be an object")
        min_sample=body.get("min_sample",100)
        max_needs=body.get("max_needs",100)
        diagnostics=body.get("diagnostics",[])
        if not isinstance(diagnostics,list) or len(diagnostics)>10000:
            raise ValueError("diagnostics must be a list of at most 10000 records")
        observations=PERFORMANCE_MEMORY.list(50000)
        report=detect_research_needs(
            observations=observations,
            diagnostics=diagnostics,
            min_sample=min_sample,
            max_needs=max_needs,
        )
        report["observation_source"]="PERSISTED_APPEND_ONLY_PERFORMANCE_MEMORY"
        report["diagnostic_source"]="CALLER_SUPPLIED_EXPLICIT_METRICS_NOT_INDEPENDENTLY_AUTHENTICATED"
        report["need_event_storage"]=RESEARCH_NEEDS.add_report(report)
        return report
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))



@app.post("/api/research/need-driven-inventor")
def run_need_driven_inventor(body:dict,authorization:str|None=Header(default=None)):
    """Run persisted-outcome diagnostics and propose bounded DSL hypotheses for eligible needs."""
    authorize(authorization)
    try:
        if not isinstance(body,dict):
            raise ValueError("request body must be an object")
        diagnostics=body.get("diagnostics",[])
        available_features=body.get("available_features",[])
        if not isinstance(diagnostics,list) or len(diagnostics)>10000:
            raise ValueError("diagnostics must be a list of at most 10000 records")
        observations=PERFORMANCE_MEMORY.list(50000)
        need_report=detect_research_needs(
            observations=observations,
            diagnostics=diagnostics,
            min_sample=body.get("min_sample",100),
            max_needs=body.get("max_needs",100),
        )
        need_storage=RESEARCH_NEEDS.add_report(need_report)
        invention=invent_from_need_report(
            need_report=need_report,
            available_features=available_features,
            max_candidates_per_need=body.get("max_candidates_per_need",4),
            blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
        )
        hypothesis_storage=TOOL_HYPOTHESES.add_many(invention["proposals"])
        return {
            "need_report":need_report,
            "need_event_storage":need_storage,
            "invention":invention,
            "hypothesis_event_storage":hypothesis_storage,
            "observation_source":"PERSISTED_APPEND_ONLY_PERFORMANCE_MEMORY",
            "diagnostic_source":"CALLER_SUPPLIED_EXPLICIT_METRICS_NOT_INDEPENDENTLY_AUTHENTICATED",
            "evaluation":"NOT_RUN",
            "promotion":"DISABLED",
            "signal_delivery":"DISABLED",
            "trade_execution":"DISABLED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))



@app.post("/api/research/evaluator-feedback")
def record_independent_evaluator_feedback(body:dict,authorization:str|None=Header(default=None)):
    """Persist immutable independent-evaluator feedback; reviewer identity remains attested."""
    authorize(authorization)
    try:
        if not isinstance(body,dict):
            raise ValueError("feedback record must be an object")
        evaluation_id=body.get("evaluation_id")
        frozen=TOOL_COMPARISONS.get(evaluation_id) if isinstance(evaluation_id,str) else None
        if not frozen or frozen[1] is None:
            raise ValueError("feedback must reference a completed immutable tool comparison")
        protocol,evaluation=frozen
        candidate_id=protocol.get("candidate_spec",{}).get("tool_id")
        if candidate_id != body.get("tool_id") or protocol.get("snapshot_id") != body.get("snapshot_id"):
            raise ValueError("feedback tool_id and snapshot_id must match the frozen evaluation")
        actual_tqi_status=evaluation.get("status")
        if str(body.get("verdict") or "").upper()=="ACCEPT_FOR_SHADOW_REVIEW":
            if actual_tqi_status != "QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW":
                raise ValueError("the frozen evaluation has not qualified for independent shadow review")
            body={**body,"tqi_status":actual_tqi_status}
        elif body.get("tqi_status") and body.get("tqi_status") != actual_tqi_status:
            raise ValueError("caller TQI status does not match the immutable evaluation")
        stored=EVALUATOR_FEEDBACK.add(body)
        if str(body.get("verdict") or "").upper()=="ACCEPT_FOR_SHADOW_REVIEW":
            feedback=EVALUATOR_FEEDBACK.get(stored["feedback_id"])
            queued=SHADOW_REVIEW_QUEUE.enqueue(feedback,protocol,evaluation)
            return {**stored,"shadow_review_queue":queued}
        return stored
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/shadow-review-queue")
def list_independent_shadow_review_queue(limit:int=Query(default=1000,ge=1,le=5000),
                                         authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {
        "items":SHADOW_REVIEW_QUEUE.list(limit),
        "event_count":SHADOW_REVIEW_QUEUE.count(),
        "queue_policy":"ACCEPTED_TQI_ONLY; HUMAN_REVIEW_REQUIRED",
        "automatic_execution":"DISABLED",
        "operational_promotion":"DISABLED",
    }


@app.post("/api/research/shadow-review-queue/{feedback_id}/reviews")
def record_independent_shadow_review(feedback_id:str,body:dict,
        authorization:str|None=Header(default=None)):
    """Record a second-stage independent review; never authorize execution or promotion."""
    authorize(authorization)
    try:
        if not isinstance(body,dict):
            raise ValueError("review record must be an object")
        items=SHADOW_REVIEW_QUEUE.list(5000)
        queued=next((item for item in items if item.get("feedback_id")==feedback_id),None)
        if queued is None:
            raise HTTPException(status_code=404,detail="Candidate is not present in the independent shadow-review queue")
        if body.get("feedback_id") != feedback_id:
            raise ValueError("feedback_id in the review body must match the route")
        return SHADOW_REVIEW_RESULTS.add(body,queued)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/shadow-review-results/{review_id}/revision-proposals")
def propose_shadow_review_revision(review_id:str,body:dict,
        authorization:str|None=Header(default=None)):
    """Route second-stage REVISE feedback to the inventor using a fresh stored snapshot."""
    authorize(authorization)
    try:
        review=SHADOW_REVIEW_RESULTS.get(review_id)
        if review is None:
            raise HTTPException(status_code=404,detail="Shadow review result not found")
        if review["verdict"] != "REVISE":
            raise HTTPException(status_code=409,detail="Only REVISE shadow reviews can request a child hypothesis")
        if review["missing_evidence"]:
            return {"review_id":review_id,"status":"BLOCKED_MISSING_EVIDENCE",
                    "missing_evidence":review["missing_evidence"],"invention":"NOT_RUN",
                    "operational_promotion":"DISABLED"}
        if not review["required_features"]:
            return {"review_id":review_id,"status":"BLOCKED_NO_TYPED_REVISION_REQUIREMENTS",
                    "invention":"NOT_RUN","operational_promotion":"DISABLED"}
        snapshot_id=body.get("snapshot_id")
        semantics=body.get("timestamp_semantics")
        if not isinstance(snapshot_id,str) or not snapshot_id.strip():
            raise ValueError("a fresh stored development snapshot_id is required")
        if snapshot_id == review["snapshot_id"]:
            raise ValueError("revision development snapshot must differ from the frozen evaluation snapshot")
        if semantics not in {"BAR_OPEN","BAR_CLOSE"}:
            raise ValueError("timestamp_semantics must explicitly be BAR_OPEN or BAR_CLOSE")
        snapshot=SNAPSHOTS.get(snapshot_id)
        if snapshot is None:
            raise HTTPException(status_code=404,detail="revision development snapshot not found")
        queued=next((item for item in SHADOW_REVIEW_QUEUE.list(5000)
                     if item.get("feedback_id")==review["feedback_id"]),None)
        if queued is None:
            raise HTTPException(status_code=404,detail="original shadow queue item not found")
        context=queued.get("context") or {}
        if str(snapshot.get("symbol","")).upper()!=str(context.get("symbol","")).upper():
            raise ValueError("revision snapshot symbol must match the reviewed candidate context")
        if str(snapshot.get("timeframe","")).upper()!=str(context.get("timeframe","UNKNOWN")).upper() and context.get("timeframe")!="UNKNOWN":
            raise ValueError("revision snapshot timeframe must match the reviewed candidate context")
        need={
            "need_id":"SHADOW-REVISION-"+review_id,
            "need_type":"EVALUATOR_REVISION",
            "status":"RESEARCH_NEEDED",
            "context":{
                "family":context.get("family"),
                "symbol":context.get("symbol"),
                "session":context.get("session"),
                "market_regime":context.get("market_regime","UNKNOWN"),
                "timeframe":context.get("timeframe","UNKNOWN"),
            },
            "required_features":review["required_features"],
            "parent_tool_id":review["tool_id"],
            "evaluator_feedback_id":review["feedback_id"],
            "shadow_review_id":review_id,
        }
        cycle=run_snapshot_research_cycle(
            snapshot=snapshot, observations=[], timestamp_semantics=semantics,
            prior_needs=[need], min_sample=100, max_needs=1,
            max_candidates_per_need=2,
            blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
        )
        if cycle["need_report"].get("persisted_prior_need_count",0)!=1:
            return {"review_id":review_id,"status":"BLOCKED_SESSION_OR_CONTEXT_MISMATCH",
                    "market_feature_evidence":cycle["market_feature_evidence"],
                    "invention":"NOT_RUN_FOR_MISMATCHED_CONTEXT",
                    "operational_promotion":"DISABLED"}
        need_storage=RESEARCH_NEEDS.add_report(cycle["need_report"])
        hypothesis_storage=TOOL_HYPOTHESES.add_many(cycle["invention"]["proposals"])
        return {
            "review_id":review_id,
            "status":"REVISION_HYPOTHESES_PROPOSED" if cycle["invention"]["proposal_count"] else "NO_COMPATIBLE_ALLOWLISTED_REVISION",
            "need_report":cycle["need_report"],
            "market_feature_evidence":cycle["market_feature_evidence"],
            "invention":cycle["invention"],
            "need_event_storage":need_storage,
            "hypothesis_event_storage":hypothesis_storage,
            "fresh_preregistration_required":True,
            "fresh_untouched_oos_required":True,
            "evaluation":"NOT_RUN",
            "operational_promotion":"DISABLED",
            "signal_delivery":"DISABLED",
            "trade_execution":"DISABLED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/shadow-review-results")
def list_independent_shadow_review_results(
        limit:int=Query(default=1000,ge=1,le=5000),
        feedback_id:str|None=Query(default=None),
        authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {
        "items":SHADOW_REVIEW_RESULTS.list(limit,feedback_id),
        "event_count":SHADOW_REVIEW_RESULTS.count(),
        "reviewer_independence":"CALLER_ATTESTED_NOT_INDEPENDENTLY_AUTHENTICATED",
        "operational_promotion":"DISABLED",
        "signal_delivery":"DISABLED",
        "trade_execution":"DISABLED",
    }


@app.get("/api/research/evaluator-feedback")
def list_independent_evaluator_feedback(limit:int=Query(default=1000,ge=1,le=5000),
                                        authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":EVALUATOR_FEEDBACK.list(limit),
            "persistence":"APPEND_ONLY_IMMUTABLE",
            "reviewer_independence":"CALLER_ATTESTED_NOT_INDEPENDENTLY_VERIFIED"}


@app.post("/api/research/evaluator-feedback/{feedback_id}/revision-proposals")
def propose_evaluator_feedback_revision(feedback_id:str,body:dict,
        authorization:str|None=Header(default=None)):
    """Route REVISE feedback to a child hypothesis using features from a stored snapshot."""
    authorize(authorization)
    try:
        feedback=EVALUATOR_FEEDBACK.get(feedback_id)
        if feedback is None:
            raise HTTPException(status_code=404,detail="Evaluator feedback not found")
        if feedback["verdict"] != "REVISE":
            raise HTTPException(status_code=409,detail="Only REVISE feedback can request a child hypothesis")
        if feedback["missing_evidence"]:
            return {
                "feedback_id":feedback_id,
                "status":"BLOCKED_MISSING_EVIDENCE",
                "missing_evidence":feedback["missing_evidence"],
                "invention":"NOT_RUN",
                "promotion":"DISABLED",
            }
        if not feedback["required_features"]:
            return {
                "feedback_id":feedback_id,
                "status":"BLOCKED_NO_TYPED_REVISION_REQUIREMENTS",
                "invention":"NOT_RUN",
                "promotion":"DISABLED",
            }
        snapshot_id=body.get("snapshot_id")
        timestamp_semantics=body.get("timestamp_semantics")
        if not isinstance(snapshot_id,str) or not snapshot_id.strip():
            raise ValueError("a stored snapshot_id is required for revision feature extraction")
        if timestamp_semantics not in {"BAR_OPEN","BAR_CLOSE"}:
            raise ValueError("timestamp_semantics must explicitly be BAR_OPEN or BAR_CLOSE")
        snapshot=SNAPSHOTS.get(snapshot_id)
        if snapshot is None:
            raise HTTPException(status_code=404,detail="revision market snapshot not found")
        context=feedback["context"]
        if str(snapshot.get("symbol","")).upper()!=context["symbol"]:
            raise ValueError("revision snapshot symbol must match evaluator feedback context")
        if context["timeframe"]!="UNKNOWN" and str(snapshot.get("timeframe","")).upper()!=context["timeframe"]:
            raise ValueError("revision snapshot timeframe must match evaluator feedback context")
        dxy_snapshot=None
        dxy_id=body.get("dxy_snapshot_id")
        if dxy_id:
            dxy_snapshot=SNAPSHOTS.get(str(dxy_id))
            if dxy_snapshot is None:
                raise HTTPException(status_code=404,detail="revision DXY snapshot not found")
            if str(dxy_snapshot.get("symbol","")).upper() not in {"DXY","USDX"}:
                raise ValueError("dxy_snapshot_id must identify DXY/USDX")
            if str(dxy_snapshot.get("timeframe","")).upper()!=str(snapshot["timeframe"]).upper():
                raise ValueError("revision DXY timeframe must match the candidate snapshot")
        timeline=build_feature_timeline(
            snapshot["candles"],
            dxy_candles=dxy_snapshot["candles"] if dxy_snapshot else None,
            timeframe=snapshot["timeframe"],
            timestamp_semantics=timestamp_semantics,
        )
        latest=timeline[-1]
        available_features=sorted(
            name for name,value in latest["features"].items()
            if isinstance(value,(int,float)) and not isinstance(value,bool)
        )
        need={
            "need_id":"REVISION-"+feedback_id,
            "need_type":"EVALUATOR_REVISION",
            "status":"RESEARCH_NEEDED",
            "context":context,
            "required_features":feedback["required_features"],
            "parent_tool_id":feedback["tool_id"],
            "evaluator_feedback_id":feedback_id,
        }
        report={"mode":"DETERMINISTIC_RESEARCH_NEED_DETECTION","needs":[need],
                "need_count":1,"persisted_prior_need_count":0}
        need_storage=RESEARCH_NEEDS.add_report(report)
        max_candidates=body.get("max_candidates_per_need",2)
        if isinstance(max_candidates,bool) or not isinstance(max_candidates,int) or not 1<=max_candidates<=2:
            raise ValueError("max_candidates_per_need must be between 1 and 2")
        invention=invent_from_need_report(
            need_report=report,
            available_features=available_features,
            max_candidates_per_need=max_candidates,
            blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
        )
        hypothesis_storage=TOOL_HYPOTHESES.add_many(invention["proposals"])
        return {
            "feedback_id":feedback_id,
            "status":"REVISION_HYPOTHESES_PROPOSED" if invention["proposal_count"] else "NO_NEW_COMPATIBLE_FINGERPRINT",
            "need_event_storage":need_storage,
            "invention":invention,
            "hypothesis_event_storage":hypothesis_storage,
            "feature_evidence":{
                "snapshot_id":snapshot_id,
                "snapshot_checksum_sha256":snapshot["checksum_sha256"],
                "feature_timestamp":latest["timestamp"],
                "session":latest["session"],
                "available_features":available_features,
                "source_authentication":"NOT_PERFORMED",
                "source_license_verification":"NOT_PERFORMED",
            },
            "caller_supplied_feature_list_used":False,
            "fresh_preregistration_required":True,
            "fresh_untouched_oos_required":True,
            "evaluation":"NOT_RUN",
            "promotion":"DISABLED",
            "signal_delivery":"DISABLED",
            "trade_execution":"DISABLED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))



@app.get("/api/research/tool-hypotheses")
def list_persisted_tool_hypotheses(limit:int=Query(default=1000,ge=1,le=10000),
                                   tool_id:str|None=Query(default=None),
                                   need_id:str|None=Query(default=None),
                                   authorization:str|None=Header(default=None)):
    """Read immutable hypothesis proposals and their parent/feedback lineage."""
    authorize(authorization)
    return {
        "items":TOOL_HYPOTHESES.list(limit,tool_id,need_id),
        "event_count":TOOL_HYPOTHESES.count(),
        "status":"HYPOTHESIS_ONLY",
        "operational_promotion":"DISABLED",
    }


@app.get("/api/research/vigilance/status")
def read_research_vigilance_status(authorization:str|None=Header(default=None)):
    authorize(authorization)
    if VIGILANCE_HANDLE is None:
        return {
            "enabled":False,
            "status":"DISABLED_OR_NOT_CONFIGURED",
            "required_configuration":[
                "IMI_ENABLE_RESEARCH_VIGILANCE=true",
                "IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_STATUS=APPROVED_BY_OPERATOR",
                "IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_REFERENCE",
                "IMI_RESEARCH_VIGILANCE_TIMESTAMP_SEMANTICS=BAR_OPEN_OR_BAR_CLOSE",
                "TWELVEDATA_API_KEY",
            ],
            "automatic_evaluation":"DISABLED",
            "operational_promotion":"DISABLED",
            "signal_delivery":"DISABLED",
            "trade_execution":"DISABLED",
        }
    scheduler,worker=VIGILANCE_HANDLE
    return {
        "enabled":bool(scheduler.running),
        "status":"RUNNING" if scheduler.running else "STOPPED",
        "interval_seconds":int(os.getenv("IMI_RESEARCH_VIGILANCE_INTERVAL_SECONDS","300")),
        "daily_provider_request_budget":worker.max_provider_requests_per_day,
        "provider_requests_used_today":worker.state_store.provider_requests_today(),
        "worker_state":worker.state_store.status(),
        "dxy_context":"NOT_POLLED_NO_CONFIGURED_DXY_PROVIDER",
        "automatic_evaluation":"DISABLED",
        "operational_promotion":"DISABLED",
        "signal_delivery":"DISABLED",
        "trade_execution":"DISABLED",
    }


@app.get("/api/research/needs")
def list_persisted_research_needs(limit:int=Query(default=1000,ge=1,le=10000),
                                  need_id:str|None=Query(default=None),
                                  authorization:str|None=Header(default=None)):
    """Read immutable need events produced by the event-driven diagnostics pipeline."""
    authorize(authorization)
    return {
        "items":RESEARCH_NEEDS.list(limit,need_id),
        "event_count":RESEARCH_NEEDS.count(),
        "persistence":"APPEND_ONLY_IMMUTABLE",
        "automatic_promotion":"DISABLED",
    }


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





@app.post("/api/research/session-tool-challengers")
def recommend_research_session_tool_challengers(body:dict,
        authorization:str|None=Header(default=None)):
    """Compare matched OOS challenger tools across contexts with batch-wide Holm correction."""
    authorize(authorization)
    try:
        return recommend_session_tool_challengers(
            observations=body.get("observations",[]),
            min_sample=body.get("min_sample",100),
            min_folds=body.get("min_folds",3),
            min_improvement_bps=body.get("min_improvement_bps",0.25),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/final-decision-audit")
def read_final_decision_audit(
        min_sample:int=Query(default=30,ge=30,le=10000),
        limit:int=Query(default=10000,ge=1,le=10000),
        authorization:str|None=Header(default=None)):
    """Read closed outcomes attributed only to the final arbiter."""
    authorize(authorization)
    try:
        outcomes=[row for row in FORECAST_LEDGER.list_outcomes(limit)
                  if row.get("decision_owner")=="IMI_FINAL_EVIDENCE_ARBITER"]
        report=summarize_adaptive_memory(outcomes,min_sample)
        report["scope"]="IMI_FINAL_EVIDENCE_ARBITER_ONLY"
        report["automatic_policy_update"]="DISABLED"
        return report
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
        closed=FORECAST_LEDGER.close_forecast(body.forecast_id,body.future_candles)
        outcomes=FORECAST_LEDGER.list_outcomes(10000)
        forecast_diagnostics=build_forecast_error_diagnostics(outcomes)
        need_report=detect_research_needs(
            PERFORMANCE_MEMORY.list(50000),
            diagnostics=forecast_diagnostics["diagnostics"],
            min_sample=100,
        )
        need_storage=RESEARCH_NEEDS.add_report(need_report)
        return {
            **closed,
            "research_need_monitor":{
                "trigger":"CLOSED_FORECAST_PATH_OUTCOME",
                "forecast_diagnostics":forecast_diagnostics,
                "need_report":need_report,
                "event_storage":need_storage,
                "inventor":"NOT_RUN_UNTIL_REQUIRED_FEATURES_ARE_AVAILABLE",
                "automatic_promotion":"DISABLED",
                "trading_win_rate":"NOT_INFERRED",
            },
        }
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
    """Store an immutable snapshot and optionally trigger one bounded research cycle."""
    authorize(authorization)
    try:
        if body.timestamp_semantics is not None and body.timestamp_semantics not in {"BAR_OPEN","BAR_CLOSE"}:
            raise ValueError("timestamp_semantics must be BAR_OPEN or BAR_CLOSE")
        symbol=body.symbol.strip().upper()
        dxy_snapshot=None
        if body.dxy_snapshot_id:
            dxy_snapshot=SNAPSHOTS.get(body.dxy_snapshot_id)
            if dxy_snapshot is None:
                raise ValueError("dxy_snapshot_id does not identify a stored snapshot")
            if str(dxy_snapshot.get("symbol","")).upper() not in {"DXY","USDX"}:
                raise ValueError("dxy_snapshot_id must identify a DXY/USDX snapshot")
            if str(dxy_snapshot.get("timeframe","")).upper()!=body.timeframe.strip().upper():
                raise ValueError("DXY snapshot timeframe must match the new market snapshot")
        if body.timestamp_semantics=="BAR_OPEN" and body.timeframe.strip().upper() not in {"M1","M5","M15","M30","H1","H4","D1"}:
            raise ValueError("BAR_OPEN timestamps require a supported timeframe")
        stored=SNAPSHOTS.save(body.model_dump(exclude={"timestamp_semantics","dxy_snapshot_id"}))
        response={**stored,"research_cycle":{"status":"NOT_TRIGGERED",
            "reason":"EXPLICIT_TIMESTAMP_SEMANTICS_REQUIRED"}}
        if body.timestamp_semantics is None:
            return response
        if symbol in {"DXY","USDX"}:
            response["research_cycle"]={"status":"NOT_TRIGGERED",
                "reason":"DXY_SNAPSHOT_IS_AUXILIARY_CONTEXT_NOT_A_TRADED_PAIR"}
            return response
        snapshot=SNAPSHOTS.get(body.snapshot_id)
        cycle=run_snapshot_research_cycle(
            snapshot=snapshot,
            observations=PERFORMANCE_MEMORY.list(50000),
            timestamp_semantics=body.timestamp_semantics,
            prior_needs=RESEARCH_NEEDS.list(10000),
            dxy_snapshot=dxy_snapshot,
            min_sample=100,
            max_needs=20,
            max_candidates_per_need=2,
            blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
        )
        cycle["need_event_storage"]=RESEARCH_NEEDS.add_report(cycle["need_report"])
        cycle["hypothesis_event_storage"]=TOOL_HYPOTHESES.add_many(cycle["invention"]["proposals"])
        cycle["evaluation"]="NOT_RUN"
        cycle["promotion"]="DISABLED"
        cycle["signal_delivery"]="DISABLED"
        cycle["trade_execution"]="DISABLED"
        response["research_cycle"]={"status":"TRIGGERED","cycle":cycle}
        return response
    except SnapshotConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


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


@app.post("/api/research/evidence/verify")
def verify_external_evidence(body:dict, authorization:str|None=Header(default=None)):
    """Preflight caller-supplied evidence metadata; never authenticates providers or enables injection."""
    authorize(authorization)
    try:
        records=body.get("records")
        max_age=body.get("max_age_seconds",900)
        if type(max_age) is not int:
            raise ValueError("max_age_seconds must be an integer")
        allowed={item.strip() for item in os.getenv("IMI_TRUSTED_PROVIDER_IDS","").split(",") if item.strip()}
        return verify_evidence_batch(records,max_age_seconds=max_age,
                                     allowed_provider_ids=allowed)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/execution-ledger")
def append_execution_ledger(body:dict, authorization:str|None=Header(default=None)):
    """Append caller-supplied closed fills with computed net returns; no fill authentication."""
    authorize(authorization)
    try:
        return EXECUTION_LEDGER.add_many(body.get("records"))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/execution-ledger")
def read_execution_ledger(limit:int=Query(default=50000,ge=1,le=50000),
                          authorization:str|None=Header(default=None)):
    """Audit closed fills by family/pair/session using computed all-in net returns."""
    authorize(authorization)
    return EXECUTION_LEDGER.audit(limit)


def _parse_aware_query_time(value:str, field:str)->datetime:
    try:
        parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
    except (TypeError,ValueError) as exc:
        raise HTTPException(status_code=422,detail=f"{field} must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise HTTPException(status_code=422,detail=f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


@app.get("/api/data/providers")
def data_provider_status(authorization:str|None=Header(default=None)):
    """Report configured provider adapters without claiming connectivity or license verification."""
    authorize(authorization)
    return {
        "market_data":TWELVE_DATA.status(),
        "economic_calendar_and_news":FINNHUB.status(),
        "official_release_feeds":OFFICIAL_RELEASES.status(),
        "macro_rates":FRED_MACRO.status(),
        "microstructure_quote":BROKER_QUOTES.status(),
        "live_data_ready":False,
        "specialist_injection":"DISABLED",
        "signal_delivery":"DISABLED",
        "trade_execution":"DISABLED",
    }


@app.get("/api/data/market-snapshot/{symbol}/{timeframe}")
def fetch_market_snapshot(symbol:str,timeframe:str,
                           outputsize:int=Query(default=5000,ge=120,le=5000),
                           timestamp_semantics:str|None=Query(default=None,pattern="^(BAR_OPEN|BAR_CLOSE)$"),
                           dxy_snapshot_id:str|None=Query(default=None),
                           authorization:str|None=Header(default=None)):
    """Fetch actual Twelve Data candles, persist them and optionally trigger bounded research."""
    authorize(authorization)
    try:
        snapshot=TWELVE_DATA.latest(symbol,timeframe,outputsize)
        saved=SNAPSHOTS.save({
            "snapshot_id":snapshot.snapshot_id,"symbol":snapshot.symbol,
            "timeframe":snapshot.timeframe,"source":snapshot.source,
            "source_timestamp":snapshot.source_timestamp,
            "candles":[dict(row) for row in snapshot.candles],
        })
        research_cycle={"status":"NOT_TRIGGERED",
            "reason":"EXPLICIT_TIMESTAMP_SEMANTICS_REQUIRED"}
        if dxy_snapshot_id:
            dxy_snapshot=SNAPSHOTS.get(dxy_snapshot_id)
            if dxy_snapshot is None:
                raise ValueError("dxy_snapshot_id does not identify a stored DXY snapshot")
            if str(dxy_snapshot.get("symbol","")).upper() not in {"DXY","USDX"}:
                raise ValueError("dxy_snapshot_id must identify DXY or USDX")
            if str(dxy_snapshot.get("timeframe","")).upper()!=str(snapshot.timeframe).upper():
                raise ValueError("DXY snapshot timeframe must match the fetched pair")
        else:
            dxy_snapshot=None
        if timestamp_semantics is not None:
            cycle=run_snapshot_research_cycle(
                snapshot=SNAPSHOTS.get(snapshot.snapshot_id),
                observations=PERFORMANCE_MEMORY.list(50000),
                timestamp_semantics=timestamp_semantics,
                prior_needs=RESEARCH_NEEDS.list(10000),
                dxy_snapshot=dxy_snapshot,
                min_sample=100,max_needs=20,max_candidates_per_need=2,
                blocked_tool_ids=EVALUATOR_FEEDBACK.rejected_tool_ids(),
            )
            cycle["need_event_storage"]=RESEARCH_NEEDS.add_report(cycle["need_report"])
            cycle["hypothesis_event_storage"]=TOOL_HYPOTHESES.add_many(cycle["invention"]["proposals"])
            cycle["evaluation"]="NOT_RUN"
            cycle["promotion"]="DISABLED"
            cycle["signal_delivery"]="DISABLED"
            cycle["trade_execution"]="DISABLED"
            research_cycle={"status":"TRIGGERED","cycle":cycle}
        return {
            "provider_id":TWELVE_DATA.PROVIDER_ID,
            "snapshot":saved,
            "symbol":snapshot.symbol,"timeframe":snapshot.timeframe,
            "source_timestamp":snapshot.source_timestamp,
            "candles":[dict(row) for row in snapshot.candles],
            "data_status":"VALID_PROVIDER_RESPONSE",
            "provider_authentication":"API_KEY_USED_NOT_INDEPENDENTLY_VERIFIED",
            "license_verification":"NOT_PERFORMED",
            "research_eligibility":"DISABLED_PENDING_SOURCE_AND_LICENSE_REVIEW",
            "research_cycle":research_cycle,
        }
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except SnapshotConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/data/economic-calendar")
def fetch_economic_calendar(start:str,end:str,
                            authorization:str|None=Header(default=None)):
    """Fetch scheduled/released calendar context; scheduled items never count as released evidence."""
    authorize(authorization)
    start_dt=_parse_aware_query_time(start,"start")
    end_dt=_parse_aware_query_time(end,"end")
    try:
        records=FINNHUB.economic_calendar(start_dt,end_dt)
        observed_at=(records[0].get("retrieved_at") if records and records[0].get("retrieved_at")
                     else datetime.now(timezone.utc).isoformat())
        ledger_write=EVENT_OBSERVATIONS.record_batch(
            FINNHUB.PROVIDER_ID,records,observed_at
        )
        return {
            "provider_id":FINNHUB.PROVIDER_ID,
            "records":records,
            "ledger_write":ledger_write,
            "ledger_audit":EVENT_OBSERVATIONS.audit(),
            "scheduled_context_count":sum(not has_source_attested_publication(
                row, str(row.get("retrieved_at") or observed_at)) for row in records),
            "released_count":sum(has_source_attested_publication(
                row, str(row.get("retrieved_at") or observed_at)) for row in records),
            "publication_time_policy":"SOURCE_ATTESTED_PROVENANCE_REQUIRED; NOT_CRYPTOGRAPHICALLY_AUTHENTICATED",
            "impact_policy":"PROVIDER_VALUE_OR_UNKNOWN; NO_IMPACT_GUESSING",
            "timestamp_policy":"SCHEDULED_TIME_IS_NOT_ACTUAL_PUBLICATION_TIME",
            "license_status":"UNKNOWN_PENDING_REVIEW",
            "specialist_injection":"DISABLED",
        }
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/data/official-releases")
def fetch_official_release_observations(start:str,end:str,authorization:str|None=Header(default=None)):
    authorize(authorization)
    start_dt=_parse_aware_query_time(start,"start")
    end_dt=_parse_aware_query_time(end,"end")
    try:
        records=OFFICIAL_RELEASES.fetch_releases(start_dt,end_dt)
        grouped={}
        for row in records:
            grouped.setdefault(row["provider_id"],[]).append(row)
        writes=[]
        for provider_id,items in sorted(grouped.items()):
            writes.append(EVENT_OBSERVATIONS.record_batch(provider_id,items,max(x["retrieved_at"] for x in items)))
        return {"records":records,"ledger_writes":writes,
                "timestamp_semantics":"OFFICIAL_AGENCY_FEED_REPORTED_PUBLICATION_TIME",
                "cryptographic_authentication":"NOT_PERFORMED",
                "impact":"UNKNOWN_NOT_INFERRED","license_verification":"NOT_PERFORMED",
                "specialist_injection":"DISABLED","operational_promotion":"DISABLED"}
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/data/economic-calendar/attested")
def fetch_attested_economic_calendar(start:str,end:str,authorization:str|None=Header(default=None)):
    authorize(authorization)
    start_dt=_parse_aware_query_time(start,"start")
    end_dt=_parse_aware_query_time(end,"end")
    try:
        calendar=FINNHUB.economic_calendar(start_dt,end_dt)
        releases=OFFICIAL_RELEASES.fetch_releases(start_dt-timedelta(hours=12),end_dt+timedelta(hours=12))
        enriched=attach_official_release_evidence(calendar,releases)
        observed=max([row["retrieved_at"] for row in enriched] or [datetime.now(timezone.utc).isoformat()])
        write=EVENT_OBSERVATIONS.record_batch(FINNHUB.PROVIDER_ID,enriched,observed)
        return {"records":enriched,"official_release_count":len(releases),
                "matched_event_count":sum(bool(x.get("actual_published_at")) for x in enriched),
                "unmatched_event_count":sum(not x.get("actual_published_at") for x in enriched),
                "ledger_write":write,
                "matching_policy":"UNIQUE_EVENT_FAMILY_CURRENCY_WITHIN_12_HOURS; AMBIGUOUS_MATCHES_REJECTED",
                "cryptographic_authentication":"NOT_PERFORMED",
                "specialist_injection":"DISABLED","operational_promotion":"DISABLED"}
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/data/economic-calendar/observations")
def list_economic_calendar_observations(as_of:str,
                                        provider_id:str|None=None,
                                        authorization:str|None=Header(default=None)):
    """Read the latest calendar revisions knowable at a historical as-of time."""
    authorize(authorization)
    try:
        # Validate before passing the cutoff to the ledger.
        cutoff=_parse_aware_query_time(as_of,"as_of")
        observations=EVENT_OBSERVATIONS.list_as_of(cutoff.isoformat(),provider_id)
        return {
            "as_of":cutoff.isoformat(),
            "observations":observations,
            "audit":EVENT_OBSERVATIONS.audit(),
            "semantics":"LATEST_KNOWN_OBSERVATION_PER_EVENT_AT_AS_OF",
            "actual_publication_inference":"FORBIDDEN",
            "specialist_injection":"DISABLED",
            "operational_promotion":"DISABLED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/data/news")
def fetch_forex_news(category:str=Query(default="forex",pattern="^(forex|general|crypto)$"),
                     authorization:str|None=Header(default=None)):
    """Fetch Finnhub news and run metadata-only provenance preflight; no automatic injection."""
    authorize(authorization)
    try:
        records=FINNHUB.news(category)
        preflight=verify_evidence_batch(records,max_age_seconds=7*86400)
        return {
            "provider_id":FINNHUB.PROVIDER_ID,
            "records":records,
            "provenance_preflight":preflight,
            "news_impact":"UNKNOWN_UNLESS_SEPARATELY_VERIFIED",
            "specialist_injection":"DISABLED",
            "signal_delivery":"DISABLED",
        }
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/preregistration")
def register_research_protocol(body:PreregistrationInput,
                               authorization:str|None=Header(default=None)):
    """Freeze a hypothesis, parameter grid, cost model and final holdout before evaluation."""
    authorize(authorization)
    try:
        snapshot_id=str(body.record.get("snapshot_id") or "")
        snapshot=SNAPSHOTS.get(snapshot_id)
        if snapshot is None:
            raise HTTPException(status_code=404,detail="Immutable source snapshot not found")
        return PREREGISTRATIONS.register(body.record,snapshot)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/preregistration/{protocol_id}/run")
def run_preregistered_protocol(protocol_id:str,
                               authorization:str|None=Header(default=None)):
    """Evaluate the locked final holdout once; parameter selection uses development bars only."""
    authorize(authorization)
    found=PREREGISTRATIONS.get(protocol_id)
    if found is None:
        raise HTTPException(status_code=404,detail="Preregistered protocol not found")
    protocol,_=found
    snapshot=SNAPSHOTS.get(protocol["snapshot_id"])
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Preregistered immutable snapshot not found")
    try:
        return PREREGISTRATIONS.evaluate_once(protocol_id,snapshot)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/preregistration")
def list_preregistered_protocols(limit:int=Query(default=100,ge=1,le=5000),
                                 authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {
        "items":PREREGISTRATIONS.list(limit),
        "mode":"IMMUTABLE_PREREGISTRATION_AND_ONE_SHOT_FINAL_HOLDOUT",
        "promotion":"DISABLED",
    }


@app.post("/api/research/preregistration/correction/{correction_family_id}/seal")
def seal_preregistered_multiple_test_family(correction_family_id:str,
                                            authorization:str|None=Header(default=None)):
    """Close hypothesis registration before final Holm-Bonferroni decisions."""
    authorize(authorization)
    try:
        return PREREGISTRATIONS.seal_correction_family(correction_family_id)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/preregistration/correction/{correction_family_id}")
def audit_preregistered_multiple_tests(correction_family_id:str,
                                       authorization:str|None=Header(default=None)):
    authorize(authorization)
    return PREREGISTRATIONS.holm_audit(correction_family_id)


@app.get("/api/data/macro-rates")
def fetch_macro_rates(currencies:str,start:str,end:str,
                      authorization:str|None=Header(default=None)):
    """Fetch explicitly mapped FRED macro series; units/series are never guessed."""
    authorize(authorization)
    start_dt=_parse_aware_query_time(start,"start")
    end_dt=_parse_aware_query_time(end,"end")
    requested=[item.strip().upper() for item in currencies.split(",") if item.strip()]
    if not requested or len(requested)>10 or any(len(item)!=3 or not item.isalpha() for item in requested):
        raise HTTPException(status_code=422,detail="currencies must be a comma-separated list of up to 10 ISO currency codes")
    try:
        records=FRED_MACRO.policy_rates(requested,start_dt,end_dt)
        return {
            "provider_id":FRED_MACRO.PROVIDER_ID,
            "records":records,
            "unmapped_currencies":sorted(set(requested)-{row["currency"] for row in records}),
            "timestamp_semantics":"OBSERVATION_DATE_NOT_RELEASE_TIMESTAMP",
            "license_status":"UNKNOWN_PENDING_REVIEW",
            "specialist_injection":"DISABLED",
        }
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/data/microstructure/{symbol}")
def fetch_microstructure_quote(symbol:str,                               authorization:str|None=Header(default=None)):
    """Fetch a configured broker/venue quote; never infer bid/ask or imbalance from OHLC."""
    authorize(authorization)
    try:
        record=BROKER_QUOTES.quote(symbol)
        preflight=verify_evidence_batch([record],max_age_seconds=30)
        return {
            "provider_id":BROKER_QUOTES.PROVIDER_ID,
            "record":record,
            "provenance_preflight":preflight,
            "microstructure_policy":"BID_ASK_SPREAD_ONLY_UNLESS_VERIFIED_FIELDS_SUPPLIED",
            "specialist_injection":"DISABLED",
        }
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderRequestError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-invention")
def create_research_tool_hypotheses(body:dict,authorization:str|None=Header(default=None)):
    """Compose bounded, session-aware analytical tool hypotheses; no arbitrary code or execution."""
    authorize(authorization)
    try:
        candidates=invent_tool_candidates(
            family=body.get("family","SCALP"),
            session=body.get("session","LONDON"),
            regime=body.get("market_regime","UNKNOWN"),
            available_features=body.get("available_features",[]),
            max_candidates=body.get("max_candidates",8),
        )
        return {
            "mode":"BOUNDED_DECLARATIVE_TOOL_INVENTION",
            "hypotheses":candidates,
            "count":len(candidates),
            "operational_promotion":"DISABLED",
            "signal_delivery":"DISABLED",
            "trade_execution":"DISABLED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-invention/evaluate")
def evaluate_research_tool_hypothesis(body:dict,authorization:str|None=Header(default=None)):
    """Evaluate one invented rule graph against supplied features in research-only mode."""
    authorize(authorization)
    try:
        return evaluate_tool_spec(body.get("spec"),body.get("features"))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-comparisons/register")
def register_tool_comparison(body:dict,authorization:str|None=Header(default=None)):
    """Freeze two DSL specs and a one-shot OOS segment against immutable snapshots."""
    authorize(authorization)
    snapshot_id=body.get("snapshot_id")
    if not isinstance(snapshot_id,str) or not snapshot_id.strip():
        raise HTTPException(status_code=422,detail="snapshot_id is required")
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="market snapshot not found")
    dxy_snapshot=None
    if body.get("dxy_snapshot_id"):
        dxy_snapshot=SNAPSHOTS.get(str(body["dxy_snapshot_id"]))
        if dxy_snapshot is None:
            raise HTTPException(status_code=404,detail="DXY snapshot not found")
    try:
        return TOOL_COMPARISONS.register(body,snapshot,dxy_snapshot)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-comparisons/{comparison_id}/evaluate")
def evaluate_registered_tool_comparison(comparison_id:str,authorization:str|None=Header(default=None)):
    """Evaluate the preregistered final OOS segment exactly once and persist the result."""
    authorize(authorization)
    found=TOOL_COMPARISONS.get(comparison_id)
    if not found:
        raise HTTPException(status_code=404,detail="tool comparison protocol not found")
    protocol,_=found
    snapshot=SNAPSHOTS.get(protocol["snapshot_id"])
    if snapshot is None:
        raise HTTPException(status_code=404,detail="preregistered market snapshot not found")
    dxy_snapshot=None
    if protocol.get("dxy_snapshot_id"):
        dxy_snapshot=SNAPSHOTS.get(protocol["dxy_snapshot_id"])
        if dxy_snapshot is None:
            raise HTTPException(status_code=404,detail="preregistered DXY snapshot not found")
    try:
        return TOOL_COMPARISONS.evaluate_once(comparison_id,snapshot,dxy_snapshot)
    except KeyError as exc:
        raise HTTPException(status_code=404,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/event-reaction-study")
def run_event_reaction_study(body:dict,authorization:str|None=Header(default=None)):
    """Measure descriptive post-release price moves from immutable snapshots and ledgered official releases."""
    authorize(authorization)
    snapshot_id=body.get("snapshot_id")
    if not isinstance(snapshot_id,str) or not snapshot_id.strip():
        raise HTTPException(status_code=422,detail="snapshot_id is required")
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="immutable market snapshot not found")
    as_of_value=body.get("as_of")
    try:
        as_of=_parse_aware_query_time(as_of_value,"as_of")
        if as_of > datetime.now(timezone.utc):
            raise ValueError("as_of cannot be in the future")
        horizons=body.get("horizons_bars",[1,3,6,12])
        costs=body.get("cost_components_bps")
        cost_source=body.get("cost_source")
        provider_ids=body.get("provider_ids")
        if provider_ids is None:
            provider_ids=[f"{OFFICIAL_RELEASES.PROVIDER_PREFIX}:{feed_id.upper()}"
                          for feed_id in OFFICIAL_RELEASES.feeds]
        if (not isinstance(provider_ids,list) or not provider_ids or len(provider_ids)>20
                or any(not isinstance(item,str) or not item.startswith("OFFICIAL_RELEASE_FEED:")
                       for item in provider_ids)):
            raise ValueError("provider_ids must contain 1 to 20 official release feed provider IDs")
        events=[]
        for provider_id in sorted(set(provider_ids)):
            events.extend(EVENT_OBSERVATIONS.list_as_of(as_of.isoformat(),provider_id))
        result=study_event_reactions(
            snapshot["candles"],events,snapshot["symbol"],horizons,costs,cost_source,
            timestamp_semantics=body.get("timestamp_semantics","BAR_CLOSE"),
            pre_event_lookback_bars=body.get("pre_event_lookback_bars",0),
        )
        result.update({
            "snapshot_id":snapshot_id,
            "snapshot_checksum_sha256":snapshot.get("checksum_sha256"),
            "snapshot_source":snapshot["source"],
            "snapshot_timeframe":snapshot["timeframe"],
            "event_ledger_as_of":as_of.isoformat(),
            "event_providers_queried":sorted(set(provider_ids)),
            "event_evidence_policy":"LEDGERED_OFFICIAL_RELEASES_WITH_VALID_PUBLICATION_PROVENANCE_ONLY",
        })
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/features/timeline")
def build_research_feature_timeline(body:dict,authorization:str|None=Header(default=None)):
    """Build point-in-time research features from immutable stored market snapshots."""
    authorize(authorization)
    snapshot_id=body.get("snapshot_id")
    if not isinstance(snapshot_id,str) or not snapshot_id.strip():
        raise HTTPException(status_code=422,detail="snapshot_id is required")
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="market snapshot not found")
    timestamp_semantics=body.get("timestamp_semantics")
    if timestamp_semantics not in {"BAR_OPEN","BAR_CLOSE"}:
        raise HTTPException(status_code=422,detail="timestamp_semantics must explicitly be BAR_OPEN or BAR_CLOSE")
    dxy_snapshot=None
    dxy_id=body.get("dxy_snapshot_id")
    if dxy_id:
        dxy_snapshot=SNAPSHOTS.get(str(dxy_id))
        if dxy_snapshot is None:
            raise HTTPException(status_code=404,detail="DXY snapshot not found")
        if str(dxy_snapshot.get("symbol","")).upper() not in {"DXY","USDX"}:
            raise HTTPException(status_code=422,detail="dxy_snapshot_id must identify a DXY/USDX snapshot")
        if str(dxy_snapshot.get("timeframe","")).upper()!=str(snapshot.get("timeframe","")).upper():
            raise HTTPException(status_code=422,detail="DXY snapshot timeframe must match the traded-pair snapshot")
    spreads=body.get("spread_by_timestamp")
    spread_meta=None
    if spreads is not None:
        if not isinstance(spreads,dict):
            raise HTTPException(status_code=422,detail="spread_by_timestamp must be an object")
        spread_source=body.get("spread_source")
        spread_snapshot_id=body.get("spread_snapshot_id")
        if not isinstance(spread_source,str) or not spread_source.strip() or not isinstance(spread_snapshot_id,str) or not spread_snapshot_id.strip():
            raise HTTPException(status_code=422,detail="spread_source and spread_snapshot_id are required with spread data")
        spread_meta={"source":spread_source.strip(),"snapshot_id":spread_snapshot_id.strip(),
                     "verification":"CALLER_SUPPLIED_PROVENANCE_NOT_INDEPENDENTLY_AUTHENTICATED"}
    try:
        limit=body.get("limit",5000)
        if type(limit) is not int or not 1<=limit<=20000:
            raise ValueError("limit must be an integer from 1 to 20000")
        timeline=build_feature_timeline(snapshot["candles"],
            dxy_candles=dxy_snapshot["candles"] if dxy_snapshot else None,
            spread_by_timestamp=spreads,timeframe=snapshot["timeframe"],
            timestamp_semantics=timestamp_semantics)
        returned=timeline[-limit:]
        return {
            "snapshot_id":snapshot_id,"symbol":snapshot["symbol"],"timeframe":snapshot["timeframe"],
            "source":snapshot["source"],"source_timestamp":snapshot["source_timestamp"],
            "dxy_snapshot_id":dxy_id,"timestamp_semantics":timestamp_semantics,"spread_metadata":spread_meta,
            "total_feature_count":len(timeline),"returned_feature_count":len(returned),"timeline":returned,
            "policy":{"point_in_time_only":True,"missing_external_data":"NONE_NOT_SYNTHESIZED",
                      "operational_signal_generation":"DISABLED","trade_execution":"DISABLED"},
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-replay/walk-forward")
def replay_research_tool_specs(body:dict,authorization:str|None=Header(default=None)):
    """Run frozen candidate/incumbent DSL specs prequentially over chronological OOS cases."""
    authorize(authorization)
    try:
        return replay_tool_specs(body)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-evidence/evaluate")
def evaluate_research_tool_evidence(body:dict,authorization:str|None=Header(default=None)):
    """Compute chronological OOS metrics from matched observations, then feed the single TQI."""
    authorize(authorization)
    try:
        return evaluate_tool_evidence(body)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tool-qualification-index")
def score_research_tool(body:dict,authorization:str|None=Header(default=None)):
    """Score one frozen OOS tool evaluation with a single composite research index."""
    authorize(authorization)
    try:
        return calculate_tool_qualification_index(body)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))