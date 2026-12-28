import hmac, os, json, hashlib, math, uuid, re, base64, threading
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Query, BackgroundTasks
from fastapi.responses import HTMLResponse
from app.core.request_limits import RequestSizeLimitMiddleware
from pydantic import BaseModel, Field
from typing import Literal
from dotenv import load_dotenv
from app.research.specialization_api import router as tool_specialization_router, REGISTRY as TOOL_SPECIALIZATION_REGISTRY
from app.research.organizational_api import (router as organizational_router,
    REGISTRY as ORGANIZATION_REGISTRY, EXIT_REGISTRIES as FAMILY_EXIT_REGISTRIES)
from app.research.currency_pair_taxonomy import classify_currency_pair
from app.signals import SignalStore
from app.research.signal_path_service import evaluate_stored_signal_against_snapshot
from app.research.director import ResearchDirector
from app.research.evaluation import evaluate_walk_forward, HOLD_BARS
from app.research.comparison import compare_research_families, compare_aligned_research_families
from app.research.dependence import power_analysis, dependence_diagnostics
from app.research.bootstrap_power import bootstrap_power_analysis
from app.research.invention import generate_inventions
from app.research.opportunity_intelligence import discover_opportunities, invent_hypotheses
from app.research.signal_capacity import daily_signal_targets
from app.research.turning_point_engine import detect_turning_point_candidates
from app.research.research_calendar import inventor_status
from app.research.event_intelligence import validate_event_calendar, evaluate_pre_release_analogs
from app.research.invention_registry import InventionRegistry
from app.research.invention_evaluation_registry import InventionEvaluationRegistry
from app.research.autonomy import build_autonomous_research_cycle, evaluate_invention_readiness
from app.research.decision_council import ChiefDecisionEngineer
from app.research.adaptive_tools import select_research_tools
from app.research.tool_evidence_registry import ToolEvidenceRegistry
from app.research.segmented_performance import summarize_segmented_oos
from app.research.news_intelligence import validate_news_feed, high_impact_release_window
from app.research.sandbox import execute_sandbox
from app.research.sandbox_run_registry import SandboxRunRegistry
from app.research.compiler import compile_invention
from app.data.contracts import MarketSnapshot
from app.research.power_registry import PowerRegistry
from app.research.study_registry import StudyRegistry
from app.research.registry import ExperimentRegistry
from app.data.snapshot_registry import SnapshotRegistry, SnapshotConflict
from app.data.provenance_attestation_registry import (
    ProvenanceAttestationRegistry, load_trusted_ed25519_keys,
    INDEPENDENT_STATUS as PROVENANCE_INDEPENDENT_STATUS,
)
from app.data.provider_client import fetch_provider_snapshot, ProviderNotConfigured, ProviderContractError
from app.data.provider_client import fetch_biquote_snapshot
from app.data.biquote_context import fetch_biquote_market_news, fetch_biquote_economic_calendar
import httpx
from app.data.public_macro_client import fetch_ecb_reference_rates, PublicMacroSourceError
from app.data.context_provider_client import fetch_context_envelope, ContextProviderNotConfigured, ContextProviderContractError
from app.data.free_public_api import router as free_public_data_router
from app.research.optimizer import next_parameter_generation
from app.audit.daily import build_daily_audit
from app.core.scheduler import start_daily_audit, stop_scheduler
from app.core.readiness import operational_readiness
from app.research.scientific_evaluator import evaluate_scientific_evidence
from app.research.candidate_evidence_artifact import build_registered_candidate_artifact
from app.research.mathematical_verifier import verifier_manifest
from app.research.mathematical_verification_registry import MathematicalVerificationRegistry
from app.research.independent_review_registry import IndependentReviewRegistry
from app.research.final_chain_evaluator import evaluate_final_chain
from app.research.final_chain_registry import FinalChainEvaluationRegistry
from app.research.evidence_content_registry import EvidenceContentVerificationRegistry
from app.research.wave_formation import analyze_wave_formation
from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
from app.research.scientific_preregistration_registry import ScientificPreregistrationRegistry
from app.research.parameter_grid_registry import ParameterGridPreregistrationRegistry
from app.research.parameter_candidate_evidence_registry import ParameterCandidateEvidenceRegistry
from app.research.multiple_testing import evaluate_preregistered_family
from app.research.multiplicity_registry import MultiplicityFamilyRegistry
from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
from app.research.context_evidence import validate_context_evidence
from app.research.context_registry import ContextEvidenceRegistry, ContextEvidenceConflict
from app.research.specialist_contract import build_input_manifest, validate_specialist_output, canonical_sha256, _feature_bundle as specialist_feature_bundle, ROLES
from app.research.specialist_provider_client import (SpecialistGatewayConfig, SpecialistGatewayNotConfigured, SpecialistGatewayContractError, request_specialist_review)
from concurrent.futures import ThreadPoolExecutor
from app.research.specialist_evidence_registry import SpecialistEvidenceRegistry
from app.research.outcome_api import (router as outcome_router, register_discovery_candidates,
    register_family_manager_candidate, LEDGER as OUTCOME_LEDGER)
from app.research.paper_trading_api import router as paper_trading_router
from app.research.paper_portfolio_api import router as paper_portfolio_router
from app.research.economic_calendar_api import router as economic_calendar_router
from app.research.independent_ai_family import router as independent_ai_router
from app.research.independent_ai_generator import router as independent_ai_generator_router
from app.research.scheduled_market_scan import market_scan_config, run_scheduled_market_scan
from app.research.trading_signal_api import router as trading_signal_router

BASE=Path(__file__).resolve().parents[1]
load_dotenv(BASE/".env")
DATA_DIR=BASE/"data"
DATA_DIR.mkdir(parents=True,exist_ok=True)
DB_PATH=DATA_DIR/"signals.sqlite3"
STORE=SignalStore(str(DB_PATH))
EXPERIMENTS=ExperimentRegistry(str(DATA_DIR/"experiments.sqlite3"))
SNAPSHOTS=SnapshotRegistry(str(DATA_DIR/"snapshots.sqlite3"))
POWER=PowerRegistry(str(DATA_DIR/"power.sqlite3"))
STUDIES=StudyRegistry(str(DATA_DIR/"studies.sqlite3"))
INVENTIONS=InventionRegistry(str(DATA_DIR/"inventions.sqlite3"))
INVENTION_ASSESSMENTS=InventionEvaluationRegistry(str(DATA_DIR/"invention_assessments.sqlite3"))
SANDBOX_RUNS=SandboxRunRegistry(str(DATA_DIR/"sandbox_oos_runs.sqlite3"))
PROVENANCE_ATTESTATIONS=ProvenanceAttestationRegistry(str(DATA_DIR/"provenance_attestations.sqlite3"))
PROVENANCE_TRUSTED_KEYS=load_trusted_ed25519_keys(os.getenv("IMI_PROVENANCE_TRUSTED_ED25519_KEYS"))
TOOL_EVIDENCE=ToolEvidenceRegistry(str(DATA_DIR/"tool_evidence.sqlite3"))
SCIENTIFIC_ASSESSMENTS=ScientificAssessmentRegistry(str(DATA_DIR/"scientific_assessments.sqlite3"))
SCIENTIFIC_PREREGISTRATIONS=ScientificPreregistrationRegistry(str(DATA_DIR/"scientific_preregistrations.sqlite3"))
PARAMETER_GRIDS=ParameterGridPreregistrationRegistry(str(DATA_DIR/"parameter_grid_preregistrations.sqlite3"))
PARAMETER_CANDIDATE_EVIDENCE=ParameterCandidateEvidenceRegistry(str(DATA_DIR/"parameter_candidate_evidence.sqlite3"))
MULTIPLICITY_FAMILIES=MultiplicityFamilyRegistry(str(DATA_DIR/"multiplicity_families.sqlite3"))
MULTIPLICITY_ASSESSMENTS=MultiplicityAssessmentRegistry(str(DATA_DIR/"multiplicity_assessments.sqlite3"))
CONTEXT_EVIDENCE=ContextEvidenceRegistry(str(DATA_DIR/"context_evidence.sqlite3"))
SPECIALIST_EVIDENCE=SpecialistEvidenceRegistry(str(DATA_DIR/"specialist_evidence.sqlite3"))
MATH_VERIFICATIONS=MathematicalVerificationRegistry(str(DATA_DIR/"math_verifications.sqlite3"))
INDEPENDENT_REVIEWS=IndependentReviewRegistry(str(DATA_DIR/"independent_reviews.sqlite3"))
REVIEW_TRUSTED_KEYS=load_trusted_ed25519_keys(os.getenv("IMI_REVIEW_TRUSTED_ED25519_KEYS"))
FINAL_CHAIN_EVALUATIONS=FinalChainEvaluationRegistry(str(DATA_DIR/"final_chain_evaluations.sqlite3"))
EVIDENCE_CONTENT_VERIFICATIONS=EvidenceContentVerificationRegistry(str(DATA_DIR/"evidence_content_verifications.sqlite3"))
CHIEF_ENGINEER=ChiefDecisionEngineer()
DIRECTOR=ResearchDirector(specialist_evidence_registry=SPECIALIST_EVIDENCE,
                          organization_registry=ORGANIZATION_REGISTRY,
                          family_exit_registries=FAMILY_EXIT_REGISTRIES,
                          snapshot_registry=SNAPSHOTS,
                          outcome_candidate_capture=register_family_manager_candidate)
API_TOKEN=os.getenv("IMI_API_TOKEN","")
ENV=os.getenv("IMI_ENV","production")
SCAN_JOB_PATH=DATA_DIR/"audits"/"market_scan_job.json"
SCAN_JOB_LOCK=threading.Lock()

def _write_scan_job(payload:dict):
    SCAN_JOB_PATH.parent.mkdir(parents=True,exist_ok=True)
    temporary=SCAN_JOB_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    os.replace(temporary,SCAN_JOB_PATH)

def _read_scan_job():
    if not SCAN_JOB_PATH.exists():
        return None
    try:
        payload=json.loads(SCAN_JOB_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload,dict) else None
    except (OSError,ValueError):
        return None

def _recover_interrupted_scan_job():
    """Fail closed on a persisted queued/running job after an app process restart."""
    current=_read_scan_job()
    if not current or current.get("status") not in {"QUEUED","RUNNING"}:
        return False
    current.update({
        "status":"FAILED_CLOSED",
        "completed_at":datetime.now(timezone.utc).isoformat(),
        "error_type":"PROCESS_RESTART_INTERRUPTED_SCAN",
        "signal_pipeline_status":"INTERRUPTED_BEFORE_CANDIDATE_PIPELINE",
        "approved_signal_publication":"NOT_PERFORMED_BY_SCAN_JOB",
        "broker_execution":"DISABLED",
    })
    _write_scan_job(current)
    return True

# BackgroundTasks are process-local. A service restart cannot resume their stack.
# Recover the durable job marker so the next scan request can start a fresh run.
_RECOVERED_INTERRUPTED_SCAN=_recover_interrupted_scan_job()

def _execute_market_scan_job(job_id:str,symbols:list[str]):
    if not SCAN_JOB_LOCK.acquire(blocking=False):
        current=_read_scan_job() or {}
        if current.get("job_id")==job_id:
            current.update({"status":"REJECTED","error_type":"SCAN_ALREADY_RUNNING"})
            _write_scan_job(current)
        return
    try:
        job=_read_scan_job() or {"job_id":job_id,"symbols":symbols}
        job.update({"status":"RUNNING","started_at":datetime.now(timezone.utc).isoformat()})
        _write_scan_job(job)
        def progress(update:dict):
            current=_read_scan_job() or {"job_id":job_id,"symbols":symbols}
            current.update({
                "status":"RUNNING",
                "progress": {
                    "completed_scans": int(update.get("completed_scans",0)),
                    "requested_scans": int(update.get("requested_scans",0)),
                    "last_item": update.get("last_item"),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                "signal_pipeline_status":"SCAN_RUNNING_CANDIDATE_CAPTURE_ONLY",
                "approved_signal_publication":"AWAITING_FAMILY_MANAGER_AND_CHIEF",
                "broker_execution":"DISABLED",
            })
            _write_scan_job(current)
        report=run_scheduled_market_scan(
            SNAPSHOTS,symbols=symbols,progress_callback=progress,signal_store=STORE
        )
        job.update({
            "status":report.get("status","UNKNOWN"),
            "completed_at":datetime.now(timezone.utc).isoformat(),
            "completed_scans":report.get("completed_scans",0),
            "failed_scans":report.get("failed_scans",0),
            "candidate_capture_status":report.get("candidate_capture_status"),
            "signal_pipeline_status": report.get("candidate_capture_status","UNKNOWN"),
            "approved_signal_publication":"AWAITING_FAMILY_MANAGER_AND_CHIEF",
            "live_data_signal_count":report.get("live_data_signal_count",0),
            "broker_execution":"DISABLED",
            "signal_emission":report.get("signal_emission","NO_QUALIFIED_LIVE_SIGNAL"),
            "trading":"DISABLED",
        })
        _write_scan_job(job)
    except Exception as exc:
        job=_read_scan_job() or {"job_id":job_id,"symbols":symbols}
        job.update({
            "status":"FAILED_CLOSED",
            "completed_at":datetime.now(timezone.utc).isoformat(),
            "error_type":type(exc).__name__,
            "signal_pipeline_status":"FAILED_CLOSED",
            "approved_signal_publication":"NOT_PERFORMED_AFTER_SCAN_FAILURE",
            "broker_execution":"DISABLED",
            "signal_emission":"DISABLED",
            "trading":"DISABLED",
        })
        _write_scan_job(job)
    finally:
        SCAN_JOB_LOCK.release()

def authorize(authorization: str | None):
    if ENV=="development" and not API_TOKEN:return
    supplied=(authorization or "").removeprefix("Bearer ").strip()
    if len(API_TOKEN) < 32 or not hmac.compare_digest(supplied,API_TOKEN):
        raise HTTPException(status_code=401,detail="Unauthorized")

@asynccontextmanager
async def lifespan(app):
    start_daily_audit(STORE,EXPERIMENTS,SNAPSHOTS,INVENTIONS,INVENTION_ASSESSMENTS,
                      outcome_ledger=OUTCOME_LEDGER,tool_evidence_registry=TOOL_EVIDENCE)
    yield
    stop_scheduler()

app=FastAPI(title="Independent Market Intelligence",version="0.5.0",
    description="Independent shadow research. No broker connection and no trade execution.",
    lifespan=lifespan)
app.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=64 * 1024 * 1024)
app.include_router(tool_specialization_router)
app.include_router(organizational_router)
app.include_router(outcome_router)
app.include_router(paper_trading_router)
app.include_router(paper_portfolio_router)
app.include_router(economic_calendar_router)
app.include_router(independent_ai_router)
app.include_router(independent_ai_generator_router)
app.include_router(free_public_data_router)
app.include_router(trading_signal_router)

class ScientificEvidenceInput(BaseModel):
    artifact:dict
    preregistration:dict

class SpecialistInputManifestInput(BaseModel):
    snapshot_id:str=Field(min_length=1,max_length=128)
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    horizon:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    evidence_refs:list[dict]

class SpecialistEvidenceInput(BaseModel):
    snapshot_id:str=Field(min_length=1,max_length=128)
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    horizon:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    evidence_refs:list[dict]
    output:dict


class SpecialistPanelInput(BaseModel):
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    horizon:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    evidence_refs:list[dict]
    roles:list[str]=Field(default_factory=lambda:sorted(ROLES),min_length=1,max_length=12)
    invention_id:str|None=Field(default=None,min_length=64,max_length=64)

class ScientificPreregistrationInput(BaseModel):
    specification:dict

class ParameterGridPreregistrationInput(BaseModel):
    specification:dict

class ParameterGridEvaluationInput(BaseModel):
    grid_id:str=Field(min_length=1,max_length=128)

class ParameterCandidateEvidenceInput(BaseModel):
    hypothesis_id:str=Field(min_length=1,max_length=128)

class CandidateEvidenceAssessmentInput(BaseModel):
    multiplicity_assessment_id:str|None=Field(default=None,min_length=1,max_length=128)

class RegisteredScientificEvidenceInput(BaseModel):
    preregistration_id:str=Field(min_length=1,max_length=128)
    multiplicity_assessment_id:str|None=Field(default=None,min_length=1,max_length=128)
    artifact:dict

class RegisteredCandidateEvidenceAssessmentInput(BaseModel):
    evidence_id:str=Field(min_length=1,max_length=128)
    multiplicity_assessment_id:str|None=Field(default=None,min_length=1,max_length=128)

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
    session:str|None=None
    regime:str|None=None
    event_context:str|None=None
    event_type:str|None=Field(default=None,max_length=64)
    tool_id:str|None=Field(default=None,max_length=128)

class MultiplicityFamilyInput(BaseModel):
    specification:dict


class RegisteredMultiplicityAssessmentInput(BaseModel):
    family_id:str=Field(min_length=1,max_length=128)
    candidates:list[dict]=Field(min_length=2,max_length=256)


class ContextEvidenceInput(BaseModel):
    envelope:dict


class ProvenanceAttestationInput(BaseModel):
    snapshot_id:str=Field(min_length=1,max_length=128)
    receipt:dict


class IndependentReviewInput(BaseModel):
    receipt:dict


class EvidenceContentVerificationInput(BaseModel):
    attestation_type:Literal["PROVENANCE_ATTESTATION","INDEPENDENT_REVIEW"]
    attestation_id:str=Field(min_length=64,max_length=64)
    evidence_role:Literal["SOURCE_LICENSE_DOCUMENT","REVIEWER_CREDENTIAL","REVIEW_EVIDENCE"]
    content_base64:str=Field(min_length=4,max_length=14000000)


class FinalChainEvaluationInput(BaseModel):
    invention_id:str=Field(min_length=64,max_length=64)
    preregistration_id:str=Field(min_length=1,max_length=128)
    snapshot_id:str=Field(min_length=1,max_length=128)
    sandbox_run_id:str=Field(min_length=64,max_length=64)
    parameter_grid_id:str|None=Field(default=None,min_length=1,max_length=128)
    candidate_evidence_id:str|None=Field(default=None,min_length=1,max_length=128)
    multiplicity_family_id:str|None=Field(default=None,min_length=1,max_length=128)
    multiplicity_assessment_id:str|None=Field(default=None,min_length=1,max_length=128)
    scientific_assessment_id:str|None=Field(default=None,min_length=1,max_length=128)
    mathematical_receipt_id:str|None=Field(default=None,min_length=1,max_length=128)
    provenance_attestation_id:str|None=Field(default=None,min_length=64,max_length=64)
    independent_review_id:str|None=Field(default=None,min_length=64,max_length=64)


class ProviderSnapshotRequest(BaseModel):
    symbol:str=Field(min_length=3,max_length=32)
    timeframe:str=Field(min_length=2,max_length=8)


class SnapshotInput(BaseModel):
    symbol:str
    timeframe:str
    source:str
    source_timestamp:str
    source_license_ref:str|None=None
    provider_dataset_id:str|None=None
    snapshot_id:str
    candles:list[dict]=Field(min_length=120,max_length=200000)

class StoredEvaluationInput(BaseModel):
    confirmatory_study_id:str|None=None
    confirmatory_look_number:int|None=Field(default=None,ge=1,le=100)
    spread_bps:float=Field(ge=0,le=100)
    commission_bps:float=Field(ge=0,le=100)
    slippage_bps:float=Field(ge=0,le=100)
    swap_bps:float=Field(ge=0,le=100)
    folds:int=Field(default=3,ge=2,le=8)
    min_oos_trades:int=Field(default=30,ge=1,le=10000)


class AutonomyCycleInput(BaseModel):
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    session:Literal["ASIA","LONDON","NEW_YORK","OVERLAP","OFF_HOURS","UNKNOWN"]="UNKNOWN"
    regime:Literal["TRENDING","RANGING","HIGH_VOLATILITY","LOW_VOLATILITY","TRANSITION","UNKNOWN"]="UNKNOWN"
    observed:dict=Field(default_factory=dict)
    available_tools:list[str]=Field(default_factory=list)
    invention_evidence:dict=Field(default_factory=dict)

class DecisionPreviewInput(BaseModel):
    evidence_by_family:dict=Field(default_factory=dict)
    news:list[dict]=Field(default_factory=list)
    macro:list[dict]=Field(default_factory=list)
    news_feed_verified:bool=False
    macro_feed_verified:bool=False
    context_snapshot_ids:list[str]=Field(default_factory=list,max_length=8)
    expected_context_timeframes:list[str]=Field(default_factory=list,max_length=8)
    pair_families:list[str]=Field(default_factory=list,max_length=16)

class AdaptiveToolSelectionInput(BaseModel):
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    session:Literal["ASIA","LONDON","NEW_YORK","OVERLAP","OFF_HOURS","UNKNOWN"]
    regime:Literal["TRENDING","RANGING","HIGH_VOLATILITY","LOW_VOLATILITY","TRANSITION","UNKNOWN"]
    event_context:Literal["PRE_RELEASE","RELEASE","POST_RELEASE","NO_EVENT","UNKNOWN"]="UNKNOWN"
    event_type:str=Field(default="UNKNOWN",min_length=1,max_length=64)
    performance:list[dict]=Field(default_factory=list,max_length=500)

class InventionReadinessInput(BaseModel):
    evidence:dict=Field(default_factory=dict)

class SandboxExecutionInput(BaseModel):
    snapshot_id:str=Field(min_length=1,max_length=128)
    preregistration_id:str|None=Field(default=None,min_length=1,max_length=128)
    provenance_attestation_id:str|None=Field(default=None,min_length=64,max_length=64)
    parameter_values:dict[str,int]=Field(default_factory=dict)
    costs_bps:dict[str,float]=Field(default_factory=dict)
    train_fraction:float=Field(default=0.7,ge=0.5,le=0.9)
    folds:int=Field(default=3,ge=2,le=8)
    program:dict|None=None

class InventionGenerationInput(BaseModel):
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]|None=None
    limit:int=Field(default=32,ge=1,le=32)

class PowerPreRegistrationInput(BaseModel):
    standard_deviation_bps:float=Field(gt=0,le=10000)
    minimum_detectable_effect_bps:float=Field(gt=0,le=10000)
    alpha:float=Field(default=0.05,gt=0,lt=1)
    target_power:float=Field(default=0.80,gt=0.5,lt=1)
    temporal_design_effect:float=Field(default=1.0,ge=1,le=100)
    cluster_design_effect:float=Field(default=1.0,ge=1,le=100)
    cluster_size:float=Field(default=1.0,ge=1,le=100000)
    intracluster_correlation:float=Field(default=0.0,ge=0,le=1)

class BootstrapPowerInput(BaseModel):
    pilot_returns_bps:list[float]=Field(min_length=20,max_length=20000)
    minimum_detectable_effect_bps:float=Field(gt=0,le=10000)
    alpha:float=Field(default=0.05,gt=0,lt=1)
    target_power:float=Field(default=0.80,gt=0.5,lt=1)
    block_length:int|None=Field(default=None,ge=1,le=20000)
    n_resamples:int=Field(default=1999,ge=499,le=10000)
    max_sample_size:int=Field(default=5000,ge=20,le=20000)
    seed:int=20261219

class PowerAssessmentInput(BaseModel):
    observed_n:int=Field(ge=0,le=200000)
    observed_returns_bps:list[float]|None=Field(default=None,max_length=200000)
    cluster_ids:list[str]|None=Field(default=None,max_length=200000)

class StudyPreRegistrationInput(BaseModel):
    study_name:str=Field(min_length=3,max_length=120)
    hypothesis_count:int=Field(ge=1,le=256)
    planned_looks:int=Field(ge=1,le=100)
    familywise_alpha:float=Field(default=0.05,gt=0,lt=1)
    correction:Literal["holm","bonferroni"]="holm"
    hypothesis_ids:list[str]|None=Field(default=None,max_length=256)

class StudyAssessmentInput(BaseModel):
    look_number:int=Field(ge=1,le=100)
    p_values:list[float]=Field(min_length=1,max_length=256)

class EvaluationInput(BaseModel):
    confirmatory_study_id:str|None=None
    confirmatory_look_number:int|None=Field(default=None,ge=1,le=100)
    symbol:str
    timeframe:str
    source:str
    source_timestamp:str
    source_license_ref:str|None=None
    provider_dataset_id:str|None=None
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
    provider=os.getenv("IMI_MARKET_DATA_PROVIDER","NOT_CONFIGURED").strip().upper()
    configured=market_scan_config() is not None
    if not configured:
        provider="NOT_CONFIGURED"
    specialist_status="NOT_CONFIGURED"
    specialist_roles_covered=0
    try:
        specialist_config=SpecialistGatewayConfig.from_env()
        specialist_roles_covered=sum(
            1 for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")
            for role in ROLES
            if specialist_config.route_for(role,family)
        )
        specialist_status="CONFIGURED" if specialist_roles_covered==len(ROLES)*4 else "PARTIAL"
    except Exception:
        pass
    try:
        from app.research.independent_ai_generator import _configuration as _independent_ai_config
        independent_ai=_independent_ai_config()
        independent_ai_status="CONFIGURED"
        independent_ai_provider=independent_ai["provider_id"]
        independent_ai_model=independent_ai["model_id"]
    except Exception:
        independent_ai_status="NOT_CONFIGURED"
        independent_ai_provider=None
        independent_ai_model=None
    return {"status":"ok","mode":"shadow_research","trading":"DISABLED",
            "signal_emission":"DISABLED",
            "build_version":os.getenv("IMI_BUILD_VERSION","UNVERSIONED"),
            "build_commit":os.getenv("IMI_DEPLOYED_GIT_SHA","UNKNOWN"),
            "deployment_branch":os.getenv("IMI_DEPLOYED_BRANCH","UNKNOWN"),
            "deployed_at_utc":os.getenv("IMI_DEPLOYED_AT_UTC","UNKNOWN"),
            "market_data_provider":provider,
            "live_quote_provider":"BIQUOTE_READ_ONLY",
            "external_ai_reviewer":specialist_status,
            "external_ai_role_family_routes":specialist_roles_covered,
            "independent_ai_fifth_family":independent_ai_status,
            "independent_ai_provider":independent_ai_provider,
            "independent_ai_model":independent_ai_model,
            "walk_forward_evaluator":"AVAILABLE"}

@app.get("/api/operations/readiness")
def operations_readiness(authorization: str | None = Header(default=None)):
    """Report concrete setup blockers; this endpoint never enables live operation."""
    authorize(authorization)
    return operational_readiness()


@app.get("/",response_class=HTMLResponse)
def dashboard():
    """Serve the professional IMI terminal as the default application."""
    return (BASE/"app"/"professional_terminal.html").read_text(encoding="utf-8")

@app.get("/legacy",response_class=HTMLResponse)
def legacy_dashboard():
    """Keep the original research dashboard accessible for existing workflows."""
    return (BASE/"app"/"dashboard.html").read_text(encoding="utf-8")

@app.get("/api/research/signals/{signal_id}/path-evaluation/{snapshot_id}")
def evaluate_signal_history_path(signal_id: str, snapshot_id: str,
                                 authorization: str | None = Header(default=None)):
    """Read-only TP/SL touch evaluation against a later, provenance-matched snapshot."""
    authorize(authorization)
    signal = STORE.get(signal_id)
    if signal is None:
        raise HTTPException(status_code=404, detail="Signal not found")
    try:
        return evaluate_stored_signal_against_snapshot(signal, snapshot_id, SNAPSHOTS)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail="Snapshot integrity verification failed") from exc


