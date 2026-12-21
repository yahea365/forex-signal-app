from datetime import datetime, timezone

import pytest

from app.research.alpari_mt4_demo_contract import build_demo_order_intent
from app.research.demo_order_lifecycle import (
    DemoOrderLifecycleSimulator, LifecycleSimulationError, SIMULATOR_ID,
)


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
EVIDENCE = {
    "broker": "ALPARI", "platform": "MT4", "trade_mode": "DEMO", "is_demo": True,
    "evidence_source": "MT4_TERMINAL", "server": "Alpari-Demo-Server",
    "account_fingerprint": "a" * 64, "observed_at": NOW.isoformat(),
}
POLICY = {
    "allowed_symbols": ["EURUSD"], "min_volume_lots": 0.01, "max_volume_lots": 0.10,
    "volume_step_lots": 0.01, "max_quote_age_seconds": 5, "max_spread_points": 25,
    "max_risk_percent": 0.5, "requested_risk_percent": 0.25,
}


def intent(**overrides):
    args = {
        "evidence": EVIDENCE, "policy": POLICY, "symbol": "EURUSD", "direction": "BUY",
        "volume_lots": 0.03, "entry_price": 1.1000, "stop_loss": 1.0990,
        "take_profit": 1.1020, "quote_timestamp": NOW.isoformat(),
        "spread_points": 12, "idempotency_key": "imi-demo-lifecycle-0001", "now": NOW,
    }
    args.update(overrides)
    return build_demo_order_intent(**args)


def create():
    simulator = DemoOrderLifecycleSimulator()
    order = simulator.submit(intent())
    return simulator, order["order_id"]


def test_only_prepared_demo_intents_are_accepted_and_never_routed():
    simulator, order_id = create()
    state = simulator.get_order(order_id)
    assert state["simulator_id"] == SIMULATOR_ID
    assert state["status"] == "CREATED"
    assert state["simulation_only"] is True
    assert state["broker_connection"] == "NONE"
    assert state["live_routing"] == "FORBIDDEN"


@pytest.mark.parametrize("changes", [
    {"account_mode": "REAL"}, {"live_routing": "ALLOWED"},
    {"execution_status": "SENT"}, {"transport_status": "CONNECTED"},
    {"broker": "OTHER"}, {"platform": "MT5"}, {"broker_order_id": "123"},
])
def test_non_demo_or_non_prepared_intents_are_rejected(changes):
    simulator = DemoOrderLifecycleSimulator()
    payload = intent()
    payload.update(changes)
    with pytest.raises(LifecycleSimulationError):
        simulator.submit(payload)


def test_submit_is_idempotent_but_conflicting_intent_is_rejected():
    simulator = DemoOrderLifecycleSimulator()
    first = simulator.submit(intent())
    repeated = simulator.submit(intent())
    assert first["order_id"] == repeated["order_id"]
    assert simulator.status()["orders"] == 1
    changed = intent(entry_price=1.1001)
    with pytest.raises(LifecycleSimulationError):
        simulator.submit(changed)


def test_accept_partial_fill_and_final_fill_lifecycle():
    simulator, order_id = create()
    accepted = simulator.apply_event(order_id, event_id="event-accept-001", event_type="ACCEPT")
    assert accepted["status"] == "ACCEPTED"
    partial = simulator.apply_event(order_id, event_id="event-partial-001",
                                    event_type="PARTIAL_FILL", executed_lots=0.01)
    assert partial["status"] == "PARTIALLY_FILLED"
    assert partial["filled_lots"] == pytest.approx(0.01)
    filled = simulator.apply_event(order_id, event_id="event-fill-001",
                                   event_type="FILL", executed_lots=0.02)
    assert filled["status"] == "FILLED"
    assert filled["remaining_lots"] == pytest.approx(0.0)


def test_reject_and_cancel_paths():
    simulator, order_id = create()
    rejected = simulator.apply_event(order_id, event_id="event-reject-001",
                                     event_type="REJECT", reason="fixture_reject")
    assert rejected["status"] == "REJECTED"
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-002", event_type="ACCEPT")
    cancelled = simulator.apply_event(order_id, event_id="event-cancel-001", event_type="CANCEL")
    assert cancelled["status"] == "CANCELLED"


def test_partial_fill_then_cancel_preserves_executed_volume():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-003", event_type="ACCEPT")
    simulator.apply_event(order_id, event_id="event-partial-002",
                          event_type="PARTIAL_FILL", executed_lots=0.01)
    cancelled = simulator.apply_event(order_id, event_id="event-cancel-002", event_type="CANCEL")
    assert cancelled["status"] == "PARTIALLY_FILLED_CANCELLED"
    assert cancelled["filled_lots"] == pytest.approx(0.01)
    assert cancelled["remaining_lots"] == pytest.approx(0.02)


def test_fill_cannot_exceed_requested_volume_or_be_mislabelled_partial():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-004", event_type="ACCEPT")
    with pytest.raises(LifecycleSimulationError):
        simulator.apply_event(order_id, event_id="event-overfill-001",
                              event_type="FILL", executed_lots=0.04)
    with pytest.raises(LifecycleSimulationError):
        simulator.apply_event(order_id, event_id="event-not-partial-001",
                              event_type="PARTIAL_FILL", executed_lots=0.03)


