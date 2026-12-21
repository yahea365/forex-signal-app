from __future__ import annotations

import hmac
import math
import os
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.data.snapshot_registry import SnapshotRegistry
from app.research.outcome_evaluator import evaluate_outcome_performance
from app.research.probability_calibration import evaluate_ledger_probability_calibration
from app.research.probability_drift import assess_probability_drift
from app.research.historical_probability_forecaster import build_historical_probability_forecast
from app.research.temporal_contract import snapshot_feature_manifest, validate_feature_manifest
from app.research.walk_forward import build_walk_forward_folds
from app.research.outcome_walk_forward import evaluate_candidate_walk_forward
from app.research.outcome_ledger import (
    OutcomeLedger, OutcomeLedgerConflict, resolve_fixed_horizon_outcome, _aware_epoch,
)

router = APIRouter(prefix="/api/research/outcomes", tags=["research-outcomes"])
BASE = Path(__file__).resolve().parents[2]
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
LEDGER = OutcomeLedger(str(DATA_DIR / "outcome_ledger.sqlite3"))
SNAPSHOTS = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3"))
API_TOKEN = os.getenv("IMI_API_TOKEN", "")
ENV = os.getenv("IMI_ENV", "production")
FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
COST_KEYS = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")


def _ensure_integrity() -> None:
    result = LEDGER.verify()
    if not result["valid"]:
        raise HTTPException(status_code=500, detail={
            "message": "Outcome ledger integrity verification failed",
            "integrity": result,
        })


def _authorize(authorization: str | None) -> None:
    if ENV == "development" and not API_TOKEN:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not API_TOKEN or not hmac.compare_digest(supplied, API_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized")


class CandidateRegistrationInput(BaseModel):
    family: Literal["SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"]
    snapshot_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)
    decision_time: str = Field(min_length=1, max_length=64)
    horizon_bars: int = Field(ge=1, le=100000)
    prediction: dict
    cost_model_bps: dict
    engine_version: str = Field(min_length=1, max_length=128)
    scanner_version: str = Field(min_length=1, max_length=128)
    policy_version: str = Field(min_length=1, max_length=128)
    gate_status: dict = Field(default_factory=dict)
    market_context: dict = Field(default_factory=dict)
    feature_provenance: list[dict] = Field(default_factory=list)


class OutcomeResolutionInput(BaseModel):
    outcome_snapshot_id: str = Field(min_length=1, max_length=128)


class ProbabilityDriftInput(BaseModel):
    baseline_observations: list[dict] = Field(min_length=200, max_length=10000)
    current_observations: list[dict] = Field(min_length=200, max_length=10000)
    model_id: str = Field(min_length=1, max_length=128)
    model_version: str = Field(min_length=1, max_length=128)
    preregistration_id: str = Field(min_length=1, max_length=128)
    bins: int = Field(default=10, ge=2, le=20)
    psi_review_threshold: float = Field(default=0.20, gt=0, le=10)
    brier_degradation_review_threshold: float = Field(default=0.05, gt=0, le=1)
    win_rate_shift_review_threshold: float = Field(default=0.10, gt=0, le=1)


