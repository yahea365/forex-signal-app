"""Opt-in Groq-backed independent AI research candidate generator.

Candidates are immutable research hypotheses. They are never promoted to live
signals, never counted as calibrated forecasts, and never routed to a broker.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.data.egress_policy import validate_https_provider_target
from app.research.independent_ai_family import (
    REGISTRY, SNAPSHOTS, _authorize, _sha, validate_candidate,
)

router = APIRouter(prefix="/api/research/independent-ai", tags=["independent-ai-generator"])
FAMILIES = {
    "AI-SCOPE-SCALP-001": ("SCALP", "M5", timedelta(hours=8), timedelta(hours=6)),
    "AI-SCOPE-SWING-001": ("SWING", "M15", timedelta(days=2), timedelta(hours=36)),
    "AI-SCOPE-MULTI-DAY-001": ("MULTI_DAY", "H1", timedelta(days=7), timedelta(days=3)),
    "AI-SCOPE-TURNING-POINT-001": ("FUTURE_TURNING_POINT", "D1", timedelta(days=5), timedelta(days=7)),
}
OUTPUT_KEYS = {
    "direction", "thesis", "evidence", "counter_evidence",
    "entry_hypothesis", "invalidation", "target_hypotheses",
}


class GenerateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_id: str = Field(min_length=1, max_length=128)
    scope_id: str


def _configuration() -> dict:
    if os.getenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "false").strip().lower() != "true":
        raise HTTPException(status_code=503, detail="Independent AI generator is disabled by operator policy")
    key = os.getenv("GROQ_API_KEY", "").strip()
    if len(key) < 32:
        raise HTTPException(status_code=503, detail="GROQ_API_KEY is not configured on the IMI server")
    provider = os.getenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "GROQ").strip()
    approved = {x.strip() for x in os.getenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "").split(",") if x.strip()}
    if not provider or provider not in approved:
        raise HTTPException(status_code=503, detail="Independent-AI provider is not explicitly allowlisted")
    model = os.getenv("IMI_INDEPENDENT_AI_MODEL_ID", os.getenv("IMI_GROQ_MODEL_ID", "openai/gpt-oss-120b")).strip()
    version = os.getenv("IMI_INDEPENDENT_AI_MODEL_VERSION", os.getenv("IMI_GROQ_MODEL_VERSION", "UNPINNED_GROQ_MODEL_REVISION")).strip()
    base_url = os.getenv("IMI_INDEPENDENT_AI_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/")
    hosts = tuple(x.strip() for x in os.getenv("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "api.groq.com").split(",") if x.strip())
    try:
        parsed = urlsplit(base_url)
        if parsed.query or parsed.fragment or not parsed.netloc:
            raise ValueError("invalid endpoint URL")
        validate_https_provider_target(f"{parsed.scheme}://{parsed.netloc}", hosts, label="Independent AI provider")
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=f"Independent-AI egress policy rejected endpoint: {exc}") from exc
    costs = {}
    configured = 0
    for key_name, env_name in (
        ("spread", "IMI_INDEPENDENT_AI_SPREAD_BPS"),
        ("commission", "IMI_INDEPENDENT_AI_COMMISSION_BPS"),
        ("slippage", "IMI_INDEPENDENT_AI_SLIPPAGE_BPS"),
        ("swap", "IMI_INDEPENDENT_AI_SWAP_BPS"),
    ):
        raw = os.getenv(env_name, "").strip()
        if not raw:
            costs[key_name] = None
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise HTTPException(status_code=503, detail=f"{env_name} must be a finite number or left blank")
        if value < 0 or value > 100 or not __import__("math").isfinite(value):
            raise HTTPException(status_code=503, detail=f"{env_name} must be between 0 and 100 bps")
        costs[key_name] = value
        configured += 1
    cost_status = "NOT_CONFIGURED" if configured == 0 else ("CONFIGURED" if configured == 4 else "PARTIAL")
    return {
        "key": key, "provider_id": provider, "model_id": model,
        "model_version": version, "base_url": base_url, "hosts": hosts,
        "costs": {**costs, "status": cost_status}, "cost_model_status": cost_status,
    }


def _feature_bundle(snapshot: dict) -> dict:
    candles = snapshot.get("candles", [])
    closes = [float(x["close"]) for x in candles]
    highs = [float(x["high"]) for x in candles]
    lows = [float(x["low"]) for x in candles]
    if len(closes) < 120:
        raise HTTPException(status_code=422, detail="At least 120 verified closed candles are required")
    returns = [(closes[i] / closes[i-1] - 1) * 10000 for i in range(1, len(closes))]
    def momentum(n: int) -> float:
        return round((closes[-1] / closes[-n-1] - 1) * 10000, 4)
    def volatility(n: int) -> float:
        values = returns[-n:]
        mean = sum(values) / len(values)
        return round((sum((x-mean)**2 for x in values) / max(1, len(values)-1))**0.5, 4)
    def ema(period: int) -> float:
        values = closes[-max(period * 4, period):]
        alpha = 2.0 / (period + 1)
        value = sum(values[:period]) / period
        for item in values[period:]:
            value = alpha * item + (1.0 - alpha) * value
        return value
    high20, low20 = max(highs[-20:]), min(lows[-20:])
    true_ranges = [
        max(highs[i] - lows[i], abs(highs[i] - closes[i-1]), abs(lows[i] - closes[i-1]))
        for i in range(1, len(closes))
    ]
    atr14 = sum(true_ranges[-14:]) / 14
    return {
        "schema": "imi-independent-ai-features-v1",
        "symbol": snapshot["symbol"], "timeframe": snapshot["timeframe"],
        "bar_count": len(closes), "last_closed_bar": candles[-1]["timestamp"],
        "reference_price": round(closes[-1], 8), "atr14": round(atr14, 8),
        "recent_high20": round(high20, 8), "recent_low20": round(low20, 8),
        "momentum_bps": {str(n): momentum(n) for n in (5, 20, 60)},
        "realized_volatility_bps": {str(n): volatility(n) for n in (20, 60)},
        "range_position_20": round((closes[-1]-low20)/(high20-low20), 5) if high20 > low20 else 0.5,
        "ema_context": {
            "ema20": round(ema(20), 8),
            "ema50": round(ema(50), 8),
            "ema200": round(ema(200), 8) if len(closes) >= 200 else None,
        },
        "raw_candles_in_prompt": False,
    }


def _validate_feature_evidence(items: list, features: dict, label: str) -> None:
    """Reject model-claimed observations absent from or different to the verified snapshot."""
    for item in items:
        if not isinstance(item, dict) or set(item) != {"feature", "observed_value", "interpretation", "limitation"}:
            raise HTTPException(status_code=502, detail=f"{label} item schema is invalid")
        path = item.get("feature")
        if not isinstance(path, str) or not path or len(path) > 160:
            raise HTTPException(status_code=502, detail=f"{label} feature path is invalid")
        actual = features
        for part in path.split("."):
            if not isinstance(actual, dict) or part not in actual:
                raise HTTPException(status_code=502, detail=f"{label} references a feature not supplied to the model")
            actual = actual[part]
        claimed = item.get("observed_value")
        if isinstance(actual, bool) or actual is None or isinstance(claimed, bool) or claimed is None:
            raise HTTPException(status_code=502, detail=f"{label} observation is not verifiable")
        if isinstance(actual, (int, float)):
            if not isinstance(claimed, (int, float)):
                raise HTTPException(status_code=502, detail=f"{label} observation type does not match snapshot feature")
            tolerance = max(1e-8, abs(float(actual)) * 1e-6)
            if not __import__("math").isfinite(float(claimed)) or abs(float(claimed) - float(actual)) > tolerance:
                raise HTTPException(status_code=502, detail=f"{label} observed value does not match verified snapshot")
        elif claimed != actual:
            raise HTTPException(status_code=502, detail=f"{label} observed value does not match verified snapshot")
        for field in ("interpretation", "limitation"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > 1000:
                raise HTTPException(status_code=502, detail=f"{label} {field} must be non-empty bounded text")

def _system_prompt(family: str) -> str:
    return (
        "You are the independent quantitative hypothesis generator for IMI. "
        "You are not the existing technical signal engine and must not copy its output. "
        f"Research horizon: {family}. Analyze only the supplied derived feature bundle. "
        "Return exactly one JSON object with keys: direction (BUY|SELL|NEUTRAL), thesis "
        "(string), evidence (array of objects), counter_evidence (array of objects), "
        "entry_hypothesis (object), invalidation (object), target_hypotheses (array of exactly "
        "three objects). Each evidence object must identify feature, observed_value, "
        "interpretation and limitation. Include at least two evidence items and one "
        "counter_evidence item. Entry hypothesis must include method and rationale; "
        "invalidation must include condition and rationale; each target object must "
        "include method and rationale. Do not output numeric price levels: the server derives entry, invalidation and three ATR-based targets from the verified snapshot. Copy every observed_value exactly from the supplied feature bundle without rounding; use only supplied feature values; "
        "never invent prices, news, spreads, probabilities, win rates or calibration. "
        "If evidence is insufficient or contradictory, return NEUTRAL and explain why. "
        "Do not output confidence or a numeric probability. Do not claim independence from "
        "shared market data. This is a research candidate only, not a live trading signal."
    )


def _build_candidate(snapshot: dict, scope_id: str, config: dict, model_output: dict, prompt: str) -> dict:
    family, expected_timeframe, ttl, max_age = FAMILIES[scope_id]
    if snapshot.get("timeframe", "").upper() != expected_timeframe:
        raise HTTPException(status_code=422, detail=f"{family} requires a {expected_timeframe} verified snapshot")
    snapshot_time = datetime.fromisoformat(snapshot["source_timestamp"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if snapshot_time.tzinfo is None or now - snapshot_time.astimezone(timezone.utc) > max_age:
        raise HTTPException(status_code=422, detail="Snapshot is too old for this independent-AI horizon")
    if set(model_output) != OUTPUT_KEYS:
        raise HTTPException(status_code=502, detail="AI output did not match the strict candidate response schema")
    if model_output.get("direction") not in {"BUY", "SELL", "NEUTRAL"}:
        raise HTTPException(status_code=502, detail="AI output direction is invalid")
    if not isinstance(model_output.get("evidence"), list) or len(model_output["evidence"]) < 2:
        raise HTTPException(status_code=502, detail="AI output lacks sufficient structured evidence")
    if not isinstance(model_output.get("counter_evidence"), list) or not model_output["counter_evidence"]:
        raise HTTPException(status_code=502, detail="AI output must disclose counter-evidence")
    if not isinstance(model_output.get("target_hypotheses"), list) or len(model_output["target_hypotheses"]) != 3:
        raise HTTPException(status_code=502, detail="AI output must contain exactly three target hypotheses")
    if not isinstance(model_output.get("thesis"), str) or not model_output["thesis"].strip():
        raise HTTPException(status_code=502, detail="AI output thesis must be non-empty text")
    if not isinstance(model_output.get("entry_hypothesis"), dict) or set(model_output["entry_hypothesis"]) != {"method", "rationale"}:
        raise HTTPException(status_code=502, detail="AI entry hypothesis must contain only method and rationale")
    if not isinstance(model_output.get("invalidation"), dict) or set(model_output["invalidation"]) != {"condition", "rationale"}:
        raise HTTPException(status_code=502, detail="AI invalidation must contain only condition and rationale")
    if any(not isinstance(item, dict) or set(item) != {"method", "rationale"} for item in model_output["target_hypotheses"]):
        raise HTTPException(status_code=502, detail="AI target hypotheses must contain only method and rationale")
    features = _feature_bundle(snapshot)
    _validate_feature_evidence(model_output["evidence"], features, "AI evidence")
    _validate_feature_evidence(model_output["counter_evidence"], features, "AI counter-evidence")
    reference = float(features["reference_price"])
    atr = float(features["atr14"])
    if not __import__("math").isfinite(reference) or not __import__("math").isfinite(atr) or reference <= 0 or atr <= 0:
        raise HTTPException(status_code=422, detail="Verified snapshot does not support finite ATR-based price levels")
    direction_sign = 1.0 if model_output["direction"] == "BUY" else -1.0
    if model_output["direction"] == "NEUTRAL":
        invalidation_level = None
        target_levels = [None, None, None]
    else:
        invalidation_level = round(reference - direction_sign * 1.5 * atr, 8)
        target_levels = [round(reference + direction_sign * atr * multiple, 8) for multiple in (1.0, 2.0, 3.0)]
    entry_hypothesis = dict(model_output["entry_hypothesis"])
    entry_hypothesis["reference_level"] = round(reference, 8)
    invalidation = dict(model_output["invalidation"])
    invalidation["reference_level"] = invalidation_level
    targets = []
    for item, level in zip(model_output["target_hypotheses"], target_levels):
        target = dict(item)
        target["reference_level"] = level
        targets.append(target)
    model = {
        "provider_id": config["provider_id"], "model_id": config["model_id"],
        "model_version": config["model_version"],
        "prompt_sha256": __import__("hashlib").sha256(prompt.encode("utf-8")).hexdigest(),
    }
    snapshot_id = snapshot["snapshot_id"]
    snapshot_sha = snapshot["checksum_sha256"]
    source = snapshot["source"]
    pipeline = {"feature_bundle": features, "pipeline": "imi-independent-ai-feature-pipeline-v1"}
    nodes = [
        {"node_id":"model","node_type":"MODEL","identity":"/".join((model["provider_id"],model["model_id"],model["model_version"])),"content_sha256":_sha(model),"dependency_domain":"EXTERNAL_MODEL"},
        {"node_id":"prompt","node_type":"PROMPT","identity":model["prompt_sha256"],"content_sha256":model["prompt_sha256"],"dependency_domain":"PROMPT"},
        {"node_id":"pipeline","node_type":"FEATURE_PIPELINE","identity":"imi-independent-ai-feature-pipeline-v1","content_sha256":_sha(pipeline),"dependency_domain":"IMI_FEATURE_PIPELINE"},
        {"node_id":"snapshot","node_type":"DATA_SNAPSHOT","identity":snapshot_id,"content_sha256":snapshot_sha,"dependency_domain":"SHARED_MARKET_DATA"},
        {"node_id":"provider","node_type":"DATA_PROVIDER","identity":source,"content_sha256":_sha({"source":source}),"dependency_domain":"SHARED_MARKET_DATA"},
    ]
    graph = {
        "contract_version":"imi-independent-ai-dependency-graph-v1","root_node_id":"model","nodes":nodes,
        "edges":[
            {"from_node":"model","to_node":"prompt","relation":"USES_PROMPT"},
            {"from_node":"model","to_node":"pipeline","relation":"USES_FEATURE_PIPELINE"},
            {"from_node":"pipeline","to_node":"snapshot","relation":"USES_SNAPSHOT"},
            {"from_node":"snapshot","to_node":"provider","relation":"SOURCED_FROM"},
        ],
    }
    graph["graph_sha256"] = _sha(graph)
    candidate = {
        "contract_version":"imi-independent-ai-candidate-v2","scope_id":scope_id,
        "symbol":snapshot["symbol"],"direction":model_output["direction"],"horizon":family,
        "as_of":snapshot_time.astimezone(timezone.utc).isoformat(),
        "expires_at":(now+ttl).isoformat(),"snapshot_id":snapshot_id,"snapshot_sha256":snapshot_sha,
        "data_lineage":[{"snapshot_id":snapshot_id,"source":source,"source_timestamp":snapshot["source_timestamp"],"checksum_sha256":snapshot_sha}],
        "model":model,"thesis":model_output["thesis"],"evidence":model_output["evidence"],
        "counter_evidence":model_output["counter_evidence"],
        "entry_hypothesis":entry_hypothesis,"invalidation":invalidation,
        "target_hypotheses":targets,
        "costs":{**config["costs"],"currency":"BPS"},
        "uncertainty":{"status":"UNCALIBRATED","estimate":None,"calibration_receipt":None},
        "dependency_disclosure":{
            "shared_snapshot_status":"SHARED_WITH_EXISTING_FAMILIES",
            "independence_claim":"Distinct external model-generated research hypothesis; shared market snapshot and data dependencies mean statistical independence is not established.",
        },
        "dependency_graph":graph,
    }
    approved = {config["provider_id"]}
    try:
        return validate_candidate(candidate, approved)
    except (ValueError, TypeError, PermissionError) as exc:
        raise HTTPException(status_code=502, detail=f"Generated candidate failed contract validation: {exc}") from exc


@router.get("/generator/status")
def independent_ai_generator_status(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    try:
        config = _configuration()
        return {
            "status":"CONFIGURED_NOT_TESTED", "connection_test":"NOT_PROBED", "provider_id":config["provider_id"],
            "model_id":config["model_id"], "model_version":config["model_version"],
            "cost_model":config["cost_model_status"], "signal_emission":"DISABLED",
            "decision_authority":"RESEARCH_CANDIDATE_ONLY", "trading":"DISABLED",
        }
    except HTTPException as exc:
        return {
            "status":"NOT_READY", "reason":str(exc.detail),
            "signal_emission":"DISABLED", "trading":"DISABLED",
        }


@router.post("/generate")
def generate_independent_ai_candidate(body: GenerateInput, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    if body.scope_id not in FAMILIES:
        raise HTTPException(status_code=422, detail="Unknown independent-AI scope")
    config = _configuration()
    snapshot = SNAPSHOTS.get(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Verified market snapshot not found")
    features = _feature_bundle(snapshot)
    family = FAMILIES[body.scope_id][0]
    prompt = _system_prompt(family)
    request_payload = {
        "model":config["model_id"],"temperature":0,"max_tokens":1600,
        "response_format":{"type":"json_object"},
        "messages":[
            {"role":"system","content":prompt},
            {"role":"user","content":json.dumps({"family":family,"features":features},sort_keys=True,ensure_ascii=False)},
        ],
    }
    try:
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            response=client.post(
                config["base_url"]+"/chat/completions",
                headers={"Authorization":"Bearer "+config["key"],"Accept":"application/json","Content-Type":"application/json"},
                json=request_payload,
            )
            response.raise_for_status()
            body_json=response.json()
        raw=body_json["choices"][0]["message"]["content"]
        model_output=json.loads(raw)
        if not isinstance(model_output,dict):
            raise ValueError("model output must be a JSON object")
    except (httpx.HTTPError,KeyError,IndexError,TypeError,ValueError) as exc:
        raise HTTPException(status_code=502,detail="Independent-AI provider request or response validation failed") from exc
    candidate=_build_candidate(snapshot,body.scope_id,config,model_output,prompt)
    try:
        record=REGISTRY.append_candidate(candidate)
    except (RuntimeError,OSError,ValueError) as exc:
        raise HTTPException(status_code=500,detail="Independent-AI candidate ledger write failed") from exc
    return {
        **record,
        "provider_response_id":body_json.get("id"),
        "provider_usage":body_json.get("usage"),
        "decision_authority":"RESEARCH_CANDIDATE_ONLY",
        "signal_emission":"DISABLED","trading":"DISABLED",
    }
