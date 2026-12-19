"""Forecast snapshot and delayed path-outcome evaluation; research-only, no look-ahead.

Forecasts are stored with an issue-time anchor and horizon. Evaluation requires
strictly later, completed OHLC bars and does not invent calibrated probabilities.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import math
import sqlite3
from typing import Any

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}
SCENARIOS = {"CONTINUATION", "FAILED_BREAKOUT_OR_SWEEP_RECLAIM",
             "COMPRESSION_RELEASE", "REVERSAL_AFTER_EXHAUSTION"}
SPECIALIST_IDS = {
    "PRICE_STRUCTURE", "MACROECONOMICS", "NEWS_AND_EVENTS",
    "LIQUIDITY_MICROSTRUCTURE", "QUANTITATIVE_STATISTICS",
    "ADAPTIVE_MARKET_BEHAVIOR",
    "IMI_FINAL_EVIDENCE_ARBITER",
}


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be timezone-aware ISO-8601 text")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be timezone-aware ISO-8601 text") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamp must include timezone offset")
    return dt


def _validate_candle(candle: dict, index: int) -> datetime:
    if not isinstance(candle, dict):
        raise ValueError(f"candle {index} must be an object")
    values = {}
    for key in ("open", "high", "low", "close"):
        value = candle.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value <= 0:
            raise ValueError(f"candle {index}: invalid {key}")
        values[key] = float(value)
    if values["high"] < max(values.values()) or values["low"] > min(values.values()):
        raise ValueError(f"candle {index}: inconsistent OHLC")
    return _timestamp(candle.get("timestamp"))


def create_forecast_snapshot(record: dict) -> dict:
    """Validate and normalize a point-in-time forecast record.

    Required: forecast_id, issued_at, symbol, family, session, anchor_price,
    horizon_bars, data_source, data_version. Scenario labels are optional;
    probabilities are deliberately not accepted as calibrated evidence.
    """
    if not isinstance(record, dict):
        raise ValueError("forecast record must be an object")
    required = ("forecast_id", "issued_at", "symbol", "family", "session",
                "anchor_price", "horizon_bars", "data_source", "data_version")
    if any(not record.get(key) for key in required):
        raise ValueError("missing required forecast metadata")
    issued = _timestamp(record["issued_at"])
    symbol = str(record["symbol"]).upper()
    family = str(record["family"]).upper()
    session = str(record["session"]).upper()
    if symbol not in SYMBOLS or family not in FAMILIES or session not in SESSIONS:
        raise ValueError("unsupported symbol, family or session")
    price = record["anchor_price"]
    horizon = record["horizon_bars"]
    if isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0:
        raise ValueError("anchor_price must be positive")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 10000:
        raise ValueError("horizon_bars must be an integer from 1 to 10000")
    scenarios = record.get("scenarios", [])
    if not isinstance(scenarios, list) or any(str(s).upper() not in SCENARIOS for s in scenarios):
        raise ValueError("scenario labels must use known conditional scenario names")
    normalized = {
        "forecast_id": str(record["forecast_id"]),
        "issued_at": issued.isoformat(),
        "symbol": symbol, "family": family, "session": session,
        "anchor_price": float(price), "horizon_bars": horizon,
        "timeframe": str(record.get("timeframe") or "UNKNOWN").strip().upper() or "UNKNOWN",
        "specialist_id": str(record.get("specialist_id") or "UNKNOWN").strip().upper() or "UNKNOWN",
        "decision_owner": str(record.get("decision_owner") or "SPECIALIST_EMITTER").strip().upper() or "SPECIALIST_EMITTER",
        "specialist_directional_view": str(record.get("specialist_directional_view") or "UNKNOWN").strip().upper() or "UNKNOWN",
        "specialist_abstained": bool(record.get("specialist_abstained", False)),
        "input_provenance": record.get("input_provenance", {}),
        "anchor_atr": (float(record["anchor_atr"]) if record.get("anchor_atr") is not None else None),
        "data_source": str(record["data_source"]),
        "data_version": str(record["data_version"]),
        "behavior_context": record.get("behavior_context", {}),
        "market_regime_at_issue": str(record.get("market_regime_at_issue") or "").upper() or None,
        "market_behavior_at_issue": str(record.get("market_behavior_at_issue") or "").upper() or None,
        "scenarios": [str(s).upper() for s in scenarios],
        "expected_path_direction": (str(record.get("expected_path_direction") or "").upper() or None),
        "scenario_invalidation": record.get("scenario_invalidation", {}),
        "notes": str(record.get("notes", "")),
        "probabilities": None,
        "status": "FORECAST_ISSUED_AWAITING_HORIZON",
        "model_promotion": "DISABLED",
    }
    if normalized["anchor_atr"] is not None and (isinstance(record.get("anchor_atr"), bool) or not isinstance(record.get("anchor_atr"), (int, float)) or record["anchor_atr"] <= 0):
        raise ValueError("anchor_atr must be positive when supplied")
    if normalized["specialist_id"] != "UNKNOWN" and normalized["specialist_id"] not in SPECIALIST_IDS:
        raise ValueError("specialist_id must identify a registered market specialist or the final evidence arbiter")
    if len(normalized["decision_owner"]) > 100:
        raise ValueError("decision_owner must be at most 100 characters")
    if normalized["specialist_directional_view"] not in {"BUY", "SELL", "NEUTRAL", "UNKNOWN"}:
        raise ValueError("specialist_directional_view must be BUY, SELL, NEUTRAL or UNKNOWN")
    if not isinstance(normalized["input_provenance"], dict):
        raise ValueError("input_provenance must be an object")
    if normalized["specialist_abstained"] and normalized["expected_path_direction"] is not None:
        raise ValueError("abstained specialist forecasts cannot carry a directional target")
    if normalized["expected_path_direction"] not in {None, "UP", "DOWN", "FLAT"}:
        raise ValueError("expected_path_direction must be UP, DOWN, FLAT or omitted")
    if not normalized["forecast_id"].strip():
        raise ValueError("forecast_id cannot be blank")
    json.dumps(normalized, allow_nan=False)
    return normalized


def evaluate_completed_path(forecast: dict, future_candles: list[dict],
                            flat_threshold_bps: float = 2.0) -> dict:
    """Evaluate only after exactly horizon bars after issue time are available."""
    snap = create_forecast_snapshot(forecast)
    if not isinstance(future_candles, list) or len(future_candles) < snap["horizon_bars"]:
        raise ValueError("forecast horizon is not complete")
    if (isinstance(flat_threshold_bps, bool) or not isinstance(flat_threshold_bps, (int, float))
            or not math.isfinite(float(flat_threshold_bps)) or flat_threshold_bps < 0):
        raise ValueError("flat_threshold_bps must be non-negative")
    bars = future_candles[:snap["horizon_bars"]]
    timestamps = [_validate_candle(c, i) for i, c in enumerate(bars)]
    issued = _timestamp(snap["issued_at"])
    if any(ts <= issued for ts in timestamps):
        raise ValueError("outcome candles must be strictly after forecast issue time")
    if any(timestamps[i] >= timestamps[i + 1] for i in range(len(timestamps) - 1)):
        raise ValueError("outcome candles must be strictly chronological")
    anchor = snap["anchor_price"]
    terminal = float(bars[-1]["close"])
    move_bps = (terminal / anchor - 1.0) * 10000.0
    threshold = float(flat_threshold_bps)
    direction = "UP" if move_bps > threshold else ("DOWN" if move_bps < -threshold else "FLAT")
    highs = [float(c["high"]) for c in bars]
    lows = [float(c["low"]) for c in bars]
    result = {
        "forecast_id": snap["forecast_id"], "symbol": snap["symbol"],
        "family": snap["family"], "session": snap["session"],
        "timeframe": snap["timeframe"], "specialist_id": snap["specialist_id"],
        "decision_owner": snap["decision_owner"],
        "specialist_directional_view": snap["specialist_directional_view"],
        "specialist_abstained": snap["specialist_abstained"],
        "input_provenance": snap["input_provenance"],
        "market_regime_at_issue": snap["market_regime_at_issue"],
        "market_behavior_at_issue": snap["market_behavior_at_issue"],
        "issued_at": snap["issued_at"], "evaluated_through": timestamps[-1].isoformat(),
        "horizon_bars": snap["horizon_bars"], "anchor_price": anchor,
        "terminal_close": terminal, "terminal_move_bps": round(move_bps, 4),
        "terminal_move_atr": (round((terminal - anchor) / snap["anchor_atr"], 4) if snap["anchor_atr"] else None),
        "realized_path_direction": direction,
        "max_favorable_excursion_bps": round((max(highs) / anchor - 1) * 10000, 4),
        "max_adverse_excursion_bps": round((min(lows) / anchor - 1) * 10000, 4),
        "max_favorable_excursion_atr": (round((max(highs) - anchor) / snap["anchor_atr"], 4) if snap["anchor_atr"] else None),
        "max_adverse_excursion_atr": (round((min(lows) - anchor) / snap["anchor_atr"], 4) if snap["anchor_atr"] else None),
        "scenario_labels_at_issue": snap["scenarios"],
        "expected_path_direction": snap["expected_path_direction"],
        "directional_hit": (direction == snap["expected_path_direction"] if snap["expected_path_direction"] else None),
        "directional_error_category": (("DIRECTIONAL_MISS_" + snap["expected_path_direction"] + "_VS_" + direction)
            if snap["expected_path_direction"] and direction != snap["expected_path_direction"] else
            ("DIRECTIONAL_HIT" if snap["expected_path_direction"] else "NO_DIRECTIONAL_FORECAST_TO_SCORE")),
        "scenario_probabilities": None, "brier_score": None, "log_score": None,
        "status": "CLOSED_PATH_RESEARCH_LABEL",
        "probability_scoring": "NOT_AVAILABLE_NO_CALIBRATED_PROBABILITIES",
        "operational_update": "DISABLED",
        "cost_adjusted_trade_edge": None,
        "limitations": ["OHLC path labels do not reveal market-maker intent or order flow.",
                        "Costs and executable entry/exit prices are not supplied.",
                        "This is descriptive path evaluation, not a trading win-rate estimate."],
    }
    return result


class ForecastOutcomeLedger:
    """Append-only SQLite ledger with idempotent forecast/outcome inserts."""
    def __init__(self, path: str):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS forecast_snapshots(
                forecast_id TEXT PRIMARY KEY, issued_at TEXT NOT NULL, record_json TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS forecast_outcomes(
                outcome_id TEXT PRIMARY KEY, forecast_id TEXT UNIQUE NOT NULL,
                evaluated_through TEXT NOT NULL, record_json TEXT NOT NULL)""")

    def add_forecast(self, record: dict) -> dict:
        snap = create_forecast_snapshot(record)
        encoded = json.dumps(snap, sort_keys=True, separators=(",", ":"), allow_nan=False)
        with sqlite3.connect(self.path) as db:
            existing = db.execute("SELECT record_json FROM forecast_snapshots WHERE forecast_id=?",
                                  (snap["forecast_id"],)).fetchone()
            if existing:
                if existing[0] != encoded:
                    raise ValueError("forecast_id already exists with different immutable content")
                return {"forecast_id": snap["forecast_id"], "inserted": False,
                        "duplicate_ignored": True, "immutable_match": True}
            db.execute("INSERT INTO forecast_snapshots VALUES(?,?,?)",
                       (snap["forecast_id"], snap["issued_at"], encoded))
        return {"forecast_id": snap["forecast_id"], "inserted": True,
                "duplicate_ignored": False, "immutable_match": False}

    def add_forecasts(self, records: list[dict]) -> list[dict]:
        """Validate and persist a specialist batch atomically, including ID conflicts."""
        if not isinstance(records, list) or not records:
            raise ValueError("records must be a non-empty list")
        snapshots = [create_forecast_snapshot(record) for record in records]
        encoded_by_id: dict[str, str] = {}
        for snap in snapshots:
            encoded = json.dumps(snap, sort_keys=True, separators=(",", ":"), allow_nan=False)
            prior = encoded_by_id.get(snap["forecast_id"])
            if prior is not None and prior != encoded:
                raise ValueError("forecast_id is repeated in batch with different immutable content")
            encoded_by_id[snap["forecast_id"]] = encoded
        results = []
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing_rows = {
                row[0]: row[1] for row in db.execute(
                    "SELECT forecast_id, record_json FROM forecast_snapshots WHERE forecast_id IN (%s)"
                    % ",".join("?" for _ in encoded_by_id),
                    tuple(encoded_by_id),
                ).fetchall()
            }
            for forecast_id, encoded in encoded_by_id.items():
                if forecast_id in existing_rows and existing_rows[forecast_id] != encoded:
                    raise ValueError("forecast_id already exists with different immutable content")
            inserted_ids = set()
            for forecast_id, encoded in encoded_by_id.items():
                if forecast_id not in existing_rows:
                    snap = next(item for item in snapshots if item["forecast_id"] == forecast_id)
                    db.execute("INSERT INTO forecast_snapshots VALUES(?,?,?)",
                               (forecast_id, snap["issued_at"], encoded))
                    inserted_ids.add(forecast_id)
            reported_ids = set()
            for snap in snapshots:
                forecast_id = snap["forecast_id"]
                first_occurrence = forecast_id not in reported_ids
                inserted = forecast_id in inserted_ids and first_occurrence
                results.append({
                    "forecast_id": forecast_id,
                    "inserted": inserted,
                    "duplicate_ignored": not inserted,
                    "immutable_match": not inserted,
                })
                reported_ids.add(forecast_id)
        return results

    def close_forecast(self, forecast_id: str, future_candles: list[dict]) -> dict:
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT record_json FROM forecast_snapshots WHERE forecast_id=?",
                             (forecast_id,)).fetchone()
            prior = db.execute("SELECT record_json FROM forecast_outcomes WHERE forecast_id=?",
                               (forecast_id,)).fetchone()
        if not row:
            raise ValueError("unknown forecast_id")
        if prior:
            return {"forecast_id": forecast_id, "inserted": False,
                    "duplicate_ignored": True, "already_closed": True,
                    "outcome": json.loads(prior[0])}
        outcome = evaluate_completed_path(json.loads(row[0]), future_candles)
        encoded = json.dumps(outcome, sort_keys=True, separators=(",", ":"), allow_nan=False)
        identity = hashlib.sha256(encoded.encode()).hexdigest()
        with sqlite3.connect(self.path) as db:
            cur = db.execute("INSERT OR IGNORE INTO forecast_outcomes VALUES(?,?,?,?)",
                             (identity, forecast_id, outcome["evaluated_through"], encoded))
        return {"forecast_id": forecast_id, "inserted": cur.rowcount == 1,
                "duplicate_ignored": cur.rowcount == 0, "outcome": outcome}

    def list_forecasts(self, limit: int = 1000) -> list[dict]:
        bounded = min(max(int(limit), 1), 10000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT record_json FROM forecast_snapshots ORDER BY issued_at LIMIT ?",
                              (bounded,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def list_outcomes(self, limit: int = 1000) -> list[dict]:
        bounded = min(max(int(limit), 1), 10000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT record_json FROM forecast_outcomes ORDER BY evaluated_through LIMIT ?",
                              (bounded,)).fetchall()
        return [json.loads(row[0]) for row in rows]


def propose_research_from_path_errors(outcomes: list[dict], min_pattern_sample: int = 10) -> dict:
    """Turn repeated path mismatches into falsifiable research suggestions only.

    Groups stay isolated by family/symbol/session. This is a descriptive trigger,
    not a significance test, model selection or automatic parameter adaptation.
    """
    if not isinstance(outcomes, list):
        raise ValueError("outcomes must be a list")
    if isinstance(min_pattern_sample, bool) or not isinstance(min_pattern_sample, int) or min_pattern_sample < 5:
        raise ValueError("min_pattern_sample must be an integer >= 5")
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for row in outcomes:
        if not isinstance(row, dict):
            raise ValueError("every outcome must be an object")
        family, symbol, session = row.get("family"), row.get("symbol"), row.get("session")
        if family not in FAMILIES or symbol not in SYMBOLS or session not in SESSIONS:
            raise ValueError("outcome has unsupported family, symbol or session")
        if row.get("directional_error_category", "NO_DIRECTIONAL_FORECAST_TO_SCORE") == "NO_DIRECTIONAL_FORECAST_TO_SCORE":
            continue
        key = (family, symbol, session)
        groups.setdefault(key, []).append(row)
    proposals = []
    for key, rows in sorted(groups.items()):
        errors = [r for r in rows if r.get("directional_hit") is False]
        if len(errors) < min_pattern_sample:
            continue
        categories = sorted({str(r.get("directional_error_category")) for r in errors})
        proposals.append({
            "scope": {"family": key[0], "symbol": key[1], "session": key[2]},
            "evaluated_forecasts": len(rows), "directional_misses": len(errors),
            "miss_rate_descriptive": round(len(errors) / len(rows), 4),
            "error_categories": categories,
            "hypothesis": "Forecast path or regime transition logic may be systematically mis-timed in this isolated scope.",
            "candidate_research": ["test regime-transition lag features",
                                   "test false-break and reclaim confirmation timing",
                                   "test volatility-normalized path labels"],
            "required_validation": ["chronological holdout", "walk-forward OOS",
                                    "five scientific/economic gates", "net costs when trading edge is tested"],
            "status": "HYPOTHESIS_ONLY_NOT_VALIDATED",
            "model_change_authorized": False,
            "operational_promotion": "DISABLED",
        })
    return {
        "mode": "DESCRIPTIVE_FORECAST_ERROR_RESEARCH",
        "scope_isolation": ["family", "symbol", "session"],
        "proposal_count": len(proposals), "proposals": proposals,
        "policy": "No automatic learning update, threshold change, or operational promotion.",
        "warning": "A repeated error cluster is a research lead, not proof of causality or statistical significance.",
    }