def register_discovery_candidates(snapshot_payload: dict, opportunities: list[dict]) -> dict:
    """Freeze discovery diagnostics as research candidates when a complete cost model exists."""
    integrity = LEDGER.verify()
    if not integrity["valid"]:
        return {"status": "FAILED_LEDGER_INTEGRITY", "registered": 0,
                "already_registered": 0, "integrity": integrity}
    raw_costs = {key: os.getenv("IMI_" + key.upper()) for key in COST_KEYS}
    if any(value is None or value.strip() == "" for value in raw_costs.values()):
        return {
            "status": "SKIPPED_COST_MODEL_NOT_CONFIGURED",
            "registered": 0, "already_registered": 0,
            "required_environment_variables": ["IMI_" + key.upper() for key in COST_KEYS],
        }
    try:
        costs = _validate_costs({key: float(value) for key, value in raw_costs.items()})
        available_epoch = _aware_epoch(snapshot_payload.get("source_timestamp"), "snapshot source_timestamp")
    except (ValueError, TypeError, HTTPException) as exc:
        return {"status": "SKIPPED_INVALID_PREREQUISITES", "registered": 0,
                "already_registered": 0, "reason": str(exc)[:240]}
    decision_time = datetime.now(timezone.utc).isoformat()
    decision_epoch = _aware_epoch(decision_time, "decision_time")
    try:
        feature_manifest = validate_feature_manifest(
            snapshot_feature_manifest(snapshot_payload), decision_time
        )
    except ValueError as exc:
        return {"status": "SKIPPED_TEMPORAL_CONTRACT", "registered": 0,
                "already_registered": 0, "reason": str(exc)[:240]}
    if available_epoch > decision_epoch:
        return {"status": "SKIPPED_SNAPSHOT_FROM_FUTURE", "registered": 0,
                "already_registered": 0}
    snapshot_id = snapshot_payload.get("snapshot_id")
    snapshot_hash = snapshot_payload.get("checksum_sha256")
    if not snapshot_id or not snapshot_hash:
        return {"status": "SKIPPED_SNAPSHOT_IDENTITY_MISSING", "registered": 0,
                "already_registered": 0}
    approved_sources = {
        item.strip().casefold() for item in
        os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if item.strip()
    }
    source = str(snapshot_payload.get("source") or "")
    license_ref = str(snapshot_payload.get("source_license_ref") or "")
    dataset_id = str(snapshot_payload.get("provider_dataset_id") or "")
    provenance_status = (
        "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"
        if source.casefold() in approved_sources and license_ref and dataset_id
        else "UNVERIFIED_PROVENANCE"
    )
    horizons = {"SCALP": 1, "SWING": 3, "MULTI_DAY": 12, "FUTURE_TURNING_POINT": 3}
    registered = []
    already = 0
    for opportunity in opportunities:
        family = str(opportunity.get("family", "")).upper()
        direction = opportunity.get("candidate_direction")
        if family not in horizons or direction not in {"BUY", "SELL", "WAIT"}:
            continue
        idempotency_key = f"discovery:{snapshot_id}:{family}:opportunity-discovery-v1"
        candidate_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "imi-outcome-candidate:" + idempotency_key))
        existing = LEDGER.get_candidate(candidate_id)
        if existing is not None:
            already += 1
            registered.append({"candidate_id": candidate_id, "family": family,
                               "status": "ALREADY_RECORDED"})
            continue
        prediction_payload = {
            "direction": "ABSTAIN" if direction == "WAIT" else direction,
            "diagnostic_priority_score": opportunity.get("diagnostic_priority_score"),
            "score_semantics": "HEURISTIC_PRIORITY_NOT_PROBABILITY",
            "research_thesis": opportunity.get("research_thesis"),
        }
        if prediction_payload["direction"] in {"BUY", "SELL"}:
            probability_forecast = build_historical_probability_forecast(
                LEDGER, family=family, symbol=str(snapshot_payload["symbol"]),
                session="UNKNOWN", decision_time=decision_time,
            )
            if probability_forecast is not None:
                prediction_payload["probability_forecast"] = _validate_probability_forecast(
                    probability_forecast, decision_time, prediction_payload["direction"],
                )
        candidate = {
            "candidate_id": candidate_id,
            "idempotency_key": idempotency_key,
            "origin": "OPPORTUNITY_DISCOVERY",
            "family": family,
            "symbol": snapshot_payload["symbol"],
            "timeframe": snapshot_payload["timeframe"],
            "snapshot_id": snapshot_id,
            "snapshot_sha256": snapshot_hash,
            "data_available_at": snapshot_payload["source_timestamp"],
            "decision_time": decision_time,
            "horizon_bars": horizons[family],
            "evaluation_protocol": "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE",
            "prediction": prediction_payload,
            "cost_model_bps": costs,
            "engine_version": "opportunity-discovery-v1",
            "scanner_version": "momentum-volatility-diagnostics-v1",
            "policy_version": "discovery-heuristics-v1",
            "data_provenance": {
                "source": source, "source_license_ref": license_ref,
                "provider_dataset_id": dataset_id, "status": provenance_status,
            },
            "feature_provenance": feature_manifest,
            "market_context": {"regime": "UNKNOWN", "session": "UNKNOWN",
                               "event_context": "UNKNOWN", "event_type": "UNKNOWN"},
            "gate_status": {
                "mathematical_validity": "NOT_EVALUATED",
                "statistical_validity": "NOT_EVALUATED",
                "data_sufficiency": "NOT_EVALUATED",
                "temporal_oos": "NOT_EVALUATED",
                "net_economic_validity": "NOT_EVALUATED",
            },
            "gate_status_semantics": "NOT_EVALUATED_BY_DISCOVERY",
            "scientific_status": "RESEARCH_ONLY",
            "signal_emission": "DISABLED",
            "promotion": "FORBIDDEN",
        }
        saved = LEDGER.append("CANDIDATE_REGISTERED", candidate_id, candidate)
        registered.append({"candidate_id": candidate_id, "family": family,
                           "status": saved["status"]})
        if saved["status"] == "RECORDED":
            pass
        else:
            already += 1
    return {
        "status": "COMPLETED",
        "registered": sum(1 for item in registered if item["status"] == "RECORDED"),
        "already_registered": already,
        "items": registered,
        "scientific_status": "RESEARCH_ONLY",
        "signal_emission": "DISABLED",
    }


