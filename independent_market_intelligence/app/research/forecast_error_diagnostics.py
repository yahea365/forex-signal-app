"""Convert immutable forecast path outcomes into context-isolated need diagnostics."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.research.performance_memory import FAMILIES, SYMBOLS, SESSIONS


def build_forecast_error_diagnostics(outcomes: list[dict[str, Any]]) -> dict:
    if not isinstance(outcomes, list):
        raise ValueError("forecast outcomes must be a list")
    groups = defaultdict(list)
    scored = 0
    for index, row in enumerate(outcomes):
        if not isinstance(row, dict):
            raise ValueError(f"forecast outcome {index} must be an object")
        hit = row.get("directional_hit")
        if hit is None:
            continue
        if type(hit) is not bool:
            raise ValueError(f"forecast outcome {index} directional_hit must be boolean or null")
        family = str(row.get("family") or "").upper()
        symbol = str(row.get("symbol") or "").upper()
        session = str(row.get("session") or "").upper()
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"forecast outcome {index} has unsupported family, symbol or session")
        regime = str(row.get("market_regime_at_issue") or "UNKNOWN").upper()
        timeframe = str(row.get("timeframe") or "UNKNOWN").upper()
        groups[(family, symbol, session, regime, timeframe)].append(hit)
        scored += 1
    diagnostics = []
    for context, hits in sorted(groups.items()):
        diagnostics.append({
            "family": context[0],
            "symbol": context[1],
            "session": context[2],
            "market_regime_at_issue": context[3],
            "timeframe": context[4],
            "directional_forecast_miss_count": sum(hit is False for hit in hits),
            "directional_forecast_evaluation_count": len(hits),
            "evidence_source": "IMMUTABLE_CLOSED_FORECAST_PATH_LEDGER",
        })
    return {
        "mode": "FORECAST_PATH_ERROR_DIAGNOSTICS",
        "diagnostics": diagnostics,
        "context_count": len(diagnostics),
        "scored_forecast_count": scored,
        "probability_scoring": "NOT_AVAILABLE_NO_CALIBRATED_PROBABILITIES",
        "trading_win_rate": "NOT_INFERRED",
        "promotion": "DISABLED",
    }
