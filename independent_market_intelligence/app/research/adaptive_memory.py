"""Context-isolated adaptive memory derived only from closed forecast outcomes.

This is directional forecast research, not a trade ledger or a live policy updater.
Missing issue-time context remains UNKNOWN; it is never reconstructed from outcomes.
"""
from __future__ import annotations

from collections import defaultdict
from math import sqrt
from statistics import mean
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}
DIRECTIONS = {"UP", "DOWN", "FLAT"}
UNKNOWN = "UNKNOWN"
SPECIALIST_IDS = {
    "PRICE_STRUCTURE", "MACROECONOMICS", "NEWS_AND_EVENTS",
    "LIQUIDITY_MICROSTRUCTURE", "QUANTITATIVE_STATISTICS",
    "ADAPTIVE_MARKET_BEHAVIOR",
    "IMI_FINAL_EVIDENCE_ARBITER",
}


def _wilson_interval(hits: int, n: int, z: float = 1.96) -> list[float] | None:
    if n <= 0:
        return None
    p = hits / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    margin = z * sqrt((p * (1.0 - p) / n) + z * z / (4.0 * n * n)) / denom
    return [round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)]


def _context_value(row: dict[str, Any], key: str) -> str:
    value = row.get(key)
    if value is None or str(value).strip() == "":
        return UNKNOWN
    return str(value).strip().upper()


def summarize_adaptive_memory(
    outcomes: list[dict[str, Any]],
    min_sample: int = 30,
) -> dict:
    """Summarize closed directional forecasts by their immutable issue-time context.

    The grouping dimensions are specialist, family, pair, session, timeframe, horizon,
    regime and behavior. Missing historical context is explicitly grouped as UNKNOWN.
    Outcomes without an issue-time directional forecast are excluded from scoring.
    """
    if not isinstance(outcomes, list):
        raise ValueError("outcomes must be a list")
    if isinstance(min_sample, bool) or not isinstance(min_sample, int) or min_sample < 30:
        raise ValueError("min_sample must be an integer of at least 30")

    groups: dict[tuple, list[dict]] = defaultdict(list)
    activity: dict[tuple, dict[str, int]] = defaultdict(lambda: {"issued": 0, "abstentions": 0, "directional": 0})
    ignored = 0
    for index, row in enumerate(outcomes):
        if not isinstance(row, dict):
            raise ValueError(f"outcome {index} must be an object")
        family = _context_value(row, "family")
        symbol = _context_value(row, "symbol")
        session = _context_value(row, "session")
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"outcome {index} has unsupported family, symbol or session")
        expected = _context_value(row, "expected_path_direction")
        realized = _context_value(row, "realized_path_direction")
        horizon = row.get("horizon_bars")
        if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
            raise ValueError(f"outcome {index} has invalid horizon_bars")
        specialist_id = _context_value(row, "specialist_id")
        if specialist_id != UNKNOWN and specialist_id not in SPECIALIST_IDS:
            raise ValueError(f"outcome {index} has an unregistered specialist_id")
        key = (
            _context_value(row, "decision_owner"), specialist_id, family, symbol, session,
            _context_value(row, "timeframe"),
            horizon,
            _context_value(row, "market_regime_at_issue"),
            _context_value(row, "market_behavior_at_issue"),
        )
        activity[key]["issued"] += 1
        is_abstention = bool(row.get("specialist_abstained", False)) or expected == UNKNOWN
        if is_abstention:
            activity[key]["abstentions"] += 1
        else:
            if expected not in DIRECTIONS or realized not in DIRECTIONS:
                raise ValueError(f"outcome {index} has invalid directional labels")
            activity[key]["directional"] += 1
            groups[key].append(row)
        if expected == UNKNOWN:
            ignored += 1

    reports = []
    for key, rows in sorted(groups.items()):
        hits = sum(1 for row in rows
                   if _context_value(row, "expected_path_direction") ==
                   _context_value(row, "realized_path_direction"))
        misses = len(rows) - hits
        moves = [float(row["terminal_move_bps"]) for row in rows
                 if isinstance(row.get("terminal_move_bps"), (int, float))
                 and not isinstance(row.get("terminal_move_bps"), bool)]
        n = len(rows)
        sufficient = n >= min_sample
        reports.append({
            "scope": {
                "decision_owner": key[0], "specialist_id": key[1],
                "family": key[2], "symbol": key[3], "session": key[4],
                "timeframe": key[5], "horizon_bars": key[6],
                "market_regime_at_issue": key[7],
                "market_behavior_at_issue": key[8],
            },
            "closed_directional_forecasts": n,
            "directional_hits": hits,
            "directional_misses": misses,
            "directional_hit_rate_descriptive": round(hits / n, 4) if n else None,
            "wilson_95_interval": _wilson_interval(hits, n),
            "mean_terminal_move_bps": round(mean(moves), 4) if moves else None,
            "sample_sufficient_for_review": sufficient,
            "review_status": "ELIGIBLE_FOR_SHADOW_RESEARCH_REVIEW" if sufficient
                else "DESCRIPTIVE_ONLY_INSUFFICIENT_SAMPLE",
            "policy_update": "DISABLED",
            "promotion": "DISABLED",
        })

    activity_reports = []
    for key, counts in sorted(activity.items()):
        issued = counts["issued"]
        activity_reports.append({
            "scope": {
                "decision_owner": key[0], "specialist_id": key[1],
                "family": key[2], "symbol": key[3], "session": key[4],
                "timeframe": key[5], "horizon_bars": key[6],
                "market_regime_at_issue": key[7],
                "market_behavior_at_issue": key[8],
            },
            "closed_specialist_forecasts": issued,
            "directional_forecasts": counts["directional"],
            "abstentions": counts["abstentions"],
            "abstention_rate_descriptive": round(counts["abstentions"] / issued, 4) if issued else None,
            "policy_update": "DISABLED",
        })

    return {
        "mode": "ADAPTIVE_DIRECTIONAL_MEMORY_SHADOW_ONLY",
        "source": "CLOSED_FORECAST_OUTCOME_LEDGER",
        "grouping": [
            "decision_owner", "specialist_id", "family", "symbol", "session", "timeframe", "horizon_bars",
            "market_regime_at_issue", "market_behavior_at_issue",
        ],
        "groups": reports,
        "group_count": len(reports),
        "specialist_activity": activity_reports,
        "specialist_activity_group_count": len(activity_reports),
        "scored_directional_forecasts": sum(len(rows) for rows in groups.values()),
        "ignored_without_issue_time_direction": ignored,
        "unknown_context_policy": "Missing historical issue-time context remains UNKNOWN; no outcome-derived backfill.",
        "interpretation": "Directional forecast hit rate is not executable-trade win rate or profitability.",
        "promotion": "DISABLED",
        "policy": "No cross-context borrowing, automatic threshold changes, model updates, or promotion.",
    }