def register_family_manager_candidate(snapshot_payload: dict, manager_report: dict) -> dict:
    """Capture a persisted family-manager report as a prospective research candidate."""
    integrity = LEDGER.verify()
    if not integrity["valid"]:
        return {"status": "FAILED_LEDGER_INTEGRITY", "registered": False, "integrity": integrity}
    raw_costs = {key: os.getenv("IMI_" + key.upper()) for key in COST_KEYS}
    if any(value is None or value.strip() == "" for value in raw_costs.values()):
        return {"status": "SKIPPED_COST_MODEL_NOT_CONFIGURED", "registered": False}
    try:
        costs = _validate_costs({key: float(value) for key, value in raw_costs.items()})
        available_epoch = _aware_epoch(snapshot_payload.get("source_timestamp"), "snapshot source_timestamp")
    except (ValueError, TypeError, HTTPException) as exc:
        return {"status": "SKIPPED_INVALID_PREREQUISITES", "registered": False,
                "reason": str(exc)[:240]}
    decision_time = datetime.now(timezone.utc).isoformat()
    if available_epoch > _aware_epoch(decision_time, "decision_time"):
        return {"status": "SKIPPED_SNAPSHOT_FROM_FUTURE", "registered": False}
    try:
        feature_manifest = validate_feature_manifest(
            snapshot_feature_manifest(snapshot_payload), decision_time
        )
    except ValueError as exc:
        return {"status": "SKIPPED_TEMPORAL_CONTRACT", "registered": False,
                "reason": str(exc)[:240]}
    family = str(manager_report.get("family", "")).upper()
    horizons = {"SCALP": 1, "SWING": 3, "MULTI_DAY": 12, "FUTURE_TURNING_POINT": 3}
    if family not in horizons or manager_report.get("manager_id") is None:
        return {"status": "SKIPPED_INVALID_MANAGER_REPORT", "registered": False}
    candidate_info = manager_report.get("candidate") or {}
    direction = str(candidate_info.get("direction", "WAIT")).upper()
    if direction not in {"BUY", "SELL", "WAIT"}:
        direction = "WAIT"
    snapshot_id = snapshot_payload.get("snapshot_id")
    snapshot_hash = snapshot_payload.get("checksum_sha256")
    if not snapshot_id or not snapshot_hash:
        return {"status": "SKIPPED_SNAPSHOT_IDENTITY_MISSING", "registered": False}
    report_id = manager_report.get("report_id")
    report_sha256 = manager_report.get("report_sha256")
    idempotency_key = f"family-report:{report_id or snapshot_id}:{family}:manager-v1"
    candidate_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "imi-outcome-candidate:" + idempotency_key))
    existing = LEDGER.get_candidate(candidate_id)
    if existing is not None:
        return {"status": "ALREADY_RECORDED", "registered": False,
                "candidate_id": candidate_id, "family": family}
    source = str(snapshot_payload.get("source") or "")
    license_ref = str(snapshot_payload.get("source_license_ref") or "")
    dataset_id = str(snapshot_payload.get("provider_dataset_id") or "")
    approved_sources = {
        item.strip().casefold() for item in
        os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if item.strip()
    }
    provenance_status = (
        "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"
        if source.casefold() in approved_sources and license_ref and dataset_id
        else "UNVERIFIED_PROVENANCE"
    )
    scanner_review = manager_report.get("scanner_review") or {}
    risk_review = manager_report.get("risk_exit_review") or {}
    prediction_payload = {
        "direction": "ABSTAIN" if direction == "WAIT" else direction,
        "reference_price": candidate_info.get("reference_price"),
        "horizon": candidate_info.get("horizon"),
        "candidate_status": candidate_info.get("candidate_status"),
        "rationale": candidate_info.get("rationale"),
    }
    try:
        probability_forecast = _validate_probability_forecast(
            manager_report.get("probability_forecast"), decision_time,
            prediction_payload["direction"],
        )
        if probability_forecast is None and prediction_payload["direction"] in {"BUY", "SELL"}:
            market_context = manager_report.get("market_context") or {}
            probability_forecast = build_historical_probability_forecast(
                LEDGER,
                family=family,
                symbol=str(snapshot_payload["symbol"]),
                session=str(market_context.get("session") or "UNKNOWN"),
                decision_time=decision_time,
            )
            if probability_forecast is not None:
                probability_forecast = _validate_probability_forecast(
                    probability_forecast, decision_time, prediction_payload["direction"],
                )
    except (ValueError, RuntimeError) as exc:
        return {"status": "SKIPPED_INVALID_PROBABILITY_FORECAST",
                "registered": False, "reason": str(exc)[:240]}
    if probability_forecast is not None:
        prediction_payload["probability_forecast"] = probability_forecast
    candidate = {
        "candidate_id": candidate_id,
        "idempotency_key": idempotency_key,
        "origin": "FAMILY_MANAGER_REPORT",
        "family": family,
        "symbol": snapshot_payload["symbol"],
        "timeframe": snapshot_payload["timeframe"],
        "snapshot_id": snapshot_id,
        "snapshot_sha256": snapshot_hash,
        "data_available_at": snapshot_payload["source_timestamp"],
        "decision_time": decision_time,
        "horizon_bars": horizons[family],
        "evaluation_protocol": "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE",
        "prediction": prediction_payload,
        "cost_model_bps": costs,
        "engine_version": f'{manager_report.get("manager_id")}@{manager_report.get("manager_version", "unknown")}',
        "scanner_version": str(scanner_review.get("suite_id") or "family-scanner-suite-unknown"),
        "policy_version": str(risk_review.get("unit_policy_version") or "family-policy-unknown"),
        "family_manager_evidence": {
            "report_id": report_id, "report_sha256": report_sha256,
            "manager_status": manager_report.get("manager_status"),
            "manager_recommendation": manager_report.get("manager_recommendation"),
            "scanner_payload_sha256": scanner_review.get("scanner_payload_sha256"),
            "risk_exit_plan_id": risk_review.get("plan_id"),
            "tool_ids": manager_report.get("tool_ids", []),
        },
        "decision_disposition": manager_report.get("manager_recommendation", "UNCLASSIFIED"),
        "tool_id": scanner_review.get("suite_id") or "UNKNOWN_SCANNER_SUITE",
        "data_provenance": {
            "source": source, "source_license_ref": license_ref,
            "provider_dataset_id": dataset_id, "status": provenance_status,
        },
        "feature_provenance": feature_manifest,
        "market_context": {
            key: value for key, value in (manager_report.get("market_context") or {}).items()
            if key in {"session", "regime", "event_context", "event_type"}
        } or {"regime": "UNKNOWN", "session": "UNKNOWN",
              "event_context": "UNKNOWN", "event_type": "UNKNOWN"},
        "gate_status": {
            "mathematical_validity": "NOT_EVALUATED",
            "statistical_validity": "NOT_EVALUATED",
            "data_sufficiency": "NOT_EVALUATED",
            "temporal_oos": "NOT_EVALUATED",
            "net_economic_validity": "NOT_EVALUATED",
        },
        "gate_status_semantics": "MANAGER_REPORT_IS_ADVISORY_NOT_SCIENTIFIC_APPROVAL",
        "scientific_status": "RESEARCH_ONLY",
        "signal_emission": "DISABLED",
        "promotion": "FORBIDDEN",
    }
    saved = LEDGER.append("CANDIDATE_REGISTERED", candidate_id, candidate)
    return {"status": saved["status"], "registered": saved["status"] == "RECORDED",
            "candidate_id": candidate_id, "family": family}



