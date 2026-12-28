"""Opt-in Groq-backed independent AI research candidate generator.

Candidates are immutable research hypotheses. They are never promoted to live
signals, never counted as calibrated forecasts, and never routed to a broker.
"""
from __future__ import annotations

import json
import os
import time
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
    "entry_hypothesis", "invalidation",
}


class GenerateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_id: str = Field(min_length=1, max_length=128)
    scope_id: str


def _configuration() -> dict:
    explicit_key = os.getenv("IMI_INDEPENDENT_AI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    provider = os.getenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "").strip().upper()
    if not provider:
        provider = "GROQ" if groq_key and not explicit_key else ""
    if not provider:
        raise HTTPException(status_code=503, detail="IMI_INDEPENDENT_AI_PROVIDER_ID is required")

    enabled_raw = os.getenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED")
    enabled = (enabled_raw.strip().lower() == "true") if enabled_raw is not None else bool(explicit_key or groq_key or provider == "OLLAMA")
    if not enabled:
        raise HTTPException(status_code=503, detail="Independent AI generator is disabled by operator policy")

    local_provider = provider == "OLLAMA"
    if not local_provider and os.getenv("IMI_EXTERNAL_AI_COST_APPROVED", "false").strip().lower() != "true":
        raise HTTPException(
            status_code=503,
            detail="External independent-AI calls are disabled pending explicit cost approval; set IMI_EXTERNAL_AI_COST_APPROVED=true only after approval",
        )
    if provider == "OLLAMA":
        key = explicit_key or "ollama-local-no-auth-token"
    else:
        key = explicit_key or groq_key
        if len(key) < 32:
            raise HTTPException(status_code=503, detail="No valid server-side independent AI credential is configured")

    approved_raw = os.getenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "").strip()
    approved = {x.strip().upper() for x in approved_raw.split(",") if x.strip()}
    if not approved or provider not in approved:
        raise HTTPException(status_code=503, detail="Independent-AI provider is not explicitly allowlisted")

    model = os.getenv("IMI_INDEPENDENT_AI_MODEL_ID", "").strip()
    if not model and provider == "GROQ":
        model = os.getenv("IMI_GROQ_MODEL_ID", "openai/gpt-oss-120b").strip()
    if not model and provider == "OLLAMA":
        model = "qwen2.5-coder:3b"
    version = os.getenv("IMI_INDEPENDENT_AI_MODEL_VERSION", "").strip()
    if not version and provider == "GROQ":
        version = os.getenv("IMI_GROQ_MODEL_VERSION", "UNPINNED_GROQ_MODEL_REVISION").strip()
    if not version and provider == "OLLAMA":
        version = model
    base_url = os.getenv("IMI_INDEPENDENT_AI_BASE_URL", "").strip().rstrip("/")
    if not base_url and provider == "GROQ":
        base_url = "https://api.groq.com/openai/v1"
    if not base_url and provider == "OLLAMA":
        base_url = "http://127.0.0.1:11434/v1"
    host_value = os.getenv("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "").strip()
    if not host_value and provider == "GROQ":
        host_value = "api.groq.com"
    if not host_value and provider == "OLLAMA":
        host_value = "127.0.0.1"
    hosts = tuple(x.strip().lower() for x in host_value.split(",") if x.strip())
    if not model or not version or not base_url or not hosts:
        raise HTTPException(status_code=503, detail="Independent-AI model, revision, endpoint and allowed host are required")
    try:
        parsed = urlsplit(base_url)
        if parsed.query or parsed.fragment or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("invalid endpoint URL")
        path_segments = [part for part in parsed.path.split("/") if part]
        if any(part in {".", ".."} for part in path_segments):
            raise ValueError("base URL path contains a traversal segment")
        if provider == "OLLAMA":
            if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
                    or parsed.port != 11434 or parsed.path != "/v1"
                    or hosts != ("127.0.0.1",)):
                raise ValueError("Ollama is restricted to http://127.0.0.1:11434/v1 with a literal loopback allowlist")
        else:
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
    estimated_cost = None
    if not local_provider:
        raw_estimated_cost = os.getenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "").strip()
        try:
            estimated_cost = float(raw_estimated_cost)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=503,
                detail="IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL must be a positive operator-supplied estimate",
            )
        if not __import__("math").isfinite(estimated_cost) or estimated_cost <= 0 or estimated_cost > 100:
            raise HTTPException(
                status_code=503,
                detail="IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL must be a positive operator-supplied estimate greater than 0 and no more than 100 USD",
            )
    return {
        "key": key, "provider_id": provider, "model_id": model,
        "model_version": version, "base_url": base_url, "hosts": hosts,
        "local_provider": local_provider,
        "external_cost_approved": bool(local_provider or os.getenv("IMI_EXTERNAL_AI_COST_APPROVED", "false").strip().lower() == "true"),
        "estimated_cost_usd_per_call": estimated_cost,
        "provider_compute_cost_status": "LOCAL_RESOURCE_COST_UNMONETIZED" if local_provider else "EXTERNAL_PROVIDER_COST_ESTIMATE_CONFIGURED",
        "costs": {**costs, "status": cost_status}, "cost_model_status": cost_status,
    }


