from datetime import datetime, timedelta, timezone

import pytest

from app.data.contracts import MarketSnapshot
from app.research.family_market_engines import ENGINE_VERSIONS, run_family_engine
from app.research.organizational import FamilyManager


def make_snapshot(count=160, drift=0.0004):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    price = 1.1000
    for index in range(count):
        open_price = price
        close = price * (1.0 + drift)
        high = max(open_price, close) * 1.0008
        low = min(open_price, close) * 0.9992
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": open_price, "high": high, "low": low, "close": close,
        })
        price = close
    return MarketSnapshot(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="TEST_FIXTURE_NOT_MARKET_EVIDENCE",
        source_timestamp=candles[-1]["timestamp"], snapshot_id="test-snapshot-family-engines",
    )


@pytest.mark.parametrize("family", ["SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"])
def test_each_family_has_a_distinct_engine_version_and_diagnostic_contract(family):
    result = run_family_engine(make_snapshot(), family)
    assert result["family"] == family
    assert result["engine_version"] == ENGINE_VERSIONS[family]
    assert result["diagnostic_only"] is True
    assert result["signal_voting"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"
    assert result["trading"] == "DISABLED"


def test_scalp_engine_does_not_claim_order_flow_without_tick_and_book_data():
    result = run_family_engine(make_snapshot(), "SCALP")
    assert result["microstructure_status"] == "UNAVAILABLE_NO_TICK_BID_ASK_OR_ORDER_BOOK"
    assert "order_book_depth" in result["data_requirements_missing"]
    assert "not true order flow" in result["interpretation"]


def test_swing_engine_uses_structure_and_pullback_features():
    result = run_family_engine(make_snapshot(), "SWING")
    assert "structure_state" in result
    assert "higher_high" in result and "higher_low" in result
    assert "pullback_distance_atr" in result


def test_multi_day_engine_exposes_missing_macro_context():
    result = run_family_engine(make_snapshot(), "MULTI_DAY")
    assert result["macro_context_status"] == "UNAVAILABLE_NO_RATES_INFLATION_OR_CROSS_ASSET_INPUTS"
    assert "central_bank_rates" in result["data_requirements_missing"]
    assert "trend_efficiency_60_bar" in result


def test_turning_point_engine_never_returns_probability_or_trade_signal():
    result = run_family_engine(make_snapshot(drift=-0.0001), "FUTURE_TURNING_POINT")
    assert result["probability"] is None
    assert result["win_rate_claim"] is None
    assert result["signal_emission"] == "DISABLED"


def test_family_manager_dispatches_only_its_dedicated_engine(monkeypatch):
    captured = {}

    def fake_scanners(snapshot, family=None):
        captured["family"] = family
        return {"scanners": [], "suite_status": "COMPLETED"}

    monkeypatch.setattr("app.research.organizational.run_specialist_scanners", fake_scanners)
    manager = FamilyManager("SWING")
    result = manager.scan(make_snapshot())
    assert captured["family"] == "SWING"
    assert result["dispatch_scope"] == "SWING"
    assert result["signal_emission"] == "DISABLED"


def test_short_snapshot_fails_closed_for_long_horizon_engine():
    with pytest.raises(ValueError, match="at least 120 candles"):
        run_family_engine(make_snapshot(count=80), "MULTI_DAY")


def test_unknown_family_engine_fails_closed():
    with pytest.raises(ValueError, match="unsupported IMI family engine"):
        run_family_engine(make_snapshot(), "UNKNOWN")