def _validate_probability_forecast(forecast: dict | None, decision_time: str,
                                   direction: str) -> dict | None:
    """Validate a frozen, provenance-complete research probability forecast."""
    if forecast is None:
        return None
    if not isinstance(forecast, dict):
        raise ValueError("probability_forecast must be an object")
    required = {
        "probability", "model_id", "model_version", "target", "generated_at",
        "estimator", "training_sample_count", "training_positive_count",
        "training_nonpositive_count", "training_date_clusters", "training_cutoff",
        "training_scope", "training_data_sha256", "calibration_status",
        "scientific_status",
    }
    if set(forecast) != required:
        raise ValueError("probability_forecast must include the complete frozen training provenance")
    probability = forecast["probability"]
    if isinstance(probability, bool) or not isinstance(probability, (int, float)):
        raise ValueError("probability_forecast.probability must be numeric")
    probability = float(probability)
    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("probability_forecast.probability must be finite and between 0 and 1")
    if direction not in {"BUY", "SELL"}:
        raise ValueError("ABSTAIN candidates cannot carry a profitability probability")
    if forecast.get("target") != "NET_PROFIT":
        raise ValueError("probability_forecast.target must be NET_PROFIT")
    for key in ("model_id", "model_version", "estimator", "training_scope",
                "calibration_status", "scientific_status"):
        if not isinstance(forecast.get(key), str) or not forecast[key].strip():
            raise ValueError(f"probability_forecast.{key} is required")
    if forecast["estimator"] != "BETA_BINOMIAL_NET_WIN_BASELINE_V1":
        raise ValueError("probability forecast estimator is not an approved research baseline")
    if forecast["calibration_status"] != "NOT_CALIBRATED":
        raise ValueError("historical baseline must remain NOT_CALIBRATED")
    if forecast["scientific_status"] != "RESEARCH_BASELINE_ONLY":
        raise ValueError("historical baseline cannot claim scientific approval")
    if forecast["training_scope"] not in {"FAMILY_SYMBOL_SESSION", "FAMILY_SYMBOL"}:
        raise ValueError("probability forecast training_scope is unsupported")
    generated_epoch = _aware_epoch(forecast.get("generated_at"), "probability_forecast.generated_at")
    decision_epoch = _aware_epoch(decision_time, "decision_time")
    if generated_epoch > decision_epoch:
        raise ValueError("probability forecast cannot be generated after decision_time")
    counts = {}
    for key in ("training_sample_count", "training_positive_count",
                "training_nonpositive_count", "training_date_clusters"):
        value = forecast.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"probability_forecast.{key} must be a non-negative integer")
        counts[key] = value
    if counts["training_sample_count"] != (
        counts["training_positive_count"] + counts["training_nonpositive_count"]
    ):
        raise ValueError("probability forecast training class counts do not reconcile")
    if (counts["training_sample_count"] < 200
            or counts["training_positive_count"] < 10
            or counts["training_nonpositive_count"] < 10
            or counts["training_date_clusters"] < 20):
        raise ValueError("probability forecast training evidence is below minimum requirements")
    cutoff_epoch = _aware_epoch(forecast["training_cutoff"], "probability_forecast.training_cutoff")
    if cutoff_epoch > generated_epoch:
        raise ValueError("probability forecast training_cutoff cannot follow generation")
    cutoff = datetime.fromtimestamp(cutoff_epoch, timezone.utc)
    if (cutoff.day, cutoff.hour, cutoff.minute, cutoff.second, cutoff.microsecond) != (1, 0, 0, 0, 0):
        raise ValueError("probability forecast training_cutoff must be the first instant of a UTC month")
    digest = forecast.get("training_data_sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        c not in "0123456789abcdef" for c in digest
    ):
        raise ValueError("probability forecast training_data_sha256 must be lowercase SHA-256")
    # The estimator is the Beta(1,1)-smoothed empirical net-profit frequency.
    expected_probability = (counts["training_positive_count"] + 1.0) / (
        counts["training_sample_count"] + 2.0
    )
    if not math.isclose(probability, expected_probability, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError("probability forecast does not match its frozen Beta-Binomial training counts")
    return {
        "probability": probability,
        "model_id": forecast["model_id"].strip(),
        "model_version": forecast["model_version"].strip(),
        "target": "NET_PROFIT",
        "generated_at": forecast["generated_at"],
        **{key: forecast[key] for key in required if key not in {
            "probability", "model_id", "model_version", "target", "generated_at"
        }},
    }


def _validate_costs(costs: dict) -> dict:
    if not isinstance(costs, dict) or set(costs) != set(COST_KEYS):
        raise HTTPException(status_code=422, detail="cost_model_bps must contain exactly spread, commission, slippage and swap")
    normalized = {}
    for key in COST_KEYS:
        value = costs[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HTTPException(status_code=422, detail=f"{key} must be numeric")
        value = float(value)
        if not 0 <= value <= 1000 or value != value or value in (float("inf"), float("-inf")):
            raise HTTPException(status_code=422, detail=f"{key} must be finite and between 0 and 1000 bps")
        normalized[key] = value
    return normalized


@router.post("/candidates", status_code=201)
def register_candidate(body: CandidateRegistrationInput,
                       authorization: str | None = Header(default=None)):
    """Freeze a candidate and its evaluation protocol before future outcome observations."""
    _authorize(authorization)
    _ensure_integrity()
    snapshot = SNAPSHOTS.get(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Decision snapshot not found")
    if not snapshot.get("checksum_sha256"):
        raise HTTPException(status_code=409, detail="Decision snapshot checksum is unavailable")
    try:
        from app.research.outcome_ledger import _aware_epoch
        decision_epoch = _aware_epoch(body.decision_time, "decision_time")
        available_epoch = _aware_epoch(snapshot.get("source_timestamp"), "snapshot source_timestamp")
        if decision_epoch < available_epoch:
            raise ValueError("decision_time cannot precede snapshot availability")
        feature_manifest = validate_feature_manifest(
            snapshot_feature_manifest(snapshot) + body.feature_provenance,
            body.decision_time,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    prediction = body.prediction
    if not isinstance(prediction, dict) or prediction.get("direction") not in {"BUY", "SELL", "ABSTAIN"}:
        raise HTTPException(status_code=422, detail="prediction.direction must be BUY, SELL or ABSTAIN")
    if "probability" in prediction:
        probability = prediction["probability"]
        if isinstance(probability, bool) or not isinstance(probability, (int, float)) or not 0 <= probability <= 1:
            raise HTTPException(status_code=422, detail="prediction.probability must be between 0 and 1")
    try:
        probability_forecast = _validate_probability_forecast(
            prediction.get("probability_forecast"), body.decision_time,
            prediction.get("direction"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    prediction = dict(prediction)
    if probability_forecast is not None:
        prediction["probability_forecast"] = probability_forecast
    costs = _validate_costs(body.cost_model_bps)
    bracket_fields = ("stop_loss_price" in prediction, "take_profit_price" in prediction)
    if bracket_fields[0] != bracket_fields[1]:
        raise HTTPException(status_code=422, detail="stop_loss_price and take_profit_price must be supplied together")
    evaluation_protocol = "OHLC_BRACKET_CONSERVATIVE_V1" if all(bracket_fields) else "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE"
    candidate_id = (str(uuid.uuid5(uuid.NAMESPACE_URL, "imi-outcome-candidate:" + body.idempotency_key))
                    if body.idempotency_key else str(uuid.uuid4()))
    approved_sources = {
        item.strip().casefold() for item in
        os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if item.strip()
    }
    decision_source = str(snapshot.get("source") or "")
    decision_license = str(snapshot.get("source_license_ref") or "")
    decision_dataset = str(snapshot.get("provider_dataset_id") or "")
    decision_provenance_status = (
        "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"
        if decision_source.casefold() in approved_sources and decision_license and decision_dataset
        else "UNVERIFIED_PROVENANCE"
    )
    candidate = {
        "candidate_id": candidate_id,
        "idempotency_key": body.idempotency_key,
        "family": body.family,
        "symbol": snapshot["symbol"],
        "timeframe": snapshot["timeframe"],
        "snapshot_id": body.snapshot_id,
        "snapshot_sha256": snapshot["checksum_sha256"],
        "data_available_at": snapshot["source_timestamp"],
        "data_provenance": {
            "source": decision_source, "source_license_ref": decision_license,
            "provider_dataset_id": decision_dataset, "status": decision_provenance_status,
        },
        "decision_time": body.decision_time,
        "horizon_bars": body.horizon_bars,
        "evaluation_protocol": evaluation_protocol,
        "prediction": prediction,
        "cost_model_bps": costs,
        "engine_version": body.engine_version,
        "scanner_version": body.scanner_version,
        "policy_version": body.policy_version,
        "gate_status": body.gate_status,
        "market_context": body.market_context,
        "feature_provenance": feature_manifest,
        "gate_status_semantics": "CALLER_DECLARED_METADATA_NOT_INDEPENDENTLY_VERIFIED",
        "scientific_status": "RESEARCH_ONLY",
        "signal_emission": "DISABLED",
        "promotion": "FORBIDDEN",
    }
    try:
        saved = LEDGER.append("CANDIDATE_REGISTERED", candidate_id, candidate)
    except (ValueError, OutcomeLedgerConflict) as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return saved


@router.get("/candidates")
def list_candidates(
    family: Literal["SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"] | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    _ensure_integrity()
    try:
        events = LEDGER.list(limit=limit, event_type="CANDIDATE_REGISTERED")
        items = []
        for event in events:
            payload = event["payload"]
            if family is not None and payload.get("family") != family:
                continue
            items.append({
                "candidate": payload,
                "event_id": event["event_id"],
                "created_at": event["created_at"],
                "entry_hash": event["entry_hash"],
                "outcome_recorded": LEDGER.get_outcome(payload["candidate_id"]) is not None,
            })
        return {"items": items, "ledger_integrity": LEDGER.verify()}
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail="Outcome ledger integrity check failed") from exc


@router.post("/candidates/{candidate_id}/resolve")
def resolve_candidate(candidate_id: str, body: OutcomeResolutionInput,
                      authorization: str | None = Header(default=None)):
    """Resolve only from a separately stored later snapshot; client-supplied prices are never accepted."""
    _authorize(authorization)
    _ensure_integrity()
    candidate_event = LEDGER.get_candidate(candidate_id)
    if candidate_event is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    candidate = candidate_event["payload"]
    if candidate.get("evaluation_protocol") == "OHLC_BRACKET_CONSERVATIVE_V1":
        raise HTTPException(status_code=409, detail="Bracket candidate must use the resolve-bracket endpoint")
    decision_snapshot = SNAPSHOTS.get(candidate["snapshot_id"])
    if decision_snapshot is None:
        raise HTTPException(status_code=409, detail="Original decision snapshot is no longer available")
    if (decision_snapshot.get("checksum_sha256") != candidate.get("snapshot_sha256") or
        decision_snapshot.get("symbol") != candidate.get("symbol") or
        decision_snapshot.get("timeframe") != candidate.get("timeframe")):
        raise HTTPException(status_code=409, detail="Original decision snapshot identity or checksum changed")
    existing = LEDGER.get_outcome(candidate_id)
    if existing is not None:
        return {**existing, "status": "ALREADY_RESOLVED"}
    outcome_snapshot = SNAPSHOTS.get(body.outcome_snapshot_id)
    if outcome_snapshot is None:
        raise HTTPException(status_code=404, detail="Outcome snapshot not found")
    try:
        from app.research.outcome_ledger import _aware_epoch
        if _aware_epoch(outcome_snapshot.get("created_at"), "outcome snapshot created_at") < _aware_epoch(
            candidate_event["created_at"], "candidate registered_at"
        ):
            raise ValueError("outcome snapshot must be ingested after candidate registration")
        outcome = resolve_fixed_horizon_outcome(candidate, outcome_snapshot)
        outcome_source = str(outcome_snapshot.get("source") or "")
        outcome_license = str(outcome_snapshot.get("source_license_ref") or "")
        outcome_dataset = str(outcome_snapshot.get("provider_dataset_id") or "")
        approved_sources = {
            item.strip().casefold() for item in
            os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if item.strip()
        }
        outcome["outcome_data_provenance"] = {
            "source": outcome_source,
            "source_license_ref": outcome_license,
            "provider_dataset_id": outcome_dataset,
            "status": (
                "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"
                if outcome_source.casefold() in approved_sources and outcome_license and outcome_dataset
                else "UNVERIFIED_PROVENANCE"
            ),
        }
        saved = LEDGER.append("OUTCOME_RESOLVED", candidate_id, outcome)
    except OutcomeLedgerConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return saved


@router.post("/candidates/{candidate_id}/resolve-bracket")
def resolve_bracket_candidate(candidate_id: str, body: OutcomeResolutionInput,
                              authorization: str | None = Header(default=None)):
    """Resolve a preregistered stop/target candidate using later immutable OHLC data."""
    _authorize(authorization)
    _ensure_integrity()
    candidate_event = LEDGER.get_candidate(candidate_id)
    if candidate_event is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    candidate = candidate_event["payload"]
    if candidate.get("evaluation_protocol") != "OHLC_BRACKET_CONSERVATIVE_V1":
        raise HTTPException(status_code=409, detail="Candidate was not preregistered with the OHLC bracket protocol")
    decision_snapshot = SNAPSHOTS.get(candidate["snapshot_id"])
    if decision_snapshot is None:
        raise HTTPException(status_code=409, detail="Original decision snapshot is no longer available")
    if decision_snapshot.get("checksum_sha256") != candidate.get("snapshot_sha256") or decision_snapshot.get("symbol") != candidate.get("symbol") or decision_snapshot.get("timeframe") != candidate.get("timeframe"):
        raise HTTPException(status_code=409, detail="Original decision snapshot identity or checksum changed")
    existing = LEDGER.get_outcome(candidate_id)
    if existing is not None:
        return {**existing, "status": "ALREADY_RESOLVED"}
    outcome_snapshot = SNAPSHOTS.get(body.outcome_snapshot_id)
    if outcome_snapshot is None:
        raise HTTPException(status_code=404, detail="Outcome snapshot not found")
    try:
        if _aware_epoch(outcome_snapshot.get("created_at"), "outcome snapshot created_at") < _aware_epoch(candidate_event["created_at"], "candidate registered_at"):
            raise ValueError("outcome snapshot must be ingested after candidate registration")
        from app.research.outcome_bracket import resolve_bracket_outcome
        outcome = resolve_bracket_outcome(candidate, outcome_snapshot)
        source = str(outcome_snapshot.get("source") or "")
        license_ref = str(outcome_snapshot.get("source_license_ref") or "")
        dataset_id = str(outcome_snapshot.get("provider_dataset_id") or "")
        approved = {x.strip().casefold() for x in os.getenv("IMI_APPROVED_DATA_SOURCES", "").split(",") if x.strip()}
        outcome["outcome_data_provenance"] = {"source": source, "source_license_ref": license_ref, "provider_dataset_id": dataset_id, "status": "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET" if source.casefold() in approved and license_ref and dataset_id else "UNVERIFIED_PROVENANCE"}
        return LEDGER.append("OUTCOME_RESOLVED", candidate_id, outcome)
    except OutcomeLedgerConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))

@router.get("/walk-forward")
def walk_forward_partitions(
    n_splits: int = Query(default=3, ge=1, le=20),
    min_train_size: int = Query(default=30, ge=1, le=100000),
    test_size: int = Query(default=10, ge=1, le=100000),
    embargo_seconds: float = Query(default=0, ge=0, le=2678400),
    authorization: str | None = Header(default=None),
):
    """Build auditable temporal partitions; this endpoint does not calculate metrics."""
    _authorize(authorization)
    _ensure_integrity()
    candidates = LEDGER.all_events("CANDIDATE_REGISTERED")
    outcomes = {
        event["candidate_id"]: event["payload"]
        for event in LEDGER.all_events("OUTCOME_RESOLVED")
    }
    samples = [
        {"candidate": event["payload"], "outcome": outcomes.get(event["candidate_id"])}
        for event in candidates
    ]
    try:
        result = build_walk_forward_folds(
            samples, n_splits=n_splits, min_train_size=min_train_size,
            test_size=test_size, embargo=timedelta(seconds=embargo_seconds),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {**result, "ledger_integrity": LEDGER.verify(),
            "performance_evaluation": "NOT_PERFORMED",
            "scientific_status": "RESEARCH_ONLY",
            "automatic_promotion": "DISABLED",
            "signal_emission": "DISABLED"}


@router.get("/walk-forward/performance")
def walk_forward_performance(
    n_splits: int = Query(default=3, ge=1, le=20),
    min_train_size: int = Query(default=30, ge=1, le=100000),
    test_size: int = Query(default=10, ge=1, le=100000),
    embargo_seconds: float = Query(default=0, ge=0, le=2678400),
    min_eligible_outcomes: int = Query(default=30, ge=1, le=100000),
    min_independent_date_clusters: int = Query(default=10, ge=1, le=100000),
    authorization: str | None = Header(default=None),
):
    """Evaluate immutable preregistered outcomes only inside their temporal test folds."""
    _authorize(authorization)
    _ensure_integrity()
    candidates = LEDGER.all_events("CANDIDATE_REGISTERED")
    outcomes = {
        event["candidate_id"]: event["payload"]
        for event in LEDGER.all_events("OUTCOME_RESOLVED")
    }
    samples = [
        {"candidate": event["payload"], "outcome": outcomes.get(event["candidate_id"])}
        for event in candidates
    ]
    try:
        result = evaluate_candidate_walk_forward(
            samples, n_splits=n_splits, min_train_size=min_train_size,
            test_size=test_size, embargo_seconds=embargo_seconds,
            min_eligible_outcomes=min_eligible_outcomes,
            min_independent_date_clusters=min_independent_date_clusters,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {**result, "ledger_integrity": LEDGER.verify(),
            "evaluation_scope": "IMMUTABLE_LEDGER_CANDIDATES_TEMPORAL_TEST_FOLDS",
            "performance_evaluation": "DESCRIPTIVE_ONLY",
            "scientific_status": "RESEARCH_ONLY",
            "automatic_promotion": "DISABLED",
            "signal_emission": "DISABLED",
            "trading": "DISABLED"}


@router.get("/ledger/verify")
def verify_outcome_ledger(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    result = LEDGER.verify()
    if not result["valid"]:
        raise HTTPException(status_code=500, detail=result)
    return result


@router.get("/performance")
def get_outcome_performance(
    min_trades: int = Query(default=30, ge=1, le=100000),
    min_independent_date_clusters: int = Query(default=10, ge=1, le=100000),
    authorization: str | None = Header(default=None),
):
    """Return descriptive, provenance-filtered metrics without approval or promotion."""
    _authorize(authorization)
    _ensure_integrity()
    try:
        return evaluate_outcome_performance(
            LEDGER, min_trades=min_trades,
            min_independent_date_clusters=min_independent_date_clusters,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail="Outcome performance evaluation failed closed") from exc



@router.get("/calibration")
def get_probability_calibration(authorization: str | None = Header(default=None)):
    """Audit frozen model probabilities against later realized net profitability."""
    _authorize(authorization)
    _ensure_integrity()
    try:
        return evaluate_ledger_probability_calibration(LEDGER)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(
            status_code=500,
            detail="Probability calibration audit failed closed: " + str(exc)[:240],
        ) from exc



@router.post("/calibration/drift")
def post_probability_drift(body: ProbabilityDriftInput,
                           authorization: str | None = Header(default=None)):
    """Compare two disjoint OOS windows; return diagnostics only, never model actions."""
    _authorize(authorization)
    _ensure_integrity()
    try:
        result = assess_probability_drift(
            baseline_observations=body.baseline_observations,
            current_observations=body.current_observations,
            model_id=body.model_id,
            model_version=body.model_version,
            preregistration_id=body.preregistration_id,
            bins=body.bins,
            psi_review_threshold=body.psi_review_threshold,
            brier_degradation_review_threshold=body.brier_degradation_review_threshold,
            win_rate_shift_review_threshold=body.win_rate_shift_review_threshold,
        )
        return {
            **result,
            "ledger_integrity": LEDGER.verify(),
            "preregistration_verification": "CALLER_SUPPLIED_ID_NOT_EXTERNALLY_VERIFIED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