def _ollama_resource_guard(mem_available_kb: int | None = None,
                           swap_free_kb: int | None = None,
                           load_1m: float | None = None) -> None:
    try:
        if mem_available_kb is None or swap_free_kb is None:
            values = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith(("MemAvailable:", "SwapFree:")):
                        name, raw = line.split(":", 1)
                        values[name] = int(raw.strip().split()[0])
            mem_available_kb = values["MemAvailable"]
            swap_free_kb = values["SwapFree"]
        if load_1m is None:
            load_1m = os.getloadavg()[0]
    except (OSError, KeyError, ValueError, IndexError) as exc:
        raise HTTPException(status_code=503, detail="Ollama resource state could not be verified; inference deferred") from exc
    # A full swap device must not block a local model when RAM headroom is
    # already ample. Require 512 MiB free swap only while available RAM is
    # below 3 GiB; always retain the hard RAM floor and load guard.
    low_ram_with_low_swap = (
        mem_available_kb < 3 * 1024 * 1024 and swap_free_kb < 512 * 1024
    )
    if mem_available_kb < 1536 * 1024 or low_ram_with_low_swap or load_1m > 1.5:
        raise HTTPException(
            status_code=503,
            detail="Ollama inference deferred by VPS resource guard (requires >=1.5 GiB available RAM; if below 3 GiB, >=512 MiB free swap; and load1 <=1.5)",
        )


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


