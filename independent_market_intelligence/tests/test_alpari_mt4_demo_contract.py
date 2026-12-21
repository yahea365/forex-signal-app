from datetime import datetime, timezone, timedelta

import pytest

from app.research.alpari_mt4_demo_contract import (
    DemoExecutionBlocked,
    build_demo_order_intent,
    verify_demo_account_evidence,
)


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
EVIDENCE = {
    "broker": "ALPARI",
    "platform": "MT4",
    "trade_mode": "DEMO",
    "is_demo": True,
    "evidence_source": "MT4_TERMINAL",
    "server": "Alpari-Demo-Server",
    "account_fingerprint": "a" * 64,
    "observed_at": NOW.isoformat(),
}
POLICY = {
    "allowed_symbols": ["EURUSD", "GBPUSD"],
    "min_volume_lots": 0.01,
    "max_volume_lots": 0.10,
    "volume_step_lots": 0.01,
    "max_quote_age_seconds": 5,
    "max_spread_points": 25,
    "max_risk_percent": 0.5,
    "requested_risk_percent": 0.25,
}


def _intent(**overrides):
    args = {
        "evidence": EVIDENCE,
        "policy": POLICY,
        "symbol": "EURUSD",
        "direction": "BUY",
        "volume_lots": 0.01,
        "entry_price": 1.1000,
        "stop_loss": 1.0990,
        "take_profit": 1.1020,
        "quote_timestamp": NOW.isoformat(),
        "spread_points": 12,
        "idempotency_key": "imi-demo-order-0001",
        "now": NOW,
    }
    args.update(overrides)
    return build_demo_order_intent(**args)


def test_demo_account_evidence_requires_terminal_reported_demo_mode():
    verified = verify_demo_account_evidence(EVIDENCE, now=NOW)
    assert verified["trade_mode"] == "DEMO"
    assert verified["verification_status"] == "TERMINAL_REPORTED_DEMO_NOT_BROKER_SIGNED"


@pytest.mark.parametrize("changes", [
    {"trade_mode": "REAL", "is_demo": False},
    {"is_demo": False},
    {"evidence_source": "USER_INPUT"},
    {"platform": "MT5"},
    {"broker": "OTHER"},
    {"account_fingerprint": "not-a-digest"},
    {"server": ""},
])
def test_account_evidence_fails_closed(changes):
    evidence = {**EVIDENCE, **changes}
    with pytest.raises(DemoExecutionBlocked):
        verify_demo_account_evidence(evidence, now=NOW)


def test_stale_or_future_account_evidence_is_rejected():
    stale = {**EVIDENCE, "observed_at": (NOW - timedelta(seconds=61)).isoformat()}
    future = {**EVIDENCE, "observed_at": (NOW + timedelta(seconds=1)).isoformat()}
    with pytest.raises(DemoExecutionBlocked):
        verify_demo_account_evidence(stale, now=NOW)
    with pytest.raises(DemoExecutionBlocked):
        verify_demo_account_evidence(future, now=NOW)


def test_valid_order_intent_is_demo_only_and_not_sent():
    result = _intent()
    assert result["account_mode"] == "DEMO"
    assert result["execution_status"] == "PREPARED_NOT_SENT"
    assert result["transport_status"] == "NOT_CONNECTED"
    assert result["live_routing"] == "FORBIDDEN"
    assert result["broker_order_id"] is None
    assert len(result["intent_sha256"]) == 64


@pytest.mark.parametrize("overrides", [
    {"symbol": "USDJPY"},
    {"direction": "HOLD"},
    {"volume_lots": 0.02 + 0.005},
    {"volume_lots": 0.20},
    {"stop_loss": 1.1010},
    {"take_profit": 1.0990},
    {"spread_points": 26},
    {"quote_timestamp": (NOW - timedelta(seconds=6)).isoformat()},
    {"quote_timestamp": (NOW + timedelta(seconds=1)).isoformat()},
    {"idempotency_key": "short"},
])
def test_order_intent_rejects_invalid_order_or_market_state(overrides):
    with pytest.raises(DemoExecutionBlocked):
        _intent(**overrides)


def test_order_intent_rejects_live_account_even_when_symbol_and_order_are_valid():
    live = {**EVIDENCE, "trade_mode": "REAL", "is_demo": False}
    with pytest.raises(DemoExecutionBlocked):
        _intent(evidence=live)


def test_order_intent_rejects_missing_risk_policy():
    policy = dict(POLICY)
    policy.pop("max_risk_percent")
    with pytest.raises(DemoExecutionBlocked):
        _intent(policy=policy)


def test_order_intent_rejects_requested_risk_above_cap():
    policy = {**POLICY, "requested_risk_percent": 0.75}
    with pytest.raises(DemoExecutionBlocked):
        _intent(policy=policy)
