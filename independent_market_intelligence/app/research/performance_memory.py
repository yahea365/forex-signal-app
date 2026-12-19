"""Isolated descriptive performance memory for shadow research.

This module never changes thresholds or promotes a strategy. It groups closed
observations by family, symbol and session so evidence cannot leak across them.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from math import sqrt
from statistics import mean
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}
DEFAULT_MIN_SAMPLE = 100


def _wilson_interval(wins: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = wins / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = z * sqrt((p * (1 - p) / n) + z * z / (4 * n * n)) / denom
    return (round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4))


def summarize_performance(
    observations: list[dict[str, Any]],
    min_sample: int = DEFAULT_MIN_SAMPLE,
) -> dict:
    """Summarize closed outcomes by family/pair/session; never mutate live policy.

    Each record requires family, symbol, session, accepted, outcome and net_return_bps.
    outcome is WIN, LOSS or BREAKEVEN for accepted trades; rejected candidates may
    use REJECTED_TP / REJECTED_SL and are counted separately from executed outcomes.
    """
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    if not isinstance(min_sample, int) or min_sample < 30:
        raise ValueError("min_sample must be an integer of at least 30")

    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for index, row in enumerate(observations):
        if not isinstance(row, dict):
            raise ValueError(f"observation {index} must be an object")
        family = str(row.get("family", "")).upper()
        symbol = str(row.get("symbol", "")).upper()
        session = str(row.get("session", "")).upper()
        outcome = str(row.get("outcome", "")).upper()
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError(f"observation {index} has an unsupported family, symbol or session")
        if outcome not in {"WIN", "LOSS", "BREAKEVEN", "REJECTED_TP", "REJECTED_SL"}:
            raise ValueError(f"observation {index} has an unsupported outcome")
        accepted = row.get("accepted")
        if not isinstance(accepted, bool):
            raise ValueError(f"observation {index} accepted must be boolean")
        net = row.get("net_return_bps")
        if not isinstance(net, (int, float)) or isinstance(net, bool):
            raise ValueError(f"observation {index} net_return_bps must be numeric")
        if accepted and outcome not in {"WIN", "LOSS", "BREAKEVEN"}:
            raise ValueError(f"observation {index}: accepted trade needs a closed trade outcome")
        if not accepted and outcome not in {"REJECTED_TP", "REJECTED_SL"}:
            raise ValueError(f"observation {index}: rejected candidate needs REJECTED_TP or REJECTED_SL")
        groups[(family, symbol, session)].append(row)

    reports = []
    for (family, symbol, session), rows in sorted(groups.items()):
        accepted_rows = [r for r in rows if r["accepted"]]
        rejected_tp = sum(1 for r in rows if not r["accepted"] and str(r["outcome"]).upper() == "REJECTED_TP")
        rejected_sl = sum(1 for r in rows if not r["accepted"] and str(r["outcome"]).upper() == "REJECTED_SL")
        wins = sum(1 for r in accepted_rows if str(r["outcome"]).upper() == "WIN")
        losses = sum(1 for r in accepted_rows if str(r["outcome"]).upper() == "LOSS")
        n = len(accepted_rows)
        returns = [float(r["net_return_bps"]) for r in accepted_rows]
        win_rate = wins / n if n else None
        expectancy = mean(returns) if returns else None
        interval = _wilson_interval(wins, n)
        enough = n >= min_sample
        if not enough:
            recommendation = "DESCRIPTIVE_ONLY_INSUFFICIENT_SAMPLE"
        elif expectancy is not None and expectancy < 0:
            recommendation = "SHADOW_REVIEW_NEGATIVE_NET_EXPECTANCY"
        else:
            recommendation = "SHADOW_REVIEW_REQUIRED_NO_AUTOMATIC_CHANGE"
        reports.append({
            "key": {"family": family, "symbol": symbol, "session": session},
            "accepted_closed_trades": n,
            "wins": wins,
            "losses": losses,
            "breakeven": n - wins - losses,
            "win_rate": round(win_rate, 4) if win_rate is not None else None,
            "win_rate_wilson_95": list(interval) if interval else None,
            "mean_net_return_bps": round(expectancy, 4) if expectancy is not None else None,
            "rejected_candidates": rejected_tp + rejected_sl,
            "rejected_to_tp": rejected_tp,
            "rejected_to_sl": rejected_sl,
            "sample_sufficient_for_review": enough,
            "recommendation": recommendation,
            "threshold_change": 0.0,
            "promotion": "DISABLED",
        })

    return {
        "mode": "SHADOW_DESCRIPTIVE_PERFORMANCE_MEMORY",
        "grouping": ["family", "symbol", "session"],
        "groups": reports,
        "group_count": len(reports),
        "policy": "No cross-family or cross-pair borrowing; small samples are descriptive only; no automatic threshold changes or promotion.",
        "limitations": [
            "Observations must be closed and net of spread, commission, slippage and swap.",
            "The caller is responsible for chronological out-of-sample separation and data provenance.",
            "This summary is not a calibrated forecast and does not establish causal improvement.",
        ],
    }


class PerformanceMemoryStore:
    """Append-only SQLite ledger for closed trade and rejected-candidate outcomes."""

    def __init__(self, path: str):
        self.path = path
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS performance_observations(
                observation_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                record_json TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_performance_created ON performance_observations(created_at)")

    def add_many(self, observations: list[dict]) -> dict:
        if not isinstance(observations, list):
            raise ValueError("observations must be a list")
        # Validate the entire batch before writing any row.
        summarize_performance(observations, min_sample=30)
        inserted = 0
        with sqlite3.connect(self.path) as db:
            for record in observations:
                canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                identity = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                cursor = db.execute(
                    "INSERT OR IGNORE INTO performance_observations VALUES(?,?,?)",
                    (identity, datetime.now(timezone.utc).isoformat(), canonical),
                )
                inserted += cursor.rowcount
        return {"received": len(observations), "inserted": inserted,
                "duplicates_ignored": len(observations) - inserted}

    def list(self, limit: int = 50000) -> list[dict]:
        bounded = min(max(int(limit), 1), 50000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT record_json FROM performance_observations ORDER BY created_at, observation_id LIMIT ?",
                (bounded,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]
