from datetime import datetime, timezone
import pytest

from app.research.trade_execution_ledger import TradeExecutionLedger, normalize_trade


def trade(**overrides):
    value = {
        "trade_id": "trade-001", "forecast_id": "forecast-001",
        "family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
        "direction": "BUY", "opened_at": "2026-12-19T09:00:00Z",
        "closed_at": "2026-12-19T09:05:00Z", "entry_price": 1.1000,
        "exit_price": 1.1010, "quantity": 0.1, "exit_reason": "TIME_EXIT",
        "execution_venue": "demo-venue", "fill_id": "fill-001",
        "data_source": "execution-adapter-test",
        "spread_cost_bps": 0.5, "commission_cost_bps": 0.2,
        "slippage_cost_bps": 0.1, "swap_cost_bps": 0.0,
        "stop_loss": 1.0980, "take_profit": 1.1030,
    }
    value.update(overrides)
    return value


def test_trade_net_return_is_computed_from_fill_prices_and_all_costs():
    item, checksum, _ = normalize_trade(
        trade(), now=datetime(2026, 12, 19, 9, 6, tzinfo=timezone.utc))
    assert item["gross_return_bps"] == pytest.approx((1.1010 / 1.1 - 1) * 10000)
    assert item["total_cost_bps"] == pytest.approx(0.8)
    assert item["net_return_bps"] == pytest.approx(item["gross_return_bps"] - 0.8)
    assert len(checksum) == 64
    assert item["provider_authentication"] == "NOT_PERFORMED"


def test_rejects_missing_cost_component_and_naive_time():
    bad_cost = trade()
    del bad_cost["swap_cost_bps"]
    with pytest.raises(ValueError):
        normalize_trade(bad_cost)
    with pytest.raises(ValueError):
        normalize_trade(trade(opened_at="2026-12-19T09:00:00"))


def test_take_profit_and_stop_loss_require_consistent_frozen_levels():
    with pytest.raises(ValueError):
        normalize_trade(trade(exit_reason="TAKE_PROFIT", take_profit=None))
    with pytest.raises(ValueError):
        normalize_trade(trade(direction="BUY", exit_reason="STOP_LOSS",
                              exit_price=1.0990, stop_loss=1.0980))


def test_execution_ledger_is_immutable_and_idempotent(tmp_path):
    store = TradeExecutionLedger(str(tmp_path / "trades.sqlite3"))
    first = trade()
    assert store.add_many([first])["inserted"] == 1
    assert store.add_many([first])["duplicates_ignored"] == 1
    changed = trade(exit_price=1.1020)
    with pytest.raises(ValueError):
        store.add_many([changed])
    assert len(store.list()) == 1


def test_audit_groups_by_family_pair_session_and_keeps_costs(tmp_path):
    store = TradeExecutionLedger(str(tmp_path / "trades.sqlite3"))
    store.add_many([trade(), trade(trade_id="trade-002", symbol="GBPUSD",
                                  forecast_id="forecast-002", fill_id="fill-002")])
    audit = store.audit()
    assert audit["trade_count"] == 2
    assert len(audit["groups"]) == 2
    assert all(group["minimum_sample_met"] is False for group in audit["groups"])
    assert audit["trade_execution"] == "DISABLED"
