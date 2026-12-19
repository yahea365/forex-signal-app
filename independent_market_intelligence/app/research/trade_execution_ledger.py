from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY"}
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}
COST_FIELDS = ("spread_cost_bps", "commission_cost_bps", "slippage_cost_bps", "swap_cost_bps")


def _timestamp(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _positive_number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} must be finite and positive")
    return value


def normalize_trade(record, now=None):
    if not isinstance(record, dict):
        raise ValueError("trade record must be an object")
    required = ("trade_id", "forecast_id", "family", "symbol", "session", "direction",
                "opened_at", "closed_at", "entry_price", "exit_price", "quantity",
                "exit_reason", "execution_venue", "fill_id", "data_source")
    if any(not isinstance(record.get(key), str) or not record[key].strip() for key in required):
        raise ValueError("trade identity, attribution, timestamps, fill and source metadata are required")
    item = dict(record)
    item["family"] = item["family"].strip().upper()
    item["symbol"] = item["symbol"].strip().upper()
    item["session"] = item["session"].strip().upper()
    item["direction"] = item["direction"].strip().upper()
    item["exit_reason"] = item["exit_reason"].strip().upper()
    if item["family"] not in FAMILIES or item["symbol"] not in SYMBOLS or item["session"] not in SESSIONS:
        raise ValueError("unsupported family, symbol or session")
    if item["direction"] not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL")
    if item["exit_reason"] not in {"TAKE_PROFIT", "STOP_LOSS", "TIME_EXIT", "MANUAL", "OTHER"}:
        raise ValueError("unsupported exit_reason")
    opened = _timestamp(item["opened_at"], "opened_at")
    closed = _timestamp(item["closed_at"], "closed_at")
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if closed <= opened:
        raise ValueError("closed_at must be later than opened_at")
    if closed > now_utc.replace(microsecond=0).timestamp() and (closed - now_utc).total_seconds() > 60:
        raise ValueError("closed_at cannot be future-dated")
    entry = _positive_number(item["entry_price"], "entry_price")
    exit_price = _positive_number(item["exit_price"], "exit_price")
    _positive_number(item["quantity"], "quantity")
    sign = 1.0 if item["direction"] == "BUY" else -1.0
    gross_bps = sign * (exit_price / entry - 1.0) * 10000.0
    costs = {}
    for field in COST_FIELDS:
        value = item.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field} must be numeric")
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{field} must be finite and non-negative")
        costs[field] = value
    total_cost = sum(costs.values())
    net_bps = gross_bps - total_cost
    for level in ("stop_loss", "take_profit"):
        if item.get(level) is not None:
            item[level] = _positive_number(item[level], level)
    if item["exit_reason"] == "TAKE_PROFIT":
        target = item.get("take_profit")
        if target is None or (exit_price < target if item["direction"] == "BUY" else exit_price > target):
            raise ValueError("TAKE_PROFIT exit must include a compatible frozen take_profit level")
    if item["exit_reason"] == "STOP_LOSS":
        stop = item.get("stop_loss")
        if stop is None or (exit_price > stop if item["direction"] == "BUY" else exit_price < stop):
            raise ValueError("STOP_LOSS exit must include a compatible frozen stop_loss level")
    item.update({
        "opened_at": opened.isoformat(),
        "closed_at": closed.isoformat(),
        "entry_price": entry,
        "exit_price": exit_price,
        "gross_return_bps": round(gross_bps, 8),
        "total_cost_bps": round(total_cost, 8),
        "net_return_bps": round(net_bps, 8),
        "outcome": "WIN" if net_bps > 0 else ("LOSS" if net_bps < 0 else "BREAKEVEN"),
        "accepted": True,
        "cost_breakdown_bps": costs,
        "provider_authentication": "NOT_PERFORMED",
        "execution_fill_authentication": "NOT_PERFORMED",
    })
    try:
        serialized = json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("trade must be finite JSON-compatible data") from exc
    return item, hashlib.sha256(serialized.encode("utf-8")).hexdigest(), serialized


class TradeExecutionLedger:
    """Immutable caller-supplied closed-fill ledger; no broker integration or fill authentication."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS execution_trades(
                trade_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                checksum_sha256 TEXT NOT NULL, record_json TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_execution_closed ON execution_trades(created_at)")

    def add_many(self, records):
        if not isinstance(records, list) or not 1 <= len(records) <= 500:
            raise ValueError("records must contain between 1 and 500 trades")
        prepared = [normalize_trade(row) for row in records]
        ids = [row[0]["trade_id"] for row in prepared]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate trade_id in submitted batch")
        inserted = 0
        with sqlite3.connect(self.path) as db:
            for item, checksum, serialized in prepared:
                existing = db.execute("SELECT checksum_sha256 FROM execution_trades WHERE trade_id=?",
                                      (item["trade_id"],)).fetchone()
                if existing:
                    if existing[0] != checksum:
                        raise ValueError("trade_id already exists with different content; ledger is immutable")
                    continue
                db.execute("INSERT INTO execution_trades VALUES(?,?,?,?)",
                           (item["trade_id"], datetime.now(timezone.utc).isoformat(), checksum, serialized))
                inserted += 1
        return {"received": len(records), "inserted": inserted,
                "duplicates_ignored": len(records) - inserted, "persistence": "APPEND_ONLY_SQLITE"}

    def list(self, limit=50000):
        bounded = min(max(int(limit), 1), 50000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT record_json FROM execution_trades ORDER BY created_at,trade_id LIMIT ?",
                              (bounded,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def audit(self, limit=50000):
        rows = self.list(limit)
        groups = {}
        for row in rows:
            key = (row["family"], row["symbol"], row["session"])
            groups.setdefault(key, []).append(row)
        reports = []
        for (family, symbol, session), items in sorted(groups.items()):
            wins = sum(item["outcome"] == "WIN" for item in items)
            losses = sum(item["outcome"] == "LOSS" for item in items)
            n = len(items)
            total = sum(item["net_return_bps"] for item in items)
            reports.append({
                "family": family, "symbol": symbol, "session": session,
                "closed_trades": n, "wins": wins, "losses": losses,
                "breakeven": n - wins - losses,
                "net_win_rate": round(wins / n, 4) if n else None,
                "mean_net_return_bps": round(total / n, 4) if n else None,
                "total_net_return_bps": round(total, 4),
                "total_cost_bps": round(sum(item["total_cost_bps"] for item in items), 4),
                "minimum_sample_met": n >= 100,
                "status": "DESCRIPTIVE_ONLY" if n < 100 else "REQUIRES_WALK_FORWARD_AND_INDEPENDENT_REVIEW",
            })
        return {
            "mode": "CLOSED_EXECUTION_LEDGER_AUDIT",
            "trade_count": len(rows),
            "groups": reports,
            "provider_and_fill_authentication": "NOT_PERFORMED",
            "policy_update": "DISABLED",
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        }