def _validate_feature_evidence(items: list, features: dict, label: str) -> list[dict]:
    """Resolve evidence values server-side from the immutable snapshot; ignore model-supplied numbers."""
    if not isinstance(items, list) or not items or len(items) > 8:
        raise HTTPException(status_code=502, detail=f"{label} must contain one to eight evidence items")
    canonical = []
    allowed_keys = {"feature", "interpretation", "limitation"}
    for item in items:
        if not isinstance(item, dict) or set(item) not in (allowed_keys, allowed_keys | {"observed_value"}):
            raise HTTPException(status_code=502, detail=f"{label} item schema is invalid")
        path = item.get("feature")
        if not isinstance(path, str) or not path or len(path) > 160:
            raise HTTPException(status_code=502, detail=f"{label} feature path is invalid")
        aliases = {
            "momentum_5": "momentum_bps.5", "momentum_20": "momentum_bps.20",
            "momentum_60": "momentum_bps.60", "volatility_20": "realized_volatility_bps.20",
            "volatility_60": "realized_volatility_bps.60", "ema20": "ema_context.ema20",
            "ema50": "ema_context.ema50", "ema200": "ema_context.ema200",
            "high20": "recent_high20", "low20": "recent_low20",
            "range_position": "range_position_20", "atr": "atr14", "close": "reference_price",
        }
        path = aliases.get(path, path)
        actual = features
        for part in path.split("."):
            if not isinstance(actual, dict) or part not in actual:
                raise HTTPException(status_code=502, detail=f"{label} references unknown feature path {path!r}; use only supplied feature paths")
            actual = actual[part]
        if isinstance(actual, (dict, list, bool)) or actual is None:
            raise HTTPException(status_code=502, detail=f"{label} feature is not a verifiable scalar")
        if isinstance(actual, (int, float)) and not __import__("math").isfinite(float(actual)):
            raise HTTPException(status_code=502, detail=f"{label} feature is not finite")
        normalized = {"feature": path, "observed_value": actual}
        for field in ("interpretation", "limitation"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > 1000:
                raise HTTPException(status_code=502, detail=f"{label} {field} must be non-empty bounded text")
            normalized[field] = value.strip()
        canonical.append(normalized)
    return canonical


def _flatten_feature_paths(value: dict, prefix: str = "") -> list[str]:
    paths = []
    for key, item in value.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(item, dict):
            paths.extend(_flatten_feature_paths(item, path))
        elif item is not None and not isinstance(item, (bool, list)):
            paths.append(path)
    return sorted(paths)


def _response_schema(allowed_feature_paths: list[str]) -> dict:
    evidence_item = {
        "type": "object",
        "properties": {
            "feature": {"type": "string", "enum": allowed_feature_paths},
            "interpretation": {"type": "string"},
            "limitation": {"type": "string"},
        },
        "required": ["feature", "interpretation", "limitation"],
        "additionalProperties": False,
    }
    schema = {
        "type": "object",
        "properties": {
            "direction": {"type": "string", "enum": ["BUY", "SELL", "NEUTRAL"]},
            "thesis": {"type": "string"},
            "evidence": {"type": "array", "items": evidence_item},
            "counter_evidence": {"type": "array", "items": evidence_item},
            "entry_hypothesis": {
                "type": "object",
                "properties": {"method": {"type": "string"}, "rationale": {"type": "string"}},
                "required": ["method", "rationale"],
                "additionalProperties": False,
            },
            "invalidation": {
                "type": "object",
                "properties": {"condition": {"type": "string"}, "rationale": {"type": "string"}},
                "required": ["condition", "rationale"],
                "additionalProperties": False,
            },
        },
        "required": list(OUTPUT_KEYS),
        "additionalProperties": False,
    }
    return {"name": "imi_independent_candidate", "strict": True, "schema": schema}


def _system_prompt(family: str, allowed_feature_paths: list[str] | None = None) -> str:
    paths = allowed_feature_paths or []
    return (
        "You are the independent quantitative hypothesis generator for IMI. "
        "You are not the existing technical signal engine and must not copy its output. "
        f"Research horizon: {family}. Analyze only the supplied derived feature bundle. "
        "Return one JSON object with required keys: direction (BUY|SELL|NEUTRAL), thesis "
        "(string), evidence (array), counter_evidence (array), entry_hypothesis (object), "
        "invalidation (object). Evidence and counter_evidence items must contain only "
        "feature (exact feature path from the supplied bundle), interpretation and limitation. "
        "The exact permitted feature paths for this request are: " + json.dumps(paths, ensure_ascii=False) + ". "
        "Use these paths verbatim in evidence and counter_evidence. Never use a shorthand, "
        "synonym, alias, inferred field, or path absent from this list. Do not reference null values. "
        "Do not include observed_value; the server resolves it from the immutable snapshot. "
        "Include at least two evidence items and at least one counter-evidence "
        "item. Entry hypothesis must include method and rationale; invalidation must include "
        "condition and rationale. Do not output target_hypotheses or numeric price levels: "
        "the server derives the entry reference, invalidation and exactly three ATR-based targets. "
        "Never invent prices, news, spreads, probabilities, win rates or calibration. "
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
    if not isinstance(model_output, dict) or not OUTPUT_KEYS.issubset(model_output):
        raise HTTPException(status_code=502, detail="AI output is missing required candidate fields")
    model_output = {key: model_output[key] for key in OUTPUT_KEYS}
    if model_output.get("direction") not in {"BUY", "SELL", "NEUTRAL"}:
        raise HTTPException(status_code=502, detail="AI output direction is invalid")
    if not isinstance(model_output.get("thesis"), str) or not model_output["thesis"].strip() or len(model_output["thesis"]) > 4000:
        raise HTTPException(status_code=502, detail="AI output thesis must be non-empty bounded text")
    if not isinstance(model_output.get("entry_hypothesis"), dict) or not {"method", "rationale"}.issubset(model_output["entry_hypothesis"]):
        raise HTTPException(status_code=502, detail="AI entry hypothesis must include method and rationale")
    if not isinstance(model_output.get("invalidation"), dict) or not {"condition", "rationale"}.issubset(model_output["invalidation"]):
        raise HTTPException(status_code=502, detail="AI invalidation must include condition and rationale")
    for field in ("method", "rationale"):
        if not isinstance(model_output["entry_hypothesis"].get(field), str) or not model_output["entry_hypothesis"][field].strip():
            raise HTTPException(status_code=502, detail=f"AI entry hypothesis {field} must be non-empty text")
    for field in ("condition", "rationale"):
        if not isinstance(model_output["invalidation"].get(field), str) or not model_output["invalidation"][field].strip():
            raise HTTPException(status_code=502, detail=f"AI invalidation {field} must be non-empty text")
    features = _feature_bundle(snapshot)
    evidence = _validate_feature_evidence(model_output["evidence"], features, "AI evidence")
    counter_evidence = _validate_feature_evidence(model_output["counter_evidence"], features, "AI counter-evidence")
    if len(evidence) < 2 or not counter_evidence:
        raise HTTPException(status_code=502, detail="AI output requires at least two evidence items and one counter-evidence item")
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
    entry_hypothesis = {key: model_output["entry_hypothesis"][key] for key in ("method", "rationale")}
    entry_hypothesis["reference_level"] = round(reference, 8)
    invalidation = {key: model_output["invalidation"][key] for key in ("condition", "rationale")}
    invalidation["reference_level"] = invalidation_level
    target_multiples = (1.0, 2.0, 3.0)
    targets = [
        {
            "method": f"{multiple:.1f}x ATR14 from verified close",
            "rationale": "Server-derived volatility target; not a model-invented price level.",
            "reference_level": level,
        }
        for multiple, level in zip(target_multiples, target_levels)
    ]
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
        "model":model,"thesis":model_output["thesis"],"evidence":evidence,
        "counter_evidence":counter_evidence,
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
        prior = REGISTRY.list_candidates(limit=100)
        verified = next((
            item for item in prior
            if (item.get("candidate") or {}).get("model", {}).get("provider_id") == config["provider_id"]
            and (item.get("candidate") or {}).get("model", {}).get("model_id") == config["model_id"]
        ), None)
        tested = verified is not None
        return {
            "status":"CONFIGURED_TESTED" if tested else "CONFIGURED_NOT_TESTED",
            "connection_test":"MODEL_CALL_SUCCEEDED" if tested else "NOT_PROBED",
            "provider_id":config["provider_id"], "model_id":config["model_id"],
            "model_version":config["model_version"], "cost_model":config["cost_model_status"],
            "provider_compute_cost_status":config["provider_compute_cost_status"],
            "local_provider":config["local_provider"],
            "last_candidate_id":verified.get("candidate_id") if verified else None,
            "last_candidate_at":verified.get("created_at") if verified else None,
            "signal_emission":"DISABLED", "decision_authority":"RESEARCH_CANDIDATE_ONLY",
            "trading":"DISABLED",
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
    allowed_feature_paths = _flatten_feature_paths(features)
    if not allowed_feature_paths:
        raise HTTPException(status_code=503, detail="Verified snapshot has no scalar research features")
    family = FAMILIES[body.scope_id][0]
    prompt = _system_prompt(family, allowed_feature_paths)
    if config["local_provider"]:
        _ollama_resource_guard()
    request_payload = {
        "model": config["model_id"],
        "temperature": 0,
        "max_tokens": 800 if config["local_provider"] else 1600,
        "response_format": {"type": "json_object"} if config["local_provider"] else {
            "type": "json_schema", "json_schema": _response_schema(allowed_feature_paths)
        },
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({
                "family": family, "features": features, "allowed_feature_paths": allowed_feature_paths
            }, sort_keys=True, ensure_ascii=False)},
        ],
    }
    if not config["local_provider"]:
        request_payload["reasoning_effort"] = "low"
    body_json = None
    attempts = 1 if config["local_provider"] else 2
    for attempt in range(attempts):
        try:
            with httpx.Client(timeout=180 if config["local_provider"] else 90,
                              follow_redirects=False, trust_env=False) as client:
                response = client.post(
                    config["base_url"] + "/chat/completions",
                    headers={"Authorization": "Bearer " + config["key"],
                             "Accept": "application/json", "Content-Type": "application/json"},
                    json=request_payload,
                )
                response.raise_for_status()
                body_json = response.json()
            break
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if not config["local_provider"] and attempt == 0 and status in {429, 500, 502, 503, 504}:
                time.sleep(1)
                continue
            raise HTTPException(
                status_code=502, detail=f"{config['provider_id']} provider returned HTTP {status}"
            ) from exc
        except httpx.TransportError as exc:
            if not config["local_provider"] and attempt == 0:
                time.sleep(1)
                continue
            raise HTTPException(
                status_code=504, detail="Independent-AI provider transport timed out; no automatic retry for local Ollama"
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=502, detail="Independent-AI provider returned invalid JSON"
            ) from exc
    try:
        raw=body_json["choices"][0]["message"]["content"]
        model_output=json.loads(raw)
        if not isinstance(model_output,dict):
            raise ValueError("model output must be a JSON object")
    except (KeyError,IndexError,TypeError,ValueError) as exc:
        raise HTTPException(
            status_code=502, detail=f"Independent-AI response contract invalid: {type(exc).__name__}"
        ) from exc
    candidate=_build_candidate(snapshot,body.scope_id,config,model_output,prompt)
    try:
        record=REGISTRY.append_candidate(candidate)
    except (RuntimeError,OSError,ValueError) as exc:
        raise HTTPException(status_code=500,detail="Independent-AI candidate ledger write failed") from exc
    try:
        from app.core.research_mirror import append_event
        append_event("INDEPENDENT_AI_CANDIDATE_CREATED",record["candidate_id"],record,
                     family="AI",snapshot_id=candidate.get("snapshot_id"))
    except Exception:
        pass
    return {
        **record,
        "provider_response_id":body_json.get("id"),
        "provider_usage":body_json.get("usage"),
        "decision_authority":"RESEARCH_CANDIDATE_ONLY",
        "signal_emission":"DISABLED","trading":"DISABLED",
    }
