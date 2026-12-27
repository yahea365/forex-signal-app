from datetime import datetime, timezone, timedelta

import pytest

from app.research.paper_simulator import (
    ExecutionCosts, SimulationInputError, STARTING_CAPITAL_USD, FIXED_LOT,
    simulate_trade, simulate_sequence,
)


def candles(*rows):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        {"timestamp": (base + timedelta(minutes=i)).isoformat(),
         "open": row[0], "high": row[1], "low": row[2], "close": row[3]}
        for i, row in enumerate(rows)
    ]


def costs():
    return ExecutionCosts(spread_price=0.0001, slippage_price_per_side=0.00002,
                          commission_usd_round_turn=0.07, swap_usd=0.0)


def trade(**overrides):
    args = dict(
        trade_id="T-001", symbol="EURUSD", direction="BUY",
        source_snapshot_id="SNAP-001", source="approved-test-provider",
        source_license_ref="licence-ref-001", provider_dataset_id="dataset-001",
        entry_price=1.1000, stop_loss=1.0990, take_profit=1.1020,
        issued_at="2026-01-01T00:00:00+00:00",
        candles=candles((1.1000, 1.1010, 1.0995, 1.1005),
                        (1.1005, 1.1022, 1.1001, 1.1018)),
        quote_to_usd_rate_at_exit=1.0, costs=costs(),
    )
    args.update(overrides)
    return args


def test_fixed_capital_and_lot_contract():
    result = simulate_trade(**trade())
    assert result["starting_equity_usd"] == STARTING_CAPITAL_USD == 100.0
    assert result["lot_size"] == FIXED_LOT == 0.01
    assert result["contract_units"] == 1000.0
    assert result["status"] == "CLOSED"
    assert result["exit_reason"] == "TAKE_PROFIT"


def test_stop_first_when_same_ohlc_bar_hits_stop_and_target():
    args = trade(candles=candles((1.1000, 1.1030, 1.0980, 1.1010)))
    result = simulate_trade(**args)
    assert result["exit_reason"] == "STOP_LOSS"


def test_gap_through_stop_uses_worse_open_fill():
    args = trade(candles=candles((1.0970, 1.0980, 1.0960, 1.0975)))
    result = simulate_trade(**args)
    assert result["exit_price"] == 1.0970
    assert result["exit_reason"] == "STOP_LOSS"


def test_sell_stop_and_target_geometry():
    args = trade(direction="SELL", stop_loss=1.1010, take_profit=1.0980,
                 candles=candles((1.1000, 1.1005, 1.0975, 1.0980)))
    result = simulate_trade(**args)
    assert result["exit_reason"] == "TAKE_PROFIT"
    assert result["net_pnl_usd"] > 0


def test_missing_costs_or_conversion_never_defaults_to_zero():
    with pytest.raises(TypeError):
        simulate_trade(**{k: v for k, v in trade().items() if k != "costs"})
    with pytest.raises(SimulationInputError):
        simulate_trade(**trade(quote_to_usd_rate_at_exit=None))


def test_fixed_lot_cannot_be_overridden():
    with pytest.raises(SimulationInputError):
        simulate_trade(**trade(lot_size=0.1))


def test_nonchronological_and_invalid_candles_rejected():
    rows = candles((1.1, 1.101, 1.099, 1.100), (1.1, 1.101, 1.099, 1.100))
    rows[1]["timestamp"] = rows[0]["timestamp"]
    with pytest.raises(SimulationInputError):
        simulate_trade(**trade(candles=rows))
    with pytest.raises(SimulationInputError):
        simulate_trade(**trade(candles=[{"timestamp": "2026-01-01", "open": 1.1,
                                         "high": 1.0, "low": 1.09, "close": 1.1}]))


def test_unresolved_trade_does_not_change_equity():
    result = simulate_trade(**trade(candles=candles((1.1, 1.1005, 1.0995, 1.1))))
    assert result["status"] == "OPEN_UNRESOLVED"
    assert result["ending_equity_usd"] == 100.0
    assert result["net_pnl_usd"] is None


def test_sequence_keeps_fixed_lot_and_rolls_equity_sequentially():
    result = simulate_sequence([trade(), trade(trade_id="T-002")])
    assert result["starting_capital_usd"] == 100.0
    assert result["fixed_lot_per_trade"] == 0.01
    assert result["closed_trades"] == 2
    assert result["ending_equity_usd"] > 100.0
    assert all(x["lot_size"] == 0.01 for x in result["results"])


def test_quote_conversion_applied_to_pnl():
    usd = simulate_trade(**trade(quote_to_usd_rate_at_exit=1.0))
    half = simulate_trade(**trade(quote_to_usd_rate_at_exit=0.5))
    assert half["gross_pnl_usd"] == pytest.approx(usd["gross_pnl_usd"] * 0.5)


def test_pre_signal_candles_are_never_used_for_outcome():
    rows = candles((1.1000, 1.1005, 1.0980, 1.0990),
                   (1.1000, 1.1025, 1.0995, 1.1020))
    result = simulate_trade(**trade(candles=rows, issued_at="2026-01-01T00:01:00+00:00"))
    assert result["exit_reason"] == "TAKE_PROFIT"
    assert result["exit_time"] == rows[1]["timestamp"]


def test_no_post_signal_candles_remains_unresolved():
    rows = candles((1.1000, 1.1025, 1.0980, 1.1000))
    result = simulate_trade(**trade(candles=rows, issued_at="2026-01-02T00:00:00+00:00"))
    assert result["status"] == "OPEN_UNRESOLVED"
    assert result["exit_reason"] == "NO_POST_SIGNAL_CANDLES"


def test_gross_net_pnl_and_execution_costs_are_separately_accounted():
    result = simulate_trade(**trade())
    costs = result["costs_usd"]
    assert costs["spread"] > 0
    assert costs["slippage"] > 0
    assert result["gross_pnl_usd"] > result["executable_pnl_after_spread_slippage_usd"]
    expected_net = (
        result["gross_pnl_usd"] - costs["spread"] - costs["slippage"]
        - costs["commission"] - costs["swap"]
    )
    assert result["net_pnl_usd"] == pytest.approx(expected_net)
    assert result["ending_equity_usd"] == pytest.approx(100.0 + expected_net)