@app.get("/api/signals")
def list_signals(family:str|None=Query(default=None),limit:int=Query(default=200,ge=1,le=500),
                 authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":STORE.list(family,limit)}

@app.post("/api/signals")
def create_signal(body:SignalInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    raise HTTPException(status_code=403,detail="Signal emission is disabled in the independent research lab")


@app.get("/api/research/candidates/latest")
def latest_research_candidates(authorization:str|None=Header(default=None)):
    """Return the latest verified scan report as research candidates, not trade signals."""
    authorize(authorization)
    path=DATA_DIR/"audits"/"market_scan_latest.json"
    if not path.exists():
        return {"status":"NO_SCAN_YET","items":[],"signal_emission":"DISABLED","trading":"DISABLED"}
    try:
        report=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError) as exc:
        raise HTTPException(status_code=500,detail="Latest market scan report is unreadable") from exc
    items=[]
    for scan in report.get("items",[]):
        candidate=scan.get("opportunity_discovery") if isinstance(scan,dict) else None
        if scan.get("status")=="COMPLETED" and isinstance(candidate,dict):
            items.append({"symbol":scan.get("symbol"),"family":scan.get("family"),
                         "timeframe":scan.get("timeframe"),"snapshot_id":scan.get("snapshot_id"),
                         "snapshot_sha256":scan.get("snapshot_sha256"),
                         "source_timestamp":scan.get("source_timestamp"),"source_status":"VERIFIED_SNAPSHOT",
                         "candidate":candidate,"technical_signal":scan.get("technical_signal"),
                         "signal_record":scan.get("signal_record"),
                         "classification":"TECHNICAL_SIGNAL_CANDIDATE" if scan.get("technical_signal") else "RESEARCH_CANDIDATE_NO_SETUP"})
    diagnostics=[
        {"symbol":scan.get("symbol"),"family":scan.get("family"),
         "timeframe":scan.get("timeframe"),"status":scan.get("status"),
         "error_type":scan.get("error_type"),"reason":scan.get("reason")}
        for scan in report.get("items",[])
        if isinstance(scan,dict) and scan.get("status")!="COMPLETED"
    ]
    return {"status":report.get("status","UNKNOWN"),"run_id":report.get("run_id"),
            "source_interpretation":report.get("interpretation"),"requested_scans":report.get("requested_scans",0),
            "completed_scans":report.get("completed_scans",0),"failed_scans":report.get("failed_scans",0),
            "items":items,"scan_diagnostics":diagnostics,
            "live_data_signal_count":report.get("live_data_signal_count",0),
            "signal_emission":report.get("signal_emission","DISABLED"),
            "broker_execution":report.get("broker_execution","DISABLED"),
            "trading":"DISABLED",
            "scientific_approval":"NOT_GRANTED"}


@app.post("/api/research/candidates/scan-now")
def scan_research_candidates_now(background_tasks:BackgroundTasks,
                                 symbols:str|None=None,
                                 authorization:str|None=Header(default=None)):
    """Queue a bounded background scan; optional symbols must be a subset of the approved runtime allowlist."""
    authorize(authorization)
    config=market_scan_config()
    if config is None:
        raise HTTPException(status_code=409,detail="Research scan is not configured. Enable the approved research data provider first.")
    requested_symbols=list(config["symbols"])
    if symbols is not None and len(symbols)>160:
        raise HTTPException(status_code=422,detail="Requested scan symbols parameter exceeds 160 characters.")
    if symbols is not None:
        requested_symbols=[item.strip().upper() for item in symbols.split(",") if item.strip()]
        if (not requested_symbols or len(requested_symbols)>len(config["symbols"])
                or len(set(requested_symbols))!=len(requested_symbols)
                or any(item not in config["symbols"] for item in requested_symbols)):
            raise HTTPException(status_code=422,detail="Requested scan symbols must be a unique subset of the approved runtime symbols.")
    current=_read_scan_job()
    if current and current.get("status") in {"QUEUED","RUNNING"}:
        return {"status":current.get("status"),"job_id":current.get("job_id"),
                "symbols":current.get("symbols",[]),
                "signal_emission":"DISABLED","trading":"DISABLED"}
    job_id=uuid.uuid4().hex
    job={"job_id":job_id,"status":"QUEUED","symbols":requested_symbols,
         "queued_at":datetime.now(timezone.utc).isoformat(),
         "signal_emission":"DISABLED","trading":"DISABLED"}
    _write_scan_job(job)
    background_tasks.add_task(_execute_market_scan_job,job_id,requested_symbols)
    return {"status":"QUEUED","job_id":job_id,"symbols":requested_symbols,
            "signal_emission":"DISABLED","trading":"DISABLED"}

@app.get("/api/research/candidates/scan-status/{job_id}")
def get_research_scan_status(job_id:str,authorization:str|None=Header(default=None)):
    authorize(authorization)
    job=_read_scan_job()
    if not job or job.get("job_id")!=job_id:
        raise HTTPException(status_code=404,detail="Research scan job not found")
    return job


@app.post("/api/research/inventions/generate")
def create_research_inventions(body:InventionGenerationInput,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    calendar=inventor_status()
    if not calendar["inventor_enabled"]:
        raise HTTPException(status_code=423,detail=calendar)
    try:
        specifications=generate_inventions(body.family,body.limit)
        items=INVENTIONS.add_many(specifications)
        return {
            "mode":"CONSTRAINED_HYPOTHESIS_INVENTION",
            "grammar_version":"imi-hypothesis-grammar-v1",
            "generated":len(items),
            "items":items,
            "guardrails":[
                "Generated specifications are falsifiable research hypotheses, not executable code.",
                "No signal engine, live strategy, broker, or deployment is modified.",
                "Every hypothesis requires all five acceptance gates and independent review.",
            ],
        }
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/inventions")
def list_research_inventions(
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]|None=None,
    limit:int=Query(default=100,ge=1,le=500),
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    return {"items":INVENTIONS.list(family,limit)}


@app.post("/api/research/intelligence/discover/{snapshot_id}")
def discover_and_invent_opportunities(
    snapshot_id:str,
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]|None=Query(default=None),
    limit:int=Query(default=24,ge=1,le=48),
    authorization:str|None=Header(default=None),
):
    """Discover market-state candidates and synthesize bounded hypotheses; never emit signals."""
    authorize(authorization)
    payload=SNAPSHOTS.get(snapshot_id)
    if payload is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    snapshot=MarketSnapshot(
        symbol=payload["symbol"],timeframe=payload["timeframe"],
        candles=tuple(payload["candles"]),source=payload["source"],
        source_timestamp=payload["source_timestamp"],
        snapshot_id=payload["snapshot_id"],status="VALID")
    try:
        discovery=discover_opportunities(snapshot)
        outcome_registration=register_discovery_candidates(payload,discovery["opportunities"])
        calendar=inventor_status()
        proposals=invent_hypotheses(snapshot,family=family,limit=limit) if calendar["inventor_enabled"] else []
        stored=INVENTIONS.add_many(proposals) if proposals else []
        return {
            "discovery":discovery,
            "signal_capacity_policy":daily_signal_targets(),
            "outcome_registration":outcome_registration,
            "inventor":{
                "calendar_status":inventor_status(),
                "grammar_version":"imi-discovery-invention-grammar-v1",
                "generated":len(stored),
                "items":stored,
                "execution_status":"SPECIFICATION_ONLY_NOT_EXECUTABLE" if calendar["inventor_enabled"] else "PAUSED_BY_RESEARCH_CALENDAR",
            },
            "evaluator":{
                "status":"AWAITING_PREREGISTERED_OOS_EVIDENCE",
                "probability_estimation":"NOT_AVAILABLE_FROM_A_SINGLE_MARKET_SNAPSHOT",
            },
            "chief_decision":{
                "status":"RESEARCH_PRIORITIZATION_ONLY",
                "signal_emission":"DISABLED",
                "production_execution":"DISABLED",
            },
            "evidence_warning":"A snapshot can discover conditions, not prove profitability. Caller-provided booleans are not accepted as empirical proof.",
        }
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/intelligence/turning-points/{snapshot_id}")
def discover_turning_point_opportunities(
    snapshot_id:str,
    authorization:str|None=Header(default=None),
):
    """Detect research-only BUY-near-floor / SELL-near-ceiling reversal candidates."""
    authorize(authorization)
    payload=SNAPSHOTS.get(snapshot_id)
    if payload is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    snapshot=MarketSnapshot(
        symbol=payload["symbol"],timeframe=payload["timeframe"],
        candles=tuple(payload["candles"]),source=payload["source"],
        source_timestamp=payload["source_timestamp"],
        snapshot_id=payload["snapshot_id"],status="VALID")
    try:
        result=detect_turning_point_candidates(snapshot)
        result["evidence_status"]="DIAGNOSTIC_ONLY_REQUIRES_PREREGISTERED_OOS_AND_FIVE_GATES"
        result["promotion_status"]="FORBIDDEN_PENDING_INDEPENDENT_VALIDATION"
        return result
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/autonomy/cycle")
def run_autonomous_research_cycle(body:AutonomyCycleInput,
                                  authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        cycle=build_autonomous_research_cycle(
            family=body.family,session=body.session,regime=body.regime,
            observed=body.observed,available_tools=body.available_tools)
        if body.invention_evidence:
            for assessment in cycle["invention_evaluations"]:
                spec=next(x for x in cycle["inventions"]
                          if x["invention_id"]==assessment["invention_id"])
                refreshed=evaluate_invention_readiness(spec,body.invention_evidence)
                assessment.update(refreshed)
        INVENTIONS.add_many(cycle["inventions"])
        for spec, assessment in zip(cycle["inventions"], cycle["invention_evaluations"]):
            INVENTION_ASSESSMENTS.record(
                spec["invention_id"], body.invention_evidence, assessment)
        cycle["persisted_inventions"]=len(cycle["inventions"])
        cycle["persisted_assessments"]=len(cycle["invention_evaluations"])
        cycle["evidence_provenance"]="CALLER_SUPPLIED_EVIDENCE_IS_NOT_INDEPENDENTLY_VERIFIED"
        return cycle
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/inventions/{invention_id}/evaluate")
def evaluate_invention_api(invention_id:str,body:InventionReadinessInput,
                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    item=next((x for x in INVENTIONS.list(limit=500)
               if x["invention_id"]==invention_id),None)
    if item is None:
        raise HTTPException(status_code=404,detail="Invention not found")
    assessment=evaluate_invention_readiness(item["specification"],body.evidence)
    try:
        stored=INVENTION_ASSESSMENTS.record(invention_id,body.evidence,assessment)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    return {**stored,"assessment":assessment,
            "evidence_provenance":"CALLER_SUPPLIED_NOT_INDEPENDENTLY_VERIFIED",
            "production_promotion":"FORBIDDEN"}


@app.post("/api/research/inventions/{invention_id}/sandbox")
def execute_invention_in_sandbox(invention_id:str,body:SandboxExecutionInput,
                                 authorization:str|None=Header(default=None)):
    """Run a bounded allow-listed DSL program against a checksum-verified snapshot."""
    authorize(authorization)
    item=next((x for x in INVENTIONS.list(limit=500)
               if x["invention_id"]==invention_id),None)
    if item is None:
        raise HTTPException(status_code=404,detail="Invention not found")
    snapshot=SNAPSHOTS.get(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        if item["specification"].get("invention_id") != invention_id:
            raise ValueError("registered invention identity does not match the requested ID")
        compiled_program=compile_invention(
            item["specification"],
            parameter_values=body.parameter_values,
            costs_bps=body.costs_bps,
            train_fraction=body.train_fraction,
            folds=body.folds,
        )
        if body.program is not None and body.program != compiled_program:
            raise ValueError("caller-supplied program does not exactly match the registered invention compilation")
        preregistration=None
        preregistration_sha256=None
        preregistration_linkage_status="UNLINKED_EXPLORATORY_NOT_ELIGIBLE"
        if body.preregistration_id is not None:
            preregistration=SCIENTIFIC_PREREGISTRATIONS.get(body.preregistration_id)
            if preregistration is None:
                raise HTTPException(status_code=404,detail="Scientific preregistration not found")
            prereg_spec=preregistration["specification"]
            binding=prereg_spec.get("invention_method_binding")
            if prereg_spec.get("invention_id") != invention_id:
                raise ValueError("preregistration is not bound to the requested invention")
            if prereg_spec.get("family") != item["family"]:
                raise ValueError("preregistration family does not match registered invention family")
            if not isinstance(binding,dict) or binding.get("invention_id") != invention_id:
                raise ValueError("preregistration lacks a valid invention-to-method binding declaration")
            if (binding.get("method_id") != prereg_spec.get("method_id")
                    or binding.get("method_sha256") != prereg_spec.get("method_sha256")
                    or binding.get("contract_version") != "imi-invention-method-binding-v1"):
                raise ValueError("preregistration invention-to-method binding does not match frozen method identity")
            preregistration_sha256=preregistration["preregistration_sha256"]
            preregistration_linkage_status="DECLARED_PENDING_INDEPENDENT_REVIEW"
        provenance_attestation=None
        provenance_attestation_sha256=None
        provenance_attestation_status="UNVERIFIED_NO_INDEPENDENT_ATTESTATION"
        if body.provenance_attestation_id is not None:
            provenance_attestation=PROVENANCE_ATTESTATIONS.get(
                body.provenance_attestation_id,PROVENANCE_TRUSTED_KEYS)
            if provenance_attestation is None:
                raise HTTPException(status_code=404,detail="Provenance attestation not found")
            if provenance_attestation["status"] != PROVENANCE_INDEPENDENT_STATUS:
                raise ValueError("provenance attestation lacks a configured independent trusted signature")
            if (provenance_attestation["snapshot_id"] != snapshot["snapshot_id"]
                    or provenance_attestation["snapshot_checksum_sha256"] != snapshot["checksum_sha256"]):
                raise ValueError("provenance attestation does not match the execution snapshot")
            provenance_attestation_sha256=provenance_attestation["attestation_id"]
            provenance_attestation_status="INDEPENDENT_ATTESTATION_VERIFIED_CLAIM_ONLY"
        elif body.preregistration_id is not None:
            raise ValueError("preregistered OOS execution requires a trusted independent provenance attestation")
        result=execute_sandbox(snapshot,compiled_program,invention_id)
        raw_trades=result.pop("trades")
        result["preregistration_id"]=body.preregistration_id
        result["preregistration_sha256"]=preregistration_sha256
        result["preregistration_linkage_status"]=preregistration_linkage_status
        result["provenance_attestation_id"]=body.provenance_attestation_id
        result["provenance_attestation_sha256"]=provenance_attestation_sha256
        result["provenance_attestation_status"]=provenance_attestation_status
        full_report={**result,"trades":raw_trades}
        run_evidence={
            "invention_id":invention_id,
            "snapshot_id":snapshot["snapshot_id"],
            "snapshot_checksum_sha256":snapshot["checksum_sha256"],
            "program_sha256":result["program_sha256"],
            "program":compiled_program,
            "preregistration_id":body.preregistration_id,
            "preregistration_sha256":preregistration_sha256,
            "preregistration_linkage_status":preregistration_linkage_status,
            "provenance_attestation_id":body.provenance_attestation_id,
            "provenance_attestation_sha256":provenance_attestation_sha256,
            "provenance_attestation_status":provenance_attestation_status,
            "source_provider":snapshot.get("source"),
            "source_timestamp":snapshot.get("source_timestamp"),
            "source_license_ref":snapshot.get("source_license_ref"),
            "provider_dataset_id":snapshot.get("provider_dataset_id"),
            "fold_summaries":result["fold_summaries"],
            "oos_start_timestamp":result["oos_start_timestamp"],
            "oos_end_timestamp":result["oos_end_timestamp"],
        }
        run_record=SANDBOX_RUNS.append(
            invention_id=invention_id,report=full_report,evidence=run_evidence,
            preregistration_id=body.preregistration_id,
            preregistration_sha256=preregistration_sha256,
        )
        assessment={
            **result,
            "sandbox_run_id":run_record["run_id"],
            "raw_trade_records_persisted":False,
            "ledger_status":"APPENDED",
        }
        assessment["assessment_id"]=hashlib.sha256(
            json.dumps(assessment,sort_keys=True,separators=(",",":"),
                       ensure_ascii=False,allow_nan=False).encode("utf-8")
        ).hexdigest()
        ledger=INVENTION_ASSESSMENTS.record(
            invention_id,
            {
                "snapshot_id":snapshot["snapshot_id"],
                "snapshot_checksum_sha256":snapshot["checksum_sha256"],
                "program_sha256":result["program_sha256"],
                "program":compiled_program,
                "sandbox_run_id":run_record["run_id"],
            },
            assessment,
        )
        return {
            **result,
            "trades":raw_trades,
            "ledger":{"assessment_id":ledger["assessment_id"],
                      "evidence_sha256":ledger["evidence_sha256"],
                      "assessed_at":ledger["assessed_at"]},
            "run_ledger":{"run_id":run_record["run_id"],
                          "created_at":run_record["created_at"],
                          "integrity_status":run_record["integrity_status"],
                          "preregistration_linkage_status":preregistration_linkage_status},
            "invention_name":item["specification"].get("name"),
            "invention_expression_status":item["specification"].get("execution_status"),
            "relationship_note":"The compiler used only the invention's explicit allow-listed sandbox_binding. Its free-form expression was not parsed or executed.",
        }
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/inventions/{invention_id}/evaluations")
def list_invention_evaluations(invention_id:str,
                               limit:int=Query(default=100,ge=1,le=500),
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    item=next((x for x in INVENTIONS.list(limit=500)
               if x["invention_id"]==invention_id),None)
    if item is None:
        raise HTTPException(status_code=404,detail="Invention not found")
    return {"items":INVENTION_ASSESSMENTS.list(invention_id,limit)}


def _verify_sandbox_run_references(record:dict):
    """Re-resolve external immutable references whenever a run is read."""
    payload=record["payload"]
    invention=INVENTIONS.get(payload["invention_id"])
    if invention is None:
        raise RuntimeError("sandbox run invention reference no longer resolves")
    snapshot=SNAPSHOTS.get(payload["snapshot_id"])
    if (snapshot is None
            or snapshot.get("snapshot_id") != payload["snapshot_id"]
            or snapshot.get("checksum_sha256") != payload["snapshot_checksum_sha256"]):
        raise RuntimeError("sandbox run snapshot reference is missing or its checksum changed")
    attestation_id=payload["evidence"].get("provenance_attestation_id")
    attestation_sha=payload["evidence"].get("provenance_attestation_sha256")
    if attestation_id is not None:
        attestation=PROVENANCE_ATTESTATIONS.get(attestation_id,PROVENANCE_TRUSTED_KEYS)
        if (attestation is None
                or attestation["status"] != PROVENANCE_INDEPENDENT_STATUS
                or attestation["attestation_id"] != attestation_sha
                or attestation["snapshot_id"] != payload["snapshot_id"]
                or attestation["snapshot_checksum_sha256"] != payload["snapshot_checksum_sha256"]):
            raise RuntimeError("sandbox run provenance attestation is missing or mismatched")
    elif payload.get("preregistration_id") is not None:
        raise RuntimeError("preregistered sandbox run has no independent provenance attestation")
    preregistration_id=payload.get("preregistration_id")
    if preregistration_id is not None:
        preregistration=SCIENTIFIC_PREREGISTRATIONS.get(preregistration_id)
        if (preregistration is None
                or preregistration.get("preregistration_sha256") != payload.get("preregistration_sha256")
                or preregistration["specification"].get("invention_id") != payload["invention_id"]
                or preregistration["specification"].get("family") != invention["family"]):
            raise RuntimeError("sandbox run preregistration reference is missing or mismatched")
    return record


@app.get("/api/research/inventions/{invention_id}/sandbox-runs")
def list_invention_sandbox_runs(invention_id:str,
                                limit:int=Query(default=100,ge=1,le=500),
                                authorization:str|None=Header(default=None)):
    authorize(authorization)
    item=INVENTIONS.get(invention_id)
    if item is None:
        raise HTTPException(status_code=404,detail="Invention not found")
    try:
        return {"items":[_verify_sandbox_run_references(item)
                         for item in SANDBOX_RUNS.list(invention_id,limit)]}
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500,detail="Sandbox OOS run ledger integrity verification failed") from exc


@app.get("/api/research/sandbox-runs/{run_id}")
def get_sandbox_run(run_id:str,authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=SANDBOX_RUNS.get(run_id)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500,detail="Sandbox OOS run ledger integrity verification failed") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Sandbox OOS run not found")
    try:
        return _verify_sandbox_run_references(record)
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc


@app.get("/api/research/inventions/{invention_id}/evaluations/{assessment_id}")
def get_invention_evaluation(invention_id:str,assessment_id:str,
                             authorization:str|None=Header(default=None)):
    """Resolve one immutable sandbox/evaluation record and verify its evidence digest."""
    authorize(authorization)
    item=next((x for x in INVENTIONS.list(limit=500)
               if x["invention_id"]==invention_id),None)
    if item is None:
        raise HTTPException(status_code=404,detail="Invention not found")
    try:
        stored=INVENTION_ASSESSMENTS.get(assessment_id)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500,detail="Invention evaluation integrity verification failed") from exc
    if stored is None or stored["invention_id"] != invention_id:
        raise HTTPException(status_code=404,detail="Invention evaluation not found")
    return stored


class NewsFeedValidationInput(BaseModel):
    events:list[dict]=Field(default_factory=list,max_length=5000)
    snapshot_timestamp:str=Field(min_length=1,max_length=64)
    feed_complete:bool=False
    provider_id:str|None=None
    dataset_id:str|None=None
    licence_reference:str|None=None


class EventCalendarInput(BaseModel):
    events:list[dict]=Field(default_factory=list,max_length=5000)
    as_of:str=Field(min_length=1,max_length=64)
    feed_complete:bool=False
    provider_id:str|None=None
    dataset_id:str|None=None
    licence_reference:str|None=None


class PreReleaseAnalogInput(BaseModel):
    current_event:dict
    historical_events:list[dict]=Field(default_factory=list,max_length=20000)
    as_of:str=Field(min_length=1,max_length=64)
    top_k:int=Field(default=100,ge=10,le=500)


class NewsWindowInput(BaseModel):
    events:list[dict]=Field(default_factory=list,max_length=5000)
    now_timestamp:str=Field(min_length=1,max_length=64)
    pre_minutes:int=Field(default=30,ge=0,le=1440)
    post_minutes:int=Field(default=30,ge=0,le=1440)


class SegmentedAttributionInput(BaseModel):
    family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"]
    tool:str=Field(min_length=1,max_length=128)
    observations:list[dict]=Field(default_factory=list,max_length=20000)
    regime_by_timestamp:dict[str,str]=Field(default_factory=dict,max_length=20000)
    costs_included:bool=False
    temporal_holdout_passed:bool=False
    multiple_testing_adjusted:bool=False
    independent_review_passed:bool=False
    provenance_verified:bool=False


class ToolEvidenceInput(BaseModel):
    evidence:dict=Field(default_factory=dict)


@app.post("/api/research/news/calendar/validate")
def validate_point_in_time_event_calendar(body:EventCalendarInput,
                                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return validate_event_calendar(body.events,body.as_of,body.provider_id,
                                       body.dataset_id,body.licence_reference,
                                       body.feed_complete)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/news/pre-release-analogs")
def pre_release_event_analogs(body:PreReleaseAnalogInput,
                              authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return evaluate_pre_release_analogs(body.current_event,body.historical_events,
                                            body.as_of,body.top_k)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/news/validate")
def validate_news_context(body:NewsFeedValidationInput,
                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return validate_news_feed(body.events,body.snapshot_timestamp,
                                  body.feed_complete,body.provider_id,
                                  body.dataset_id,body.licence_reference)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/news/high-impact-window")
def evaluate_news_window(body:NewsWindowInput,
                         authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return high_impact_release_window(body.events,body.now_timestamp,
                                          body.pre_minutes,body.post_minutes)
    except (ValueError,TypeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tools/attribute-oos")
def attribute_tool_oos(body:SegmentedAttributionInput,
                       authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return {
            "segments":summarize_segmented_oos(
                body.family,body.tool,body.observations,body.regime_by_timestamp,
                body.costs_included,body.temporal_holdout_passed,
                body.multiple_testing_adjusted,body.independent_review_passed,
                body.provenance_verified),
            "raw_oos_observations_persisted":False,
            "confidence_bound_status":"NOT_COMPUTED_REQUIRES_DEPENDENCE_AWARE_REGISTERED_EVALUATOR",
            "promotion":"FORBIDDEN",
        }
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/tools/evidence")
def append_tool_evidence(body:ToolEvidenceInput,
                         authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return TOOL_EVIDENCE.append(body.evidence)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/tools/evidence")
def list_tool_evidence(family:str|None=None,session:str|None=None,
                       regime:str|None=None,event_context:str|None=None,event_type:str|None=None,
                       limit:int=Query(default=100,ge=1,le=500),
                       authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":TOOL_EVIDENCE.list(family,session,regime,limit,
                                      event_context=event_context,event_type=event_type)}


@app.post("/api/research/tools/select")
def select_adaptive_research_tool(body:AdaptiveToolSelectionInput,
                                  authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        result=select_research_tools(body.family,body.session,body.regime,body.performance,
                                     event_context=body.event_context,event_type=body.event_type)
        result["performance_evidence_origin"]="CALLER_SUPPLIED_NOT_INDEPENDENTLY_VERIFIED"
        result["use"]="RESEARCH_ROUTING_ONLY"
        return result
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/tools/select-from-ledger")
def select_tool_from_evidence_ledger(
        family:Literal["SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"],
        session:Literal["ASIA","LONDON","NEW_YORK","OVERLAP","OFF_HOURS","UNKNOWN"],
        regime:Literal["TRENDING","RANGING","HIGH_VOLATILITY","LOW_VOLATILITY","TRANSITION","UNKNOWN"],
        event_context:Literal["PRE_RELEASE","RELEASE","POST_RELEASE","NO_EVENT","UNKNOWN"]="UNKNOWN",
        event_type:str="UNKNOWN",
        authorization:str|None=Header(default=None)):
    authorize(authorization)
    records=TOOL_EVIDENCE.list(family,session,regime,limit=500,
                               event_context=event_context,event_type=event_type)
    evidence=[item["evidence"] for item in records]
    result=select_research_tools(family,session,regime,evidence,
                                 event_context=event_context,event_type=event_type)
    result["performance_evidence_origin"]="APPEND_ONLY_LEDGER_CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED"
    result["ledger_evidence_ids"]=[item["evidence_id"] for item in records]
    result["use"]="RESEARCH_ROUTING_ONLY"
    return result


@app.post("/api/research/decision/{snapshot_id}")
def chief_engineer_decision(snapshot_id:str,body:DecisionPreviewInput,
                            authorization:str|None=Header(default=None)):
    authorize(authorization)
    payload=SNAPSHOTS.get(snapshot_id)
    if payload is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    snapshot=MarketSnapshot(
        symbol=payload["symbol"],timeframe=payload["timeframe"],
        candles=tuple(payload["candles"]),source=payload["source"],
        source_timestamp=payload["source_timestamp"],
        snapshot_id=payload["snapshot_id"],status="VALID")
    try:
        external_evidence=SPECIALIST_EVIDENCE.list(snapshot_id=snapshot_id,limit=500)
        context_snapshots=[]
        for context_id in body.context_snapshot_ids:
            context_payload=SNAPSHOTS.get(context_id)
            if context_payload is None:
                raise HTTPException(status_code=404,detail=f"Context snapshot not found: {context_id}")
            context_snapshots.append(MarketSnapshot(
                symbol=context_payload["symbol"],timeframe=context_payload["timeframe"],
                candles=tuple(context_payload["candles"]),source=context_payload["source"],
                source_timestamp=context_payload["source_timestamp"],
                snapshot_id=context_payload["snapshot_id"],status="VALID"))
        decision=CHIEF_ENGINEER.decide(
            snapshot,evidence_by_family=body.evidence_by_family,
            news=body.news,macro=body.macro,
            news_feed_verified=body.news_feed_verified,
            macro_feed_verified=body.macro_feed_verified,
            specialist_evidence=external_evidence,
            context_snapshots=context_snapshots,
            expected_context_timeframes=body.expected_context_timeframes)
        context=decision["market_context"]
        for family,lane in decision["family_lanes"].items():
            records=TOOL_EVIDENCE.list(
                family,context["session_utc_approximation"],context["regime_diagnostic"],
                limit=500,event_context=context["event_context"],
                event_type=context["event_type"])
            lane["adaptive_tool_selection"]=select_research_tools(
                family,context["session_utc_approximation"],context["regime_diagnostic"],
                [item["evidence"] for item in records],
                event_context=context["event_context"],event_type=context["event_type"])
            lane["adaptive_tool_evidence_ids"]=[item["evidence_id"] for item in records]
            lane["specialized_tool_selection"]=TOOL_SPECIALIZATION_REGISTRY.select({
                "symbol":snapshot.symbol,
                "pair_families":sorted(set(body.pair_families).union(classify_currency_pair(snapshot.symbol))),
                "family":family,
                "horizon":family,
                "session":context["session_utc_approximation"],
                "regime":context["regime_diagnostic"],
                "event_context":context["event_context"],
                "event_type":context["event_type"],
            })
            lane["specialized_tool_selection"]["selection_use"]="RESEARCH_ROUTING_ONLY"
        return decision
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/power/preregister")
def preregister_power(body:PowerPreRegistrationInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    assumptions=body.model_dump()
    try:
        plan=power_analysis(observed_n=0,**assumptions)
        return POWER.preregister(assumptions,plan)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.post("/api/research/power/bootstrap-plan")
def preregister_bootstrap_power(body:BootstrapPowerInput,
                                authorization:str|None=Header(default=None)):
    authorize(authorization)
    pilot=[float(value) for value in body.pilot_returns_bps]
    if any(not math.isfinite(value) for value in pilot):
        raise HTTPException(status_code=422,detail="pilot returns must be finite")
    pilot_fingerprint=hashlib.sha256(
        json.dumps(pilot,separators=(",",":"),allow_nan=False).encode("utf-8")
    ).hexdigest()
    assumptions={
        "method":"two_sided_circular_moving_block_bootstrap_power_location_shift",
        "pilot_observations":len(pilot),
        "pilot_sha256":pilot_fingerprint,
        "minimum_detectable_effect_bps":body.minimum_detectable_effect_bps,
        "alpha":body.alpha,
        "target_power":body.target_power,
        "block_length":body.block_length,
        "n_resamples":body.n_resamples,
        "max_sample_size":body.max_sample_size,
        "seed":body.seed,
    }
    try:
        plan=bootstrap_power_analysis(
            pilot,
            minimum_detectable_effect_bps=body.minimum_detectable_effect_bps,
            alpha=body.alpha,target_power=body.target_power,
            block_length=body.block_length,n_resamples=body.n_resamples,
            max_sample_size=body.max_sample_size,seed=body.seed)
        plan["pilot_sha256"]=pilot_fingerprint
        return POWER.preregister(assumptions,plan)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/power/preregistrations")
def list_power_preregistrations(limit:int=Query(default=100,ge=1,le=500),
                                authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":POWER.list(limit)}

@app.post("/api/research/power/{analysis_id}/assess")
def assess_preregistered_power(analysis_id:str,body:PowerAssessmentInput,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    registered=POWER.get(analysis_id)
    if registered is None:
        raise HTTPException(status_code=404,detail="Power preregistration not found")
    assumptions=registered["assumptions"]
    if assumptions.get("method")=="two_sided_circular_moving_block_bootstrap_power_location_shift":
        raise HTTPException(status_code=422,
            detail="bootstrap power plans are immutable planning results and cannot use the normal-power assessment endpoint")
    temporal_deff=assumptions["temporal_design_effect"]
    cluster_deff=assumptions["cluster_design_effect"]
    diagnostics=None
    if body.observed_returns_bps is not None:
        if len(body.observed_returns_bps)!=body.observed_n or len(body.observed_returns_bps)<2:
            raise HTTPException(status_code=422,detail="observed_returns_bps must match observed_n and contain at least two values")
        if body.cluster_ids is not None and len(body.cluster_ids)!=body.observed_n:
            raise HTTPException(status_code=422,detail="cluster_ids length must equal observed_n")
        try:
            diagnostics=dependence_diagnostics(body.observed_returns_bps,body.cluster_ids)
        except ValueError as exc:
            raise HTTPException(status_code=422,detail=str(exc))
        temporal_deff=max(temporal_deff,diagnostics["temporal_design_effect"])
        cluster_deff=max(cluster_deff,diagnostics["cluster_design_effect"])
    try:
        result=power_analysis(
            observed_n=body.observed_n,
            standard_deviation_bps=assumptions["standard_deviation_bps"],
            minimum_detectable_effect_bps=assumptions["minimum_detectable_effect_bps"],
            alpha=assumptions["alpha"],target_power=assumptions["target_power"],
            temporal_design_effect=temporal_deff,cluster_design_effect=cluster_deff,
            cluster_size=assumptions["cluster_size"],
            intracluster_correlation=assumptions["intracluster_correlation"])
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    result.update({"analysis_id":analysis_id,"preregistered_at":registered["created_at"],
                   "observed_dependence":diagnostics,
                   "assessment_note":"Assumptions are immutable; this assessment does not authorize method promotion."})
    return POWER.record_assessment(analysis_id,result)

@app.post("/api/research/studies/preregister")
def preregister_study(body:StudyPreRegistrationInput,
                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return STUDIES.preregister(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))

@app.get("/api/research/studies")
def list_studies(limit:int=Query(default=100,ge=1,le=500),
                 authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":STUDIES.list(limit)}

@app.post("/api/research/studies/{study_id}/assess")
def assess_study(study_id:str,body:StudyAssessmentInput,
                 authorization:str|None=Header(default=None)):
    authorize(authorization)
    raise HTTPException(status_code=403,
        detail="Caller-supplied p-values are not accepted; evidence-bound confirmatory assessment is not implemented for this legacy study route.")



def _confirmatory_assessment(study_id,look_number,comparison):
    if study_id is None and look_number is None:
        return None
    raise HTTPException(status_code=422,
        detail=("Confirmatory assessment is blocked on legacy walk-forward endpoints: "
                "the adaptive parameter-generation grid is not frozen and bound to the "
                "study preregistration. Use the evidence-bound scientific assessment path."))


@app.post("/api/research/run")
def run_research(authorization:str|None=Header(default=None)):
    authorize(authorization)
    return DIRECTOR.run()

@app.get("/api/data/public-macro/ecb-reference")
def get_ecb_public_reference_rates(
    last_n:int=Query(default=30,ge=1,le=500),
    authorization:str|None=Header(default=None),
):
    """Read-only official ECB daily reference rates; never OHLC or executable prices."""
    authorize(authorization)
    try:
        result=fetch_ecb_reference_rates(
            last_n=last_n,
            retrieved_at=datetime.now(timezone.utc).isoformat(),
        )
        return {
            **result,
            "research_context_only": True,
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
            "promotion": "FORBIDDEN",
        }
    except PublicMacroSourceError as exc:
        raise HTTPException(status_code=502,detail=str(exc)) from exc
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.post("/api/data/provider/snapshot")
def fetch_and_store_provider_snapshot(body:ProviderSnapshotRequest,
                                      authorization:str|None=Header(default=None)):
    """Fetch a configured licensed HTTPS feed; fail closed if unavailable."""
    authorize(authorization)
    try:
        snapshot=fetch_provider_snapshot(body.symbol,body.timeframe)
        approved={item.strip().casefold() for item in
                  os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
        if snapshot["source"].casefold() not in approved:
            raise HTTPException(status_code=403,
                detail="Configured market-data provider is not in the server-approved source allowlist")
        stored=SNAPSHOTS.save(snapshot)
        return {**stored,"provider_id":snapshot["source"],
                "provider_dataset_id":snapshot["provider_dataset_id"],
                "source_license_ref":snapshot["source_license_ref"],
                "data_origin":"CONFIGURED_EXTERNAL_PROVIDER",
                "synthetic_data":"NOT_USED","promotion":"FORBIDDEN",
                "signal_emission":"DISABLED"}
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderContractError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except SnapshotConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/evidence-content/verify")
def verify_uploaded_evidence_content(body:EvidenceContentVerificationInput,
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        content=base64.b64decode(body.content_base64,validate=True)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail="content_base64 must be valid base64") from exc
    if len(content)>10*1024*1024:
        raise HTTPException(status_code=413,detail="evidence content exceeds the 10 MiB verification limit")
    if body.attestation_type=="PROVENANCE_ATTESTATION":
        if body.evidence_role!="SOURCE_LICENSE_DOCUMENT":
            raise HTTPException(status_code=422,detail="provenance attestation supports SOURCE_LICENSE_DOCUMENT only")
        try:
            attestation=PROVENANCE_ATTESTATIONS.get(
                body.attestation_id,PROVENANCE_TRUSTED_KEYS)
        except RuntimeError as exc:
            raise HTTPException(status_code=409,detail="Provenance attestation integrity verification failed") from exc
        if attestation is None:
            raise HTTPException(status_code=404,detail="Provenance attestation not found")
        if attestation["status"]!=PROVENANCE_INDEPENDENT_STATUS:
            raise HTTPException(status_code=409,detail="provenance attestation has no trusted independent signature")
        expected=attestation["receipt"]["evidence_sha256"]
    else:
        if body.evidence_role not in {"REVIEWER_CREDENTIAL","REVIEW_EVIDENCE"}:
            raise HTTPException(status_code=422,detail="independent review supports credential or review evidence only")
        try:
            review=INDEPENDENT_REVIEWS.get(body.attestation_id,REVIEW_TRUSTED_KEYS)
        except RuntimeError as exc:
            raise HTTPException(status_code=409,detail="Independent review integrity verification failed") from exc
        if review is None:
            raise HTTPException(status_code=404,detail="Independent review not found")
        if review["status"]!="INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY":
            raise HTTPException(status_code=409,detail="reviewer signature is not independently trusted")
        expected=review["receipt"][
            "credential_sha256" if body.evidence_role=="REVIEWER_CREDENTIAL" else "evidence_sha256"
        ]
    try:
        return EVIDENCE_CONTENT_VERIFICATIONS.append(
            body.attestation_type,body.attestation_id,body.evidence_role,expected,content)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc


@app.get("/api/research/evidence-content/{verification_id}")
def get_evidence_content_verification(verification_id:str,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=EVIDENCE_CONTENT_VERIFICATIONS.get(verification_id)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Evidence content verification integrity failure") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Evidence content verification not found")
    return record


@app.post("/api/research/provenance/attestations")
def create_provenance_attestation(body:ProvenanceAttestationInput,
                                  authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        return PROVENANCE_ATTESTATIONS.append(
            snapshot,body.receipt,PROVENANCE_TRUSTED_KEYS)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc


@app.get("/api/research/provenance/attestations/{attestation_id}")
def get_provenance_attestation(attestation_id:str,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=PROVENANCE_ATTESTATIONS.get(attestation_id,PROVENANCE_TRUSTED_KEYS)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Provenance attestation integrity verification failed") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Provenance attestation not found")
    snapshot=SNAPSHOTS.get(record["snapshot_id"])
    if (snapshot is None
            or snapshot.get("checksum_sha256") != record["snapshot_checksum_sha256"]):
        raise HTTPException(status_code=409,detail="Attestation snapshot reference is missing or mismatched")
    return _with_provenance_content_status(record)


@app.get("/api/research/snapshots/{snapshot_id}/provenance-attestations")
def list_snapshot_provenance_attestations(snapshot_id:str,
                                          limit:int=Query(default=100,ge=1,le=500),
                                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        items=PROVENANCE_ATTESTATIONS.list(snapshot_id,PROVENANCE_TRUSTED_KEYS,limit)
        if any(item["snapshot_checksum_sha256"] != snapshot["checksum_sha256"] for item in items):
            raise RuntimeError("attestation snapshot checksum mismatch")
        return {"items":[_with_provenance_content_status(item) for item in items]}
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Provenance attestation integrity verification failed") from exc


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

@app.post("/api/research/snapshots/{snapshot_id}/wave-anatomy")
def inspect_stored_wave_anatomy(snapshot_id:str,authorization:str|None=Header(default=None)):
    """Run causal wave-formation diagnostics on an immutable stored snapshot."""
    authorize(authorization)
    try:
        snapshot=SNAPSHOTS.get(snapshot_id)
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Stored snapshot integrity check failed") from exc
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        return analyze_wave_formation(snapshot)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.post("/api/research/snapshots/{snapshot_id}/evaluate")
def evaluate_stored_snapshot(snapshot_id:str,body:StoredEvaluationInput,
                             authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:raise HTTPException(status_code=404,detail="Snapshot not found")
    results=[]
    family_return_samples={}
    family_aligned_samples={}
    history=EXPERIMENTS.list(limit=500)
    try:
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
            candidates=next_parameter_generation(family,history)
            costs={"spread_bps":body.spread_bps,"commission_bps":body.commission_bps,
                   "slippage_bps":body.slippage_bps,"swap_bps":body.swap_bps}
            result=evaluate_walk_forward(snapshot,family,cost_bps=sum(costs.values()),
                min_oos_trades=body.min_oos_trades,folds=body.folds,cost_components=costs,
                parameter_candidates=candidates,include_return_samples=True)
            family_return_samples[family]=result.pop("oos_return_samples",[])
            aligned=result.pop("oos_aligned_returns",None)
            if aligned is not None:
                family_aligned_samples[family]=aligned
            results.append(EXPERIMENTS.save(result))
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))
    try:
        if len(family_aligned_samples)==4:
            comparison=compare_aligned_research_families(family_aligned_samples,HOLD_BARS)
        else:
            comparison=compare_research_families(family_return_samples,HOLD_BARS)
    except ValueError as exc:
        comparison={"status":"UNAVAILABLE","reason":str(exc)}
    confirmatory=_confirmatory_assessment(body.confirmatory_study_id,
        body.confirmatory_look_number,comparison)
    return {"mode":"stored_snapshot_walk_forward_research","snapshot_id":snapshot_id,
            "checksum_sha256":snapshot["checksum_sha256"],"promotion":"DISABLED",
            "family_comparison":comparison,"confirmatory_assessment":confirmatory,
            "results":results}

@app.post("/api/research/evaluate")
def evaluate_research(body:EvaluationInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=body.model_dump()
    results=[]
    family_return_samples={}
    family_aligned_samples={}
    history=EXPERIMENTS.list(limit=500)
    try:
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
            candidates=next_parameter_generation(family,history)
            costs={"spread_bps":body.spread_bps,"commission_bps":body.commission_bps,
                   "slippage_bps":body.slippage_bps,"swap_bps":body.swap_bps}
            total_cost=sum(costs.values())
            result=evaluate_walk_forward(snapshot,family,cost_bps=total_cost,
                min_oos_trades=body.min_oos_trades,folds=body.folds,cost_components=costs,
                parameter_candidates=candidates,include_return_samples=True)
            family_return_samples[family]=result.pop("oos_return_samples",[])
            aligned=result.pop("oos_aligned_returns",None)
            if aligned is not None:
                family_aligned_samples[family]=aligned
            results.append(EXPERIMENTS.save(result))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    try:
        if len(family_aligned_samples)==4:
            comparison=compare_aligned_research_families(family_aligned_samples,HOLD_BARS)
        else:
            comparison=compare_research_families(family_return_samples,HOLD_BARS)
    except ValueError as exc:
        comparison={"status":"UNAVAILABLE","reason":str(exc)}
    confirmatory=_confirmatory_assessment(body.confirmatory_study_id,
        body.confirmatory_look_number,comparison)
    return {"mode":"isolated_walk_forward_research","promotion":"DISABLED",
            "family_comparison":comparison,"confirmatory_assessment":confirmatory,
            "results":results}

@app.get("/api/research/experiments")
def list_experiments(limit:int=Query(default=100,ge=1,le=500),
                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":EXPERIMENTS.list(limit)}

@app.get("/api/audit/latest")
def latest_audit(authorization:str|None=Header(default=None)):
    authorize(authorization)
    report=build_daily_audit(STORE,experiment_store=EXPERIMENTS,
        outcome_ledger=OUTCOME_LEDGER,tool_evidence_registry=TOOL_EVIDENCE,
        invention_registry=INVENTIONS)
    audit_dir=DATA_DIR/"audits"
    audit_dir.mkdir(parents=True,exist_ok=True)
    (audit_dir/f'{report["audit_date"]}.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report

@app.patch("/api/signals/{signal_id}/status")
def update_signal(signal_id:str,status:str,note:str="",authorization:str|None=Header(default=None)):
    authorize(authorization)
    raise HTTPException(status_code=403,detail="Signal lifecycle mutation is disabled in the independent research lab")


@app.post("/api/data/provider/context")
def ingest_provider_context(kind:Literal["NEWS","MACRO"],
                            authorization:str|None=Header(default=None)):
    """Fetch one real provider package; no mock or fallback context is generated."""
    authorize(authorization)
    try:
        envelope=fetch_context_envelope(kind)
        approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
        receipt=validate_context_evidence(envelope,approved_sources)
        return CONTEXT_EVIDENCE.append(receipt)
    except ContextProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ContextProviderContractError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ContextEvidenceConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/context-evidence")
def ingest_context_evidence(body:ContextEvidenceInput,
                            authorization:str|None=Header(default=None)):
    """Validate and append news/macro provider evidence; never a signal or forecast."""
    authorize(authorization)
    approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
    try:
        receipt=validate_context_evidence(body.envelope,approved_sources)
        return CONTEXT_EVIDENCE.append(receipt)
    except ContextEvidenceConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/context-evidence")
def list_context_evidence(limit:int=Query(default=100,ge=1,le=500),
                          kind:Literal["NEWS","MACRO"]|None=Query(default=None),
                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        items=CONTEXT_EVIDENCE.list(limit,kind)
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Stored context evidence integrity check failed") from exc
    return {"items":items}


@app.get("/api/research/context-evidence/{evidence_sha256}")
def get_context_evidence(evidence_sha256:str,
                         authorization:str|None=Header(default=None)):
    authorize(authorization)
    if len(evidence_sha256)!=64 or any(ch not in "0123456789abcdef" for ch in evidence_sha256.lower()):
        raise HTTPException(status_code=422,detail="evidence_sha256 must be a SHA-256 hex digest")
    try:
        receipt=CONTEXT_EVIDENCE.get(evidence_sha256)
    except (ValueError,KeyError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Stored context evidence integrity check failed")
    if receipt is None:
        raise HTTPException(status_code=404,detail="Context evidence receipt not found")
    return receipt


@app.post("/api/research/scientific-preregistrations")
def create_scientific_preregistration(body:ScientificPreregistrationInput,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        spec=body.specification
        multiple=spec.get("multiple_testing") if isinstance(spec,dict) else None
        if not isinstance(multiple,dict):
            raise ValueError("complete multiplicity family binding is required")
        family=MULTIPLICITY_FAMILIES.get(multiple.get("family_preregistration_id",""))
        if family is None:
            raise ValueError("multiplicity family preregistration not found")
        family_spec=family["specification"]
        if (family["spec_sha256"] != multiple.get("family_preregistration_sha256") or
            family_spec["correction_method"] != multiple.get("method","").lower() or
            family_spec["alpha"] != spec.get("alpha") or
            multiple.get("primary_hypothesis_id") not in family_spec["hypothesis_ids"]):
            raise ValueError("multiplicity family identity, correction, alpha or primary hypothesis mismatch")
        invention_id=spec.get("invention_id")
        if invention_id is not None:
            invention=INVENTIONS.get(invention_id)
            if invention is None:
                raise ValueError("linked invention does not exist in the immutable invention registry")
            if invention["family"] != spec.get("family"):
                raise ValueError("linked invention family does not match scientific preregistration family")
        sandbox_assessment_id=spec.get("invention_assessment_id")
        if sandbox_assessment_id is not None:
            sandbox_assessment=INVENTION_ASSESSMENTS.get(sandbox_assessment_id)
            if (sandbox_assessment is None
                    or sandbox_assessment["invention_id"] != invention_id
                    or sandbox_assessment["evidence_sha256"] != spec.get("invention_evidence_sha256")
                    or sandbox_assessment["evidence_integrity_status"] != "VERIFIED"):
                raise ValueError("linked sandbox assessment is missing, unverifiable or does not match invention evidence")
        return SCIENTIFIC_PREREGISTRATIONS.append(spec)
    except (ValueError,TypeError,RuntimeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/scientific-preregistrations")
def list_scientific_preregistrations(limit:int=Query(default=100,ge=1,le=500),
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":SCIENTIFIC_PREREGISTRATIONS.list(limit)}



@app.post("/api/research/parameter-grid-preregistrations")
def create_parameter_grid_preregistration(body:ParameterGridPreregistrationInput,
                                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        spec=PARAMETER_GRIDS.validate(body.specification)
        scientific=SCIENTIFIC_PREREGISTRATIONS.get(spec["scientific_preregistration_id"])
        if scientific is None:
            raise HTTPException(status_code=404,detail="Scientific preregistration not found")
        if scientific["preregistration_sha256"] != spec["scientific_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration identity changed")
        scientific_spec=scientific["specification"]
        multiple_testing=scientific_spec.get("multiple_testing", {})
        family_id=multiple_testing.get("family_preregistration_id")
        try:
            multiplicity_family=MULTIPLICITY_FAMILIES.get(family_id)
        except (RuntimeError,ValueError,TypeError) as exc:
            raise HTTPException(status_code=500,detail="Multiplicity preregistration integrity check failed") from exc
        if multiplicity_family is None:
            raise HTTPException(status_code=404,detail="Scientific preregistration multiplicity family not found")
        if multiple_testing.get("family_preregistration_sha256") != multiplicity_family["spec_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration multiplicity-family identity changed")
        family_spec=multiplicity_family["specification"]
        if (str(multiple_testing.get("method","")).casefold() !=
            str(family_spec.get("correction_method","")).casefold() or
            scientific_spec.get("alpha") != family_spec.get("alpha")):
            raise HTTPException(status_code=422,detail="Scientific and multiplicity preregistration correction protocols do not match")
        candidate_hypotheses=[item.get("hypothesis_id") for item in spec["candidate_grid"]]
        if (len(candidate_hypotheses) != len(set(candidate_hypotheses)) or
            set(candidate_hypotheses) != set(family_spec.get("hypothesis_ids",[])) or
            multiple_testing.get("primary_hypothesis_id") not in set(candidate_hypotheses)):
            raise HTTPException(status_code=422,detail="Frozen parameter candidates must map one-to-one to the complete preregistered multiplicity family")
        if (scientific_spec.get("method_id") != spec["method_id"] or
            scientific_spec.get("method_sha256","").lower() != spec["method_sha256"].lower() or
            scientific_spec.get("family") != spec["family"]):
            raise HTTPException(status_code=422,detail="Parameter grid method identity or family does not match scientific preregistration")
        frozen_costs=scientific_spec.get("cost_model",{})
        if frozen_costs != spec["cost_model"]:
            raise HTTPException(status_code=422,detail="Parameter grid costs do not match scientific preregistration")
        frozen_data=scientific_spec.get("data_plan",{})
        if (frozen_data.get("provider") != spec["data_plan"]["provider"] or
            frozen_data.get("license_reference") != spec["data_plan"]["license_reference"] or
            frozen_data.get("dataset_version") != spec["data_plan"]["dataset_version"]):
            raise HTTPException(status_code=422,detail="Parameter grid data plan does not match scientific preregistration")
        temporal=scientific_spec.get("temporal_split",{})
        match=re.fullmatch(r"\s*([1-9]\d*)\s*(?:bars?|candles?|observations?)\s*",
                           str(temporal.get("purge_gap","")),flags=re.IGNORECASE)
        if not match or int(match.group(1)) != spec["purge_gap_bars"]:
            raise HTTPException(status_code=422,detail="Parameter-grid purge gap does not match the frozen scientific temporal split")
        if scientific_spec.get("planned_holding_period_bars",spec["hold_bars"]) != spec["hold_bars"]:
            raise HTTPException(status_code=422,detail="Parameter-grid holding horizon does not match scientific preregistration")
        try:
            snapshot=SNAPSHOTS.get(spec["snapshot_id"])
        except (RuntimeError,ValueError,TypeError) as exc:
            raise HTTPException(status_code=500,detail="Stored snapshot integrity check failed") from exc
        if snapshot is None:
            raise HTTPException(status_code=404,detail="Market snapshot not found")
        if snapshot.get("checksum_sha256") != spec["snapshot_sha256"]:
            raise HTTPException(status_code=409,detail="Snapshot checksum does not match frozen parameter-grid plan")
        if (snapshot.get("source") != spec["data_plan"]["provider"] or
            snapshot.get("source_license_ref") != spec["data_plan"]["license_reference"] or
            snapshot.get("provider_dataset_id") != spec["data_plan"]["dataset_version"]):
            raise HTTPException(status_code=422,detail="Stored snapshot provenance does not match frozen parameter-grid data plan")
        return PARAMETER_GRIDS.append(spec)
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/parameter-grid-preregistrations")
def list_parameter_grid_preregistrations(limit:int=Query(default=100,ge=1,le=500),
                                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return {"items":PARAMETER_GRIDS.list(limit)}
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Parameter-grid preregistration ledger integrity error") from exc


def _build_public_market_context():
    """Fetch timestamped public news, macro events and DXY for a specialist review."""
    context={
        "schema_version":"imi-public-market-context-v1",
        "retrieved_at":datetime.now(timezone.utc).isoformat(),
        "news":{"status":"UNAVAILABLE","reason":"NOT_REQUESTED"},
        "economic_calendar":{"status":"UNAVAILABLE","reason":"NOT_REQUESTED"},
        "dxy":{"status":"UNAVAILABLE","reason":"NOT_REQUESTED"},
        "limitations":[
            "Public headlines are source-labelled but their claims are not independently fact-checked.",
            "Economic-calendar values remain provider-reported; null actual/consensus/previous values are not inferred.",
            "DXY is represented by a separate verified OHLC snapshot and derived features, not a synthetic proxy.",
            "No real order-book depth, dealer inventory or hidden Market Maker intent is available from these OHLC feeds.",
        ],
    }
    try:
        with httpx.Client(timeout=15.0,follow_redirects=False) as client:
            news=fetch_biquote_market_news(language="en",country="US",max_results=20,client=client)
            context["news"]={
                "status":"AVAILABLE","provider_id":news["provider_id"],
                "provider_url":news["provider_url"],"retrieved_at":news["retrieved_at"],
                "items":[
                    {key:item.get(key) for key in ("news_id","title","description","url","publisher","published_at","country","language")}
                    for item in news.get("items",[])[:12]
                ],
                "count":min(int(news.get("count",0)),12),
                "data_status":news.get("data_status"),
            }
    except Exception as exc:
        context["news"]={"status":"UNAVAILABLE","reason":type(exc).__name__}
    try:
        with httpx.Client(timeout=15.0,follow_redirects=False) as client:
            calendar=fetch_biquote_economic_calendar(
                limit=100,countries="US,DE,FR,IT,ES,NL,GB,JP,CA,AU,CH",
                importance="medium",client=client,
            )
            context["economic_calendar"]={
                "status":"AVAILABLE","provider_id":calendar["provider_id"],
                "provider_url":calendar["provider_url"],"retrieved_at":calendar["retrieved_at"],
                "items":[
                    {key:item.get(key) for key in (
                        "event_id","event_row_id","timestamp","countryCode","currency","name",
                        "importance","type","time_mode","actual","forecast","previous","sourceUrl",
                    )}
                    for item in calendar.get("items",[])[:20]
                ],
                "count":min(int(calendar.get("count",0)),20),
                "data_status":calendar.get("data_status"),
                "coverage_note":calendar.get("coverage_note"),
            }
    except Exception as exc:
        context["economic_calendar"]={"status":"UNAVAILABLE","reason":type(exc).__name__}
    try:
        with httpx.Client(timeout=15.0,follow_redirects=False) as client:
            dxy_snapshot=fetch_biquote_snapshot("DXY","D1",client=client)
        dxy_features=specialist_feature_bundle(dxy_snapshot)
        dxy_identity={
            "snapshot_id":dxy_snapshot["snapshot_id"],
            "symbol":"DXY","timeframe":"D1",
            "source":dxy_snapshot["source"],
            "source_timestamp":dxy_snapshot["source_timestamp"],
            "dataset_id":dxy_snapshot.get("provider_dataset_id"),
            "features":dxy_features,
        }
        dxy_identity["snapshot_sha256"]=canonical_sha256(dxy_identity)
        context["dxy"]={"status":"AVAILABLE",**dxy_identity}
    except Exception as exc:
        context["dxy"]={"status":"UNAVAILABLE","reason":type(exc).__name__}
    context["context_sha256"]=canonical_sha256(context)
    return context


def _build_verified_specialist_manifest(snapshot_id:str,family:str,horizon:str,evidence_refs:list[dict]):
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Stored market snapshot not found")
    try:
        manifest=build_input_manifest(snapshot,family,horizon,evidence_refs)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    verified_context=[]
    verified_assessments=[]
    for reference in manifest["evidence_refs"]:
        kind=reference["kind"]
        if kind=="MARKET_SNAPSHOT":
            continue
        if kind=="CONTEXT_EVIDENCE":
            receipt=CONTEXT_EVIDENCE.get(reference["reference"])
            if receipt is None or receipt.get("evidence_sha256")!=reference["sha256"]:
                raise HTTPException(status_code=422,detail="Specialist context evidence reference is not present in the verified ledger")
            verified_context.append({
                "evidence_sha256":receipt["evidence_sha256"],
                "kind":receipt["kind"],"provider_id":receipt["provider_id"],
                "dataset_id":receipt["dataset_id"],"source_license_ref":receipt["source_license_ref"],
                "observed_at":receipt["observed_at"],"payload_sha256":receipt["payload_sha256"],
                "stored_payload_available":False,
                "limitation":"The context evidence ledger stores a verified receipt digest, not the underlying provider payload.",
            })
        elif kind=="SCIENTIFIC_ASSESSMENT":
            assessment=SCIENTIFIC_ASSESSMENTS.get(reference["reference"])
            if assessment is None or assessment.get("assessment_sha256")!=reference["sha256"]:
                raise HTTPException(status_code=422,detail="Specialist scientific assessment reference is not present in the verified ledger")
            verified_assessments.append({
                "assessment_sha256":assessment["assessment_sha256"],
                "assessment_id":assessment.get("assessment_id"),
                "status":assessment.get("status"),
            })
    manifest["verified_context_receipts"]=verified_context
    manifest["verified_scientific_assessments"]=verified_assessments
    manifest["public_market_context"]=_build_public_market_context()
    manifest.pop("request_sha256",None)
    manifest["request_sha256"]=canonical_sha256(manifest)
    return snapshot,manifest


@app.post("/api/research/specialists/input-manifest")
def create_specialist_input_manifest(body:SpecialistInputManifestInput,
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    _,manifest=_build_verified_specialist_manifest(body.snapshot_id,body.family,body.horizon,body.evidence_refs)
    return {"manifest":manifest,"external_provider_connected":False,
            "source_trust":"INPUT_CONTRACT_ONLY","decision_authority":"NONE",
            "promotion":"FORBIDDEN","signal_emission":"DISABLED"}


@app.post("/api/research/specialists/evidence")
def append_external_specialist_evidence(body:SpecialistEvidenceInput,
                                        authorization:str|None=Header(default=None)):
    authorize(authorization)
    approved={item.strip() for item in os.getenv("IMI_APPROVED_SPECIALIST_PROVIDERS","").split(",") if item.strip()}
    if not approved:
        raise HTTPException(status_code=503,detail="No external specialist provider is operator-approved")
    _,manifest=_build_verified_specialist_manifest(body.snapshot_id,body.family,body.horizon,body.evidence_refs)
    try:
        # No calibration-report registry is available yet; therefore no numeric confidence is trusted.
        output=validate_specialist_output(body.output,manifest,approved,verified_calibration_refs=set())
        persisted=SPECIALIST_EVIDENCE.append(manifest,output)
        return persisted
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


def _build_verified_invention_review_context(invention_id:str|None,family:str):
    """Resolve invention context from the immutable server registries, never client text."""
    if not invention_id:
        return None
    if len(invention_id)!=64 or any(ch not in "0123456789abcdef" for ch in invention_id):
        raise HTTPException(status_code=422,detail="invention_id must be a lowercase SHA-256 registry ID")
    invention=INVENTIONS.get(invention_id)
    if invention is None:
        raise HTTPException(status_code=404,detail="Registered invention not found")
    specification=invention.get("specification",invention)
    registered_family=str(invention.get("family") or specification.get("family") or "").upper()
    if registered_family!=family:
        raise HTTPException(status_code=422,detail="Invention family must match the specialist review family")

    allowed_spec_fields=(
        "invention_id","family","name","grammar_version","expression_dsl",
        "falsifiable_hypothesis","parameter_space","required_controls",
        "acceptance_gates","sandbox_binding","execution_status",
    )
    safe_spec={}
    for key in allowed_spec_fields:
        value=specification.get(key)
        if isinstance(value,str):
            safe_spec[key]=value[:2500]
        elif isinstance(value,list):
            safe_spec[key]=[
                item[:400] if isinstance(item,str) else item
                for item in value[:24]
            ]
        elif isinstance(value,dict):
            safe_spec[key]={str(k)[:80]:v for k,v in list(value.items())[:24]}
        elif value is None or isinstance(value,(bool,int,float)):
            safe_spec[key]=value

    evaluations=INVENTION_ASSESSMENTS.list(invention_id,limit=5)
    review_rows=[]
    for row in evaluations:
        assessment=row.get("assessment") or {}
        summary_fields=(
            "status","decision","score","passed_gates","failed_gates",
            "blocking_reasons","recommendation","eligible_for_promotion",
            "readiness","limitations",
        )
        summary={}
        for key in summary_fields:
            value=assessment.get(key)
            if isinstance(value,str):
                summary[key]=value[:1200]
            elif isinstance(value,list):
                summary[key]=[
                    item[:300] if isinstance(item,str) else item
                    for item in value[:20]
                ]
            elif value is None or isinstance(value,(bool,int,float,dict)):
                summary[key]=value
        review_rows.append({
            "assessment_id":row.get("assessment_id"),
            "assessed_at":row.get("assessed_at"),
            "evidence_sha256":row.get("evidence_sha256"),
            "evidence_integrity_status":row.get("evidence_integrity_status"),
            "assessment_summary":summary,
        })

    context={
        "context_type":"SERVER_VERIFIED_INVENTION_REVIEW",
        "invention_id":invention_id,
        "family":family,
        "specification":safe_spec,
        "recent_independent_evaluations":review_rows,
        "evaluation_status":"EVALUATED" if review_rows else "NOT_EVALUATED",
        "registry_source":"IMMUTABLE_INVENTION_AND_ASSESSMENT_REGISTRIES",
        "promotion_authority":"CHIEF_ENGINEER_ONLY",
        "independent_evaluator_required":True,
        "limitations":[
            "This is a research specification, not executable strategy code.",
            "Caller-supplied evaluation evidence is not independently verified unless the registry marks its provenance verified.",
            "The AI adviser cannot pass the independent evaluator, approve promotion, or alter a family toolset.",
        ],
    }
    context["context_sha256"]=canonical_sha256(context)
    return context


@app.post("/api/research/specialists/panel/{snapshot_id}")
def run_external_specialist_panel(snapshot_id:str,body:SpecialistPanelInput,
                                  authorization:str|None=Header(default=None)):
    """Run configured specialist models in parallel; persist only validated advisory evidence."""
    authorize(authorization)
    roles=list(dict.fromkeys(str(role).upper() for role in body.roles))
    invalid=sorted(set(roles)-ROLES)
    if invalid:
        raise HTTPException(status_code=422,detail={"invalid_roles":invalid})
    try:
        _,manifest=_build_verified_specialist_manifest(
            snapshot_id,body.family,body.horizon,body.evidence_refs)
        invention_context=_build_verified_invention_review_context(body.invention_id,body.family)
        if invention_context:
            manifest["invention_review"]=invention_context
            manifest.pop("request_sha256",None)
            manifest["request_sha256"]=canonical_sha256(manifest)
        config=SpecialistGatewayConfig.from_env()
    except SpecialistGatewayNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc)) from exc

    def execute(role):
        route=config.route_for(role,body.family)
        raw=request_specialist_review(role,manifest,config=config)
        clean=validate_specialist_output(
            raw,manifest,{route.provider_id},verified_calibration_refs=set())
        if (clean["provider_id"]!=route.provider_id or clean["model_id"]!=route.model_id
                or clean["model_version"]!=route.model_version):
            raise ValueError("specialist model identity does not match the approved role route")
        return SPECIALIST_EVIDENCE.append(manifest,clean),route

    completed=[]
    errors=[]
    successful_routes={}
    with ThreadPoolExecutor(max_workers=min(4,len(roles))) as pool:
        futures={role:pool.submit(execute,role) for role in roles}
        for role in roles:
            try:
                record,route=futures[role].result()
                completed.append(record)
                successful_routes[role]={
                    "provider_id":route.provider_id,
                    "model_id":route.model_id,
                    "model_version":route.model_version,
                }
            except (SpecialistGatewayContractError,SpecialistGatewayNotConfigured,
                    ValueError,TypeError,RuntimeError) as exc:
                errors.append({"role":role,"error":str(exc)[:300]})
    distinct_models={
        (item["provider_id"],item["model_id"],item["model_version"])
        for item in successful_routes.values()
    }
    status="COMPLETED" if not errors else ("PARTIAL" if completed else "FAILED")
    return {
        "panel_status":status,
        "snapshot_id":snapshot_id,
        "family":body.family,
        "requested_roles":roles,
        "completed":len(completed),
        "failed":len(errors),
        "items":completed,
        "errors":errors,
        "role_model_routes":successful_routes,
        "distinct_model_route_count":len(distinct_models),
        "model_route_diversity":"MULTIPLE_DISTINCT_MODEL_ROUTES" if len(distinct_models)>1 else "SINGLE_MODEL_ROUTE_FOR_SUCCESSFUL_ROLES",
        "independence_claim":"NOT_VENDOR_VERIFIED",
        "routing_mode":getattr(config,"routing_mode","TEST_DOUBLE_OR_LEGACY_CONFIG"),
        "decision_authority":"CHIEF_ENGINEER_ONLY",
        "specialist_semantics":"ADVISORY_EVIDENCE_NOT_VOTES",
        "numeric_confidence_policy":"UNCALIBRATED_MODELS_MUST_ABSTAIN_FROM_NUMERIC_PROBABILITY",
        "promotion":"FORBIDDEN",
        "signal_emission":"DISABLED",
        "reviewed_invention":{
            "invention_id":manifest.get("invention_review",{}).get("invention_id"),
            "context_sha256":manifest.get("invention_review",{}).get("context_sha256"),
            "evaluation_status":manifest.get("invention_review",{}).get("evaluation_status"),
            "evaluation_count":len(manifest.get("invention_review",{}).get("recent_independent_evaluations",[])),
        } if manifest.get("invention_review") else None,
        "public_market_context":{
            "context_sha256":manifest.get("public_market_context",{}).get("context_sha256"),
            "news":{key:manifest.get("public_market_context",{}).get("news",{}).get(key) for key in ("status","count","provider_id","retrieved_at")},
            "economic_calendar":{key:manifest.get("public_market_context",{}).get("economic_calendar",{}).get(key) for key in ("status","count","provider_id","retrieved_at")},
            "dxy":{key:manifest.get("public_market_context",{}).get("dxy",{}).get(key) for key in ("status","snapshot_id","source_timestamp","source")},
        },
    }


@app.get("/api/research/specialists/evidence")
def list_external_specialist_evidence(snapshot_id:str|None=None,family:str|None=None,
                                      role:str|None=None,limit:int=100,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return {"items":SPECIALIST_EVIDENCE.list(snapshot_id=snapshot_id,family=family,role=role,limit=limit),
                "decision_authority":"ADVISORY_EVIDENCE_NOT_A_VOTE",
                "promotion":"FORBIDDEN","signal_emission":"DISABLED"}
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Specialist evidence ledger integrity or query error") from exc

@app.post("/api/research/snapshots/{snapshot_id}/evaluate-preregistered-grid")
def evaluate_preregistered_parameter_grid(snapshot_id:str,body:ParameterGridEvaluationInput,
                                          authorization:str|None=Header(default=None)):
    """Run a fixed, immutable candidate grid; this endpoint is a research screen only."""
    authorize(authorization)
    try:
        registered=PARAMETER_GRIDS.get(body.grid_id)
    except (RuntimeError,ValueError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Parameter-grid preregistration integrity check failed") from exc
    if registered is None:
        raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
    spec=registered["specification"]
    if spec["snapshot_id"] != snapshot_id:
        raise HTTPException(status_code=409,detail="Parameter grid is frozen to a different snapshot")
    try:
        snapshot=SNAPSHOTS.get(snapshot_id)
    except (RuntimeError,ValueError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Stored snapshot integrity check failed") from exc
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Market snapshot not found")
    if snapshot.get("checksum_sha256") != spec["snapshot_sha256"]:
        raise HTTPException(status_code=409,detail="Stored snapshot no longer matches the preregistered checksum")
    costs={"spread_bps":spec["cost_model"]["spread_bps"],
           "commission_bps":spec["cost_model"]["commission_bps"],
           "slippage_bps":spec["cost_model"]["slippage_bps"],
           "swap_bps":spec["cost_model"]["swap_bps"]}
    candidates=tuple((item["fast"],item["slow"]) for item in spec["candidate_grid"])
    try:
        result=evaluate_walk_forward(
            snapshot,spec["family"],cost_bps=sum(costs.values()),
            min_oos_trades=spec["min_oos_trades"],folds=spec["folds"],
            cost_components=costs,parameter_candidates=candidates,
            include_return_samples=False)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    result.update({
        "parameter_grid_preregistration_id":registered["grid_id"],
        "parameter_grid_sha256":registered["grid_sha256"],
        "scientific_preregistration_id":spec["scientific_preregistration_id"],
        "scientific_preregistration_sha256":spec["scientific_preregistration_sha256"],
        "snapshot_sha256":spec["snapshot_sha256"],
        "candidate_grid_frozen":True,
        "candidate_generation":"EXPLICIT_PREREGISTERED_GRID",
        "confirmatory_status":"BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE_AND_MULTIPLICITY_BINDING",
        "promotion":"FORBIDDEN",
        "signal_emission":"DISABLED",
    })
    persisted=EXPERIMENTS.save(result)
    return {"mode":"preregistered_parameter_grid_research_screen",
            "confirmatory_status":"BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE_AND_MULTIPLICITY_BINDING",
            "promotion":"FORBIDDEN","signal_emission":"DISABLED","result":persisted}


@app.post("/api/research/parameter-grid-preregistrations/{grid_id}/candidate-evidence")
def create_parameter_candidate_evidence(grid_id:str,body:ParameterCandidateEvidenceInput,
                                        authorization:str|None=Header(default=None)):
    """Generate immutable OOS evidence for exactly one frozen candidate."""
    authorize(authorization)
    try:
        registered=PARAMETER_GRIDS.get(grid_id)
        if registered is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        spec=registered["specification"]
        candidate=next((item for item in spec["candidate_grid"]
                        if item["hypothesis_id"]==body.hypothesis_id),None)
        if candidate is None:
            raise HTTPException(status_code=404,detail="Hypothesis is not part of this frozen parameter grid")
        existing=PARAMETER_CANDIDATE_EVIDENCE.get_for_hypothesis(grid_id,body.hypothesis_id)
        if existing is not None:
            return existing
        snapshot=SNAPSHOTS.get(spec["snapshot_id"])
        if snapshot is None or snapshot.get("checksum_sha256")!=spec["snapshot_sha256"]:
            raise HTTPException(status_code=409,detail="Frozen market snapshot is missing or its checksum changed")
        costs={"spread_bps":spec["cost_model"]["spread_bps"],
               "commission_bps":spec["cost_model"]["commission_bps"],
               "slippage_bps":spec["cost_model"]["slippage_bps"],
               "swap_bps":spec["cost_model"]["swap_bps"]}
        result=evaluate_walk_forward(
            snapshot,spec["family"],cost_bps=sum(costs.values()),
            min_oos_trades=spec["min_oos_trades"],folds=spec["folds"],
            cost_components=costs,
            parameter_candidates=((candidate["fast"],candidate["slow"]),),
            include_return_samples=True)
        evidence_items=result.get("candidate_oos_evidence",[])
        if (len(evidence_items)!=1 or evidence_items[0].get("fast")!=candidate["fast"] or
            evidence_items[0].get("slow")!=candidate["slow"]):
            raise HTTPException(status_code=500,detail="Candidate evaluator did not return the exact frozen candidate evidence series")
        folds=[{
            "fold":item["fold"],
            "train_end_index_exclusive":item["train_end_index_exclusive"],
            "latest_possible_train_signal_origin":item["latest_possible_train_signal_origin"],
            "latest_train_label_end_index":item["latest_train_label_end_index"],
            "first_oos_signal_origin":item["first_oos_signal_origin"],
            "first_oos_entry_index":item["first_oos_entry_index"],
            "test_end_index_exclusive":item["test_end_index_exclusive"],
            "purge_gap_observations":item["purge_gap_observations"],
        } for item in result.get("temporal_fold_boundaries",[])]
        if len(folds)<2:
            raise HTTPException(status_code=422,detail="Insufficient chronological OOS folds for candidate evidence")
        record={
            "grid_id":registered["grid_id"],
            "grid_sha256":registered["grid_sha256"],
            "scientific_preregistration_id":spec["scientific_preregistration_id"],
            "scientific_preregistration_sha256":spec["scientific_preregistration_sha256"],
            "snapshot_id":snapshot["snapshot_id"],
            "snapshot_sha256":spec["snapshot_sha256"],
            "hypothesis_id":body.hypothesis_id,
            "candidate":{"fast":candidate["fast"],"slow":candidate["slow"]},
            "family":spec["family"],
            "source":snapshot["source"],
            "source_license_ref":snapshot["source_license_ref"],
            "provider_dataset_id":snapshot["provider_dataset_id"],
            "costs_bps":{
                "spread":costs["spread_bps"],"commission":costs["commission_bps"],
                "slippage":costs["slippage_bps"],"swap":costs["swap_bps"]},
            "hold_bars":spec["hold_bars"],
            "folds":folds,
            "observations":evidence_items[0]["observations"],
            "evaluation_status":result["status"],
        }
        persisted=PARAMETER_CANDIDATE_EVIDENCE.append(record)
        return {**persisted,"evaluation_summary":{
            "oos_trades":result["oos_trades"],
            "net_return":result["net_return"],
            "baseline_net_return":result["baseline_net_return"],
            "evidence":result["evidence"],
            "gate_reasons":result["gate_reasons"],
            "candidate_bootstrap":result.get("block_bootstrap",{}).get("candidate_results",{}),
        }}
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/parameter-grid-preregistrations/{grid_id}/candidate-evidence")
def list_parameter_candidate_evidence(grid_id:str,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        if PARAMETER_GRIDS.get(grid_id) is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        return {"items":PARAMETER_CANDIDATE_EVIDENCE.list_for_grid(grid_id)}
    except HTTPException:
        raise
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Candidate evidence ledger integrity error") from exc


@app.post("/api/research/multiplicity-families")
def create_multiplicity_family(body:MultiplicityFamilyInput,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return MULTIPLICITY_FAMILIES.append(body.specification)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/multiplicity-families/assess")
def assess_registered_multiplicity_family(body:RegisteredMultiplicityAssessmentInput,
                                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        registered=MULTIPLICITY_FAMILIES.get(body.family_id)
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Multiplicity preregistration integrity check failed") from exc
    if registered is None:
        raise HTTPException(status_code=404,detail="Multiplicity family preregistration not found")
    spec=registered["specification"]
    try:
        derived_candidates=[]
        for candidate in body.candidates:
            if not isinstance(candidate,dict) or set(candidate)!={"hypothesis_id","evidence_sha256","scientific_assessment_id"}:
                raise HTTPException(status_code=422,detail="each multiplicity candidate must contain only hypothesis_id, evidence_sha256 and scientific_assessment_id; p-values are derived server-side")
            candidate_assessment_id=candidate.get("scientific_assessment_id")
            try:
                candidate_assessment=SCIENTIFIC_ASSESSMENTS.get(candidate_assessment_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Candidate scientific assessment integrity check failed") from exc
            if candidate_assessment is None:
                raise HTTPException(status_code=422,detail="each multiplicity candidate must reference a stored scientific assessment")
            if (not candidate_assessment.get("registered_preregistration_id") or
                candidate_assessment.get("primary_hypothesis_id") != candidate.get("hypothesis_id") or
                candidate_assessment.get("multiplicity_family_preregistration_id") != registered["family_id"] or
                candidate_assessment.get("multiplicity_family_preregistration_sha256") != registered["spec_sha256"]):
                raise HTTPException(status_code=422,detail="multiplicity candidates must originate from registered scientific preregistration assessments")
            candidate_gates=candidate_assessment.get("gates",{})
            candidate_details=candidate_assessment.get("details",{})
            raw_p=candidate_details.get("raw_p_value_one_sided")
            if (candidate_assessment.get("artifact_sha256") != candidate.get("evidence_sha256") or
                not all(candidate_gates.get(name) is True for name in
                        ("mathematical_validity","data_sufficiency","temporal_oos","net_economic_validity")) or
                not isinstance(raw_p,(int,float)) or isinstance(raw_p,bool) or
                not math.isfinite(raw_p) or not 0 <= float(raw_p) <= 1):
                raise HTTPException(status_code=422,detail="multiplicity candidates must match stored, independently screened scientific evidence with a server-computed p-value")
            derived_candidates.append({
                "hypothesis_id":candidate["hypothesis_id"],
                "evidence_sha256":candidate["evidence_sha256"],
                "scientific_assessment_id":candidate_assessment_id,
                "p_value":float(raw_p),
            })
        result=evaluate_preregistered_family(
            derived_candidates, method=spec["correction_method"], alpha=spec["alpha"],
            expected_family_ids=spec["hypothesis_ids"])
        result["family_preregistration_id"]=registered["family_id"]
        result["family_preregistration_sha256"]=registered["spec_sha256"]
        result["assessment_scope"]="RESEARCH_MULTIPLICITY_SCREEN_ONLY"
        persisted=MULTIPLICITY_ASSESSMENTS.append(
            registered["family_id"],registered["spec_sha256"],body.candidates,result)
        return persisted
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/parameter-grid-preregistrations/{grid_id}/assess-complete-family")
def assess_complete_parameter_grid_family(grid_id:str,
                                         authorization:str|None=Header(default=None)):
    """Assess the complete frozen hypothesis family using stored scientific assessments only."""
    authorize(authorization)
    try:
        grid=PARAMETER_GRIDS.get(grid_id)
        if grid is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        spec=grid["specification"]
        scientific=SCIENTIFIC_PREREGISTRATIONS.get(spec["scientific_preregistration_id"])
        if scientific is None or scientific["preregistration_sha256"]!=spec["scientific_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration is missing or its identity changed")
        multiple=scientific["specification"]["multiple_testing"]
        family=MULTIPLICITY_FAMILIES.get(multiple["family_preregistration_id"])
        if family is None or family["spec_sha256"]!=multiple["family_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Frozen multiplicity family is missing or its identity changed")
        grid_hypotheses=[item["hypothesis_id"] for item in spec["candidate_grid"]]
        expected_hypotheses=family["specification"]["hypothesis_ids"]
        if len(grid_hypotheses)!=len(set(grid_hypotheses)) or set(grid_hypotheses)!=set(expected_hypotheses):
            raise HTTPException(status_code=422,detail="Parameter grid does not match the complete frozen multiplicity family")
        stored_assessments=SCIENTIFIC_ASSESSMENTS.list(500)
        derived_candidates=[]
        for hypothesis_id in expected_hypotheses:
            evidence=PARAMETER_CANDIDATE_EVIDENCE.get_for_hypothesis(grid_id,hypothesis_id)
            if evidence is None:
                raise HTTPException(status_code=422,detail="Every frozen hypothesis must have stored candidate OOS evidence before family assessment")
            matches=[item for item in stored_assessments
                     if item.get("parameter_candidate_evidence_id")==evidence["evidence_id"]
                     and item.get("primary_hypothesis_id")==hypothesis_id]
            if not matches:
                raise HTTPException(status_code=422,detail="Every frozen hypothesis must have a stored scientific assessment before family assessment")
            assessment=matches[0]
            if any(item.get("artifact_sha256")!=assessment.get("artifact_sha256") or
                   item.get("details",{}).get("raw_p_value_one_sided")!=assessment.get("details",{}).get("raw_p_value_one_sided") or
                   item.get("gates")!=assessment.get("gates")
                   for item in matches[1:]):
                raise HTTPException(status_code=409,detail="Repeated candidate assessments disagree on immutable evidence")
            gates=assessment.get("gates",{})
            if (assessment.get("registered_preregistration_id")!=scientific["preregistration_id"] or
                assessment.get("multiplicity_family_preregistration_id")!=family["family_id"] or
                assessment.get("multiplicity_family_preregistration_sha256")!=family["spec_sha256"] or
                assessment.get("parameter_candidate_evidence_sha256")!=evidence["evidence_sha256"]):
                raise HTTPException(status_code=422,detail="Candidate scientific assessment provenance does not match the registered family or evidence digest")
            if not all(gates.get(name) is True for name in
                       ("mathematical_validity","data_sufficiency","temporal_oos","net_economic_validity")):
                raise HTTPException(status_code=422,detail="Every candidate must pass mathematical, data, temporal and net-economic screens before family adjustment")
            raw_p=assessment.get("details",{}).get("raw_p_value_one_sided")
            if isinstance(raw_p,bool) or not isinstance(raw_p,(int,float)) or not math.isfinite(raw_p) or not 0<=raw_p<=1:
                raise HTTPException(status_code=422,detail="Stored candidate scientific assessment has no valid server-computed raw p-value")
            derived_candidates.append({
                "hypothesis_id":hypothesis_id,"evidence_sha256":assessment["artifact_sha256"],
                "scientific_assessment_id":assessment["assessment_id"],"p_value":float(raw_p),
            })
        result=evaluate_preregistered_family(derived_candidates,method=family["specification"]["correction_method"],
                                            alpha=family["specification"]["alpha"],
                                            expected_family_ids=expected_hypotheses)
        result["family_preregistration_id"]=family["family_id"]
        result["family_preregistration_sha256"]=family["spec_sha256"]
        result["assessment_scope"]="RESEARCH_MULTIPLICITY_SCREEN_ONLY"
        persisted=MULTIPLICITY_ASSESSMENTS.append(family["family_id"],family["spec_sha256"],
                                                  derived_candidates,result)
        return persisted
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.get("/api/research/multiplicity-assessments")
def list_multiplicity_assessments(
    limit:int=Query(default=100,ge=1,le=500),
    family_id:str|None=Query(default=None),
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    try:
        return {"items":MULTIPLICITY_ASSESSMENTS.list(limit,family_id)}
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Multiplicity assessment ledger error") from exc


@app.post("/api/research/parameter-grid-preregistrations/{grid_id}/candidate-evidence/{hypothesis_id}/assess")
def assess_stored_parameter_candidate_evidence(grid_id:str,hypothesis_id:str,
                                                body:CandidateEvidenceAssessmentInput|None=None,
                                                authorization:str|None=Header(default=None)):
    """Assess server-stored candidate OOS observations against the frozen science contract."""
    authorize(authorization)
    try:
        grid=PARAMETER_GRIDS.get(grid_id)
        if grid is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        spec=grid["specification"]
        candidate=next((item for item in spec["candidate_grid"] if item["hypothesis_id"]==hypothesis_id),None)
        if candidate is None:
            raise HTTPException(status_code=404,detail="Hypothesis is not part of this frozen parameter grid")
        evidence=PARAMETER_CANDIDATE_EVIDENCE.get_for_hypothesis(grid_id,hypothesis_id)
        if evidence is None:
            raise HTTPException(status_code=404,detail="Stored candidate OOS evidence not found")
        record=evidence["record"]
        if (record["grid_sha256"]!=grid["grid_sha256"] or
            record["scientific_preregistration_id"]!=spec["scientific_preregistration_id"] or
            record["scientific_preregistration_sha256"]!=spec["scientific_preregistration_sha256"] or
            record["snapshot_id"]!=spec["snapshot_id"] or record["snapshot_sha256"]!=spec["snapshot_sha256"] or
            record["candidate"]!={"fast":candidate["fast"],"slow":candidate["slow"]}):
            raise HTTPException(status_code=409,detail="Candidate evidence does not match the immutable grid identity")
        scientific=SCIENTIFIC_PREREGISTRATIONS.get(spec["scientific_preregistration_id"])
        if scientific is None or scientific["preregistration_sha256"]!=spec["scientific_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration is missing or its identity changed")
        scientific_spec=scientific["specification"]
        invention_id=scientific_spec.get("invention_id")
        invention=None
        if invention_id is not None:
            try:
                invention=INVENTIONS.get(invention_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Linked invention integrity check failed") from exc
            if invention is None or invention["family"] != scientific_spec["family"]:
                raise HTTPException(status_code=409,detail="Linked invention is missing or its family no longer matches preregistration")
        family=MULTIPLICITY_FAMILIES.get(scientific_spec["multiple_testing"]["family_preregistration_id"])
        if family is None or family["spec_sha256"]!=scientific_spec["multiple_testing"]["family_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Frozen multiplicity family is missing or its identity changed")
        if hypothesis_id not in family["specification"]["hypothesis_ids"]:
            raise HTTPException(status_code=422,detail="Candidate hypothesis is not a member of the frozen multiplicity family")
        snapshot=SNAPSHOTS.get(spec["snapshot_id"])
        if snapshot is None or snapshot.get("checksum_sha256")!=spec["snapshot_sha256"]:
            raise HTTPException(status_code=409,detail="Source market snapshot is missing or its checksum changed")
        if (snapshot.get("source")!=record["source"] or snapshot.get("source_license_ref")!=record["source_license_ref"] or
            snapshot.get("provider_dataset_id")!=record["provider_dataset_id"]):
            raise HTTPException(status_code=409,detail="Candidate evidence provenance no longer matches the stored snapshot")
        sandbox_assessment_id=scientific_spec.get("invention_assessment_id")
        sandbox_assessment=None
        if sandbox_assessment_id is not None:
            try:
                sandbox_assessment=INVENTION_ASSESSMENTS.get(sandbox_assessment_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Linked sandbox assessment integrity check failed") from exc
            if (sandbox_assessment is None
                    or sandbox_assessment["invention_id"] != invention_id
                    or sandbox_assessment["evidence_sha256"] != scientific_spec.get("invention_evidence_sha256")
                    or sandbox_assessment["evidence_integrity_status"] != "VERIFIED"):
                raise HTTPException(status_code=409,detail="Linked sandbox assessment is missing or unverifiable")
            sandbox_evidence=sandbox_assessment["evidence"]
            if (sandbox_evidence.get("snapshot_id") != snapshot["snapshot_id"]
                    or sandbox_evidence.get("snapshot_checksum_sha256") != snapshot["checksum_sha256"]
                    or sandbox_evidence.get("program_sha256") != sandbox_assessment["assessment"].get("program_sha256")):
                raise HTTPException(status_code=409,detail="Linked sandbox run does not match the candidate OOS snapshot or program digest")
        artifact=build_registered_candidate_artifact(
            evidence["evidence_id"],evidence["evidence_sha256"],
            record,grid,snapshot,scientific,
        )
        prereg={
            "method_id":scientific_spec["method_id"],"method_sha256":scientific_spec["method_sha256"],
            "family":scientific_spec["family"],
            "minimum_effective_observations":scientific_spec["minimum_observations"],
            "minimum_independent_date_clusters":scientific_spec["minimum_independent_clusters"],
            "alpha":scientific_spec["alpha"],
            "minimum_net_expectancy_bps":scientific_spec.get("minimum_net_expectancy_bps",0.0),
            "planned_holding_period_bars":scientific_spec.get("planned_holding_period_bars",1),
            "planned_looks":scientific_spec["planned_looks"],
            "bootstrap_replicates":scientific_spec["bootstrap_replicates"],
            "bootstrap_block_length":scientific_spec["bootstrap_block_length"],
            "bootstrap_seed":scientific_spec["bootstrap_seed"],
            "preregistration_id":scientific["preregistration_id"],
            "preregistration_sha256":scientific["preregistration_sha256"],
            "multiple_testing":scientific_spec["multiple_testing"],
            "multiplicity_assessment":None,"cost_model":scientific_spec["cost_model"],
            "data_plan":scientific_spec["data_plan"],"temporal_split":scientific_spec["temporal_split"],
        }
        if body is not None and body.multiplicity_assessment_id is not None:
            if hypothesis_id != scientific_spec["multiple_testing"]["primary_hypothesis_id"]:
                raise HTTPException(status_code=422,detail="A complete-family multiplicity assessment can only be linked to the preregistered primary hypothesis")
            try:
                linked_multiplicity=MULTIPLICITY_ASSESSMENTS.get(body.multiplicity_assessment_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Multiplicity assessment integrity check failed") from exc
            if linked_multiplicity is None:
                raise HTTPException(status_code=404,detail="Linked multiplicity assessment not found")
            linked_result=linked_multiplicity["result"]
            expected_ids=family["specification"]["hypothesis_ids"]
            if (linked_multiplicity["family_id"]!=family["family_id"] or
                linked_multiplicity["family_spec_sha256"]!=family["spec_sha256"] or
                linked_result.get("family_complete") is not True or
                linked_result.get("correction_method")!=scientific_spec["multiple_testing"]["method"].lower() or
                linked_result.get("family_alpha")!=scientific_spec["alpha"] or
                linked_result.get("hypotheses")!=sorted(expected_ids) or
                linked_result.get("registered_family_size")!=len(expected_ids)):
                raise HTTPException(status_code=422,detail="Linked multiplicity assessment does not match the complete frozen family")
            prereg["multiplicity_assessment"]=linked_multiplicity
        approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
        result=evaluate_scientific_evidence(artifact,prereg,approved_sources)
        result["registered_preregistration_id"]=scientific["preregistration_id"]
        result["primary_hypothesis_id"]=hypothesis_id
        result["multiplicity_family_preregistration_id"]=family["family_id"]
        result["multiplicity_family_preregistration_sha256"]=family["spec_sha256"]
        result["parameter_grid_id"]=grid_id
        result["parameter_candidate_evidence_id"]=evidence["evidence_id"]
        result["parameter_candidate_evidence_sha256"]=evidence["evidence_sha256"]
        result["parameter_grid_sha256"]=grid["grid_sha256"]
        result["source_snapshot_id"]=snapshot["snapshot_id"]
        result["source_snapshot_sha256"]=snapshot["checksum_sha256"]
        result["invention_id"]=invention_id
        result["invention_assessment_id"]=sandbox_assessment_id
        result["invention_evidence_sha256"]=(
            sandbox_assessment["evidence_sha256"] if sandbox_assessment is not None else None
        )
        result["invention_linkage_status"]=(
            "SANDBOX_RUN_LINKED_PENDING_REVIEW" if sandbox_assessment is not None
            else ("REGISTERED_REFERENCE_PENDING_CHAIN_REVIEW" if invention is not None
                  else "UNLINKED_LEGACY")
        )
        result["method_binding_status"]=(
            "DECLARED_PENDING_INDEPENDENT_REVIEW"
            if scientific_spec.get("invention_method_binding") is not None else "MISSING"
        )
        math_audit=MATH_VERIFICATIONS.append(result["artifact_sha256"],
            result["details"]["mathematical_verification_receipt"])
        result["details"]["mathematical_verification_audit"]={
            "receipt_id":math_audit["receipt_id"],"receipt_sha256":math_audit["receipt_sha256"],"immutable":True,
        }
        persisted=SCIENTIFIC_ASSESSMENTS.append(result)
        return {**persisted,"evaluation_scope":"CANDIDATE_SCIENTIFIC_RESEARCH_SCREEN_ONLY",
                "candidate_evidence_id":evidence["evidence_id"],"promotion":"FORBIDDEN","signal_emission":"DISABLED"}
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


@app.post("/api/research/scientific-assessments/registered")
def assess_registered_scientific_evidence(body:RegisteredScientificEvidenceInput,
                                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    registered=SCIENTIFIC_PREREGISTRATIONS.get(body.preregistration_id)
    if registered is None:
        raise HTTPException(status_code=404,detail="Scientific preregistration not found")
    spec=registered["specification"]
    multiple=spec["multiple_testing"]
    family=MULTIPLICITY_FAMILIES.get(multiple["family_preregistration_id"])
    if family is None or family["spec_sha256"] != multiple["family_preregistration_sha256"]:
        raise HTTPException(status_code=409,detail="frozen multiplicity family is missing or its identity changed")
    if (family["specification"]["correction_method"] != multiple["method"].lower() or
        family["specification"]["alpha"] != spec["alpha"] or
        multiple["primary_hypothesis_id"] not in family["specification"]["hypothesis_ids"]):
        raise HTTPException(status_code=409,detail="frozen multiplicity family does not match scientific preregistration")
    multiplicity_assessment=None
    if body.multiplicity_assessment_id is not None:
        try:
            multiplicity_assessment=MULTIPLICITY_ASSESSMENTS.get(body.multiplicity_assessment_id)
        except (ValueError,RuntimeError,TypeError) as exc:
            raise HTTPException(status_code=500,detail="Multiplicity assessment integrity check failed") from exc
        if multiplicity_assessment is None:
            raise HTTPException(status_code=404,detail="Linked multiplicity assessment not found")
        multiplicity_result=multiplicity_assessment["result"]
        expected_ids=family["specification"]["hypothesis_ids"]
        if (multiplicity_assessment["family_id"] != family["family_id"] or
            multiplicity_assessment["family_spec_sha256"] != family["spec_sha256"] or
            multiplicity_result.get("family_complete") is not True or
            multiplicity_result.get("correction_method") != multiple["method"].lower() or
            multiplicity_result.get("family_alpha") != spec["alpha"] or
            multiplicity_result.get("hypotheses") != sorted(expected_ids) or
            multiplicity_result.get("registered_family_size") != len(expected_ids)):
            raise HTTPException(status_code=422,detail="linked multiplicity assessment does not match the frozen complete family")
    if body.artifact.get("method_id") != spec["method_id"] or body.artifact.get("method_sha256") != spec["method_sha256"]:
        raise HTTPException(status_code=422,detail="artifact method identity does not match frozen preregistration")
    frozen_costs = spec["cost_model"]
    expected_costs = {"spread": frozen_costs["spread_bps"], "commission": frozen_costs["commission_bps"], "slippage": frozen_costs["slippage_bps"], "swap": frozen_costs["swap_bps"]}
    if body.artifact.get("costs_bps") != expected_costs:
        raise HTTPException(status_code=422,detail="artifact transaction costs do not match frozen preregistration")
    frozen_data = spec["data_plan"]
    if body.artifact.get("source") != frozen_data["provider"] or body.artifact.get("source_license_ref") != frozen_data["license_reference"] or body.artifact.get("provider_dataset_id") != frozen_data["dataset_version"]:
        raise HTTPException(status_code=422,detail="artifact provider, licence or dataset identity does not match frozen preregistration")
    frozen_temporal = spec["temporal_split"]
    artifact_temporal = body.artifact.get("temporal_protocol")
    if not isinstance(artifact_temporal, dict) or any(artifact_temporal.get(key) != frozen_temporal[key] for key in ("training_window", "purge_gap", "oos_window", "holdout_policy")):
        raise HTTPException(status_code=422,detail="artifact temporal protocol does not match frozen preregistration")
    prereg={
        "method_id":spec["method_id"],
        "method_sha256":spec["method_sha256"],
        "family":spec["family"],
        "minimum_effective_observations":spec["minimum_observations"],
        "minimum_independent_date_clusters":spec["minimum_independent_clusters"],
        "alpha":spec["alpha"],
        "minimum_net_expectancy_bps":spec.get("minimum_net_expectancy_bps",0.0),
        "planned_holding_period_bars":spec.get("planned_holding_period_bars",1),
        "planned_looks":spec["planned_looks"],
        "bootstrap_replicates":spec["bootstrap_replicates"],
        "bootstrap_block_length":spec["bootstrap_block_length"],
        "bootstrap_seed":spec["bootstrap_seed"],
        "preregistration_id":registered["preregistration_id"],
        "preregistration_sha256":registered["preregistration_sha256"],
        "multiple_testing":spec["multiple_testing"],
        "multiplicity_assessment":multiplicity_assessment,
        "cost_model":spec["cost_model"],
        "data_plan":spec["data_plan"],
        "temporal_split":spec["temporal_split"],
    }
    approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
    try:
        prereg["multiplicity_assessment"]=multiplicity_assessment
        result=evaluate_scientific_evidence(body.artifact,prereg,approved_sources)
        result["registered_preregistration_id"]=body.preregistration_id
        result["primary_hypothesis_id"]=multiple["primary_hypothesis_id"]
        result["multiplicity_family_preregistration_id"]=multiple["family_preregistration_id"]
        result["multiplicity_family_preregistration_sha256"]=multiple["family_preregistration_sha256"]
        math_audit=MATH_VERIFICATIONS.append(
            result["artifact_sha256"],
            result["details"]["mathematical_verification_receipt"],
        )
        result["details"]["mathematical_verification_audit"]={
            "receipt_id":math_audit["receipt_id"],
            "receipt_sha256":math_audit["receipt_sha256"],
            "immutable":True,
        }
        persisted=SCIENTIFIC_ASSESSMENTS.append(result)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    return {**persisted,"preregistration_id":registered["preregistration_id"],
            "preregistration_sha256":registered["preregistration_sha256"],
            "evaluation_scope":"RESEARCH_SCREEN_ONLY","production_promotion":"FORBIDDEN",
            "signal_emission":"DISABLED","artifact_authenticity":"NOT_INDEPENDENTLY_VERIFIED"}


@app.post("/api/research/scientific-assessments/registered-candidate-evidence")
def assess_registered_candidate_evidence(
    body:RegisteredCandidateEvidenceAssessmentInput,
    authorization:str|None=Header(default=None),
):
    """Resolve an immutable OOS evidence ID and assess its registered chain."""
    authorize(authorization)
    try:
        evidence=PARAMETER_CANDIDATE_EVIDENCE.get(body.evidence_id)
        if evidence is None:
            raise HTTPException(status_code=404,detail="Registered candidate OOS evidence not found")
        record=evidence["record"]
        result=assess_stored_parameter_candidate_evidence(
            record["grid_id"],record["hypothesis_id"],
            CandidateEvidenceAssessmentInput(
                multiplicity_assessment_id=body.multiplicity_assessment_id,
            ),
            authorization,
        )
        if (result.get("parameter_candidate_evidence_id") != evidence["evidence_id"]
                or result.get("parameter_candidate_evidence_sha256") != evidence["evidence_sha256"]):
            raise HTTPException(status_code=409,detail="Resolved candidate evidence changed during assessment")
        result["evidence_chain"]={
            "candidate_evidence_id":evidence["evidence_id"],
            "candidate_evidence_sha256":evidence["evidence_sha256"],
            "parameter_grid_id":result.get("parameter_grid_id"),
            "parameter_grid_sha256":result.get("parameter_grid_sha256"),
            "snapshot_id":result.get("source_snapshot_id"),
            "source_snapshot_sha256":result.get("source_snapshot_sha256"),
            "server_resolved":True,
        }
        return result
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.post("/api/research/scientific-assessments")
def assess_scientific_evidence(body:ScientificEvidenceInput,
                               authorization:str|None=Header(default=None)):
    """Run evidence-derived gates against server-configured approved data sources."""
    authorize(authorization)
    approved_sources={
        item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",")
        if item.strip()
    }
    try:
        # Never accept a caller-supplied multiplicity receipt on this unregistered route.
        direct_preregistration={**body.preregistration,"multiplicity_assessment":None}
        result=evaluate_scientific_evidence(body.artifact,direct_preregistration,approved_sources)
        math_audit=MATH_VERIFICATIONS.append(
            result["artifact_sha256"],
            result["details"]["mathematical_verification_receipt"],
        )
        result["details"]["mathematical_verification_audit"]={
            "receipt_id":math_audit["receipt_id"],
            "receipt_sha256":math_audit["receipt_sha256"],
            "immutable":True,
        }
        persisted=SCIENTIFIC_ASSESSMENTS.append(result)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    return {**persisted,"evaluation_scope":"RESEARCH_SCREEN_ONLY",
            "production_promotion":"FORBIDDEN","signal_emission":"DISABLED",
            "artifact_authenticity":"NOT_INDEPENDENTLY_VERIFIED"}

@app.get("/api/research/math-verifier")
def get_mathematical_verifier_manifest(authorization:str|None=Header(default=None)):
    authorize(authorization)
    return verifier_manifest()


def _resolve_independent_review_subject(subject_type:str,subject_id:str):
    if subject_type == "SANDBOX_OOS_RUN":
        record=SANDBOX_RUNS.get(subject_id)
        if record is None:
            return None
        return _verify_sandbox_run_references(record)
    if subject_type == "MATHEMATICAL_RECEIPT":
        return MATH_VERIFICATIONS.get(subject_id)
    if subject_type == "INVENTION_ASSESSMENT":
        return INVENTIONS.get(subject_id)
    if subject_type == "PROVENANCE_ATTESTATION":
        record=PROVENANCE_ATTESTATIONS.get(subject_id,PROVENANCE_TRUSTED_KEYS)
        if record is None:
            return None
        snapshot=SNAPSHOTS.get(record["snapshot_id"])
        if (snapshot is None
                or snapshot.get("checksum_sha256") != record["snapshot_checksum_sha256"]):
            raise RuntimeError("review subject provenance attestation snapshot reference is invalid")
        return record
    raise ValueError("unsupported independent review subject type")


def _with_provenance_content_status(record:dict):
    enriched=dict(record)
    verification=EVIDENCE_CONTENT_VERIFICATIONS.get_for_attestation(
        "PROVENANCE_ATTESTATION",record["attestation_id"],"SOURCE_LICENSE_DOCUMENT")
    enriched["evidence_content_status"]=(
        verification["status"] if verification else "NOT_FETCHED_OR_VERIFIED"
    )
    enriched["evidence_content_verification_id"]=(
        verification["verification_id"] if verification else None
    )
    enriched["evidence_content_verification"]=verification
    return enriched


def _with_review_content_status(record:dict):
    enriched=dict(record)
    credential=EVIDENCE_CONTENT_VERIFICATIONS.get_for_attestation(
        "INDEPENDENT_REVIEW",record["review_id"],"REVIEWER_CREDENTIAL")
    evidence=EVIDENCE_CONTENT_VERIFICATIONS.get_for_attestation(
        "INDEPENDENT_REVIEW",record["review_id"],"REVIEW_EVIDENCE")
    enriched["credential_content_status"]=(
        credential["status"] if credential else "NOT_FETCHED_OR_VERIFIED"
    )
    enriched["review_evidence_content_status"]=(
        evidence["status"] if evidence else "NOT_FETCHED_OR_VERIFIED"
    )
    enriched["credential_content_verification_id"]=(
        credential["verification_id"] if credential else None
    )
    enriched["review_evidence_content_verification_id"]=(
        evidence["verification_id"] if evidence else None
    )
    enriched["credential_content_verification"]=credential
    enriched["review_evidence_content_verification"]=evidence
    return enriched


def _rebuild_registered_candidate_artifact_sha256(
    candidate_evidence:dict,
    parameter_grid:dict,
    snapshot:dict,
    preregistration:dict,
) -> str:
    """Rebuild the exact server artifact from immutable registries and fingerprint it."""
    artifact=build_registered_candidate_artifact(
        candidate_evidence["evidence_id"],
        candidate_evidence["evidence_sha256"],
        candidate_evidence["record"],
        parameter_grid,
        snapshot,
        preregistration,
    )
    canonical=json.dumps(
        artifact,sort_keys=True,separators=(",",":"),
        ensure_ascii=False,allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_final_chain_references(references:dict):
    references=dict(references)
    invention=INVENTIONS.get(references["invention_id"])
    preregistration=SCIENTIFIC_PREREGISTRATIONS.get(references["preregistration_id"])
    snapshot=SNAPSHOTS.get(references["snapshot_id"])
    sandbox_run=SANDBOX_RUNS.get(references["sandbox_run_id"])
    scientific_assessment=(
        SCIENTIFIC_ASSESSMENTS.get(references["scientific_assessment_id"])
        if references.get("scientific_assessment_id") else None
    )
    if preregistration is not None:
        prereg_multiple=preregistration.get("specification",{}).get("multiple_testing",{})
        references["multiplicity_family_id"]=(
            references.get("multiplicity_family_id")
            or prereg_multiple.get("family_preregistration_id")
        )
    if scientific_assessment is not None:
        references["parameter_grid_id"]=(
            references.get("parameter_grid_id") or scientific_assessment.get("parameter_grid_id")
        )
        references["candidate_evidence_id"]=(
            references.get("candidate_evidence_id") or scientific_assessment.get("parameter_candidate_evidence_id")
        )
        references["multiplicity_family_id"]=(
            references.get("multiplicity_family_id")
            or scientific_assessment.get("multiplicity_family_preregistration_id")
        )
        assessment_details=scientific_assessment.get("details",{})
        multiplicity_detail=assessment_details.get("multiplicity_assessment",{})
        math_detail=assessment_details.get("mathematical_verification_audit",{})
        references["multiplicity_assessment_id"]=(
            references.get("multiplicity_assessment_id")
            or multiplicity_detail.get("assessment_id")
        )
        references["mathematical_receipt_id"]=(
            references.get("mathematical_receipt_id")
            or math_detail.get("receipt_id")
        )
    if sandbox_run is not None:
        sandbox_evidence=sandbox_run.get("payload",{}).get("evidence",{})
        references["provenance_attestation_id"]=(
            references.get("provenance_attestation_id")
            or sandbox_evidence.get("provenance_attestation_id")
        )
    parameter_grid=(
        PARAMETER_GRIDS.get(references["parameter_grid_id"])
        if references.get("parameter_grid_id") else None
    )
    candidate_evidence=(
        PARAMETER_CANDIDATE_EVIDENCE.get(references["candidate_evidence_id"])
        if references.get("candidate_evidence_id") else None
    )
    invention_assessment_id=(
        preregistration.get("specification",{}).get("invention_assessment_id")
        if preregistration else None
    )
    invention_assessment=(
        INVENTION_ASSESSMENTS.get(invention_assessment_id)
        if invention_assessment_id else None
    )
    if sandbox_run is not None:
        _verify_sandbox_run_references(sandbox_run)
    multiplicity_family=(
        MULTIPLICITY_FAMILIES.get(references["multiplicity_family_id"])
        if references.get("multiplicity_family_id") else None
    )
    multiplicity_assessment=(
        MULTIPLICITY_ASSESSMENTS.get(references["multiplicity_assessment_id"])
        if references.get("multiplicity_assessment_id") else None
    )
    mathematical_receipt=(
        MATH_VERIFICATIONS.get(references["mathematical_receipt_id"])
        if references.get("mathematical_receipt_id") else None
    )
    provenance_attestation=(
        PROVENANCE_ATTESTATIONS.get(
            references["provenance_attestation_id"],PROVENANCE_TRUSTED_KEYS)
        if references.get("provenance_attestation_id") else None
    )
    if provenance_attestation is not None:
        provenance_attestation=_with_provenance_content_status(provenance_attestation)
    independent_review=(
        INDEPENDENT_REVIEWS.get(references["independent_review_id"],REVIEW_TRUSTED_KEYS)
        if references.get("independent_review_id") else None
    )
    if independent_review is not None:
        independent_review=_with_review_content_status(independent_review)

    candidate_artifact_sha256=None
    candidate_artifact_error=None
    if (scientific_assessment is not None and parameter_grid is not None
            and candidate_evidence is not None and snapshot is not None
            and preregistration is not None):
        try:
            candidate_artifact_sha256=_rebuild_registered_candidate_artifact_sha256(
                candidate_evidence,parameter_grid,snapshot,preregistration
            )
        except (ValueError,TypeError,KeyError) as exc:
            candidate_artifact_error=str(exc)

    multiplicity_candidate_chains=[]
    if isinstance(multiplicity_assessment,dict):
        for candidate in multiplicity_assessment.get("candidates",[]):
            chain={"candidate":candidate,"scientific_assessment":None,
                   "candidate_evidence":None,"parameter_grid":None,
                   "reconstructed_artifact_sha256":None,"resolution_error":None}
            if not isinstance(candidate,dict):
                chain["resolution_error"]="multiplicity candidate entry is not an object"
                multiplicity_candidate_chains.append(chain)
                continue
            assessment_id=candidate.get("scientific_assessment_id")
            if not isinstance(assessment_id,str) or not assessment_id:
                chain["resolution_error"]="multiplicity candidate has no scientific assessment ID"
                multiplicity_candidate_chains.append(chain)
                continue
            candidate_assessment=SCIENTIFIC_ASSESSMENTS.get(assessment_id)
            chain["scientific_assessment"]=candidate_assessment
            if candidate_assessment is None:
                chain["resolution_error"]="linked scientific assessment was not found"
                multiplicity_candidate_chains.append(chain)
                continue
            evidence_id=candidate_assessment.get("parameter_candidate_evidence_id")
            grid_id=candidate_assessment.get("parameter_grid_id")
            candidate_evidence_record=(
                PARAMETER_CANDIDATE_EVIDENCE.get(evidence_id)
                if isinstance(evidence_id,str) and evidence_id else None
            )
            candidate_grid_record=(
                PARAMETER_GRIDS.get(grid_id)
                if isinstance(grid_id,str) and grid_id else None
            )
            chain["candidate_evidence"]=candidate_evidence_record
            chain["parameter_grid"]=candidate_grid_record
            if candidate_evidence_record is None or candidate_grid_record is None:
                chain["resolution_error"]="candidate parameter grid or immutable candidate evidence was not found"
            else:
                try:
                    chain["reconstructed_artifact_sha256"]=_rebuild_registered_candidate_artifact_sha256(
                        candidate_evidence_record,candidate_grid_record,snapshot,preregistration
                    )
                except (ValueError,TypeError,KeyError) as exc:
                    chain["resolution_error"]=str(exc)
            multiplicity_candidate_chains.append(chain)

    if references.get("independent_review_id") and independent_review is not None:
        review_receipt=independent_review["receipt"]
        if (review_receipt.get("subject_type") != "SANDBOX_OOS_RUN"
                or review_receipt.get("subject_id") != references["sandbox_run_id"]):
            raise ValueError("independent review does not refer to the requested sandbox OOS run")
    return evaluate_final_chain(
        references=references,
        invention=invention,
        preregistration=preregistration,
        snapshot=snapshot,
        sandbox_run=sandbox_run,
        parameter_grid=parameter_grid,
        candidate_evidence=candidate_evidence,
        invention_assessment=invention_assessment,
        multiplicity_family=multiplicity_family,
        multiplicity_assessment=multiplicity_assessment,
        scientific_assessment=scientific_assessment,
        mathematical_receipt=mathematical_receipt,
        provenance_attestation=provenance_attestation,
        independent_review=independent_review,
        candidate_artifact_sha256=candidate_artifact_sha256,
        candidate_artifact_error=candidate_artifact_error,
        multiplicity_candidate_chains=multiplicity_candidate_chains,
    )


@app.post("/api/research/final-chain/evaluate")
def create_final_chain_evaluation(body:FinalChainEvaluationInput,
                                  authorization:str|None=Header(default=None)):
    authorize(authorization)
    references={
        "invention_id":body.invention_id,
        "preregistration_id":body.preregistration_id,
        "snapshot_id":body.snapshot_id,
        "sandbox_run_id":body.sandbox_run_id,
        "parameter_grid_id":body.parameter_grid_id,
        "candidate_evidence_id":body.candidate_evidence_id,
        "multiplicity_family_id":body.multiplicity_family_id,
        "multiplicity_assessment_id":body.multiplicity_assessment_id,
        "scientific_assessment_id":body.scientific_assessment_id,
        "mathematical_receipt_id":body.mathematical_receipt_id,
        "provenance_attestation_id":body.provenance_attestation_id,
        "independent_review_id":body.independent_review_id,
    }
    try:
        for field in ("invention_id","preregistration_id","snapshot_id","sandbox_run_id"):
            if field in references and references[field] is not None:
                if field == "invention_id":
                    exists=INVENTIONS.get(references[field])
                elif field == "preregistration_id":
                    exists=SCIENTIFIC_PREREGISTRATIONS.get(references[field])
                elif field == "snapshot_id":
                    exists=SNAPSHOTS.get(references[field])
                else:
                    exists=SANDBOX_RUNS.get(references[field])
                if exists is None:
                    raise HTTPException(status_code=404,detail=f"{field} reference not found")
        evaluation=_resolve_final_chain_references(references)
        resolved_references=evaluation.get("references")
        if not isinstance(resolved_references,dict):
            raise ValueError("final chain evaluator did not return canonical resolved references")
        return FINAL_CHAIN_EVALUATIONS.append(resolved_references,evaluation)
    except HTTPException:
        raise
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except (KeyError,AttributeError,IndexError) as exc:
        raise HTTPException(status_code=409,detail="Final scientific chain reference schema or integrity failure") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Final scientific chain reference or ledger integrity failure") from exc


@app.get("/api/research/final-chain/evaluations/{evaluation_id}")
def get_final_chain_evaluation(evaluation_id:str,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=FINAL_CHAIN_EVALUATIONS.get(evaluation_id)
        if record is None:
            raise HTTPException(status_code=404,detail="Final chain evaluation not found")
        current=_resolve_final_chain_references(record["references"])
        stored_manifest=record["evaluation"].get("timestamp_manifest",{})
        current_manifest=current.get("timestamp_manifest",{})
        manifest_verified=(
            isinstance(stored_manifest,dict)
            and isinstance(current_manifest,dict)
            and stored_manifest.get("manifest_sha256")==current_manifest.get("manifest_sha256")
        )
        if not manifest_verified:
            reason="resolved source-record timestamps or content identities changed since the immutable final-chain evaluation"
            current_gates=dict(current.get("gates",{}))
            temporal_gate=dict(current_gates.get("temporal_validity",{}))
            temporal_reasons=list(temporal_gate.get("reasons",[]))
            temporal_reasons.append(reason)
            current_gates["temporal_validity"]={
                "status":"BLOCKED","reasons":temporal_reasons,
                "evidence":temporal_gate.get("evidence",{}),
            }
            current={**current,"gates":current_gates,"overall_status":"BLOCKED",
                     "global_reasons":[*current.get("global_reasons",[]),reason]}
        return {**record,"current_reference_evaluation":current,
                "timestamp_manifest_integrity":"VERIFIED" if manifest_verified else "MISMATCH"}
    except HTTPException:
        raise
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except (KeyError,AttributeError,IndexError) as exc:
        raise HTTPException(status_code=409,detail="Final chain reference schema or integrity failure") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Final chain reference or ledger integrity failure") from exc


@app.post("/api/research/independent-reviews")
def create_independent_review(body:IndependentReviewInput,
                              authorization:str|None=Header(default=None)):
    authorize(authorization)
    receipt=body.receipt
    if not isinstance(receipt,dict):
        raise HTTPException(status_code=422,detail="review receipt must be an object")
    try:
        subject=_resolve_independent_review_subject(
            receipt.get("subject_type",""),receipt.get("subject_id",""))
        if subject is None:
            raise HTTPException(status_code=404,detail="Review subject not found")
        return INDEPENDENT_REVIEWS.append(receipt,REVIEW_TRUSTED_KEYS)
    except HTTPException:
        raise
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Review subject or ledger integrity verification failed") from exc


@app.get("/api/research/independent-reviews/{review_id}")
def get_independent_review(review_id:str,
                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=INDEPENDENT_REVIEWS.get(review_id,REVIEW_TRUSTED_KEYS)
        if record is None:
            raise HTTPException(status_code=404,detail="Independent review not found")
        subject=_resolve_independent_review_subject(
            record["subject_type"],record["subject_id"])
        if subject is None:
            raise HTTPException(status_code=409,detail="Independent review subject no longer resolves")
        return _with_review_content_status(record)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Independent review integrity verification failed") from exc


@app.get("/api/research/subjects/{subject_type}/{subject_id}/independent-reviews")
def list_subject_independent_reviews(subject_type:str,subject_id:str,
                                     limit:int=Query(default=100,ge=1,le=500),
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        subject=_resolve_independent_review_subject(subject_type,subject_id)
        if subject is None:
            raise HTTPException(status_code=404,detail="Review subject not found")
        items=INDEPENDENT_REVIEWS.list(
            subject_type,subject_id,REVIEW_TRUSTED_KEYS,limit)
        return {"items":[_with_review_content_status(item) for item in items]}
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Independent review subject or ledger integrity verification failed") from exc


@app.get("/api/research/math-verification-receipts/{receipt_id}")
def get_mathematical_verification_receipt(
    receipt_id:str,
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    try:
        record=MATH_VERIFICATIONS.get(receipt_id)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Mathematical verification receipt integrity error") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Mathematical verification receipt not found")
    return record


@app.get("/api/research/math-verification-receipts")
def list_mathematical_verification_receipts(
    limit:int=Query(default=100,ge=1,le=500),
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    try:
        return {"items":MATH_VERIFICATIONS.list(limit)}
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Mathematical verification ledger integrity error") from exc


@app.get("/api/research/scientific-assessments")
def list_scientific_assessments(limit:int=Query(default=100,ge=1,le=500),
                                authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":SCIENTIFIC_ASSESSMENTS.list(limit)}

def fetch_and_store_provider_snapshot(body:ProviderSnapshotRequest,
                                      authorization:str|None=Header(default=None)):
    """Fetch a configured licensed HTTPS feed; fail closed if unavailable."""
    authorize(authorization)
    try:
        snapshot=fetch_provider_snapshot(body.symbol,body.timeframe)
        approved={item.strip().casefold() for item in
                  os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
        if snapshot["source"].casefold() not in approved:
            raise HTTPException(status_code=403,
                detail="Configured market-data provider is not in the server-approved source allowlist")
        stored=SNAPSHOTS.save(snapshot)
        return {**stored,"provider_id":snapshot["source"],
                "provider_dataset_id":snapshot["provider_dataset_id"],
                "source_license_ref":snapshot["source_license_ref"],
                "data_origin":"CONFIGURED_EXTERNAL_PROVIDER",
                "synthetic_data":"NOT_USED","promotion":"FORBIDDEN",
                "signal_emission":"DISABLED"}
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ProviderContractError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except SnapshotConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def verify_uploaded_evidence_content(body:EvidenceContentVerificationInput,
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        content=base64.b64decode(body.content_base64,validate=True)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail="content_base64 must be valid base64") from exc
    if len(content)>10*1024*1024:
        raise HTTPException(status_code=413,detail="evidence content exceeds the 10 MiB verification limit")
    if body.attestation_type=="PROVENANCE_ATTESTATION":
        if body.evidence_role!="SOURCE_LICENSE_DOCUMENT":
            raise HTTPException(status_code=422,detail="provenance attestation supports SOURCE_LICENSE_DOCUMENT only")
        try:
            attestation=PROVENANCE_ATTESTATIONS.get(
                body.attestation_id,PROVENANCE_TRUSTED_KEYS)
        except RuntimeError as exc:
            raise HTTPException(status_code=409,detail="Provenance attestation integrity verification failed") from exc
        if attestation is None:
            raise HTTPException(status_code=404,detail="Provenance attestation not found")
        if attestation["status"]!=PROVENANCE_INDEPENDENT_STATUS:
            raise HTTPException(status_code=409,detail="provenance attestation has no trusted independent signature")
        expected=attestation["receipt"]["evidence_sha256"]
    else:
        if body.evidence_role not in {"REVIEWER_CREDENTIAL","REVIEW_EVIDENCE"}:
            raise HTTPException(status_code=422,detail="independent review supports credential or review evidence only")
        try:
            review=INDEPENDENT_REVIEWS.get(body.attestation_id,REVIEW_TRUSTED_KEYS)
        except RuntimeError as exc:
            raise HTTPException(status_code=409,detail="Independent review integrity verification failed") from exc
        if review is None:
            raise HTTPException(status_code=404,detail="Independent review not found")
        if review["status"]!="INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY":
            raise HTTPException(status_code=409,detail="reviewer signature is not independently trusted")
        expected=review["receipt"][
            "credential_sha256" if body.evidence_role=="REVIEWER_CREDENTIAL" else "evidence_sha256"
        ]
    try:
        return EVIDENCE_CONTENT_VERIFICATIONS.append(
            body.attestation_type,body.attestation_id,body.evidence_role,expected,content)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc


def get_evidence_content_verification(verification_id:str,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=EVIDENCE_CONTENT_VERIFICATIONS.get(verification_id)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Evidence content verification integrity failure") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Evidence content verification not found")
    return record


def create_provenance_attestation(body:ProvenanceAttestationInput,
                                  authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        return PROVENANCE_ATTESTATIONS.append(
            snapshot,body.receipt,PROVENANCE_TRUSTED_KEYS)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc


def get_provenance_attestation(attestation_id:str,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=PROVENANCE_ATTESTATIONS.get(attestation_id,PROVENANCE_TRUSTED_KEYS)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Provenance attestation integrity verification failed") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Provenance attestation not found")
    snapshot=SNAPSHOTS.get(record["snapshot_id"])
    if (snapshot is None
            or snapshot.get("checksum_sha256") != record["snapshot_checksum_sha256"]):
        raise HTTPException(status_code=409,detail="Attestation snapshot reference is missing or mismatched")
    return _with_provenance_content_status(record)


def list_snapshot_provenance_attestations(snapshot_id:str,
                                          limit:int=Query(default=100,ge=1,le=500),
                                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        items=PROVENANCE_ATTESTATIONS.list(snapshot_id,PROVENANCE_TRUSTED_KEYS,limit)
        if any(item["snapshot_checksum_sha256"] != snapshot["checksum_sha256"] for item in items):
            raise RuntimeError("attestation snapshot checksum mismatch")
        return {"items":[_with_provenance_content_status(item) for item in items]}
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Provenance attestation integrity verification failed") from exc


def save_market_snapshot(body:SnapshotInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:return SNAPSHOTS.save(body.model_dump())
    except SnapshotConflict as exc:raise HTTPException(status_code=409,detail=str(exc))
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))

def list_market_snapshots(limit:int=Query(default=100,ge=1,le=500),
                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":SNAPSHOTS.list(limit)}

def get_market_snapshot(snapshot_id:str,authorization:str|None=Header(default=None)):
    authorize(authorization)
    item=SNAPSHOTS.get(snapshot_id)
    if item is None:raise HTTPException(status_code=404,detail="Snapshot not found")
    return item

def inspect_stored_wave_anatomy(snapshot_id:str,authorization:str|None=Header(default=None)):
    """Run causal wave-formation diagnostics on an immutable stored snapshot."""
    authorize(authorization)
    try:
        snapshot=SNAPSHOTS.get(snapshot_id)
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Stored snapshot integrity check failed") from exc
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Snapshot not found")
    try:
        return analyze_wave_formation(snapshot)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


def evaluate_stored_snapshot(snapshot_id:str,body:StoredEvaluationInput,
                             authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:raise HTTPException(status_code=404,detail="Snapshot not found")
    results=[]
    family_return_samples={}
    family_aligned_samples={}
    history=EXPERIMENTS.list(limit=500)
    try:
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
            candidates=next_parameter_generation(family,history)
            costs={"spread_bps":body.spread_bps,"commission_bps":body.commission_bps,
                   "slippage_bps":body.slippage_bps,"swap_bps":body.swap_bps}
            result=evaluate_walk_forward(snapshot,family,cost_bps=sum(costs.values()),
                min_oos_trades=body.min_oos_trades,folds=body.folds,cost_components=costs,
                parameter_candidates=candidates,include_return_samples=True)
            family_return_samples[family]=result.pop("oos_return_samples",[])
            aligned=result.pop("oos_aligned_returns",None)
            if aligned is not None:
                family_aligned_samples[family]=aligned
            results.append(EXPERIMENTS.save(result))
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))
    try:
        if len(family_aligned_samples)==4:
            comparison=compare_aligned_research_families(family_aligned_samples,HOLD_BARS)
        else:
            comparison=compare_research_families(family_return_samples,HOLD_BARS)
    except ValueError as exc:
        comparison={"status":"UNAVAILABLE","reason":str(exc)}
    confirmatory=_confirmatory_assessment(body.confirmatory_study_id,
        body.confirmatory_look_number,comparison)
    return {"mode":"stored_snapshot_walk_forward_research","snapshot_id":snapshot_id,
            "checksum_sha256":snapshot["checksum_sha256"],"promotion":"DISABLED",
            "family_comparison":comparison,"confirmatory_assessment":confirmatory,
            "results":results}

def evaluate_research(body:EvaluationInput,authorization:str|None=Header(default=None)):
    authorize(authorization)
    snapshot=body.model_dump()
    results=[]
    family_return_samples={}
    family_aligned_samples={}
    history=EXPERIMENTS.list(limit=500)
    try:
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
            candidates=next_parameter_generation(family,history)
            costs={"spread_bps":body.spread_bps,"commission_bps":body.commission_bps,
                   "slippage_bps":body.slippage_bps,"swap_bps":body.swap_bps}
            total_cost=sum(costs.values())
            result=evaluate_walk_forward(snapshot,family,cost_bps=total_cost,
                min_oos_trades=body.min_oos_trades,folds=body.folds,cost_components=costs,
                parameter_candidates=candidates,include_return_samples=True)
            family_return_samples[family]=result.pop("oos_return_samples",[])
            aligned=result.pop("oos_aligned_returns",None)
            if aligned is not None:
                family_aligned_samples[family]=aligned
            results.append(EXPERIMENTS.save(result))
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    try:
        if len(family_aligned_samples)==4:
            comparison=compare_aligned_research_families(family_aligned_samples,HOLD_BARS)
        else:
            comparison=compare_research_families(family_return_samples,HOLD_BARS)
    except ValueError as exc:
        comparison={"status":"UNAVAILABLE","reason":str(exc)}
    confirmatory=_confirmatory_assessment(body.confirmatory_study_id,
        body.confirmatory_look_number,comparison)
    return {"mode":"isolated_walk_forward_research","promotion":"DISABLED",
            "family_comparison":comparison,"confirmatory_assessment":confirmatory,
            "results":results}

def list_experiments(limit:int=Query(default=100,ge=1,le=500),
                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":EXPERIMENTS.list(limit)}

def latest_audit(authorization:str|None=Header(default=None)):
    authorize(authorization)
    report=build_daily_audit(STORE,experiment_store=EXPERIMENTS)
    audit_dir=DATA_DIR/"audits"
    audit_dir.mkdir(parents=True,exist_ok=True)
    (audit_dir/f'{report["audit_date"]}.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report

def update_signal(signal_id:str,status:str,note:str="",authorization:str|None=Header(default=None)):
    authorize(authorization)
    raise HTTPException(status_code=403,detail="Signal lifecycle mutation is disabled in the independent research lab")


def ingest_provider_context(kind:Literal["NEWS","MACRO"],
                            authorization:str|None=Header(default=None)):
    """Fetch one real provider package; no mock or fallback context is generated."""
    authorize(authorization)
    try:
        envelope=fetch_context_envelope(kind)
        approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
        receipt=validate_context_evidence(envelope,approved_sources)
        return CONTEXT_EVIDENCE.append(receipt)
    except ContextProviderNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc))
    except ContextProviderContractError as exc:
        raise HTTPException(status_code=502,detail=str(exc))
    except ContextEvidenceConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def ingest_context_evidence(body:ContextEvidenceInput,
                            authorization:str|None=Header(default=None)):
    """Validate and append news/macro provider evidence; never a signal or forecast."""
    authorize(authorization)
    approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
    try:
        receipt=validate_context_evidence(body.envelope,approved_sources)
        return CONTEXT_EVIDENCE.append(receipt)
    except ContextEvidenceConflict as exc:
        raise HTTPException(status_code=409,detail=str(exc))
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def list_context_evidence(limit:int=Query(default=100,ge=1,le=500),
                          kind:Literal["NEWS","MACRO"]|None=Query(default=None),
                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        items=CONTEXT_EVIDENCE.list(limit,kind)
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Stored context evidence integrity check failed") from exc
    return {"items":items}


def get_context_evidence(evidence_sha256:str,
                         authorization:str|None=Header(default=None)):
    authorize(authorization)
    if len(evidence_sha256)!=64 or any(ch not in "0123456789abcdef" for ch in evidence_sha256.lower()):
        raise HTTPException(status_code=422,detail="evidence_sha256 must be a SHA-256 hex digest")
    try:
        receipt=CONTEXT_EVIDENCE.get(evidence_sha256)
    except (ValueError,KeyError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Stored context evidence integrity check failed")
    if receipt is None:
        raise HTTPException(status_code=404,detail="Context evidence receipt not found")
    return receipt


def create_scientific_preregistration(body:ScientificPreregistrationInput,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        spec=body.specification
        multiple=spec.get("multiple_testing") if isinstance(spec,dict) else None
        if not isinstance(multiple,dict):
            raise ValueError("complete multiplicity family binding is required")
        family=MULTIPLICITY_FAMILIES.get(multiple.get("family_preregistration_id",""))
        if family is None:
            raise ValueError("multiplicity family preregistration not found")
        family_spec=family["specification"]
        if (family["spec_sha256"] != multiple.get("family_preregistration_sha256") or
            family_spec["correction_method"] != multiple.get("method","").lower() or
            family_spec["alpha"] != spec.get("alpha") or
            multiple.get("primary_hypothesis_id") not in family_spec["hypothesis_ids"]):
            raise ValueError("multiplicity family identity, correction, alpha or primary hypothesis mismatch")
        invention_id=spec.get("invention_id")
        if invention_id is not None:
            invention=INVENTIONS.get(invention_id)
            if invention is None:
                raise ValueError("linked invention does not exist in the immutable invention registry")
            if invention["family"] != spec.get("family"):
                raise ValueError("linked invention family does not match scientific preregistration family")
        sandbox_assessment_id=spec.get("invention_assessment_id")
        if sandbox_assessment_id is not None:
            sandbox_assessment=INVENTION_ASSESSMENTS.get(sandbox_assessment_id)
            if (sandbox_assessment is None
                    or sandbox_assessment["invention_id"] != invention_id
                    or sandbox_assessment["evidence_sha256"] != spec.get("invention_evidence_sha256")
                    or sandbox_assessment["evidence_integrity_status"] != "VERIFIED"):
                raise ValueError("linked sandbox assessment is missing, unverifiable or does not match invention evidence")
        return SCIENTIFIC_PREREGISTRATIONS.append(spec)
    except (ValueError,TypeError,RuntimeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def list_scientific_preregistrations(limit:int=Query(default=100,ge=1,le=500),
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":SCIENTIFIC_PREREGISTRATIONS.list(limit)}



def create_parameter_grid_preregistration(body:ParameterGridPreregistrationInput,
                                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        spec=PARAMETER_GRIDS.validate(body.specification)
        scientific=SCIENTIFIC_PREREGISTRATIONS.get(spec["scientific_preregistration_id"])
        if scientific is None:
            raise HTTPException(status_code=404,detail="Scientific preregistration not found")
        if scientific["preregistration_sha256"] != spec["scientific_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration identity changed")
        scientific_spec=scientific["specification"]
        multiple_testing=scientific_spec.get("multiple_testing", {})
        family_id=multiple_testing.get("family_preregistration_id")
        try:
            multiplicity_family=MULTIPLICITY_FAMILIES.get(family_id)
        except (RuntimeError,ValueError,TypeError) as exc:
            raise HTTPException(status_code=500,detail="Multiplicity preregistration integrity check failed") from exc
        if multiplicity_family is None:
            raise HTTPException(status_code=404,detail="Scientific preregistration multiplicity family not found")
        if multiple_testing.get("family_preregistration_sha256") != multiplicity_family["spec_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration multiplicity-family identity changed")
        family_spec=multiplicity_family["specification"]
        if (str(multiple_testing.get("method","")).casefold() !=
            str(family_spec.get("correction_method","")).casefold() or
            scientific_spec.get("alpha") != family_spec.get("alpha")):
            raise HTTPException(status_code=422,detail="Scientific and multiplicity preregistration correction protocols do not match")
        candidate_hypotheses=[item.get("hypothesis_id") for item in spec["candidate_grid"]]
        if (len(candidate_hypotheses) != len(set(candidate_hypotheses)) or
            set(candidate_hypotheses) != set(family_spec.get("hypothesis_ids",[])) or
            multiple_testing.get("primary_hypothesis_id") not in set(candidate_hypotheses)):
            raise HTTPException(status_code=422,detail="Frozen parameter candidates must map one-to-one to the complete preregistered multiplicity family")
        if (scientific_spec.get("method_id") != spec["method_id"] or
            scientific_spec.get("method_sha256","").lower() != spec["method_sha256"].lower() or
            scientific_spec.get("family") != spec["family"]):
            raise HTTPException(status_code=422,detail="Parameter grid method identity or family does not match scientific preregistration")
        frozen_costs=scientific_spec.get("cost_model",{})
        if frozen_costs != spec["cost_model"]:
            raise HTTPException(status_code=422,detail="Parameter grid costs do not match scientific preregistration")
        frozen_data=scientific_spec.get("data_plan",{})
        if (frozen_data.get("provider") != spec["data_plan"]["provider"] or
            frozen_data.get("license_reference") != spec["data_plan"]["license_reference"] or
            frozen_data.get("dataset_version") != spec["data_plan"]["dataset_version"]):
            raise HTTPException(status_code=422,detail="Parameter grid data plan does not match scientific preregistration")
        temporal=scientific_spec.get("temporal_split",{})
        match=re.fullmatch(r"\s*([1-9]\d*)\s*(?:bars?|candles?|observations?)\s*",
                           str(temporal.get("purge_gap","")),flags=re.IGNORECASE)
        if not match or int(match.group(1)) != spec["purge_gap_bars"]:
            raise HTTPException(status_code=422,detail="Parameter-grid purge gap does not match the frozen scientific temporal split")
        if scientific_spec.get("planned_holding_period_bars",spec["hold_bars"]) != spec["hold_bars"]:
            raise HTTPException(status_code=422,detail="Parameter-grid holding horizon does not match scientific preregistration")
        try:
            snapshot=SNAPSHOTS.get(spec["snapshot_id"])
        except (RuntimeError,ValueError,TypeError) as exc:
            raise HTTPException(status_code=500,detail="Stored snapshot integrity check failed") from exc
        if snapshot is None:
            raise HTTPException(status_code=404,detail="Market snapshot not found")
        if snapshot.get("checksum_sha256") != spec["snapshot_sha256"]:
            raise HTTPException(status_code=409,detail="Snapshot checksum does not match frozen parameter-grid plan")
        if (snapshot.get("source") != spec["data_plan"]["provider"] or
            snapshot.get("source_license_ref") != spec["data_plan"]["license_reference"] or
            snapshot.get("provider_dataset_id") != spec["data_plan"]["dataset_version"]):
            raise HTTPException(status_code=422,detail="Stored snapshot provenance does not match frozen parameter-grid data plan")
        return PARAMETER_GRIDS.append(spec)
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def list_parameter_grid_preregistrations(limit:int=Query(default=100,ge=1,le=500),
                                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return {"items":PARAMETER_GRIDS.list(limit)}
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Parameter-grid preregistration ledger integrity error") from exc


def _build_verified_specialist_manifest(snapshot_id:str,family:str,horizon:str,evidence_refs:list[dict]):
    snapshot=SNAPSHOTS.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Stored market snapshot not found")
    try:
        manifest=build_input_manifest(snapshot,family,horizon,evidence_refs)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    for reference in manifest["evidence_refs"]:
        kind=reference["kind"]
        if kind=="MARKET_SNAPSHOT":
            continue
        if kind=="CONTEXT_EVIDENCE":
            receipt=CONTEXT_EVIDENCE.get(reference["reference"])
            if receipt is None or receipt.get("evidence_sha256")!=reference["sha256"]:
                raise HTTPException(status_code=422,detail="Specialist context evidence reference is not present in the verified ledger")
        elif kind=="SCIENTIFIC_ASSESSMENT":
            assessment=SCIENTIFIC_ASSESSMENTS.get(reference["reference"])
            if assessment is None or assessment.get("assessment_sha256")!=reference["sha256"]:
                raise HTTPException(status_code=422,detail="Specialist scientific assessment reference is not present in the verified ledger")
    return snapshot,manifest


def create_specialist_input_manifest(body:SpecialistInputManifestInput,
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    _,manifest=_build_verified_specialist_manifest(body.snapshot_id,body.family,body.horizon,body.evidence_refs)
    return {"manifest":manifest,"external_provider_connected":False,
            "source_trust":"INPUT_CONTRACT_ONLY","decision_authority":"NONE",
            "promotion":"FORBIDDEN","signal_emission":"DISABLED"}


def append_external_specialist_evidence(body:SpecialistEvidenceInput,
                                        authorization:str|None=Header(default=None)):
    authorize(authorization)
    approved={item.strip() for item in os.getenv("IMI_APPROVED_SPECIALIST_PROVIDERS","").split(",") if item.strip()}
    if not approved:
        raise HTTPException(status_code=503,detail="No external specialist provider is operator-approved")
    _,manifest=_build_verified_specialist_manifest(body.snapshot_id,body.family,body.horizon,body.evidence_refs)
    try:
        # No calibration-report registry is available yet; therefore no numeric confidence is trusted.
        output=validate_specialist_output(body.output,manifest,approved,verified_calibration_refs=set())
        persisted=SPECIALIST_EVIDENCE.append(manifest,output)
        return persisted
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


def run_external_specialist_panel(snapshot_id:str,body:SpecialistPanelInput,
                                  authorization:str|None=Header(default=None)):
    """Run configured specialist models in parallel; persist only validated advisory evidence."""
    authorize(authorization)
    roles=list(dict.fromkeys(str(role).upper() for role in body.roles))
    invalid=sorted(set(roles)-ROLES)
    if invalid:
        raise HTTPException(status_code=422,detail={"invalid_roles":invalid})
    try:
        _,manifest=_build_verified_specialist_manifest(
            snapshot_id,body.family,body.horizon,body.evidence_refs)
        config=SpecialistGatewayConfig.from_env()
    except SpecialistGatewayNotConfigured as exc:
        raise HTTPException(status_code=503,detail=str(exc)) from exc

    def execute(role):
        route=config.route_for(role,manifest["family"])
        raw=request_specialist_review(role,manifest,config=config,route=route)
        clean=validate_specialist_output(
            raw,manifest,{route.provider_id},verified_calibration_refs=set())
        if (clean["provider_id"]!=route.provider_id or clean["model_id"]!=route.model_id
                or clean["model_version"]!=route.model_version):
            raise ValueError("specialist model identity does not match the approved role route")
        return SPECIALIST_EVIDENCE.append(manifest,clean),route

    completed=[]
    errors=[]
    successful_routes={}
    with ThreadPoolExecutor(max_workers=min(4,len(roles))) as pool:
        futures={role:pool.submit(execute,role) for role in roles}
        for role in roles:
            try:
                record,route=futures[role].result()
                completed.append(record)
                successful_routes[role]={
                    "provider_id":route.provider_id,
                    "model_id":route.model_id,
                    "model_version":route.model_version,
                }
            except (SpecialistGatewayContractError,SpecialistGatewayNotConfigured,
                    ValueError,TypeError,RuntimeError) as exc:
                errors.append({"role":role,"error":str(exc)[:300]})
    distinct_models={
        (item["provider_id"],item["model_id"],item["model_version"])
        for item in successful_routes.values()
    }
    status="COMPLETED" if not errors else ("PARTIAL" if completed else "FAILED")
    return {
        "panel_status":status,
        "snapshot_id":snapshot_id,
        "family":body.family,
        "requested_roles":roles,
        "completed":len(completed),
        "failed":len(errors),
        "items":completed,
        "errors":errors,
        "role_model_routes":successful_routes,
        "distinct_model_route_count":len(distinct_models),
        "model_route_diversity":"MULTIPLE_DISTINCT_MODEL_ROUTES" if len(distinct_models)>1 else "SINGLE_MODEL_ROUTE_FOR_SUCCESSFUL_ROLES",
        "independence_claim":"NOT_VENDOR_VERIFIED",
        "routing_mode":config.routing_mode,
        "decision_authority":"CHIEF_ENGINEER_ONLY",
        "specialist_semantics":"ADVISORY_EVIDENCE_NOT_VOTES",
        "numeric_confidence_policy":"UNCALIBRATED_MODELS_MUST_ABSTAIN_FROM_NUMERIC_PROBABILITY",
        "promotion":"FORBIDDEN",
        "signal_emission":"DISABLED",
    }


def list_external_specialist_evidence(snapshot_id:str|None=None,family:str|None=None,
                                      role:str|None=None,limit:int=100,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return {"items":SPECIALIST_EVIDENCE.list(snapshot_id=snapshot_id,family=family,role=role,limit=limit),
                "decision_authority":"ADVISORY_EVIDENCE_NOT_A_VOTE",
                "promotion":"FORBIDDEN","signal_emission":"DISABLED"}
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Specialist evidence ledger integrity or query error") from exc

def evaluate_preregistered_parameter_grid(snapshot_id:str,body:ParameterGridEvaluationInput,
                                          authorization:str|None=Header(default=None)):
    """Run a fixed, immutable candidate grid; this endpoint is a research screen only."""
    authorize(authorization)
    try:
        registered=PARAMETER_GRIDS.get(body.grid_id)
    except (RuntimeError,ValueError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Parameter-grid preregistration integrity check failed") from exc
    if registered is None:
        raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
    spec=registered["specification"]
    if spec["snapshot_id"] != snapshot_id:
        raise HTTPException(status_code=409,detail="Parameter grid is frozen to a different snapshot")
    try:
        snapshot=SNAPSHOTS.get(snapshot_id)
    except (RuntimeError,ValueError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Stored snapshot integrity check failed") from exc
    if snapshot is None:
        raise HTTPException(status_code=404,detail="Market snapshot not found")
    if snapshot.get("checksum_sha256") != spec["snapshot_sha256"]:
        raise HTTPException(status_code=409,detail="Stored snapshot no longer matches the preregistered checksum")
    costs={"spread_bps":spec["cost_model"]["spread_bps"],
           "commission_bps":spec["cost_model"]["commission_bps"],
           "slippage_bps":spec["cost_model"]["slippage_bps"],
           "swap_bps":spec["cost_model"]["swap_bps"]}
    candidates=tuple((item["fast"],item["slow"]) for item in spec["candidate_grid"])
    try:
        result=evaluate_walk_forward(
            snapshot,spec["family"],cost_bps=sum(costs.values()),
            min_oos_trades=spec["min_oos_trades"],folds=spec["folds"],
            cost_components=costs,parameter_candidates=candidates,
            include_return_samples=False)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    result.update({
        "parameter_grid_preregistration_id":registered["grid_id"],
        "parameter_grid_sha256":registered["grid_sha256"],
        "scientific_preregistration_id":spec["scientific_preregistration_id"],
        "scientific_preregistration_sha256":spec["scientific_preregistration_sha256"],
        "snapshot_sha256":spec["snapshot_sha256"],
        "candidate_grid_frozen":True,
        "candidate_generation":"EXPLICIT_PREREGISTERED_GRID",
        "confirmatory_status":"BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE_AND_MULTIPLICITY_BINDING",
        "promotion":"FORBIDDEN",
        "signal_emission":"DISABLED",
    })
    persisted=EXPERIMENTS.save(result)
    return {"mode":"preregistered_parameter_grid_research_screen",
            "confirmatory_status":"BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE_AND_MULTIPLICITY_BINDING",
            "promotion":"FORBIDDEN","signal_emission":"DISABLED","result":persisted}


def create_parameter_candidate_evidence(grid_id:str,body:ParameterCandidateEvidenceInput,
                                        authorization:str|None=Header(default=None)):
    """Generate immutable OOS evidence for exactly one frozen candidate."""
    authorize(authorization)
    try:
        registered=PARAMETER_GRIDS.get(grid_id)
        if registered is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        spec=registered["specification"]
        candidate=next((item for item in spec["candidate_grid"]
                        if item["hypothesis_id"]==body.hypothesis_id),None)
        if candidate is None:
            raise HTTPException(status_code=404,detail="Hypothesis is not part of this frozen parameter grid")
        existing=PARAMETER_CANDIDATE_EVIDENCE.get_for_hypothesis(grid_id,body.hypothesis_id)
        if existing is not None:
            return existing
        snapshot=SNAPSHOTS.get(spec["snapshot_id"])
        if snapshot is None or snapshot.get("checksum_sha256")!=spec["snapshot_sha256"]:
            raise HTTPException(status_code=409,detail="Frozen market snapshot is missing or its checksum changed")
        costs={"spread_bps":spec["cost_model"]["spread_bps"],
               "commission_bps":spec["cost_model"]["commission_bps"],
               "slippage_bps":spec["cost_model"]["slippage_bps"],
               "swap_bps":spec["cost_model"]["swap_bps"]}
        result=evaluate_walk_forward(
            snapshot,spec["family"],cost_bps=sum(costs.values()),
            min_oos_trades=spec["min_oos_trades"],folds=spec["folds"],
            cost_components=costs,
            parameter_candidates=((candidate["fast"],candidate["slow"]),),
            include_return_samples=True)
        evidence_items=result.get("candidate_oos_evidence",[])
        if (len(evidence_items)!=1 or evidence_items[0].get("fast")!=candidate["fast"] or
            evidence_items[0].get("slow")!=candidate["slow"]):
            raise HTTPException(status_code=500,detail="Candidate evaluator did not return the exact frozen candidate evidence series")
        folds=[{
            "fold":item["fold"],
            "train_end_index_exclusive":item["train_end_index_exclusive"],
            "latest_possible_train_signal_origin":item["latest_possible_train_signal_origin"],
            "latest_train_label_end_index":item["latest_train_label_end_index"],
            "first_oos_signal_origin":item["first_oos_signal_origin"],
            "first_oos_entry_index":item["first_oos_entry_index"],
            "test_end_index_exclusive":item["test_end_index_exclusive"],
            "purge_gap_observations":item["purge_gap_observations"],
        } for item in result.get("temporal_fold_boundaries",[])]
        if len(folds)<2:
            raise HTTPException(status_code=422,detail="Insufficient chronological OOS folds for candidate evidence")
        record={
            "grid_id":registered["grid_id"],
            "grid_sha256":registered["grid_sha256"],
            "scientific_preregistration_id":spec["scientific_preregistration_id"],
            "scientific_preregistration_sha256":spec["scientific_preregistration_sha256"],
            "snapshot_id":snapshot["snapshot_id"],
            "snapshot_sha256":spec["snapshot_sha256"],
            "hypothesis_id":body.hypothesis_id,
            "candidate":{"fast":candidate["fast"],"slow":candidate["slow"]},
            "family":spec["family"],
            "source":snapshot["source"],
            "source_license_ref":snapshot["source_license_ref"],
            "provider_dataset_id":snapshot["provider_dataset_id"],
            "costs_bps":{
                "spread":costs["spread_bps"],"commission":costs["commission_bps"],
                "slippage":costs["slippage_bps"],"swap":costs["swap_bps"]},
            "hold_bars":spec["hold_bars"],
            "folds":folds,
            "observations":evidence_items[0]["observations"],
            "evaluation_status":result["status"],
        }
        persisted=PARAMETER_CANDIDATE_EVIDENCE.append(record)
        return {**persisted,"evaluation_summary":{
            "oos_trades":result["oos_trades"],
            "net_return":result["net_return"],
            "baseline_net_return":result["baseline_net_return"],
            "evidence":result["evidence"],
            "gate_reasons":result["gate_reasons"],
            "candidate_bootstrap":result.get("block_bootstrap",{}).get("candidate_results",{}),
        }}
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def list_parameter_candidate_evidence(grid_id:str,
                                      authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        if PARAMETER_GRIDS.get(grid_id) is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        return {"items":PARAMETER_CANDIDATE_EVIDENCE.list_for_grid(grid_id)}
    except HTTPException:
        raise
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Candidate evidence ledger integrity error") from exc


def create_multiplicity_family(body:MultiplicityFamilyInput,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        return MULTIPLICITY_FAMILIES.append(body.specification)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def assess_registered_multiplicity_family(body:RegisteredMultiplicityAssessmentInput,
                                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        registered=MULTIPLICITY_FAMILIES.get(body.family_id)
    except (ValueError,RuntimeError,TypeError) as exc:
        raise HTTPException(status_code=500,detail="Multiplicity preregistration integrity check failed") from exc
    if registered is None:
        raise HTTPException(status_code=404,detail="Multiplicity family preregistration not found")
    spec=registered["specification"]
    try:
        derived_candidates=[]
        for candidate in body.candidates:
            if not isinstance(candidate,dict) or set(candidate)!={"hypothesis_id","evidence_sha256","scientific_assessment_id"}:
                raise HTTPException(status_code=422,detail="each multiplicity candidate must contain only hypothesis_id, evidence_sha256 and scientific_assessment_id; p-values are derived server-side")
            candidate_assessment_id=candidate.get("scientific_assessment_id")
            try:
                candidate_assessment=SCIENTIFIC_ASSESSMENTS.get(candidate_assessment_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Candidate scientific assessment integrity check failed") from exc
            if candidate_assessment is None:
                raise HTTPException(status_code=422,detail="each multiplicity candidate must reference a stored scientific assessment")
            if (not candidate_assessment.get("registered_preregistration_id") or
                candidate_assessment.get("primary_hypothesis_id") != candidate.get("hypothesis_id") or
                candidate_assessment.get("multiplicity_family_preregistration_id") != registered["family_id"] or
                candidate_assessment.get("multiplicity_family_preregistration_sha256") != registered["spec_sha256"]):
                raise HTTPException(status_code=422,detail="multiplicity candidates must originate from registered scientific preregistration assessments")
            candidate_gates=candidate_assessment.get("gates",{})
            candidate_details=candidate_assessment.get("details",{})
            raw_p=candidate_details.get("raw_p_value_one_sided")
            if (candidate_assessment.get("artifact_sha256") != candidate.get("evidence_sha256") or
                not all(candidate_gates.get(name) is True for name in
                        ("mathematical_validity","data_sufficiency","temporal_oos","net_economic_validity")) or
                not isinstance(raw_p,(int,float)) or isinstance(raw_p,bool) or
                not math.isfinite(raw_p) or not 0 <= float(raw_p) <= 1):
                raise HTTPException(status_code=422,detail="multiplicity candidates must match stored, independently screened scientific evidence with a server-computed p-value")
            derived_candidates.append({
                "hypothesis_id":candidate["hypothesis_id"],
                "evidence_sha256":candidate["evidence_sha256"],
                "scientific_assessment_id":candidate_assessment_id,
                "p_value":float(raw_p),
            })
        result=evaluate_preregistered_family(
            derived_candidates, method=spec["correction_method"], alpha=spec["alpha"],
            expected_family_ids=spec["hypothesis_ids"])
        result["family_preregistration_id"]=registered["family_id"]
        result["family_preregistration_sha256"]=registered["spec_sha256"]
        result["assessment_scope"]="RESEARCH_MULTIPLICITY_SCREEN_ONLY"
        persisted=MULTIPLICITY_ASSESSMENTS.append(
            registered["family_id"],registered["spec_sha256"],body.candidates,result)
        return persisted
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def assess_complete_parameter_grid_family(grid_id:str,
                                         authorization:str|None=Header(default=None)):
    """Assess the complete frozen hypothesis family using stored scientific assessments only."""
    authorize(authorization)
    try:
        grid=PARAMETER_GRIDS.get(grid_id)
        if grid is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        spec=grid["specification"]
        scientific=SCIENTIFIC_PREREGISTRATIONS.get(spec["scientific_preregistration_id"])
        if scientific is None or scientific["preregistration_sha256"]!=spec["scientific_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration is missing or its identity changed")
        multiple=scientific["specification"]["multiple_testing"]
        family=MULTIPLICITY_FAMILIES.get(multiple["family_preregistration_id"])
        if family is None or family["spec_sha256"]!=multiple["family_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Frozen multiplicity family is missing or its identity changed")
        grid_hypotheses=[item["hypothesis_id"] for item in spec["candidate_grid"]]
        expected_hypotheses=family["specification"]["hypothesis_ids"]
        if len(grid_hypotheses)!=len(set(grid_hypotheses)) or set(grid_hypotheses)!=set(expected_hypotheses):
            raise HTTPException(status_code=422,detail="Parameter grid does not match the complete frozen multiplicity family")
        stored_assessments=SCIENTIFIC_ASSESSMENTS.list(500)
        derived_candidates=[]
        for hypothesis_id in expected_hypotheses:
            evidence=PARAMETER_CANDIDATE_EVIDENCE.get_for_hypothesis(grid_id,hypothesis_id)
            if evidence is None:
                raise HTTPException(status_code=422,detail="Every frozen hypothesis must have stored candidate OOS evidence before family assessment")
            matches=[item for item in stored_assessments
                     if item.get("parameter_candidate_evidence_id")==evidence["evidence_id"]
                     and item.get("primary_hypothesis_id")==hypothesis_id]
            if not matches:
                raise HTTPException(status_code=422,detail="Every frozen hypothesis must have a stored scientific assessment before family assessment")
            assessment=matches[0]
            if any(item.get("artifact_sha256")!=assessment.get("artifact_sha256") or
                   item.get("details",{}).get("raw_p_value_one_sided")!=assessment.get("details",{}).get("raw_p_value_one_sided") or
                   item.get("gates")!=assessment.get("gates")
                   for item in matches[1:]):
                raise HTTPException(status_code=409,detail="Repeated candidate assessments disagree on immutable evidence")
            gates=assessment.get("gates",{})
            if (assessment.get("registered_preregistration_id")!=scientific["preregistration_id"] or
                assessment.get("multiplicity_family_preregistration_id")!=family["family_id"] or
                assessment.get("multiplicity_family_preregistration_sha256")!=family["spec_sha256"] or
                assessment.get("parameter_candidate_evidence_sha256")!=evidence["evidence_sha256"]):
                raise HTTPException(status_code=422,detail="Candidate scientific assessment provenance does not match the registered family or evidence digest")
            if not all(gates.get(name) is True for name in
                       ("mathematical_validity","data_sufficiency","temporal_oos","net_economic_validity")):
                raise HTTPException(status_code=422,detail="Every candidate must pass mathematical, data, temporal and net-economic screens before family adjustment")
            raw_p=assessment.get("details",{}).get("raw_p_value_one_sided")
            if isinstance(raw_p,bool) or not isinstance(raw_p,(int,float)) or not math.isfinite(raw_p) or not 0<=raw_p<=1:
                raise HTTPException(status_code=422,detail="Stored candidate scientific assessment has no valid server-computed raw p-value")
            derived_candidates.append({
                "hypothesis_id":hypothesis_id,"evidence_sha256":assessment["artifact_sha256"],
                "scientific_assessment_id":assessment["assessment_id"],"p_value":float(raw_p),
            })
        result=evaluate_preregistered_family(derived_candidates,method=family["specification"]["correction_method"],
                                            alpha=family["specification"]["alpha"],
                                            expected_family_ids=expected_hypotheses)
        result["family_preregistration_id"]=family["family_id"]
        result["family_preregistration_sha256"]=family["spec_sha256"]
        result["assessment_scope"]="RESEARCH_MULTIPLICITY_SCREEN_ONLY"
        persisted=MULTIPLICITY_ASSESSMENTS.append(family["family_id"],family["spec_sha256"],
                                                  derived_candidates,result)
        return persisted
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def list_multiplicity_assessments(
    limit:int=Query(default=100,ge=1,le=500),
    family_id:str|None=Query(default=None),
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    try:
        return {"items":MULTIPLICITY_ASSESSMENTS.list(limit,family_id)}
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Multiplicity assessment ledger error") from exc


def assess_stored_parameter_candidate_evidence(grid_id:str,hypothesis_id:str,
                                                body:CandidateEvidenceAssessmentInput|None=None,
                                                authorization:str|None=Header(default=None)):
    """Assess server-stored candidate OOS observations against the frozen science contract."""
    authorize(authorization)
    try:
        grid=PARAMETER_GRIDS.get(grid_id)
        if grid is None:
            raise HTTPException(status_code=404,detail="Parameter-grid preregistration not found")
        spec=grid["specification"]
        candidate=next((item for item in spec["candidate_grid"] if item["hypothesis_id"]==hypothesis_id),None)
        if candidate is None:
            raise HTTPException(status_code=404,detail="Hypothesis is not part of this frozen parameter grid")
        evidence=PARAMETER_CANDIDATE_EVIDENCE.get_for_hypothesis(grid_id,hypothesis_id)
        if evidence is None:
            raise HTTPException(status_code=404,detail="Stored candidate OOS evidence not found")
        record=evidence["record"]
        if (record["grid_sha256"]!=grid["grid_sha256"] or
            record["scientific_preregistration_id"]!=spec["scientific_preregistration_id"] or
            record["scientific_preregistration_sha256"]!=spec["scientific_preregistration_sha256"] or
            record["snapshot_id"]!=spec["snapshot_id"] or record["snapshot_sha256"]!=spec["snapshot_sha256"] or
            record["candidate"]!={"fast":candidate["fast"],"slow":candidate["slow"]}):
            raise HTTPException(status_code=409,detail="Candidate evidence does not match the immutable grid identity")
        scientific=SCIENTIFIC_PREREGISTRATIONS.get(spec["scientific_preregistration_id"])
        if scientific is None or scientific["preregistration_sha256"]!=spec["scientific_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Scientific preregistration is missing or its identity changed")
        scientific_spec=scientific["specification"]
        invention_id=scientific_spec.get("invention_id")
        invention=None
        if invention_id is not None:
            try:
                invention=INVENTIONS.get(invention_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Linked invention integrity check failed") from exc
            if invention is None or invention["family"] != scientific_spec["family"]:
                raise HTTPException(status_code=409,detail="Linked invention is missing or its family no longer matches preregistration")
        family=MULTIPLICITY_FAMILIES.get(scientific_spec["multiple_testing"]["family_preregistration_id"])
        if family is None or family["spec_sha256"]!=scientific_spec["multiple_testing"]["family_preregistration_sha256"]:
            raise HTTPException(status_code=409,detail="Frozen multiplicity family is missing or its identity changed")
        if hypothesis_id not in family["specification"]["hypothesis_ids"]:
            raise HTTPException(status_code=422,detail="Candidate hypothesis is not a member of the frozen multiplicity family")
        snapshot=SNAPSHOTS.get(spec["snapshot_id"])
        if snapshot is None or snapshot.get("checksum_sha256")!=spec["snapshot_sha256"]:
            raise HTTPException(status_code=409,detail="Source market snapshot is missing or its checksum changed")
        if (snapshot.get("source")!=record["source"] or snapshot.get("source_license_ref")!=record["source_license_ref"] or
            snapshot.get("provider_dataset_id")!=record["provider_dataset_id"]):
            raise HTTPException(status_code=409,detail="Candidate evidence provenance no longer matches the stored snapshot")
        sandbox_assessment_id=scientific_spec.get("invention_assessment_id")
        sandbox_assessment=None
        if sandbox_assessment_id is not None:
            try:
                sandbox_assessment=INVENTION_ASSESSMENTS.get(sandbox_assessment_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Linked sandbox assessment integrity check failed") from exc
            if (sandbox_assessment is None
                    or sandbox_assessment["invention_id"] != invention_id
                    or sandbox_assessment["evidence_sha256"] != scientific_spec.get("invention_evidence_sha256")
                    or sandbox_assessment["evidence_integrity_status"] != "VERIFIED"):
                raise HTTPException(status_code=409,detail="Linked sandbox assessment is missing or unverifiable")
            sandbox_evidence=sandbox_assessment["evidence"]
            if (sandbox_evidence.get("snapshot_id") != snapshot["snapshot_id"]
                    or sandbox_evidence.get("snapshot_checksum_sha256") != snapshot["checksum_sha256"]
                    or sandbox_evidence.get("program_sha256") != sandbox_assessment["assessment"].get("program_sha256")):
                raise HTTPException(status_code=409,detail="Linked sandbox run does not match the candidate OOS snapshot or program digest")
        artifact=build_registered_candidate_artifact(
            evidence["evidence_id"],evidence["evidence_sha256"],
            record,grid,snapshot,scientific,
        )
        prereg={
            "method_id":scientific_spec["method_id"],"method_sha256":scientific_spec["method_sha256"],
            "family":scientific_spec["family"],
            "minimum_effective_observations":scientific_spec["minimum_observations"],
            "minimum_independent_date_clusters":scientific_spec["minimum_independent_clusters"],
            "alpha":scientific_spec["alpha"],
            "minimum_net_expectancy_bps":scientific_spec.get("minimum_net_expectancy_bps",0.0),
            "planned_holding_period_bars":scientific_spec.get("planned_holding_period_bars",1),
            "planned_looks":scientific_spec["planned_looks"],
            "bootstrap_replicates":scientific_spec["bootstrap_replicates"],
            "bootstrap_block_length":scientific_spec["bootstrap_block_length"],
            "bootstrap_seed":scientific_spec["bootstrap_seed"],
            "preregistration_id":scientific["preregistration_id"],
            "preregistration_sha256":scientific["preregistration_sha256"],
            "multiple_testing":scientific_spec["multiple_testing"],
            "multiplicity_assessment":None,"cost_model":scientific_spec["cost_model"],
            "data_plan":scientific_spec["data_plan"],"temporal_split":scientific_spec["temporal_split"],
        }
        if body is not None and body.multiplicity_assessment_id is not None:
            if hypothesis_id != scientific_spec["multiple_testing"]["primary_hypothesis_id"]:
                raise HTTPException(status_code=422,detail="A complete-family multiplicity assessment can only be linked to the preregistered primary hypothesis")
            try:
                linked_multiplicity=MULTIPLICITY_ASSESSMENTS.get(body.multiplicity_assessment_id)
            except (ValueError,RuntimeError,TypeError) as exc:
                raise HTTPException(status_code=500,detail="Multiplicity assessment integrity check failed") from exc
            if linked_multiplicity is None:
                raise HTTPException(status_code=404,detail="Linked multiplicity assessment not found")
            linked_result=linked_multiplicity["result"]
            expected_ids=family["specification"]["hypothesis_ids"]
            if (linked_multiplicity["family_id"]!=family["family_id"] or
                linked_multiplicity["family_spec_sha256"]!=family["spec_sha256"] or
                linked_result.get("family_complete") is not True or
                linked_result.get("correction_method")!=scientific_spec["multiple_testing"]["method"].lower() or
                linked_result.get("family_alpha")!=scientific_spec["alpha"] or
                linked_result.get("hypotheses")!=sorted(expected_ids) or
                linked_result.get("registered_family_size")!=len(expected_ids)):
                raise HTTPException(status_code=422,detail="Linked multiplicity assessment does not match the complete frozen family")
            prereg["multiplicity_assessment"]=linked_multiplicity
        approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
        result=evaluate_scientific_evidence(artifact,prereg,approved_sources)
        result["registered_preregistration_id"]=scientific["preregistration_id"]
        result["primary_hypothesis_id"]=hypothesis_id
        result["multiplicity_family_preregistration_id"]=family["family_id"]
        result["multiplicity_family_preregistration_sha256"]=family["spec_sha256"]
        result["parameter_grid_id"]=grid_id
        result["parameter_candidate_evidence_id"]=evidence["evidence_id"]
        result["parameter_candidate_evidence_sha256"]=evidence["evidence_sha256"]
        result["parameter_grid_sha256"]=grid["grid_sha256"]
        result["source_snapshot_id"]=snapshot["snapshot_id"]
        result["source_snapshot_sha256"]=snapshot["checksum_sha256"]
        result["invention_id"]=invention_id
        result["invention_assessment_id"]=sandbox_assessment_id
        result["invention_evidence_sha256"]=(
            sandbox_assessment["evidence_sha256"] if sandbox_assessment is not None else None
        )
        result["invention_linkage_status"]=(
            "SANDBOX_RUN_LINKED_PENDING_REVIEW" if sandbox_assessment is not None
            else ("REGISTERED_REFERENCE_PENDING_CHAIN_REVIEW" if invention is not None
                  else "UNLINKED_LEGACY")
        )
        result["method_binding_status"]=(
            "DECLARED_PENDING_INDEPENDENT_REVIEW"
            if scientific_spec.get("invention_method_binding") is not None else "MISSING"
        )
        math_audit=MATH_VERIFICATIONS.append(result["artifact_sha256"],
            result["details"]["mathematical_verification_receipt"])
        result["details"]["mathematical_verification_audit"]={
            "receipt_id":math_audit["receipt_id"],"receipt_sha256":math_audit["receipt_sha256"],"immutable":True,
        }
        persisted=SCIENTIFIC_ASSESSMENTS.append(result)
        return {**persisted,"evaluation_scope":"CANDIDATE_SCIENTIFIC_RESEARCH_SCREEN_ONLY",
                "candidate_evidence_id":evidence["evidence_id"],"promotion":"FORBIDDEN","signal_emission":"DISABLED"}
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))


def assess_registered_scientific_evidence(body:RegisteredScientificEvidenceInput,
                                          authorization:str|None=Header(default=None)):
    authorize(authorization)
    registered=SCIENTIFIC_PREREGISTRATIONS.get(body.preregistration_id)
    if registered is None:
        raise HTTPException(status_code=404,detail="Scientific preregistration not found")
    spec=registered["specification"]
    multiple=spec["multiple_testing"]
    family=MULTIPLICITY_FAMILIES.get(multiple["family_preregistration_id"])
    if family is None or family["spec_sha256"] != multiple["family_preregistration_sha256"]:
        raise HTTPException(status_code=409,detail="frozen multiplicity family is missing or its identity changed")
    if (family["specification"]["correction_method"] != multiple["method"].lower() or
        family["specification"]["alpha"] != spec["alpha"] or
        multiple["primary_hypothesis_id"] not in family["specification"]["hypothesis_ids"]):
        raise HTTPException(status_code=409,detail="frozen multiplicity family does not match scientific preregistration")
    multiplicity_assessment=None
    if body.multiplicity_assessment_id is not None:
        try:
            multiplicity_assessment=MULTIPLICITY_ASSESSMENTS.get(body.multiplicity_assessment_id)
        except (ValueError,RuntimeError,TypeError) as exc:
            raise HTTPException(status_code=500,detail="Multiplicity assessment integrity check failed") from exc
        if multiplicity_assessment is None:
            raise HTTPException(status_code=404,detail="Linked multiplicity assessment not found")
        multiplicity_result=multiplicity_assessment["result"]
        expected_ids=family["specification"]["hypothesis_ids"]
        if (multiplicity_assessment["family_id"] != family["family_id"] or
            multiplicity_assessment["family_spec_sha256"] != family["spec_sha256"] or
            multiplicity_result.get("family_complete") is not True or
            multiplicity_result.get("correction_method") != multiple["method"].lower() or
            multiplicity_result.get("family_alpha") != spec["alpha"] or
            multiplicity_result.get("hypotheses") != sorted(expected_ids) or
            multiplicity_result.get("registered_family_size") != len(expected_ids)):
            raise HTTPException(status_code=422,detail="linked multiplicity assessment does not match the frozen complete family")
    if body.artifact.get("method_id") != spec["method_id"] or body.artifact.get("method_sha256") != spec["method_sha256"]:
        raise HTTPException(status_code=422,detail="artifact method identity does not match frozen preregistration")
    frozen_costs = spec["cost_model"]
    expected_costs = {"spread": frozen_costs["spread_bps"], "commission": frozen_costs["commission_bps"], "slippage": frozen_costs["slippage_bps"], "swap": frozen_costs["swap_bps"]}
    if body.artifact.get("costs_bps") != expected_costs:
        raise HTTPException(status_code=422,detail="artifact transaction costs do not match frozen preregistration")
    frozen_data = spec["data_plan"]
    if body.artifact.get("source") != frozen_data["provider"] or body.artifact.get("source_license_ref") != frozen_data["license_reference"] or body.artifact.get("provider_dataset_id") != frozen_data["dataset_version"]:
        raise HTTPException(status_code=422,detail="artifact provider, licence or dataset identity does not match frozen preregistration")
    frozen_temporal = spec["temporal_split"]
    artifact_temporal = body.artifact.get("temporal_protocol")
    if not isinstance(artifact_temporal, dict) or any(artifact_temporal.get(key) != frozen_temporal[key] for key in ("training_window", "purge_gap", "oos_window", "holdout_policy")):
        raise HTTPException(status_code=422,detail="artifact temporal protocol does not match frozen preregistration")
    prereg={
        "method_id":spec["method_id"],
        "method_sha256":spec["method_sha256"],
        "family":spec["family"],
        "minimum_effective_observations":spec["minimum_observations"],
        "minimum_independent_date_clusters":spec["minimum_independent_clusters"],
        "alpha":spec["alpha"],
        "minimum_net_expectancy_bps":spec.get("minimum_net_expectancy_bps",0.0),
        "planned_holding_period_bars":spec.get("planned_holding_period_bars",1),
        "planned_looks":spec["planned_looks"],
        "bootstrap_replicates":spec["bootstrap_replicates"],
        "bootstrap_block_length":spec["bootstrap_block_length"],
        "bootstrap_seed":spec["bootstrap_seed"],
        "preregistration_id":registered["preregistration_id"],
        "preregistration_sha256":registered["preregistration_sha256"],
        "multiple_testing":spec["multiple_testing"],
        "multiplicity_assessment":multiplicity_assessment,
        "cost_model":spec["cost_model"],
        "data_plan":spec["data_plan"],
        "temporal_split":spec["temporal_split"],
    }
    approved_sources={item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
    try:
        prereg["multiplicity_assessment"]=multiplicity_assessment
        result=evaluate_scientific_evidence(body.artifact,prereg,approved_sources)
        result["registered_preregistration_id"]=body.preregistration_id
        result["primary_hypothesis_id"]=multiple["primary_hypothesis_id"]
        result["multiplicity_family_preregistration_id"]=multiple["family_preregistration_id"]
        result["multiplicity_family_preregistration_sha256"]=multiple["family_preregistration_sha256"]
        math_audit=MATH_VERIFICATIONS.append(
            result["artifact_sha256"],
            result["details"]["mathematical_verification_receipt"],
        )
        result["details"]["mathematical_verification_audit"]={
            "receipt_id":math_audit["receipt_id"],
            "receipt_sha256":math_audit["receipt_sha256"],
            "immutable":True,
        }
        persisted=SCIENTIFIC_ASSESSMENTS.append(result)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    return {**persisted,"preregistration_id":registered["preregistration_id"],
            "preregistration_sha256":registered["preregistration_sha256"],
            "evaluation_scope":"RESEARCH_SCREEN_ONLY","production_promotion":"FORBIDDEN",
            "signal_emission":"DISABLED","artifact_authenticity":"NOT_INDEPENDENTLY_VERIFIED"}


def assess_registered_candidate_evidence(
    body:RegisteredCandidateEvidenceAssessmentInput,
    authorization:str|None=Header(default=None),
):
    """Resolve an immutable OOS evidence ID and assess its registered chain."""
    authorize(authorization)
    try:
        evidence=PARAMETER_CANDIDATE_EVIDENCE.get(body.evidence_id)
        if evidence is None:
            raise HTTPException(status_code=404,detail="Registered candidate OOS evidence not found")
        record=evidence["record"]
        result=assess_stored_parameter_candidate_evidence(
            record["grid_id"],record["hypothesis_id"],
            CandidateEvidenceAssessmentInput(
                multiplicity_assessment_id=body.multiplicity_assessment_id,
            ),
            authorization,
        )
        if (result.get("parameter_candidate_evidence_id") != evidence["evidence_id"]
                or result.get("parameter_candidate_evidence_sha256") != evidence["evidence_sha256"]):
            raise HTTPException(status_code=409,detail="Resolved candidate evidence changed during assessment")
        result["evidence_chain"]={
            "candidate_evidence_id":evidence["evidence_id"],
            "candidate_evidence_sha256":evidence["evidence_sha256"],
            "parameter_grid_id":result.get("parameter_grid_id"),
            "parameter_grid_sha256":result.get("parameter_grid_sha256"),
            "snapshot_id":result.get("source_snapshot_id"),
            "source_snapshot_sha256":result.get("source_snapshot_sha256"),
            "server_resolved":True,
        }
        return result
    except HTTPException:
        raise
    except (ValueError,TypeError,RuntimeError,KeyError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


def assess_scientific_evidence(body:ScientificEvidenceInput,
                               authorization:str|None=Header(default=None)):
    """Run evidence-derived gates against server-configured approved data sources."""
    authorize(authorization)
    approved_sources={
        item.strip() for item in os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",")
        if item.strip()
    }
    try:
        # Never accept a caller-supplied multiplicity receipt on this unregistered route.
        direct_preregistration={**body.preregistration,"multiplicity_assessment":None}
        result=evaluate_scientific_evidence(body.artifact,direct_preregistration,approved_sources)
        math_audit=MATH_VERIFICATIONS.append(
            result["artifact_sha256"],
            result["details"]["mathematical_verification_receipt"],
        )
        result["details"]["mathematical_verification_audit"]={
            "receipt_id":math_audit["receipt_id"],
            "receipt_sha256":math_audit["receipt_sha256"],
            "immutable":True,
        }
        persisted=SCIENTIFIC_ASSESSMENTS.append(result)
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc))
    return {**persisted,"evaluation_scope":"RESEARCH_SCREEN_ONLY",
            "production_promotion":"FORBIDDEN","signal_emission":"DISABLED",
            "artifact_authenticity":"NOT_INDEPENDENTLY_VERIFIED"}

def get_mathematical_verifier_manifest(authorization:str|None=Header(default=None)):
    authorize(authorization)
    return verifier_manifest()


def _resolve_independent_review_subject(subject_type:str,subject_id:str):
    if subject_type == "SANDBOX_OOS_RUN":
        record=SANDBOX_RUNS.get(subject_id)
        if record is None:
            return None
        return _verify_sandbox_run_references(record)
    if subject_type == "MATHEMATICAL_RECEIPT":
        return MATH_VERIFICATIONS.get(subject_id)
    if subject_type == "PROVENANCE_ATTESTATION":
        record=PROVENANCE_ATTESTATIONS.get(subject_id,PROVENANCE_TRUSTED_KEYS)
        if record is None:
            return None
        snapshot=SNAPSHOTS.get(record["snapshot_id"])
        if (snapshot is None
                or snapshot.get("checksum_sha256") != record["snapshot_checksum_sha256"]):
            raise RuntimeError("review subject provenance attestation snapshot reference is invalid")
        return record
    raise ValueError("unsupported independent review subject type")


def _with_provenance_content_status(record:dict):
    enriched=dict(record)
    verification=EVIDENCE_CONTENT_VERIFICATIONS.get_for_attestation(
        "PROVENANCE_ATTESTATION",record["attestation_id"],"SOURCE_LICENSE_DOCUMENT")
    enriched["evidence_content_status"]=(
        verification["status"] if verification else "NOT_FETCHED_OR_VERIFIED"
    )
    enriched["evidence_content_verification_id"]=(
        verification["verification_id"] if verification else None
    )
    enriched["evidence_content_verification"]=verification
    return enriched


def _with_review_content_status(record:dict):
    enriched=dict(record)
    credential=EVIDENCE_CONTENT_VERIFICATIONS.get_for_attestation(
        "INDEPENDENT_REVIEW",record["review_id"],"REVIEWER_CREDENTIAL")
    evidence=EVIDENCE_CONTENT_VERIFICATIONS.get_for_attestation(
        "INDEPENDENT_REVIEW",record["review_id"],"REVIEW_EVIDENCE")
    enriched["credential_content_status"]=(
        credential["status"] if credential else "NOT_FETCHED_OR_VERIFIED"
    )
    enriched["review_evidence_content_status"]=(
        evidence["status"] if evidence else "NOT_FETCHED_OR_VERIFIED"
    )
    enriched["credential_content_verification_id"]=(
        credential["verification_id"] if credential else None
    )
    enriched["review_evidence_content_verification_id"]=(
        evidence["verification_id"] if evidence else None
    )
    enriched["credential_content_verification"]=credential
    enriched["review_evidence_content_verification"]=evidence
    return enriched


def _rebuild_registered_candidate_artifact_sha256(
    candidate_evidence:dict,
    parameter_grid:dict,
    snapshot:dict,
    preregistration:dict,
) -> str:
    """Rebuild the exact server artifact from immutable registries and fingerprint it."""
    artifact=build_registered_candidate_artifact(
        candidate_evidence["evidence_id"],
        candidate_evidence["evidence_sha256"],
        candidate_evidence["record"],
        parameter_grid,
        snapshot,
        preregistration,
    )
    canonical=json.dumps(
        artifact,sort_keys=True,separators=(",",":"),
        ensure_ascii=False,allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_final_chain_references(references:dict):
    references=dict(references)
    invention=INVENTIONS.get(references["invention_id"])
    preregistration=SCIENTIFIC_PREREGISTRATIONS.get(references["preregistration_id"])
    snapshot=SNAPSHOTS.get(references["snapshot_id"])
    sandbox_run=SANDBOX_RUNS.get(references["sandbox_run_id"])
    scientific_assessment=(
        SCIENTIFIC_ASSESSMENTS.get(references["scientific_assessment_id"])
        if references.get("scientific_assessment_id") else None
    )
    if preregistration is not None:
        prereg_multiple=preregistration.get("specification",{}).get("multiple_testing",{})
        references["multiplicity_family_id"]=(
            references.get("multiplicity_family_id")
            or prereg_multiple.get("family_preregistration_id")
        )
    if scientific_assessment is not None:
        references["parameter_grid_id"]=(
            references.get("parameter_grid_id") or scientific_assessment.get("parameter_grid_id")
        )
        references["candidate_evidence_id"]=(
            references.get("candidate_evidence_id") or scientific_assessment.get("parameter_candidate_evidence_id")
        )
        references["multiplicity_family_id"]=(
            references.get("multiplicity_family_id")
            or scientific_assessment.get("multiplicity_family_preregistration_id")
        )
        assessment_details=scientific_assessment.get("details",{})
        multiplicity_detail=assessment_details.get("multiplicity_assessment",{})
        math_detail=assessment_details.get("mathematical_verification_audit",{})
        references["multiplicity_assessment_id"]=(
            references.get("multiplicity_assessment_id")
            or multiplicity_detail.get("assessment_id")
        )
        references["mathematical_receipt_id"]=(
            references.get("mathematical_receipt_id")
            or math_detail.get("receipt_id")
        )
    if sandbox_run is not None:
        sandbox_evidence=sandbox_run.get("payload",{}).get("evidence",{})
        references["provenance_attestation_id"]=(
            references.get("provenance_attestation_id")
            or sandbox_evidence.get("provenance_attestation_id")
        )
    parameter_grid=(
        PARAMETER_GRIDS.get(references["parameter_grid_id"])
        if references.get("parameter_grid_id") else None
    )
    candidate_evidence=(
        PARAMETER_CANDIDATE_EVIDENCE.get(references["candidate_evidence_id"])
        if references.get("candidate_evidence_id") else None
    )
    invention_assessment_id=(
        preregistration.get("specification",{}).get("invention_assessment_id")
        if preregistration else None
    )
    invention_assessment=(
        INVENTION_ASSESSMENTS.get(invention_assessment_id)
        if invention_assessment_id else None
    )
    if sandbox_run is not None:
        _verify_sandbox_run_references(sandbox_run)
    multiplicity_family=(
        MULTIPLICITY_FAMILIES.get(references["multiplicity_family_id"])
        if references.get("multiplicity_family_id") else None
    )
    multiplicity_assessment=(
        MULTIPLICITY_ASSESSMENTS.get(references["multiplicity_assessment_id"])
        if references.get("multiplicity_assessment_id") else None
    )
    mathematical_receipt=(
        MATH_VERIFICATIONS.get(references["mathematical_receipt_id"])
        if references.get("mathematical_receipt_id") else None
    )
    provenance_attestation=(
        PROVENANCE_ATTESTATIONS.get(
            references["provenance_attestation_id"],PROVENANCE_TRUSTED_KEYS)
        if references.get("provenance_attestation_id") else None
    )
    if provenance_attestation is not None:
        provenance_attestation=_with_provenance_content_status(provenance_attestation)
    independent_review=(
        INDEPENDENT_REVIEWS.get(references["independent_review_id"],REVIEW_TRUSTED_KEYS)
        if references.get("independent_review_id") else None
    )
    if independent_review is not None:
        independent_review=_with_review_content_status(independent_review)

    candidate_artifact_sha256=None
    candidate_artifact_error=None
    if (scientific_assessment is not None and parameter_grid is not None
            and candidate_evidence is not None and snapshot is not None
            and preregistration is not None):
        try:
            candidate_artifact_sha256=_rebuild_registered_candidate_artifact_sha256(
                candidate_evidence,parameter_grid,snapshot,preregistration
            )
        except (ValueError,TypeError,KeyError) as exc:
            candidate_artifact_error=str(exc)

    multiplicity_candidate_chains=[]
    if isinstance(multiplicity_assessment,dict):
        for candidate in multiplicity_assessment.get("candidates",[]):
            chain={"candidate":candidate,"scientific_assessment":None,
                   "candidate_evidence":None,"parameter_grid":None,
                   "reconstructed_artifact_sha256":None,"resolution_error":None}
            if not isinstance(candidate,dict):
                chain["resolution_error"]="multiplicity candidate entry is not an object"
                multiplicity_candidate_chains.append(chain)
                continue
            assessment_id=candidate.get("scientific_assessment_id")
            if not isinstance(assessment_id,str) or not assessment_id:
                chain["resolution_error"]="multiplicity candidate has no scientific assessment ID"
                multiplicity_candidate_chains.append(chain)
                continue
            candidate_assessment=SCIENTIFIC_ASSESSMENTS.get(assessment_id)
            chain["scientific_assessment"]=candidate_assessment
            if candidate_assessment is None:
                chain["resolution_error"]="linked scientific assessment was not found"
                multiplicity_candidate_chains.append(chain)
                continue
            evidence_id=candidate_assessment.get("parameter_candidate_evidence_id")
            grid_id=candidate_assessment.get("parameter_grid_id")
            candidate_evidence_record=(
                PARAMETER_CANDIDATE_EVIDENCE.get(evidence_id)
                if isinstance(evidence_id,str) and evidence_id else None
            )
            candidate_grid_record=(
                PARAMETER_GRIDS.get(grid_id)
                if isinstance(grid_id,str) and grid_id else None
            )
            chain["candidate_evidence"]=candidate_evidence_record
            chain["parameter_grid"]=candidate_grid_record
            if candidate_evidence_record is None or candidate_grid_record is None:
                chain["resolution_error"]="candidate parameter grid or immutable candidate evidence was not found"
            else:
                try:
                    chain["reconstructed_artifact_sha256"]=_rebuild_registered_candidate_artifact_sha256(
                        candidate_evidence_record,candidate_grid_record,snapshot,preregistration
                    )
                except (ValueError,TypeError,KeyError) as exc:
                    chain["resolution_error"]=str(exc)
            multiplicity_candidate_chains.append(chain)

    if references.get("independent_review_id") and independent_review is not None:
        review_receipt=independent_review["receipt"]
        if (review_receipt.get("subject_type") != "SANDBOX_OOS_RUN"
                or review_receipt.get("subject_id") != references["sandbox_run_id"]):
            raise ValueError("independent review does not refer to the requested sandbox OOS run")
    return evaluate_final_chain(
        references=references,
        invention=invention,
        preregistration=preregistration,
        snapshot=snapshot,
        sandbox_run=sandbox_run,
        parameter_grid=parameter_grid,
        candidate_evidence=candidate_evidence,
        invention_assessment=invention_assessment,
        multiplicity_family=multiplicity_family,
        multiplicity_assessment=multiplicity_assessment,
        scientific_assessment=scientific_assessment,
        mathematical_receipt=mathematical_receipt,
        provenance_attestation=provenance_attestation,
        independent_review=independent_review,
        candidate_artifact_sha256=candidate_artifact_sha256,
        candidate_artifact_error=candidate_artifact_error,
        multiplicity_candidate_chains=multiplicity_candidate_chains,
    )


def create_final_chain_evaluation(body:FinalChainEvaluationInput,
                                  authorization:str|None=Header(default=None)):
    authorize(authorization)
    references={
        "invention_id":body.invention_id,
        "preregistration_id":body.preregistration_id,
        "snapshot_id":body.snapshot_id,
        "sandbox_run_id":body.sandbox_run_id,
        "parameter_grid_id":body.parameter_grid_id,
        "candidate_evidence_id":body.candidate_evidence_id,
        "multiplicity_family_id":body.multiplicity_family_id,
        "multiplicity_assessment_id":body.multiplicity_assessment_id,
        "scientific_assessment_id":body.scientific_assessment_id,
        "mathematical_receipt_id":body.mathematical_receipt_id,
        "provenance_attestation_id":body.provenance_attestation_id,
        "independent_review_id":body.independent_review_id,
    }
    try:
        for field in ("invention_id","preregistration_id","snapshot_id","sandbox_run_id"):
            if field in references and references[field] is not None:
                if field == "invention_id":
                    exists=INVENTIONS.get(references[field])
                elif field == "preregistration_id":
                    exists=SCIENTIFIC_PREREGISTRATIONS.get(references[field])
                elif field == "snapshot_id":
                    exists=SNAPSHOTS.get(references[field])
                else:
                    exists=SANDBOX_RUNS.get(references[field])
                if exists is None:
                    raise HTTPException(status_code=404,detail=f"{field} reference not found")
        evaluation=_resolve_final_chain_references(references)
        resolved_references=evaluation.get("references")
        if not isinstance(resolved_references,dict):
            raise ValueError("final chain evaluator did not return canonical resolved references")
        return FINAL_CHAIN_EVALUATIONS.append(resolved_references,evaluation)
    except HTTPException:
        raise
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except (KeyError,AttributeError,IndexError) as exc:
        raise HTTPException(status_code=409,detail="Final scientific chain reference schema or integrity failure") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Final scientific chain reference or ledger integrity failure") from exc


def get_final_chain_evaluation(evaluation_id:str,
                               authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=FINAL_CHAIN_EVALUATIONS.get(evaluation_id)
        if record is None:
            raise HTTPException(status_code=404,detail="Final chain evaluation not found")
        current=_resolve_final_chain_references(record["references"])
        stored_manifest=record["evaluation"].get("timestamp_manifest",{})
        current_manifest=current.get("timestamp_manifest",{})
        manifest_verified=(
            isinstance(stored_manifest,dict)
            and isinstance(current_manifest,dict)
            and stored_manifest.get("manifest_sha256")==current_manifest.get("manifest_sha256")
        )
        if not manifest_verified:
            reason="resolved source-record timestamps or content identities changed since the immutable final-chain evaluation"
            current_gates=dict(current.get("gates",{}))
            temporal_gate=dict(current_gates.get("temporal_validity",{}))
            temporal_reasons=list(temporal_gate.get("reasons",[]))
            temporal_reasons.append(reason)
            current_gates["temporal_validity"]={
                "status":"BLOCKED","reasons":temporal_reasons,
                "evidence":temporal_gate.get("evidence",{}),
            }
            current={**current,"gates":current_gates,"overall_status":"BLOCKED",
                     "global_reasons":[*current.get("global_reasons",[]),reason]}
        return {**record,"current_reference_evaluation":current,
                "timestamp_manifest_integrity":"VERIFIED" if manifest_verified else "MISMATCH"}
    except HTTPException:
        raise
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except (KeyError,AttributeError,IndexError) as exc:
        raise HTTPException(status_code=409,detail="Final chain reference schema or integrity failure") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Final chain reference or ledger integrity failure") from exc


def create_independent_review(body:IndependentReviewInput,
                              authorization:str|None=Header(default=None)):
    authorize(authorization)
    receipt=body.receipt
    if not isinstance(receipt,dict):
        raise HTTPException(status_code=422,detail="review receipt must be an object")
    try:
        subject=_resolve_independent_review_subject(
            receipt.get("subject_type",""),receipt.get("subject_id",""))
        if subject is None:
            raise HTTPException(status_code=404,detail="Review subject not found")
        return INDEPENDENT_REVIEWS.append(receipt,REVIEW_TRUSTED_KEYS)
    except HTTPException:
        raise
    except (ValueError,TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Review subject or ledger integrity verification failed") from exc


def get_independent_review(review_id:str,
                           authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        record=INDEPENDENT_REVIEWS.get(review_id,REVIEW_TRUSTED_KEYS)
        if record is None:
            raise HTTPException(status_code=404,detail="Independent review not found")
        subject=_resolve_independent_review_subject(
            record["subject_type"],record["subject_id"])
        if subject is None:
            raise HTTPException(status_code=409,detail="Independent review subject no longer resolves")
        return _with_review_content_status(record)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Independent review integrity verification failed") from exc


def list_subject_independent_reviews(subject_type:str,subject_id:str,
                                     limit:int=Query(default=100,ge=1,le=500),
                                     authorization:str|None=Header(default=None)):
    authorize(authorization)
    try:
        subject=_resolve_independent_review_subject(subject_type,subject_id)
        if subject is None:
            raise HTTPException(status_code=404,detail="Review subject not found")
        items=INDEPENDENT_REVIEWS.list(
            subject_type,subject_id,REVIEW_TRUSTED_KEYS,limit)
        return {"items":[_with_review_content_status(item) for item in items]}
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Independent review subject or ledger integrity verification failed") from exc


def get_mathematical_verification_receipt(
    receipt_id:str,
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    try:
        record=MATH_VERIFICATIONS.get(receipt_id)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409,detail="Mathematical verification receipt integrity error") from exc
    if record is None:
        raise HTTPException(status_code=404,detail="Mathematical verification receipt not found")
    return record


def list_mathematical_verification_receipts(
    limit:int=Query(default=100,ge=1,le=500),
    authorization:str|None=Header(default=None),
):
    authorize(authorization)
    try:
        return {"items":MATH_VERIFICATIONS.list(limit)}
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(status_code=500,detail="Mathematical verification ledger integrity error") from exc


def list_scientific_assessments(limit:int=Query(default=100,ge=1,le=500),
                                authorization:str|None=Header(default=None)):
    authorize(authorization)
    return {"items":SCIENTIFIC_ASSESSMENTS.list(limit)}

@app.get("/api/audit/history")
def audit_history(
    limit: int = Query(default=30, ge=1, le=100),
    authorization: str | None = Header(default=None),
):
    """Read persisted nightly-cycle and daily-audit reports; never triggers an audit."""
    authorize(authorization)
    audit_dir = DATA_DIR / "audits"
    if not audit_dir.exists():
        return {"items": [], "count": 0, "source": "PERSISTED_AUDIT_FILES_ONLY"}
    items = []
    nightly_archives = sorted(audit_dir.glob("nightly_20*.json"), reverse=True)
    if not nightly_archives:
        latest = audit_dir / "nightly_research_report.json"
        nightly_archives = [latest] if latest.is_file() else []
    for path in nightly_archives[:limit]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                items.append({
                    **payload,
                    "report_type": "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT",
                })
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=500, detail="Nightly audit report is unreadable") from exc
    for path in sorted(audit_dir.glob("????-??-??.json"), reverse=True):
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=500, detail=f"Daily audit report is unreadable: {path.name}") from exc
        if isinstance(payload, dict):
            items.append({
                **payload,
                "report_type": "DAILY_SIGNAL_OUTCOME_AUDIT",
            })
    items.sort(
        key=lambda item: str(item.get("finished_at") or item.get("generated_at") or item.get("audit_date") or ""),
        reverse=True,
    )
    return {
        "items": items[:limit],
        "count": min(len(items), limit),
        "available_reports": len(items),
        "source": "PERSISTED_AUDIT_FILES_ONLY",
        "audit_generation_triggered": False,
    }
