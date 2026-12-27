"""Deterministic, research-only fixed-lot FX paper simulator.

No broker connection, order routing, live signal emission or margin assumptions.
Prices are mid OHLC; explicit spread, slippage, commission, swap and FX conversion
inputs are mandatory. If any execution-cost input is unknown, simulation fails closed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Any

STARTING_CAPITAL_USD = 100.0
FIXED_LOT = 0.01
STANDARD_CONTRACT_UNITS = 100_000.0
SIMULATOR_ID = "IMI-PAPER-SIM-001"


class SimulationInputError(ValueError):
    """Raised when an execution cannot be represented without guessing."""


@dataclass(frozen=True)
class ExecutionCosts:
    spread_price: float
    slippage_price_per_side: float
    commission_usd_round_turn: float
    swap_usd: float

    def validate(self) -> None:
        for name, value in (
            ("spread_price", self.spread_price),
            ("slippage_price_per_side", self.slippage_price_per_side),
            ("commission_usd_round_turn", self.commission_usd_round_turn),
            ("swap_usd", self.swap_usd),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise SimulationInputError(f"{name} must be a finite explicit number")
            if name != "swap_usd" and value < 0:
                raise SimulationInputError(f"{name} cannot be negative")


def _number(value: Any, name: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise SimulationInputError(f"{name} must be a finite number")
    result = float(value)
    if positive and result <= 0:
        raise SimulationInputError(f"{name} must be positive")
    return result


def _timestamp(value: Any, name: str) -> datetime:
    if not isinstance(value, str):
        raise SimulationInputError(f"{name} must be timezone-aware ISO-8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SimulationInputError(f"{name} must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SimulationInputError(f"{name} must be timezone-aware ISO-8601")
    return parsed


def simulate_trade(
    *,
    trade_id: str,
    symbol: str,
    source_snapshot_id: str,
    source: str,
    source_license_ref: str,
    provider_dataset_id: str,
    direction: str,
    entry_price: float,
    stop_loss: float,
    take_profit: float,
    issued_at: str,
    candles: list[dict[str, Any]],
    quote_to_usd_rate_at_exit: float,
    costs: ExecutionCosts,
    starting_equity_usd: float = STARTING_CAPITAL_USD,
    lot_size: float = FIXED_LOT,
    contract_units_per_lot: float = STANDARD_CONTRACT_UNITS,
) -> dict[str, Any]:
    """Replay one signal through chronological OHLC candles, stop-first on ambiguity.

    The signal entry is assumed filled at entry_price at issued_at; only candles timestamped at or after issued_at are eligible for outcome evaluation.
    A candle touching both SL and TP resolves to SL (conservative, OHLC cannot
    reveal intrabar ordering). Gap exits fill at the worse of open and trigger.
    """
    if not isinstance(trade_id, str) or not trade_id.strip():
        raise SimulationInputError("trade_id is required")
    if not isinstance(symbol, str) or not symbol.strip():
        raise SimulationInputError("symbol is required")
    for value, name in ((source_snapshot_id, "source_snapshot_id"), (source, "source"),
                        (source_license_ref, "source_license_ref"),
                        (provider_dataset_id, "provider_dataset_id")):
        if not isinstance(value, str) or not value.strip():
            raise SimulationInputError(f"{name} provenance is required")
    if direction not in {"BUY", "SELL"}:
        raise SimulationInputError("direction must be BUY or SELL")
    entry = _number(entry_price, "entry_price", positive=True)
    stop = _number(stop_loss, "stop_loss", positive=True)
    target = _number(take_profit, "take_profit", positive=True)
    equity = _number(starting_equity_usd, "starting_equity_usd", positive=True)
    lot = _number(lot_size, "lot_size", positive=True)
    contract = _number(contract_units_per_lot, "contract_units_per_lot", positive=True)
    conversion = _number(quote_to_usd_rate_at_exit, "quote_to_usd_rate_at_exit", positive=True)
    if lot != FIXED_LOT:
        raise SimulationInputError("This research configuration is fixed at 0.01 lot per trade")
    if direction == "BUY" and not stop < entry < target:
        raise SimulationInputError("BUY requires stop_loss < entry_price < take_profit")
    if direction == "SELL" and not target < entry < stop:
        raise SimulationInputError("SELL requires take_profit < entry_price < stop_loss")
    if not isinstance(candles, list) or not candles:
        raise SimulationInputError("at least one real OHLC candle is required")
    costs.validate()

    issued = _timestamp(issued_at, "issued_at")
    previous = None
    validated = []
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            raise SimulationInputError(f"candle {index} must be an object")
        ts = _timestamp(candle.get("timestamp"), f"candle[{index}].timestamp")
        if previous is not None and ts <= previous:
            raise SimulationInputError("candle timestamps must be strictly increasing")
        previous = ts
        if ts < issued:
            continue
        o = _number(candle.get("open"), f"candle[{index}].open", positive=True)
        h = _number(candle.get("high"), f"candle[{index}].high", positive=True)
        low = _number(candle.get("low"), f"candle[{index}].low", positive=True)
        close = _number(candle.get("close"), f"candle[{index}].close", positive=True)
        if h < max(o, low, close) or low > min(o, h, close):
            raise SimulationInputError(f"invalid OHLC range in candle {index}")
        validated.append((ts, o, h, low, close))

    if not validated:
        return {
            "simulator_id": SIMULATOR_ID, "trade_id": trade_id, "symbol": symbol.upper(),
            "direction": direction, "status": "OPEN_UNRESOLVED",
            "source_snapshot_id": source_snapshot_id, "source": source,
            "source_license_ref": source_license_ref, "provider_dataset_id": provider_dataset_id,
            "starting_equity_usd": equity, "ending_equity_usd": equity,
            "lot_size": FIXED_LOT, "entry_price": entry, "stop_loss": stop,
            "take_profit": target, "exit_price": None, "gross_pnl_usd": None,
            "net_pnl_usd": None, "exit_reason": "NO_POST_SIGNAL_CANDLES",
            "exit_time": None, "costs": {"spread_price": costs.spread_price,
                "slippage_price_per_side": costs.slippage_price_per_side,
                "commission_usd_round_turn": costs.commission_usd_round_turn,
                "swap_usd": costs.swap_usd},
            "assumptions": ["No candle at or after issued_at; no outcome is inferred."],
        }

    exit_price = None
    exit_reason = "OPEN_AT_END_OF_AVAILABLE_DATA"
    exit_time = None
    side = 1.0 if direction == "BUY" else -1.0
    for ts, o, h, low, close in validated:
        if direction == "BUY":
            stop_hit, target_hit = low <= stop, h >= target
            if stop_hit:
                exit_price = min(o, stop)  # adverse gap-through
                exit_reason = "STOP_LOSS"
            elif target_hit:
                exit_price = max(o, target)  # conservative price improvement only
                exit_reason = "TAKE_PROFIT"
        else:
            stop_hit, target_hit = h >= stop, low <= target
            if stop_hit:
                exit_price = max(o, stop)
                exit_reason = "STOP_LOSS"
            elif target_hit:
                exit_price = min(o, target)
                exit_reason = "TAKE_PROFIT"
        if exit_price is not None:
            exit_time = ts.isoformat()
            break

    if exit_price is None:
        return {
            "simulator_id": SIMULATOR_ID, "trade_id": trade_id, "symbol": symbol.upper(),
            "direction": direction, "status": "OPEN_UNRESOLVED",
            "source_snapshot_id": source_snapshot_id, "source": source,
            "source_license_ref": source_license_ref, "provider_dataset_id": provider_dataset_id,
            "starting_equity_usd": equity, "ending_equity_usd": equity,
            "lot_size": FIXED_LOT, "entry_price": entry, "stop_loss": stop,
            "take_profit": target, "exit_price": None, "gross_pnl_usd": None,
            "net_pnl_usd": None, "exit_reason": exit_reason, "exit_time": None,
            "costs": {"spread_price": costs.spread_price,
                      "slippage_price_per_side": costs.slippage_price_per_side,
                      "commission_usd_round_turn": costs.commission_usd_round_turn,
                      "swap_usd": costs.swap_usd},
            "assumptions": ["No margin/leverage check: broker leverage and margin rules are not configured.",
                            "Open trade is not marked to market and no equity change is booked."],
        }

    # Mid-price OHLC converted to executable side with half-spread at each fill,
    # plus adverse slippage on both sides.
    half_spread = costs.spread_price / 2.0
    if direction == "BUY":
        executable_entry = entry + half_spread + costs.slippage_price_per_side
        executable_exit = exit_price - half_spread - costs.slippage_price_per_side
    else:
        executable_entry = entry - half_spread - costs.slippage_price_per_side
        executable_exit = exit_price + half_spread + costs.slippage_price_per_side
    units = lot * contract
    mid_gross_quote = units * (exit_price - entry) * side
    executable_gross_quote = units * (executable_exit - executable_entry) * side
    gross_usd = mid_gross_quote * conversion
    spread_cost_usd = units * costs.spread_price * conversion
    slippage_cost_usd = units * 2.0 * costs.slippage_price_per_side * conversion
    net = gross_usd - spread_cost_usd - slippage_cost_usd - costs.commission_usd_round_turn - costs.swap_usd
    ending = equity + net
    return {
        "simulator_id": SIMULATOR_ID, "trade_id": trade_id, "symbol": symbol.upper(),
        "direction": direction, "status": "CLOSED",
        "source_snapshot_id": source_snapshot_id, "source": source,
        "source_license_ref": source_license_ref, "provider_dataset_id": provider_dataset_id,
        "starting_equity_usd": round(equity, 8), "ending_equity_usd": round(ending, 8),
        "lot_size": FIXED_LOT, "contract_units": units,
        "entry_price": entry, "executable_entry_price": executable_entry,
        "stop_loss": stop, "take_profit": target, "exit_price": exit_price,
        "executable_exit_price": executable_exit, "exit_reason": exit_reason,
        "exit_time": exit_time, "quote_to_usd_rate_at_exit": conversion,
        "gross_pnl_usd": round(gross_usd, 8),
        "executable_pnl_after_spread_slippage_usd": round(executable_gross_quote * conversion, 8),
        "costs_usd": {
            "spread": round(spread_cost_usd, 8),
            "slippage": round(slippage_cost_usd, 8),
            "spread_and_slippage": round(spread_cost_usd + slippage_cost_usd, 8),
            "commission": round(costs.commission_usd_round_turn, 8),
            "swap": round(costs.swap_usd, 8),
        },
        "net_pnl_usd": round(net, 8),
        "return_on_starting_equity_pct": round(net / equity * 100.0, 8),
        "assumptions": [
            "Fixed 0.01 lot per trade; no compounding or dynamic position sizing.",
            "One trade replayed at a time; overlapping positions and portfolio margin are not modeled.",
            "OHLC ambiguity resolves stop-first; intrabar tick path is unavailable.",
            "Spread and slippage are explicit symmetric price assumptions; commission and swap are explicit USD amounts.",
            "quote_to_usd_rate_at_exit must be a sourced conversion; no FX conversion is guessed.",
            "No margin/leverage check: broker leverage, stop-out and margin rules are not configured.",
        ],
    }


def mark_to_market(
    *,
    entry_price: float,
    mark_price: float,
    direction: str,
    quote_to_usd_rate: float,
    costs: ExecutionCosts,
    lot_size: float = FIXED_LOT,
    contract_units_per_lot: float = STANDARD_CONTRACT_UNITS,
) -> dict[str, Any]:
    """Return explicit estimated net liquidation P&L for one open fixed-lot position.

    This is a mark only: it never changes account balance or closes a position.
    Commission and swap are the caller-supplied round-turn/accrued amounts.
    """
    if direction not in {"BUY", "SELL"}:
        raise SimulationInputError("direction must be BUY or SELL")
    entry = _number(entry_price, "entry_price", positive=True)
    mark = _number(mark_price, "mark_price", positive=True)
    conversion = _number(quote_to_usd_rate, "quote_to_usd_rate", positive=True)
    lot = _number(lot_size, "lot_size", positive=True)
    contract = _number(contract_units_per_lot, "contract_units_per_lot", positive=True)
    if lot != FIXED_LOT:
        raise SimulationInputError("This research configuration is fixed at 0.01 lot per trade")
    costs.validate()
    side = 1.0 if direction == "BUY" else -1.0
    half_spread = costs.spread_price / 2.0
    if direction == "BUY":
        executable_entry = entry + half_spread + costs.slippage_price_per_side
        executable_exit = mark - half_spread - costs.slippage_price_per_side
    else:
        executable_entry = entry - half_spread - costs.slippage_price_per_side
        executable_exit = mark + half_spread + costs.slippage_price_per_side
    units = lot * contract
    gross = units * (mark - entry) * side * conversion
    spread_cost = units * costs.spread_price * conversion
    slippage_cost = units * 2.0 * costs.slippage_price_per_side * conversion
    net = gross - spread_cost - slippage_cost - costs.commission_usd_round_turn - costs.swap_usd
    return {
        "direction": direction,
        "lot_size": FIXED_LOT,
        "contract_units": units,
        "entry_price": entry,
        "mark_price": mark,
        "executable_entry_price": executable_entry,
        "executable_liquidation_price": executable_exit,
        "quote_to_usd_rate": conversion,
        "gross_unrealized_pnl_usd": round(gross, 8),
        "estimated_liquidation_costs_usd": {
            "spread": round(spread_cost, 8),
            "slippage": round(slippage_cost, 8),
            "commission": round(costs.commission_usd_round_turn, 8),
            "swap": round(costs.swap_usd, 8),
        },
        "estimated_net_liquidation_pnl_usd": round(net, 8),
        "assumption": "No partial TP allocation or margin model; explicit costs and conversion only.",
    }


def simulate_sequence(
    trades: list[dict[str, Any]], *, starting_equity_usd: float = STARTING_CAPITAL_USD
) -> dict[str, Any]:
    """Sequential fixed-lot replay. Each trade must include all simulate_trade inputs."""
    equity = _number(starting_equity_usd, "starting_equity_usd", positive=True)
    if not isinstance(trades, list):
        raise SimulationInputError("trades must be a list")
    results = []
    for trade in trades:
        if not isinstance(trade, dict):
            raise SimulationInputError("each trade must be an object")
        result = simulate_trade(**{**trade, "starting_equity_usd": equity, "lot_size": FIXED_LOT})
        results.append(result)
        if result["status"] == "CLOSED":
            equity = result["ending_equity_usd"]
    closed = [item for item in results if item["status"] == "CLOSED"]
    wins = sum(item["net_pnl_usd"] > 0 for item in closed)
    losses = sum(item["net_pnl_usd"] < 0 for item in closed)
    return {
        "simulator_id": SIMULATOR_ID, "status": "RESEARCH_ONLY",
        "starting_capital_usd": _number(starting_equity_usd, "starting_equity_usd", positive=True),
        "fixed_lot_per_trade": FIXED_LOT, "trades_received": len(results),
        "closed_trades": len(closed),
        "open_unresolved_trades": sum(item["status"] == "OPEN_UNRESOLVED" for item in results),
        "wins": wins, "losses": losses,
        "win_rate_pct": round(wins / len(closed) * 100.0, 4) if closed else None,
        "ending_equity_usd": round(equity, 8),
        "net_pnl_usd": round(equity - starting_equity_usd, 8),
        "results": results,
        "limitations": [
            "Sequential trade accounting only; no concurrent portfolio exposure.",
            "No leverage or margin/stop-out modeling until broker-specific rules are supplied.",
            "No result is evidence of future profitability or a guaranteed win rate.",
        ],
    }
