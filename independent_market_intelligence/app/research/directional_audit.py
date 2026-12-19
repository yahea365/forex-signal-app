"""Research-grade directional forecast audit; not trade win-rate or promotion evidence.

Consumes immutable closed-path outcomes from forecast_outcome_ledger and keeps
family/symbol/session scopes isolated. All reports are descriptive until
chronological OOS, economic-cost and independent scientific gates are passed.
"""
from __future__ import annotations

from collections import defaultdict
from math import sqrt
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}
DIRECTIONS = {"UP", "DOWN", "FLAT"}


def _wilson(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = hits / n
    den = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / den
    margin = z * sqrt((p * (1 - p) / n) + z * z / (4 * n * n)) / den
    return round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)


def summarize_directional_outcomes(
    outcomes: list[dict[str, Any]], min_sample: int = 100
) -> dict:
    """Summarize forecast direction hits from closed path labels by isolated scope.

    This measures direction-label agreement only. It is not a trading win rate,
    calibrated probability, economic expectancy, or causal proof.
    """
    if not isinstance(outcomes, list):
        raise ValueError("outcomes must be a list")
    if isinstance(min_sample, bool) or not isinstance(min_sample, int) or min_sample < 30:
        raise ValueError("min_sample must be an integer >= 30")
    groups: dict[tuple[str, str, str, str, str], list[dict]] = defaultdict(list)
    ignored_without_forecast = 0
    for i, row in enumerate(outcomes):
        if not isinstance(row, dict):
            raise ValueError(f"outcome {i} must be an object")
        expected = row.get("expected_path_direction")
        if expected is None:
            ignored_without_forecast += 1
            continue
        family, symbol, session = row.get("family"), row.get("symbol"), row.get("session")
        realized = row.get("realized_path_direction")
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"outcome {i} has unsupported family, symbol or session")
        if expected not in DIRECTIONS or realized not in DIRECTIONS:
            raise ValueError(f"outcome {i} has invalid expected/realized direction")
        hit = row.get("directional_hit")
        if not isinstance(hit, bool) or hit != (expected == realized):
            raise ValueError(f"outcome {i} directional_hit does not match labels")
        regime = str(row.get('market_regime_at_issue') or 'UNKNOWN').upper()
        behavior = str(row.get('market_behavior_at_issue') or 'UNKNOWN').upper()
        if len(regime) > 64 or len(behavior) > 64:
            raise ValueError(f'outcome {i} has oversized regime or behavior label')
        groups[(family, symbol, session, regime, behavior)].append(row)

    reports = []
    for (family, symbol, session, regime, behavior), rows in sorted(groups.items()):
        n = len(rows)
        hits = sum(1 for r in rows if r["directional_hit"])
        misses = n - hits
        rate = hits / n
        enough = n >= min_sample
        reports.append({
            "scope": {"family": family, "symbol": symbol, "session": session, "market_regime_at_issue": regime, "market_behavior_at_issue": behavior},
            "closed_directional_forecasts": n,
            "directional_hits": hits,
            "directional_misses": misses,
            "directional_hit_rate_descriptive": round(rate, 4),
            "wilson_95_interval": list(_wilson(hits, n)),
            "sample_sufficient_for_review": enough,
            "recommendation": ("DESCRIPTIVE_ONLY_INSUFFICIENT_SAMPLE" if not enough
                else "SHADOW_RESEARCH_REVIEW_REQUIRED"),
            "common_miss_categories": sorted({
                str(r.get("directional_error_category"))
                for r in rows if not r["directional_hit"]
            }),
            "threshold_change": 0.0,
            "model_update": "DISABLED",
            "operational_promotion": "DISABLED",
            "interpretation": "Directional path-label hit rate only; not trade win rate or net profitability.",
        })
    return {
        "mode": "CLOSED_FORECAST_DIRECTIONAL_AUDIT",
        "scope_isolation": ["family", "symbol", "session", "market_regime_at_issue", "market_behavior_at_issue"],
        "scored_outcomes": sum(len(rows) for rows in groups.values()),
        "ignored_no_direction_forecast": ignored_without_forecast,
        "group_count": len(reports),
        "groups": reports,
        "minimum_sample": min_sample,
        "policy": "REPORT_EVIDENCE_AND_UNCERTAINTY; NEVER_AUTO_TUNE_OR_PROMOTE",
        "limitations": [
            "Directional agreement does not specify executable entry, stop, target or trade outcome.",
            "OHLC path labels do not establish order flow, market intent or causal mechanism.",
            "No spread, commission, slippage or swap adjustment is present in this audit.",
            "All conclusions require chronological holdout and walk-forward replication.",
        ],
    }
