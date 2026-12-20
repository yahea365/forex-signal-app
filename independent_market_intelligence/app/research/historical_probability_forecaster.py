"""Conservative historical baseline forecasts from strictly prior, approved outcomes.

This is a research baseline, not an AI model or a claim of calibrated probability.
It emits nothing until the matching historical sample meets explicit minimums.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any

MODEL_ALGORITHM = "BETA_BINOMIAL_NET_WIN_BASELINE_V1"
MIN_TRAINING_OBSERVATIONS = 200
MIN_CLASS_OBSERVATIONS = 10
MIN_DATE_CLUSTERS = 20
APPROVED_PROVENANCE = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed


def _context(candidate: dict) -> dict:
    value = candidate.get("market_context")
    return value if isinstance(value, dict) else {}


def build_historical_probability_forecast(
    ledger: Any,
    *,
    family: str,
    symbol: str,
    session: str,
    decision_time: str,
) -> dict | None:
    """Return a prior-only empirical baseline forecast, or None when evidence is thin.

    Training outcomes must have been registered, resolved, and observed before the
    current decision. Both decision and outcome provenance must be approved.
    The estimator is Beta(1,1)-smoothed historical net-profit frequency.
    """
    if family not in {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}:
        raise ValueError("unknown research family")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol is required")
    if not isinstance(session, str) or not session.strip():
        raise ValueError("session is required")
    decision_at = _time(decision_time, "decision_time")
    decision_utc = decision_at.astimezone(timezone.utc)
    # Freeze training data at the start of the UTC calendar month so one
    # model version is evaluated across many forecasts, not re-versioned
    # after every newly resolved trade.
    cutoff = datetime(decision_utc.year, decision_utc.month, 1, tzinfo=timezone.utc)
    integrity = ledger.verify()
    if not isinstance(integrity, dict) or integrity.get("valid") is not True:
        raise RuntimeError("outcome ledger integrity verification failed")

    pair_reader = getattr(ledger, "candidate_outcome_events", None)
    events = pair_reader() if callable(pair_reader) else ledger.all_events()
    candidates: dict[str, dict] = {}
    candidate_events: dict[str, dict] = {}
    outcomes: dict[str, dict] = {}
    outcome_events: dict[str, dict] = {}
    for event in events:
        event_type = event.get("event_type")
        candidate_id = event.get("candidate_id")
        payload = event.get("payload")
        if not isinstance(candidate_id, str) or not isinstance(payload, dict):
            raise RuntimeError("outcome ledger contains malformed event data")
        if event_type == "CANDIDATE_REGISTERED":
            if candidate_id in candidates:
                raise RuntimeError("duplicate candidate registration")
            candidates[candidate_id] = payload
            candidate_events[candidate_id] = event
        elif event_type == "OUTCOME_RESOLVED":
            if candidate_id in outcomes:
                raise RuntimeError("duplicate outcome resolution")
            outcomes[candidate_id] = payload
            outcome_events[candidate_id] = event
        else:
            raise RuntimeError("unsupported outcome event type")

    rows = []
    for candidate_id, candidate in candidates.items():
        outcome = outcomes.get(candidate_id)
        if outcome is None or outcome.get("status") != "RESOLVED":
            continue
        if candidate.get("family") != family or candidate.get("symbol") != symbol:
            continue
        prediction = candidate.get("prediction")
        if not isinstance(prediction, dict) or prediction.get("direction") not in {"BUY", "SELL"}:
            continue
        candidate_provenance = candidate.get("data_provenance")
        outcome_provenance = outcome.get("outcome_data_provenance")
        if not isinstance(candidate_provenance, dict) or candidate_provenance.get("status") != APPROVED_PROVENANCE:
            continue
        if not isinstance(outcome_provenance, dict) or outcome_provenance.get("status") != APPROVED_PROVENANCE:
            continue
        try:
            candidate_time = _time(candidate.get("decision_time"), "training candidate decision_time")
            registered_at = _time(candidate_events[candidate_id].get("created_at"),
                                  "candidate event created_at")
            exit_time = _time(outcome.get("exit_timestamp"), "training outcome exit_timestamp")
            resolved_at = _time(outcome_events[candidate_id].get("created_at"),
                                "outcome event created_at")
        except (TypeError, ValueError, OverflowError):
            # One malformed immutable record must not poison otherwise valid training pairs.
            continue
        candidate_seq = candidate_events[candidate_id].get("seq")
        outcome_seq = outcome_events[candidate_id].get("seq")
        if candidate_time > registered_at or registered_at > exit_time or resolved_at < exit_time:
            continue
        if (isinstance(candidate_seq, int) and isinstance(outcome_seq, int)
                and candidate_seq >= outcome_seq):
            continue
        if (candidate_time >= cutoff or registered_at >= cutoff
                or exit_time >= cutoff or resolved_at >= cutoff):
            continue
        net = outcome.get("net_return_bps")
        if isinstance(net, bool) or not isinstance(net, (int, float)) or not math.isfinite(float(net)):
            continue
        rows.append({
            "candidate_id": candidate_id,
            "decision_time": candidate_time.isoformat(),
            "date_cluster": candidate_time.astimezone(timezone.utc).date().isoformat(),
            "exit_timestamp": exit_time.isoformat(),
            "net_return_bps": float(net),
            "session": str(_context(candidate).get("session", "UNKNOWN")),
        })

    # Prefer the narrowest adequately powered stratum; back off only within
    # the same family and symbol. No cross-family or cross-symbol pooling.
    scopes = (
        ("FAMILY_SYMBOL_SESSION", lambda row: row["session"] == session),
        ("FAMILY_SYMBOL", lambda row: True),
    )
    selected = None
    selected_scope = None
    for scope, predicate in scopes:
        eligible = [row for row in rows if predicate(row)]
        positives = sum(row["net_return_bps"] > 0 for row in eligible)
        negatives = sum(row["net_return_bps"] <= 0 for row in eligible)
        clusters = {row["date_cluster"] for row in eligible}
        if (len(eligible) >= MIN_TRAINING_OBSERVATIONS
                and positives >= MIN_CLASS_OBSERVATIONS
                and negatives >= MIN_CLASS_OBSERVATIONS
                and len(clusters) >= MIN_DATE_CLUSTERS):
            selected, selected_scope = eligible, scope
            break
    if selected is None:
        return None

    selected.sort(key=lambda row: (row["decision_time"], row["candidate_id"]))
    wins = sum(row["net_return_bps"] > 0 for row in selected)
    count = len(selected)
    training_hash = hashlib.sha256(
        json.dumps(selected, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    version_material = {
        "algorithm": MODEL_ALGORITHM,
        "family": family,
        "symbol": symbol,
        "scope": selected_scope,
        "training_data_sha256": training_hash,
    }
    model_version = hashlib.sha256(
        json.dumps(version_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    probability = (wins + 1.0) / (count + 2.0)
    return {
        "probability": probability,
        "model_id": f"imi.empirical_net_profit_baseline.{family.lower()}.{symbol.lower()}",
        "model_version": model_version,
        "target": "NET_PROFIT",
        "generated_at": decision_at.isoformat(),
        "estimator": MODEL_ALGORITHM,
        "training_sample_count": count,
        "training_positive_count": wins,
        "training_nonpositive_count": count - wins,
        "training_date_clusters": len({row["date_cluster"] for row in selected}),
        "training_cutoff": cutoff.isoformat(),
        "training_scope": selected_scope,
        "training_data_sha256": training_hash,
        "calibration_status": "NOT_CALIBRATED",
        "scientific_status": "RESEARCH_BASELINE_ONLY",
    }
