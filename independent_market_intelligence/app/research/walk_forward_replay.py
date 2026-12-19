"""Deterministic, prequential walk-forward replay for frozen declarative tool specs.

The replay uses only allow-listed DSL rules and prior resolved observations for
probability calibration. It does not fit on future labels, generate live signals,
promote tools, or execute trades.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from datetime import datetime
from math import isfinite

from app.research.tool_invention import evaluate_tool_spec, DSL_VERSION
from app.research.tool_evidence_evaluator import evaluate_tool_evidence


_COST_KEYS = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _aware(value, name):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be timezone-aware ISO-8601 text")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be timezone-aware ISO-8601 text") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware ISO-8601 text")
    return dt


def _validate_spec(spec, name):
    if not isinstance(spec, dict) or spec.get("dsl_version") != DSL_VERSION:
        raise ValueError(f"{name} must be a frozen {DSL_VERSION} specification")
    if not isinstance(spec.get("tool_id"), str) or not spec["tool_id"].strip():
        raise ValueError(f"{name}.tool_id is required")
    if not isinstance(spec.get("required_features"), list) or not spec["required_features"]:
        raise ValueError(f"{name}.required_features is required")
    fingerprint_payload = {
        "dsl_version": spec.get("dsl_version"),
        "family": spec.get("family"),
        "session": spec.get("session"),
        "market_regime": spec.get("market_regime"),
        "tool_name": spec.get("tool_name"),
        "required_features": spec.get("required_features"),
        "buy_rules": spec.get("buy_rules"),
        "sell_rules": spec.get("sell_rules"),
    }
    canonical = json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":"))
    expected_id = "IMI-" + sha256(canonical.encode()).hexdigest()[:16].upper()
    if spec.get("tool_id") != expected_id:
        raise ValueError(f"{name} tool_id does not match its frozen DSL fingerprint")


def _calibrated_probability(direction, history, global_history):
    """P(up move | this tool's prior direction), estimated strictly prequentially."""
    if direction == "WAIT":
        positives, total = global_history
    else:
        positives, total = history[direction]
    # Jeffreys/Laplace-style smoothing prevents 0/1 probabilities on small samples.
    return (positives + 1.0) / (total + 2.0)


def replay_tool_specs(payload: dict) -> dict:
    """Replay two frozen DSL tools against chronological OOS cases and calculate TQI."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    candidate = payload.get("candidate_spec")
    incumbent = payload.get("incumbent_spec")
    _validate_spec(candidate, "candidate_spec")
    _validate_spec(incumbent, "incumbent_spec")
    if candidate["tool_id"] == incumbent["tool_id"]:
        raise ValueError("candidate and incumbent tool IDs must differ")
    for key in ("preregistration_id", "data_snapshot_id"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise ValueError(f"{key} is required")
    observations = payload.get("observations")
    if not isinstance(observations, list) or not 100 <= len(observations) <= 50000:
        raise ValueError("observations must contain between 100 and 50000 chronological OOS rows")

    histories = {
        "candidate": defaultdict(lambda: [0, 0]),
        "incumbent": defaultdict(lambda: [0, 0]),
    }
    global_histories = {"candidate": [0, 0], "incumbent": [0, 0]}
    evidence_rows = []
    probability_trace = []
    previous_end = None
    fold_order = []
    for index, obs in enumerate(observations):
        if not isinstance(obs, dict):
            raise ValueError(f"observations[{index}] must be an object")
        if obs.get("is_oos") is not True:
            raise ValueError(f"observations[{index}] must explicitly set is_oos=true")
        issued = _aware(obs.get("issued_at"), f"observations[{index}].issued_at")
        resolved = _aware(obs.get("resolved_at"), f"observations[{index}].resolved_at")
        if resolved <= issued or (previous_end is not None and issued <= previous_end):
            raise ValueError("observations must be chronological with non-overlapping outcome intervals")
        previous_end = resolved
        fold = obs.get("fold_id")
        if not isinstance(fold, str) or not fold.strip():
            raise ValueError(f"observations[{index}].fold_id is required")
        if not fold_order or fold_order[-1] != fold:
            if fold in fold_order:
                raise ValueError("fold IDs must be contiguous and chronological")
            fold_order.append(fold)
        features = obs.get("features")
        if not isinstance(features, dict):
            raise ValueError(f"observations[{index}].features must be an object")
        realized = _number(obs.get("realized_return_bps"), f"observations[{index}].realized_return_bps")
        if realized == 0:
            raise ValueError("realized_return_bps cannot be zero; define a consistent outcome threshold upstream")
        outcome = 1 if realized > 0 else 0
        directions = {}
        probabilities = {}
        for role, spec in (("candidate", candidate), ("incumbent", incumbent)):
            evaluated = evaluate_tool_spec(spec, features)
            direction = evaluated["direction"]
            directions[role] = direction
            probabilities[role] = _calibrated_probability(
                direction, histories[role], global_histories[role]
            )
        costs = {}
        for key in _COST_KEYS:
            costs[key] = _number(obs.get(key), f"observations[{index}].{key}")
            if costs[key] < 0:
                raise ValueError(f"{key} must be non-negative")
        candidate_gross = realized if directions["candidate"] == "BUY" else (
            -realized if directions["candidate"] == "SELL" else 0.0
        )
        incumbent_gross = realized if directions["incumbent"] == "BUY" else (
            -realized if directions["incumbent"] == "SELL" else 0.0
        )
        if index < 10:
            probability_trace.append({
                "event_id": obs.get("event_id"),
                "candidate_direction": directions["candidate"],
                "candidate_probability_up": probabilities["candidate"],
                "incumbent_direction": directions["incumbent"],
                "incumbent_probability_up": probabilities["incumbent"],
                "calibration_uses_current_label": False,
            })
        evidence_rows.append({
            "event_id": obs.get("event_id"),
            "is_oos": True,
            "issued_at": obs["issued_at"],
            "resolved_at": obs["resolved_at"],
            "fold_id": fold,
            "outcome": outcome,
            "candidate_probability": probabilities["candidate"],
            "baseline_probability": probabilities["incumbent"],
            "candidate_active": directions["candidate"] in {"BUY", "SELL"},
            "baseline_active": directions["incumbent"] in {"BUY", "SELL"},
            "candidate_gross_return_bps": candidate_gross,
            "baseline_gross_return_bps": incumbent_gross,
            **costs,
        })
        # Update calibration only after both forecasts have been emitted and the label resolved.
        for role in ("candidate", "incumbent"):
            direction = directions[role]
            if direction in {"BUY", "SELL"}:
                histories[role][direction][0] += outcome
                histories[role][direction][1] += 1
            global_histories[role][0] += outcome
            global_histories[role][1] += 1

    evidence = {
        "candidate_id": candidate["tool_id"],
        "incumbent_id": incumbent["tool_id"],
        "preregistration_id": payload["preregistration_id"],
        "data_snapshot_id": payload["data_snapshot_id"],
        "observations": evidence_rows,
    }
    result = evaluate_tool_evidence(evidence)
    result["evidence_source"] = "PREQUENTIAL_WALK_FORWARD_REPLAY_OF_FROZEN_DSL_SPECS"
    result["replay"] = {
        "rows": len(evidence_rows),
        "folds": fold_order,
        "probability_calibration": "prior-only empirical P(up move | prior same-tool direction); updated only after each resolved label",
        "forecast_timing": "features and predictions are evaluated before each observation's realized return is read",
        "execution": "DISABLED",
        "automatic_promotion": "DISABLED",
        "live_data_access": "NONE",
        "prequential_probability_examples": probability_trace,
    }
    return result
