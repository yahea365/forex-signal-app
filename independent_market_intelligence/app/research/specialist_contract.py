"""Versioned input/output contract for external AI specialist evidence.

External model output is advisory evidence only. It is not a vote, signal,
scientific proof, or operational authorization.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime


CONTRACT_VERSION = "imi-specialist-evidence-v1"
INPUT_CONTRACT_VERSION = "imi-specialist-input-v1"
FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
HORIZONS = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
ROLES = {
    "DATA_STEWARD", "TREND_STRUCTURE", "VOLATILITY", "REVERSAL",
    "NEWS", "MACRO", "CROSS_ASSET", "MICROSTRUCTURE", "SESSION",
    "QUANT_STATISTICIAN", "RISK_EXECUTION", "ADVERSARIAL_AUDITOR",
}
ASSESSMENTS = {"SUPPORT", "CONTRADICT", "NEUTRAL", "ABSTAIN"}
OUTPUT_KEYS = {
    "contract_version", "specialist_id", "role", "provider_id", "model_id",
    "model_version", "request_sha256", "snapshot_id", "snapshot_sha256",
    "family", "horizon", "as_of", "assessment", "confidence",
    "calibration_status", "calibration_ref", "evidence_refs", "findings",
    "dissent", "assumptions", "abstain_reason", "latency_ms", "cost_usd",
}


def canonical_sha256(value: dict) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False).encode("utf-8")).hexdigest()


def _feature_bundle(snapshot: dict) -> dict:
    """Expose derived, non-price features to models without exporting raw candles."""
    candles = snapshot.get("candles")
    if not isinstance(candles, (list, tuple)) or len(candles) < 30:
        return {"schema_version": "imi-feature-bundle-v1", "status": "UNAVAILABLE"}
    try:
        closes = [float(item["close"]) for item in candles]
        highs = [float(item["high"]) for item in candles]
        lows = [float(item["low"]) for item in candles]
        if any(not math.isfinite(x) or x <= 0 for x in closes + highs + lows):
            raise ValueError("invalid candle values")
        returns = [(closes[i] / closes[i-1] - 1.0) * 10000.0
                   for i in range(1, len(closes))]
        def vol(window):
            values = returns[-window:]
            mean = sum(values) / len(values)
            variance = sum((x-mean)**2 for x in values) / max(1, len(values)-1)
            return round(math.sqrt(max(0.0, variance)), 6)
        def momentum(window):
            return round((closes[-1] / closes[-window-1] - 1.0) * 10000.0, 6)
        def efficiency(window):
            section = closes[-window-1:]
            path = sum(abs(section[i]-section[i-1]) for i in range(1, len(section)))
            return round(abs(section[-1]-section[0])/path, 6) if path else 0.0
        high20, low20 = max(highs[-20:]), min(lows[-20:])
        range_position = (closes[-1]-low20)/(high20-low20) if high20 > low20 else 0.5
        return {
            "schema_version": "imi-feature-bundle-v1",
            "status": "DERIVED_FEATURES_AVAILABLE",
            "bar_count": len(candles),
            "last_bar_timestamp": candles[-1].get("timestamp"),
            "momentum_bps": {
                str(window): momentum(window)
                for window in (5, 20, 60) if len(closes) > window
            },
            "realized_volatility_bps": {
                str(window): vol(window)
                for window in (20, 60) if len(returns) >= window
            },
            "trend_efficiency_ratio": {
                str(window): efficiency(window)
                for window in (20, 60) if len(closes) > window
            },
            "range_position_20": round(max(0.0, min(1.0, range_position)), 6),
            "raw_prices_included": False,
        }
    except (KeyError, TypeError, ValueError, OverflowError, ZeroDivisionError):
        return {"schema_version": "imi-feature-bundle-v1", "status": "INVALID_SOURCE_FEATURES"}


def build_input_manifest(snapshot: dict, family: str, horizon: str,
                         evidence_refs: list[dict]) -> dict:
    family, horizon = str(family).upper(), str(horizon).upper()
    if family not in FAMILIES or horizon not in HORIZONS:
        raise ValueError("unknown specialist family or horizon")
    if not isinstance(snapshot, dict) or not snapshot.get("snapshot_id") or not snapshot.get("checksum_sha256"):
        raise ValueError("a stored checksum-verified market snapshot is required")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        raise ValueError("specialist input requires evidence references")
    refs = []
    seen = set()
    for item in evidence_refs:
        if not isinstance(item, dict) or set(item) != {"kind", "reference", "sha256"}:
            raise ValueError("evidence references must contain exactly kind, reference and sha256")
        kind, reference, digest = item["kind"], item["reference"], item["sha256"]
        if kind not in {"MARKET_SNAPSHOT", "CONTEXT_EVIDENCE", "SCIENTIFIC_ASSESSMENT"}:
            raise ValueError("unsupported specialist evidence reference kind")
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError("evidence reference identifier is required")
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
            raise ValueError("evidence reference must contain a SHA-256 digest")
        key = (kind, reference)
        if key in seen:
            raise ValueError("duplicate specialist evidence reference")
        seen.add(key)
        refs.append({"kind": kind, "reference": reference, "sha256": digest.lower()})
    if not any(item["kind"] == "MARKET_SNAPSHOT" and
               item["reference"] == snapshot["snapshot_id"] and
               item["sha256"] == snapshot["checksum_sha256"] for item in refs):
        raise ValueError("input must reference the exact stored market snapshot")
    refs.sort(key=lambda item: (item["kind"], item["reference"]))
    manifest = {
        "contract_version": INPUT_CONTRACT_VERSION,
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_sha256": snapshot["checksum_sha256"],
        "snapshot_timestamp": snapshot["source_timestamp"],
        "symbol": snapshot["symbol"],
        "timeframe": snapshot["timeframe"],
        "family": family,
        "horizon": horizon,
        "evidence_refs": refs,
        "feature_bundle": _feature_bundle(snapshot),
        "constraints": {
            "evidence_only": True,
            "no_signal_or_order_output": True,
            "abstain_allowed": True,
            "hard_veto_authority": False,
            "numeric_confidence_allowed": False,
            "raw_market_data_must_not_be_repeated": True,
        },
    }
    manifest["request_sha256"] = canonical_sha256(manifest)
    return manifest


def validate_specialist_output(output: dict, manifest: dict,
                               approved_providers: set[str],
                               verified_calibration_refs: set[str] | None = None) -> dict:
    if not isinstance(output, dict) or set(output) != OUTPUT_KEYS:
        raise ValueError("specialist output does not match the exact versioned schema")
    if output["contract_version"] != CONTRACT_VERSION:
        raise ValueError("unsupported specialist output contract version")
    for key in ("specialist_id", "provider_id", "model_id", "model_version"):
        if not isinstance(output[key], str) or not output[key].strip():
            raise ValueError(f"{key} must be a non-empty string")
    if output["provider_id"] not in approved_providers:
        raise ValueError("specialist provider is not operator-approved")
    if output["role"] not in ROLES or output["assessment"] not in ASSESSMENTS:
        raise ValueError("specialist role or assessment is invalid")
    for key in ("request_sha256", "snapshot_sha256"):
        value = output[key]
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
            raise ValueError(f"{key} must be a SHA-256 digest")
    if (output["request_sha256"] != manifest["request_sha256"] or
        output["snapshot_id"] != manifest["snapshot_id"] or
        output["snapshot_sha256"] != manifest["snapshot_sha256"] or
        output["family"] != manifest["family"] or
        output["horizon"] != manifest["horizon"] or
        output["evidence_refs"] != manifest["evidence_refs"]):
        raise ValueError("specialist output does not match the exact server-built input manifest")
    try:
        as_of = datetime.fromisoformat(str(output["as_of"]).replace("Z", "+00:00"))
        snapshot_time = datetime.fromisoformat(str(manifest["snapshot_timestamp"]).replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("specialist as_of timestamp is invalid") from exc
    if as_of.tzinfo is None or snapshot_time.tzinfo is None:
        raise ValueError("specialist as_of and snapshot timestamps must be timezone-aware")
    if as_of > snapshot_time:
        raise ValueError("specialist as_of must be no later than the snapshot")
    confidence = output["confidence"]
    calibration_status = output["calibration_status"]
    verified_calibration_refs = verified_calibration_refs or set()
    calibration_ref = output["calibration_ref"]
    if calibration_status == "CALIBRATED":
        if (isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or
            not math.isfinite(confidence) or not 0 <= confidence <= 1 or
            not isinstance(calibration_ref, str) or not calibration_ref.strip() or
            calibration_ref not in {
                item["sha256"] for item in manifest["evidence_refs"]
                if item["kind"] == "SCIENTIFIC_ASSESSMENT"
            } or calibration_ref not in verified_calibration_refs):
            raise ValueError("calibrated confidence requires a finite probability and verified scientific-assessment calibration reference")
    elif calibration_status == "UNCALIBRATED":
        if confidence is not None or calibration_ref is not None:
            raise ValueError("uncalibrated specialist output must not publish numeric confidence")
    else:
        raise ValueError("calibration_status must be CALIBRATED or UNCALIBRATED")
    if output["assessment"] == "ABSTAIN":
        if not isinstance(output["abstain_reason"], str) or not output["abstain_reason"].strip():
            raise ValueError("ABSTAIN requires an explicit abstain_reason")
    elif output["abstain_reason"] is not None:
        raise ValueError("abstain_reason is only valid for ABSTAIN")
    for key in ("findings", "dissent", "assumptions"):
        value = output[key]
        if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
            raise ValueError(f"{key} must be a list of non-empty strings")
        if len(value) > 50 or any(len(item) > 2000 for item in value):
            raise ValueError(f"{key} exceeds the specialist contract size limits")
    latency = output["latency_ms"]
    cost = output["cost_usd"]
    if isinstance(latency, bool) or not isinstance(latency, int) or latency < 0:
        raise ValueError("latency_ms must be a non-negative integer")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost < 0:
        raise ValueError("cost_usd must be finite and non-negative")
    clean = dict(output)
    clean["confidence"] = float(confidence) if confidence is not None else None
    clean["cost_usd"] = float(cost)
    clean["as_of"] = as_of.isoformat()
    return clean
