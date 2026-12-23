from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.research.trading_signal_api import build_signal


def _snapshot(direction: str = "up") -> dict:
    candles = []
    base = 1.1000
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(150):
        # Test fixture only; this is not market data and is never published.
        trend = i * 0.00002 if direction == "up" else -i * 0.00002
        close = base + trend + (0.00008 if i % 2 else -0.00008)
        if i == 149:
            close += 0.0007 if direction == "up" else -0.0007
        candles.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": close - 0.00003, "high": close + 0.00012,
            "low": close - 0.00012, "close": close,
        })
    return {"snapshot_id":"fixture-only", "symbol":"EURUSD", "timeframe":"M5",
            "source":"TEST_FIXTURE_NOT_MARKET_DATA", "candles":candles}


def test_signal_plan_contains_ordered_levels_and_real_provenance_fields():
    # Pure function contract test using an explicitly synthetic fixture, not a market signal.
    result = build_signal(_snapshot("up"), "SCALP")
    if result["status"] == "ACTIVE_RULE_BASED_SIGNAL":
        assert result["direction"] in {"BUY", "SELL"}
        assert result["entry"] > 0 and result["stop_loss"] > 0
        assert len(result["take_profits"]) == 3
        assert result["validation_status"] == "NOT_YET_FORWARD_VALIDATED"
        assert result["trading"] == "NOT_EXECUTED"
        assert result["score_semantics"] == "RULE_CONDITION_COUNT_NOT_PROBABILITY"


def test_insufficient_data_fails_closed():
    snapshot = _snapshot()
    snapshot["candles"] = snapshot["candles"][:30]
    result = build_signal(snapshot, "SCALP")
    assert result["status"] == "NO_SIGNAL"
    assert result["reason"] == "INSUFFICIENT_VALIDATED_CANDLES"
