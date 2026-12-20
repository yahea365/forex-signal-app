from __future__ import annotations
from datetime import datetime, timezone
from math import isfinite, sqrt
from statistics import mean, median, stdev
from typing import Any

APPROVED_PROVENANCE = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"


def _wilson(wins: int, n: int, z: float = 1.959963984540054):
    if n <= 0:
        return None
    p = wins / n
    d = 1 + z*z/n
    center = (p + z*z/(2*n))/d
    radius = z*sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return [max(0.0, center-radius), min(1.0, center+radius)]


def _exit_date(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return "UNKNOWN"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return "UNKNOWN"
    if dt.tzinfo is None or dt.utcoffset() is None:
        return "UNKNOWN"
    return dt.astimezone(timezone.utc).date().isoformat()


def _key(candidate: dict[str, Any]) -> tuple:
    context = candidate.get("market_context") or {}
    if not isinstance(context, dict):
        context = {}
    return (
        str(candidate.get("family", "UNKNOWN")),
        str(candidate.get("engine_version", "UNKNOWN")),
        str(candidate.get("scanner_version", "UNKNOWN")),
        str(candidate.get("symbol", "UNKNOWN")),
        str(candidate.get("timeframe", "UNKNOWN")),
        str(candidate.get("evaluation_protocol", "LEGACY_OR_UNSPECIFIED")),
        int(candidate.get("horizon_bars", 0) or 0),
        str(context.get("regime", "UNKNOWN")),
        str(context.get("session", "UNKNOWN")),
    )


def evaluate_outcome_performance(ledger, *, min_trades: int = 30,
                                 min_independent_date_clusters: int = 10) -> dict[str, Any]:
    """Provenance-filtered descriptive evaluation; it never approves or promotes."""
    if isinstance(min_trades, bool) or not isinstance(min_trades, int) or min_trades < 1:
        raise ValueError("min_trades must be a positive integer")
    if (isinstance(min_independent_date_clusters, bool)
            or not isinstance(min_independent_date_clusters, int)
            or min_independent_date_clusters < 1):
        raise ValueError("min_independent_date_clusters must be a positive integer")
    integrity = ledger.verify()
    if not integrity.get("valid"):
        raise RuntimeError("outcome ledger integrity verification failed")
    candidates = ledger.all_events("CANDIDATE_REGISTERED")
    outcomes = {e["candidate_id"]: e["payload"]
                for e in ledger.all_events("OUTCOME_RESOLVED")}
    groups: dict[tuple, dict[str, Any]] = {}
    summary = {"candidate_count": len(candidates), "resolved_count": 0,
               "pending_count": 0, "abstention_count": 0, "ambiguous_count": 0,
               "eligible_outcome_count": 0,
               "excluded_unverified_provenance": 0, "invalid_outcome_count": 0}
    for event in candidates:
        candidate = event["payload"]
        key = _key(candidate)
        g = groups.setdefault(key, {
            "family": key[0], "engine_version": key[1], "scanner_version": key[2],
            "symbol": key[3], "timeframe": key[4],
            "evaluation_protocol": key[5], "horizon_bars": key[6],
            "regime": key[7], "session": key[8],
            "candidate_count": 0, "resolved_count": 0, "pending_count": 0,
            "abstention_count": 0, "ambiguous_count": 0, "excluded_unverified_provenance": 0,
            "invalid_outcome_count": 0, "_values": [], "_directional": [], "_dates": set(),
        })
        g["candidate_count"] += 1
        outcome = outcomes.get(event["candidate_id"])
        if outcome is None:
            g["pending_count"] += 1
            summary["pending_count"] += 1
            continue
        g["resolved_count"] += 1
        summary["resolved_count"] += 1
        if outcome.get("status") == "ABSTENTION_OUTCOME_RECORDED":
            g["abstention_count"] += 1
            summary["abstention_count"] += 1
            continue
        if outcome.get("status") == "AMBIGUOUS_INTRABAR_UNRESOLVED":
            g["ambiguous_count"] += 1
            summary["ambiguous_count"] += 1
            continue
        if outcome.get("status") != "RESOLVED":
            g["invalid_outcome_count"] += 1
            summary["invalid_outcome_count"] += 1
            continue
        declared_protocol = candidate.get("evaluation_protocol")
        resolved_protocol = outcome.get("resolution_method")
        if declared_protocol and resolved_protocol and declared_protocol != resolved_protocol:
            g["invalid_outcome_count"] += 1
            summary["invalid_outcome_count"] += 1
            continue
        dp = (candidate.get("data_provenance") or {}).get("status")
        op = (outcome.get("outcome_data_provenance") or {}).get("status")
        if dp != APPROVED_PROVENANCE or op != APPROVED_PROVENANCE:
            g["excluded_unverified_provenance"] += 1
            summary["excluded_unverified_provenance"] += 1
            continue
        value = outcome.get("net_return_bps")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            g["invalid_outcome_count"] += 1
            summary["invalid_outcome_count"] += 1
            continue
        directional_correct = outcome.get("direction_correct")
        if not isinstance(directional_correct, bool):
            g["invalid_outcome_count"] += 1
            summary["invalid_outcome_count"] += 1
            continue
        g["_values"].append(float(value))
        g["_directional"].append(directional_correct)
        g["_dates"].add(_exit_date(outcome.get("exit_timestamp")))
        summary["eligible_outcome_count"] += 1

    rendered = []
    for key in sorted(groups):
        g = groups[key]
        values, dates = g.pop("_values"), g.pop("_dates")
        directional = g.pop("_directional")
        n = len(values)
        wins = sum(v > 0 for v in values)
        losses = sum(v < 0 for v in values)
        flats = n - wins - losses
        avg = mean(values) if n else None
        se = stdev(values)/sqrt(n) if n > 1 else None
        mean_ci = [avg-1.96*se, avg+1.96*se] if avg is not None and se is not None else None
        gross_wins = sum(v for v in values if v > 0)
        gross_losses = abs(sum(v for v in values if v < 0))
        if n < min_trades:
            status = "INSUFFICIENT_SAMPLE"
        elif len(dates) < min_independent_date_clusters:
            status = "INSUFFICIENT_INDEPENDENT_DATE_CLUSTERS"
        else:
            status = "DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW"
        rendered.append({
            **g, "eligible_outcome_count": n, "wins": wins, "losses": losses,
            "flat_outcomes": flats, "hit_rate": wins/n if n else None,
            "net_positive_rate": wins/n if n else None,
            "hit_rate_wilson_95_ci": _wilson(wins, n),
            "directionally_correct": sum(directional),
            "directional_accuracy": sum(directional)/len(directional) if directional else None,
            "directional_accuracy_wilson_95_ci": _wilson(sum(directional), len(directional)),
            "mean_net_return_bps": avg, "mean_net_return_normal_95_ci_bps": mean_ci,
            "median_net_return_bps": median(values) if values else None,
            "profit_factor": gross_wins/gross_losses if gross_losses > 0 else None,
            "independent_exit_date_clusters": len(dates),
            "evaluation_status": status,
            "metrics_semantics": "DESCRIPTIVE_ONLY_NOT_CALIBRATED_NOT_A_PROFITABILITY_PROOF",
        })
    return {
        "evaluation_scope": "PROVENANCE_FILTERED_REALIZED_OUTCOMES",
        "summary": summary, "groups": rendered,
        "thresholds": {"minimum_eligible_outcomes": min_trades,
                       "minimum_independent_exit_date_clusters": min_independent_date_clusters},
        "uncertainty_method": {
            "net_positive_rate": "Wilson score interval, 95%",
            "directional_accuracy": "Wilson score interval, 95%; direction correctness before transaction costs",
            "mean_net_return": "Normal approximation using sample standard deviation, 95%; descriptive only",
        },
        "limitations": [
            "Unverified decision or outcome provenance is excluded from performance metrics.",
            "ABSTAIN outcomes are counted separately and receive no fabricated trade return.",
            "Pending, invalid, rejected and late records remain in the ledger.",
            "Grouping is descriptive and does not establish causality or predictive calibration.",
            "Fixed-horizon outcomes do not model stop/target path, intrabar ordering, fill quality or live execution.",
            "No scientific gate is passed by this report; independent review remains mandatory.",
        ],
        "scientific_approval": "NOT_GRANTED", "automatic_promotion": "DISABLED",
        "signal_emission": "DISABLED", "trading": "DISABLED",
        "ledger_integrity": integrity,
    }