def test_duplicate_event_is_idempotent_and_conflicting_replay_is_rejected():
    simulator, order_id = create()
    first = simulator.apply_event(order_id, event_id="event-accept-005", event_type="ACCEPT")
    again = simulator.apply_event(order_id, event_id="event-accept-005", event_type="ACCEPT")
    assert first["status"] == again["status"] == "ACCEPTED"
    with pytest.raises(LifecycleSimulationError):
        simulator.apply_event(order_id, event_id="event-accept-005",
                              event_type="REJECT", reason="conflict")


def test_disconnect_marks_unknown_and_blocks_retries_until_reconciliation():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-006", event_type="ACCEPT")
    unknown = simulator.disconnect()
    assert unknown["orders_requiring_reconciliation"] == 1
    assert simulator.get_order(order_id)["status"] == "UNKNOWN"
    with pytest.raises(LifecycleSimulationError):
        simulator.apply_event(order_id, event_id="event-fill-unknown", event_type="FILL",
                              executed_lots=0.03)
    simulator.reconnect()
    assert simulator.get_order(order_id)["status"] == "UNKNOWN"
    reconciled = simulator.reconcile(
        order_id, event_id="event-reconcile-001", broker_status="PARTIALLY_FILLED",
        cumulative_filled_lots=0.01, simulated_broker_order_id="SIM-BROKER-SIM-00000001",
    )
    assert reconciled["status"] == "PARTIALLY_FILLED"
    assert reconciled["remaining_lots"] == pytest.approx(0.02)


def test_reconciliation_rejects_impossible_or_inferred_states():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-007", event_type="ACCEPT")
    simulator.disconnect()
    simulator.reconnect()
    with pytest.raises(LifecycleSimulationError):
        simulator.reconcile(order_id, event_id="event-reconcile-bad1",
                            broker_status="FILLED", cumulative_filled_lots=0.02,
                            simulated_broker_order_id="SIM-BROKER-SIM-00000001")
    with pytest.raises(LifecycleSimulationError):
        simulator.reconcile(order_id, event_id="event-reconcile-bad2",
                            broker_status="UNKNOWN", cumulative_filled_lots=0,
                            simulated_broker_order_id="SIM-BROKER-SIM-00000001")
    with pytest.raises(LifecycleSimulationError):
        simulator.reconcile(order_id, event_id="event-reconcile-bad3",
                            broker_status="ACCEPTED", cumulative_filled_lots=0,
                            simulated_broker_order_id="LIVE-ORDER-1")


def test_expiry_and_terminal_state_guards():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-008", event_type="ACCEPT")
    expired = simulator.apply_event(order_id, event_id="event-expire-001", event_type="EXPIRE")
    assert expired["status"] == "EXPIRED"
    with pytest.raises(LifecycleSimulationError):
        simulator.apply_event(order_id, event_id="event-late-fill-001",
                              event_type="FILL", executed_lots=0.03)


def test_event_chain_is_hash_linked_and_fixture_only():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-009", event_type="ACCEPT")
    chain = simulator.export_event_chain()
    assert len(chain) == 2
    assert chain[0]["previous_event_sha256"] == "0" * 64
    assert chain[1]["previous_event_sha256"] == chain[0]["event_sha256"]
    assert all(item["source"] == "SIMULATED_BROKER_FIXTURE" for item in chain)
    assert simulator.status()["live_routing"] == "FORBIDDEN"


def test_intent_digest_binds_every_order_field():
    simulator = DemoOrderLifecycleSimulator()
    payload = intent()
    payload["volume_lots"] = 0.09
    with pytest.raises(LifecycleSimulationError):
        simulator.submit(payload)


def test_reconciliation_replay_is_idempotent_after_state_is_resolved():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-010", event_type="ACCEPT")
    simulator.disconnect()
    simulator.reconnect()
    kwargs = dict(
        event_id="event-reconcile-010", broker_status="PARTIALLY_FILLED",
        cumulative_filled_lots=0.01,
        simulated_broker_order_id="SIM-BROKER-SIM-00000001",
    )
    first = simulator.reconcile(order_id, **kwargs)
    repeated = simulator.reconcile(order_id, **kwargs)
    assert first["status"] == repeated["status"] == "PARTIALLY_FILLED"
    assert simulator.status()["event_count"] == 5


def test_reconciliation_event_id_conflict_is_rejected_without_state_mutation():
    simulator, order_id = create()
    simulator.apply_event(order_id, event_id="event-accept-011", event_type="ACCEPT")
    simulator.disconnect()
    simulator.reconnect()
    simulator.reconcile(
        order_id, event_id="event-reconcile-011", broker_status="ACCEPTED",
        cumulative_filled_lots=0,
        simulated_broker_order_id="SIM-BROKER-SIM-00000001",
    )
    before = simulator.get_order(order_id)
    with pytest.raises(LifecycleSimulationError):
        simulator.reconcile(
            order_id, event_id="event-reconcile-011", broker_status="FILLED",
            cumulative_filled_lots=0.03,
            simulated_broker_order_id="SIM-BROKER-SIM-00000001",
        )
    assert simulator.get_order(order_id) == before
