from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.research.outcome_ledger import _aware_epoch, _epoch, math_is_finite_nonnegative, math_is_finite_positive


def resolve_bracket_outcome(candidate: dict[str, Any], outcome_snapshot: dict[str, Any], *,
                            ambiguous_bar_policy: str = "ABSTAIN_UNRESOLVED") -> dict[str, Any]:
    """Resolve stop/target using OHLC only; ambiguous intrabar order remains unresolved."""
    if not isinstance(candidate, dict) or not isinstance(outcome_snapshot, dict):
        raise ValueError("candidate and outcome snapshot must be objects")
    if ambiguous_bar_policy != "ABSTAIN_UNRESOLVED":
        raise ValueError("unsupported ambiguous_bar_policy")
    if (candidate.get("symbol") != outcome_snapshot.get("symbol")
            or candidate.get("timeframe") != outcome_snapshot.get("timeframe")):
        raise ValueError("outcome snapshot symbol/timeframe does not match candidate")
    decision = _aware_epoch(candidate.get("decision_time"), "decision_time")
    source = _aware_epoch(outcome_snapshot.get("source_timestamp"), "outcome source_timestamp")
    candles = outcome_snapshot.get("candles")
    if not isinstance(candles, list) or not candles:
        raise ValueError("outcome snapshot must contain candles")
    indexed, previous = [], None
    for i, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise ValueError("outcome candle must be an object")
        ts = _epoch(candle.get("timestamp"), f"outcome candle {i} timestamp")
        if previous is not None and ts <= previous:
            raise ValueError("outcome candle timestamps must be strictly increasing")
        previous = ts
        prices = {}
        for field in ("open", "high", "low", "close"):
            value = candle.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math_is_finite_positive(value):
                raise ValueError(f"outcome candle {i} {field} must be finite and positive")
            prices[field] = float(value)
        if prices["high"] < max(prices.values()) or prices["low"] > min(prices.values()):
            raise ValueError(f"outcome candle {i} has inconsistent OHLC")
        indexed.append((ts, prices))
    entry = next((i for i, (ts, _) in enumerate(indexed) if ts > decision), None)
    if entry is None:
        raise ValueError("outcome snapshot contains no market observation after decision_time")
    horizon = candidate.get("horizon_bars")
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 100000:
        raise ValueError("candidate horizon_bars is invalid")
    end = entry + horizon - 1
    available_end = min(end, len(indexed) - 1)
    if source < indexed[available_end][0]:
        raise ValueError("outcome source_timestamp precedes its final candle")
    if available_end < entry:
        raise ValueError("outcome horizon has not elapsed; candidate remains pending")
    prediction = candidate.get("prediction") or {}
    side = prediction.get("direction")
    if side not in {"BUY", "SELL", "ABSTAIN"}:
        raise ValueError("candidate prediction direction is invalid")
    entry_price = indexed[entry][1]["open"]
    if side == "ABSTAIN":
        return {"candidate_id": candidate.get("candidate_id"), "status": "ABSTENTION_OUTCOME_RECORDED",
                "entry_timestamp": datetime.fromtimestamp(indexed[entry][0], timezone.utc).isoformat(),
                "exit_timestamp": None, "gross_return_bps": None, "net_return_bps": None,
                "direction_correct": None, "resolution_method": "OHLC_BRACKET_CONSERVATIVE_V1"}
    stop, target = prediction.get("stop_loss_price"), prediction.get("take_profit_price")
    for value, name in ((stop, "stop_loss_price"), (target, "take_profit_price")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math_is_finite_positive(value):
            raise ValueError(f"prediction {name} must be finite and positive")
    stop, target = float(stop), float(target)
    if side == "BUY" and not stop < entry_price < target:
        raise ValueError("BUY bracket must satisfy stop_loss < entry_open < take_profit")
    if side == "SELL" and not target < entry_price < stop:
        raise ValueError("SELL bracket must satisfy take_profit < entry_open < stop_loss")
    costs = candidate.get("cost_model_bps")
    keys = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")
    if not isinstance(costs, dict) or any(
        k not in costs or isinstance(costs[k], bool) or not isinstance(costs[k], (int, float))
        or not math_is_finite_nonnegative(costs[k]) for k in keys
    ):
        raise ValueError("candidate must contain a complete non-negative cost model")
    total_cost = sum(float(costs[k]) for k in keys)
    for i in range(entry, available_end + 1):
        ts, bar = indexed[i]
        o, h, l = bar["open"], bar["high"], bar["low"]
        if side == "BUY":
            stop_gap, target_gap = o <= stop, o >= target
            stop_hit, target_hit = l <= stop, h >= target
        else:
            stop_gap, target_gap = o >= stop, o <= target
            stop_hit, target_hit = h >= stop, l <= target
        if stop_gap:
            exit_price, reason = o, "STOP_GAP_FILLED_AT_OPEN"
        elif target_gap:
            exit_price, reason = target, "TARGET_GAP_CREDITED_AT_LIMIT"
        elif stop_hit and target_hit:
            return {"candidate_id": candidate.get("candidate_id"),
                    "status": "AMBIGUOUS_INTRABAR_UNRESOLVED",
                    "entry_timestamp": datetime.fromtimestamp(indexed[entry][0], timezone.utc).isoformat(),
                    "ambiguous_timestamp": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                    "stop_loss_price": stop, "take_profit_price": target,
                    "resolution_method": "OHLC_BRACKET_CONSERVATIVE_V1",
                    "reason": "OHLC cannot establish whether stop or target was reached first",
                    "performance_eligible": False}
        elif stop_hit:
            exit_price, reason = stop, "STOP_FILLED_AT_LEVEL"
        elif target_hit:
            exit_price, reason = target, "TARGET_FILLED_AT_LIMIT"
        else:
            continue
        gross = ((exit_price / entry_price) - 1.0) * 10000.0 * (1 if side == "BUY" else -1)
        return {"candidate_id": candidate.get("candidate_id"), "status": "RESOLVED",
                "entry_timestamp": datetime.fromtimestamp(indexed[entry][0], timezone.utc).isoformat(),
                "exit_timestamp": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                "entry_price": entry_price, "exit_price": exit_price,
                "stop_loss_price": stop, "take_profit_price": target,
                "prediction_direction": side, "exit_reason": reason,
                "gross_return_bps": gross, "total_cost_bps": total_cost,
                "net_return_bps": gross-total_cost, "direction_correct": gross > 0,
                "resolution_method": "OHLC_BRACKET_CONSERVATIVE_V1",
                "ambiguous_bar_policy": ambiguous_bar_policy, "performance_eligible": True}
    if available_end < end:
        raise ValueError("outcome horizon has not elapsed; candidate remains pending")
    ts, bar = indexed[end]
    exit_price = bar["close"]
    gross = ((exit_price / entry_price) - 1.0) * 10000.0 * (1 if side == "BUY" else -1)
    return {"candidate_id": candidate.get("candidate_id"), "status": "RESOLVED",
            "entry_timestamp": datetime.fromtimestamp(indexed[entry][0], timezone.utc).isoformat(),
            "exit_timestamp": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
            "entry_price": entry_price, "exit_price": exit_price,
            "stop_loss_price": stop, "take_profit_price": target,
            "prediction_direction": side, "exit_reason": "TIME_HORIZON_CLOSE",
            "gross_return_bps": gross, "total_cost_bps": total_cost,
            "net_return_bps": gross-total_cost, "direction_correct": gross > 0,
            "resolution_method": "OHLC_BRACKET_CONSERVATIVE_V1",
            "ambiguous_bar_policy": ambiguous_bar_policy, "performance_eligible": True}
