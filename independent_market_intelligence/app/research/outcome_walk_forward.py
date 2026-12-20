from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite, sqrt
from statistics import mean, median, stdev
from typing import Any

from app.research.walk_forward import build_walk_forward_folds
from app.research.outcome_evaluator import APPROVED_PROVENANCE, _wilson


def _group_key(candidate: dict[str, Any]) -> tuple[str, ...]:
    context = candidate.get("market_context") or {}
    if not isinstance(context, dict):
        context = {}
    return (
        str(candidate.get("family", "UNKNOWN")),
        str(candidate.get("symbol", "UNKNOWN")),
        str(candidate.get("timeframe", "UNKNOWN")),
        str(candidate.get("horizon_bars", "UNKNOWN")),
        str(candidate.get("engine_version", "UNKNOWN")),
        str(candidate.get("scanner_version", "UNKNOWN")),
        str(candidate.get("policy_version", "UNKNOWN")),
        str(candidate.get("evaluation_protocol", "LEGACY_OR_UNSPECIFIED")),
        str(context.get("regime", "UNKNOWN")),
        str(context.get("session", "UNKNOWN")),
    )


def evaluate_candidate_walk_forward(
    samples: list[dict[str, Any]],
    *,
    n_splits: int = 3,
    min_train_size: int = 30,
    test_size: int = 10,
    embargo_seconds: float = 0,
    min_eligible_outcomes: int = 30,
    min_independent_date_clusters: int = 10,
) -> dict[str, Any]:
    """Evaluate only preregistered candidate outcomes assigned to each temporal test fold.

    This is a descriptive ledger evaluator, not model fitting or scientific approval.
    """
    for name, value in (("min_eligible_outcomes", min_eligible_outcomes),
                        ("min_independent_date_clusters", min_independent_date_clusters)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if isinstance(embargo_seconds, bool) or not isinstance(embargo_seconds, (int, float)) or not isfinite(embargo_seconds) or embargo_seconds < 0:
        raise ValueError("embargo_seconds must be finite and non-negative")

    partition = build_walk_forward_folds(
        samples, n_splits=n_splits, min_train_size=min_train_size,
        test_size=test_size,
        embargo=__import__("datetime").timedelta(seconds=float(embargo_seconds)),
    )
    candidates: dict[str, dict[str, Any]] = {}
    outcomes: dict[str, dict[str, Any] | None] = {}
    for sample in samples:
        candidate = sample.get("candidate", sample)
        cid = candidate["candidate_id"]
        candidates[cid] = candidate
        outcomes[cid] = sample.get("outcome")

    fold_results = []
    for fold in partition["folds"]:
        grouped: dict[tuple[str, ...], dict[str, Any]] = {}
        for cid in fold["test_candidate_ids"]:
            candidate = candidates[cid]
            key = _group_key(candidate)
            group = grouped.setdefault(key, {
                "family": key[0], "symbol": key[1], "timeframe": key[2],
                "horizon_bars": key[3], "engine_version": key[4],
                "scanner_version": key[5], "policy_version": key[6],
                "evaluation_protocol": key[7], "regime": key[8], "session": key[9],
                "test_candidate_count": 0, "resolved_count": 0, "pending_count": 0,
                "abstention_count": 0, "ambiguous_count": 0,
                "unverified_provenance_count": 0, "invalid_outcome_count": 0,
                "_returns": [], "_dates": set(),
            })
            group["test_candidate_count"] += 1
            outcome = outcomes[cid]
            if outcome is None:
                group["pending_count"] += 1
                continue
            if outcome.get("status") == "ABSTENTION_OUTCOME_RECORDED":
                group["abstention_count"] += 1
                continue
            if outcome.get("status") == "AMBIGUOUS_INTRABAR_UNRESOLVED":
                group["ambiguous_count"] += 1
                continue
            if outcome.get("status") != "RESOLVED":
                group["invalid_outcome_count"] += 1
                continue
            group["resolved_count"] += 1
            declared = candidate.get("evaluation_protocol")
            resolved = outcome.get("resolution_method")
            if declared and resolved and declared != resolved:
                group["invalid_outcome_count"] += 1
                continue
            decision_provenance = (candidate.get("data_provenance") or {}).get("status")
            outcome_provenance = (outcome.get("outcome_data_provenance") or {}).get("status")
            if decision_provenance != APPROVED_PROVENANCE or outcome_provenance != APPROVED_PROVENANCE:
                group["unverified_provenance_count"] += 1
                continue
            value = outcome.get("net_return_bps")
            direction_correct = outcome.get("direction_correct")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not isinstance(direction_correct, bool):
                group["invalid_outcome_count"] += 1
                continue
            exit_time = outcome.get("exit_timestamp")
            if not isinstance(exit_time, str):
                group["invalid_outcome_count"] += 1
                continue
            try:
                dt = datetime.fromisoformat(exit_time.replace("Z", "+00:00"))
                if dt.tzinfo is None or dt.utcoffset() is None:
                    raise ValueError("timezone required")
            except ValueError:
                group["invalid_outcome_count"] += 1
                continue
            group["_returns"].append(float(value))
            group["_dates"].add(dt.astimezone(timezone.utc).date().isoformat())

        rendered = []
        for key in sorted(grouped):
            group = grouped[key]
            values = group.pop("_returns")
            dates = group.pop("_dates")
            n = len(values)
            wins = sum(value > 0 for value in values)
            losses = sum(value < 0 for value in values)
            flats = n - wins - losses
            avg = mean(values) if n else None
            se = stdev(values) / (n ** 0.5) if n > 1 else None
            if n < min_eligible_outcomes:
                status = "INSUFFICIENT_SAMPLE"
            elif len(dates) < min_independent_date_clusters:
                status = "INSUFFICIENT_INDEPENDENT_DATE_CLUSTERS"
            else:
                status = "DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW"
            rendered.append({
                **group, "eligible_outcome_count": n, "wins": wins,
                "losses": losses, "flat_outcomes": flats,
                "net_positive_rate": wins / n if n else None,
                "net_positive_rate_wilson_95_ci": _wilson(wins, n),
                "mean_net_return_bps": avg,
                "mean_net_return_normal_95_ci_bps": [avg - 1.96 * se, avg + 1.96 * se] if se is not None else None,
                "median_net_return_bps": median(values) if values else None,
                "independent_exit_date_clusters": len(dates),
                "evaluation_status": status,
                "metrics_semantics": "FOLD_LOCAL_DESCRIPTIVE_ONLY_NOT_CALIBRATED_NOT_A_PROFITABILITY_PROOF",
            })
        fold_results.append({
            "fold": fold["fold"],
            "test_start": fold["test_start"],
            "test_end": fold["test_end"],
            "train_count": fold["train_count"],
            "train_unique_decision_timestamps": fold["train_unique_decision_timestamps"],
            "test_count": fold["test_count"],
            "purged_count": fold["purged_count"],
            "embargoed_count": fold["embargoed_count"],
            "unresolved_training_count": fold["unresolved_training_count"],
            "groups": rendered,
        })

    return {
        "protocol": partition["protocol"],
        "status": "TEMPORAL_FOLD_OUTCOMES_EVALUATED_DESCRIPTIVELY",
        "partition": partition,
        "fold_results": fold_results,
        "scientific_approval": "NOT_GRANTED",
        "automatic_promotion": "DISABLED",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "limitations": [
            "Only outcomes in each fold test partition contribute to that fold's metrics.",
            "The function does not fit or update a predictive model.",
            "Groups remain separate by family, symbol, timeframe, horizon, engine, scanner, policy and outcome protocol.",
            "Unverified provenance, pending, abstention, ambiguous and invalid outcomes remain counted but are excluded from return metrics.",
            "Fold metrics are descriptive and correlated across expanding folds; they are not independent confirmatory replications.",
            "No calibration, causal attribution, economic execution realism or scientific gate is established by this report.",
        ],
    }
