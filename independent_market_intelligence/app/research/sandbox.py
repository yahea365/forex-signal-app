"""Deterministic, fail-closed execution sandbox for a tiny research DSL.

This is not arbitrary Python execution. Only versioned JSON programs and two
allow-listed signal operators are accepted. Results are chronological OOS
diagnostics and can never create signals or promote a strategy.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from typing import Any

DSL_VERSION = "imi-sandbox-dsl-v1"
OPERATORS = {"momentum_threshold", "range_breakout"}


def _finite_number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    value = float(value)
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return value


def validate_program(program: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(program, dict) or set(program) - {
        "dsl_version", "operator", "window", "threshold_bps", "hold_bars",
        "train_fraction", "costs_bps", "folds"
    }:
        raise ValueError("program contains unsupported fields")
    if program.get("dsl_version") != DSL_VERSION:
        raise ValueError("unsupported sandbox DSL version")
    operator = program.get("operator")
    if operator not in OPERATORS:
        raise ValueError("operator is not allow-listed")
    window = program.get("window")
    hold = program.get("hold_bars")
    if isinstance(window, bool) or not isinstance(window, int) or not 3 <= window <= 120:
        raise ValueError("window must be an integer between 3 and 120")
    if isinstance(hold, bool) or not isinstance(hold, int) or not 1 <= hold <= 120:
        raise ValueError("hold_bars must be an integer between 1 and 120")
    threshold = _finite_number(program.get("threshold_bps"), "threshold_bps", 0.01, 10000)
    train_fraction = _finite_number(program.get("train_fraction", 0.7), "train_fraction", 0.5, 0.9)
    folds = program.get("folds", 3)
    if isinstance(folds, bool) or not isinstance(folds, int) or not 2 <= folds <= 8:
        raise ValueError("folds must be an integer between 2 and 8")
    costs = program.get("costs_bps", {})
    if not isinstance(costs, dict) or set(costs) - {"spread", "commission", "slippage", "swap"}:
        raise ValueError("costs_bps must contain only spread, commission, slippage and swap")
    normalized_costs = {
        key: _finite_number(costs.get(key, 0), f"costs_bps.{key}", 0, 100)
        for key in ("spread", "commission", "slippage", "swap")
    }
    return {
        "dsl_version": DSL_VERSION, "operator": operator, "window": window,
        "threshold_bps": threshold, "hold_bars": hold,
        "train_fraction": train_fraction, "costs_bps": normalized_costs,
        "folds": folds,
    }



def _verify_snapshot_checksum(snapshot: dict[str, Any]) -> None:
    required = ("snapshot_id", "symbol", "timeframe", "source", "source_timestamp",
                "source_license_ref", "provider_dataset_id", "candles", "checksum_sha256")
    if any(key not in snapshot or not snapshot.get(key) for key in required):
        raise ValueError("complete stored snapshot provenance and checksum are required")
    normalized = {key: snapshot[key] for key in required if key != "checksum_sha256"}
    try:
        canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("snapshot is not canonical finite JSON") from exc
    actual = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not isinstance(snapshot["checksum_sha256"], str) or actual != snapshot["checksum_sha256"]:
        raise ValueError("stored snapshot checksum does not match its contents")



def _timestamp_order(value: Any, index: int) -> float:
    if isinstance(value, bool):
        raise ValueError(f"candle {index} has an invalid timestamp")
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError(f"candle {index} has an invalid timestamp")
        return float(value)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError()
            return parsed.timestamp()
        except ValueError as exc:
            raise ValueError(f"candle {index} timestamp must be timezone-aware ISO-8601") from exc
    raise ValueError(f"candle {index} has an invalid timestamp")


def _validate_candles(candles: list[dict[str, Any]]) -> list[dict[str, float]]:
    if not isinstance(candles, list) or len(candles) < 120:
        raise ValueError("at least 120 candles are required")
    result = []
    previous_timestamp = None
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError(f"candle {index} must be an object")
        timestamp = candle.get("timestamp")
        order = _timestamp_order(timestamp, index)
        if previous_timestamp is not None and order <= previous_timestamp:
            raise ValueError("candle timestamps must be strictly increasing")
        previous_timestamp = order
        values = {}
        for key in ("open", "high", "low", "close"):
            value = _finite_number(candle.get(key), f"candle[{index}].{key}", 1e-12, 1e12)
            values[key] = value
        if values["low"] > min(values["open"], values["close"]) or values["high"] < max(values["open"], values["close"]) or values["low"] > values["high"]:
            raise ValueError(f"candle {index} has inconsistent OHLC")
        result.append(values)
    return result


def _direction(candles: list[dict[str, float]], index: int, program: dict[str, Any]) -> int:
    window = program["window"]
    history = candles[index-window:index]
    current = candles[index]["close"]
    if len(history) != window:
        return 0
    if program["operator"] == "momentum_threshold":
        momentum_bps = (current / history[0]["close"] - 1.0) * 10000.0
        if momentum_bps >= program["threshold_bps"]:
            return 1
        if momentum_bps <= -program["threshold_bps"]:
            return -1
        return 0
    upper = max(item["high"] for item in history)
    lower = min(item["low"] for item in history)
    if current > upper * (1 + program["threshold_bps"] / 10000):
        return 1
    if current < lower * (1 - program["threshold_bps"] / 10000):
        return -1
    return 0


def execute_sandbox(snapshot: dict[str, Any], program: dict[str, Any],
                    invention_id: str) -> dict[str, Any]:
    """Run bounded purged chronological folds; no code eval or live-signal persistence."""
    if not isinstance(invention_id, str) or len(invention_id) != 64:
        raise ValueError("a registered invention SHA-256 id is required")
    normalized = validate_program(program)
    candles = _validate_candles(snapshot.get("candles"))
    _verify_snapshot_checksum(snapshot)
    n = len(candles)
    first_oos = max(normalized["window"] + 1, int(n * normalized["train_fraction"]))
    folds = normalized["folds"]
    remaining = n - first_oos
    block_size = remaining // folds
    if block_size <= normalized["hold_bars"] + 1:
        raise ValueError("insufficient untouched out-of-sample bars per fold")
    total_cost_bps = sum(normalized["costs_bps"].values())
    trades = []
    fold_summaries = []
    for fold_index in range(folds):
        fold_start = first_oos + fold_index * block_size
        fold_end = n if fold_index == folds - 1 else fold_start + block_size
        fold_trade_count = 0
        fold_net = 0.0
        next_available_entry = fold_start + 1
        # Purge the fold tail: entry and exit must both remain inside this fold.
        for signal_index in range(fold_start, fold_end - normalized["hold_bars"]):
            if signal_index + 1 < next_available_entry:
                continue
            direction = _direction(candles, signal_index, normalized)
            if direction == 0:
                continue
            entry_index = signal_index + 1
            exit_index = entry_index + normalized["hold_bars"] - 1
            if exit_index >= fold_end:
                continue
            entry = candles[entry_index]["open"]
            exit_price = candles[exit_index]["close"]
            gross_bps = direction * (exit_price / entry - 1.0) * 10000.0
            net_bps = gross_bps - total_cost_bps
            if not math.isfinite(net_bps):
                raise ValueError("non-finite return rejected")
            trades.append({
                "fold": fold_index + 1,
                "signal_timestamp": snapshot["candles"][signal_index]["timestamp"],
                "entry_timestamp": snapshot["candles"][entry_index]["timestamp"],
                "exit_timestamp": snapshot["candles"][exit_index]["timestamp"],
                "direction": "BUY" if direction > 0 else "SELL",
                "gross_return_bps": gross_bps,
                "net_return_bps": net_bps,
            })
            fold_trade_count += 1
            fold_net += net_bps
            next_available_entry = exit_index + 1
        fold_summaries.append({
            "fold": fold_index + 1,
            "start_timestamp": snapshot["candles"][fold_start]["timestamp"],
            "end_timestamp": snapshot["candles"][fold_end - 1]["timestamp"],
            "bars": fold_end - fold_start,
            "trade_count": fold_trade_count,
            "net_return_bps": fold_net,
        })
    returns = [item["net_return_bps"] for item in trades]
    wins = sum(value > 0 for value in returns)
    losses = sum(value < 0 for value in returns)
    gross_total = sum(item["gross_return_bps"] for item in trades)
    net_total = sum(returns)
    canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {
        "status": "SANDBOX_EXECUTED_RESEARCH_ONLY",
        "dsl_version": DSL_VERSION,
        "operator": normalized["operator"],
        "invention_id": invention_id,
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_checksum_sha256": snapshot["checksum_sha256"],
        "program_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
        "train_bars": first_oos,
        "oos_bars": n - first_oos,
        "fold_count": folds,
        "fold_summaries": fold_summaries,
        "oos_start_timestamp": snapshot["candles"][first_oos]["timestamp"],
        "oos_end_timestamp": snapshot["candles"][-1]["timestamp"],
        "trade_count": len(trades),
        "win_rate": wins / len(trades) if trades else None,
        "wins": wins, "losses": losses,
        "gross_total_return_bps": gross_total,
        "net_total_return_bps": net_total,
        "mean_net_return_bps": net_total / len(trades) if trades else None,
        "total_cost_bps_per_trade": total_cost_bps,
        "trades": trades,
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
        "persistence": "NONE_RAW_TRADES_NOT_STORED",
        "limitations": [
            "The sandbox DSL is a restricted experimental grammar, not arbitrary invention-expression execution.",
            "Purged chronological folds are diagnostic evidence only; they do not satisfy all five acceptance gates.",
            "No portfolio, capital, leverage, margin, market impact or broker execution is modeled.",
        ],
    }
