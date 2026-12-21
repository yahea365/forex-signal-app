"""Deterministic offline lifecycle simulator for Alpari MT4 Demo order intents.

This is NOT a broker adapter. It accepts only the fail-closed Demo intent contract,
uses simulated broker events, performs no network/file I/O, and can never send orders.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


SIMULATOR_ID = "IMI-DEMO-LIFECYCLE-SIM-001"
SIMULATED_SOURCE = "SIMULATED_BROKER_FIXTURE"
TERMINAL_STATES = {
    "FILLED", "REJECTED", "CANCELLED", "PARTIALLY_FILLED_CANCELLED",
    "EXPIRED", "PARTIALLY_FILLED_EXPIRED",
}


class LifecycleSimulationError(ValueError):
    """Raised when an offline simulated lifecycle transition is invalid."""


def hmac_compare_digest(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False)


def _positive_number(value: Any, field_name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LifecycleSimulationError(f"{field_name} must be a finite number")
    number = float(value)
    if not math.isfinite(number) or (number < 0 if allow_zero else number <= 0):
        qualifier = "non-negative" if allow_zero else "positive"
        raise LifecycleSimulationError(f"{field_name} must be finite and {qualifier}")
    return number


def _copy(value: Any) -> Any:
    return deepcopy(value)


@dataclass
class _Order:
    order_id: str
    idempotency_key: str
    intent_sha256: str
    symbol: str
    direction: str
    requested_lots: float
    filled_lots: float = 0.0
    status: str = "CREATED"
    simulated_broker_order_id: str | None = None
    pre_disconnect_status: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)


class DemoOrderLifecycleSimulator:
    """In-memory deterministic state machine; no broker or external transport exists."""

    def __init__(self) -> None:
        self.connected = True  # simulated fixture channel only
        self._orders: dict[str, _Order] = {}
        self._idempotency: dict[str, str] = {}
        self._event_ids: dict[str, str] = {}
        self._event_chain: list[dict[str, Any]] = []
        self._last_event_hash = "0" * 64

    @staticmethod
    def _validate_intent(intent: dict[str, Any]) -> tuple[str, str, float, str, str]:
        if not isinstance(intent, dict):
            raise LifecycleSimulationError("Demo order intent must be an object")
        required = {
            "contract": "IMI-ALPARI-MT4-DEMO-ORDER-INTENT-V1",
            "broker": "ALPARI",
            "platform": "MT4",
            "account_mode": "DEMO",
            "execution_status": "PREPARED_NOT_SENT",
            "transport_status": "NOT_CONNECTED",
            "live_routing": "FORBIDDEN",
        }
        for key, expected in required.items():
            if intent.get(key) != expected:
                raise LifecycleSimulationError(f"intent {key} must equal {expected}")
        if intent.get("broker_order_id") is not None:
            raise LifecycleSimulationError("prepared intent cannot contain a broker order id")
        fingerprint = intent.get("account_fingerprint")
        digest = intent.get("intent_sha256")
        if not isinstance(fingerprint, str) or not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
            raise LifecycleSimulationError("verified Demo account fingerprint is required")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise LifecycleSimulationError("canonical intent SHA-256 is required")
        canonical_intent = dict(intent)
        canonical_intent.pop("intent_sha256", None)
        calculated_digest = hashlib.sha256(_canonical(canonical_intent).encode("utf-8")).hexdigest()
        if not hmac_compare_digest(calculated_digest, digest):
            raise LifecycleSimulationError("intent SHA-256 does not match canonical content")
        idempotency_key = intent.get("idempotency_key")
        if not isinstance(idempotency_key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{12,128}", idempotency_key):
            raise LifecycleSimulationError("valid intent idempotency key is required")
        symbol = intent.get("symbol")
        direction = intent.get("direction")
        if not isinstance(symbol, str) or not symbol.strip() or direction not in {"BUY", "SELL"}:
            raise LifecycleSimulationError("valid symbol and direction are required")
        lots = _positive_number(intent.get("volume_lots"), "volume_lots")
        return idempotency_key, symbol.strip().upper(), lots, direction, digest

    def submit(self, intent: dict[str, Any]) -> dict[str, Any]:
        """Register a PREPARED_NOT_SENT intent for simulated events only."""
        key, symbol, lots, direction, digest = self._validate_intent(intent)
        existing_id = self._idempotency.get(key)
        if existing_id:
            existing = self._orders[existing_id]
            if existing.intent_sha256 != digest:
                raise LifecycleSimulationError("idempotency key reused for a different intent")
            return self.get_order(existing_id)
        order_id = f"SIM-{len(self._orders) + 1:08d}"
        order = _Order(order_id, key, digest, symbol, direction, lots)
        self._orders[order_id] = order
        self._idempotency[key] = order_id
        self._append_event(order, "INTENT_REGISTERED", {"intent_sha256": digest})
        return self.get_order(order_id)

    def apply_event(
        self,
        order_id: str,
        *,
        event_id: str,
        event_type: str,
        executed_lots: float | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Apply one deterministic simulated broker event with replay-safe event identity."""
        order = self._get(order_id)
        if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", event_id):
            raise LifecycleSimulationError("event_id must be 8-128 safe characters")
        payload = {
            "order_id": order_id, "event_id": event_id, "event_type": event_type,
            "executed_lots": executed_lots, "reason": reason,
        }
        event_digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
        prior = self._event_ids.get(event_id)
        if prior:
            if prior != event_digest:
                raise LifecycleSimulationError("event_id replayed with conflicting content")
            return self.get_order(order_id)
        if not self.connected:
            raise LifecycleSimulationError("simulated channel disconnected; reconcile after reconnect")
        if order.status in TERMINAL_STATES:
            raise LifecycleSimulationError("terminal order cannot accept further lifecycle events")

        if event_type == "ACCEPT":
            if order.status != "CREATED":
                raise LifecycleSimulationError("ACCEPT is only valid for a newly registered intent")
            order.status = "ACCEPTED"
            order.simulated_broker_order_id = f"SIM-BROKER-{order.order_id}"
        elif event_type == "REJECT":
            if order.status != "CREATED":
                raise LifecycleSimulationError("REJECT is only valid before acceptance")
            if not isinstance(reason, str) or not reason.strip():
                raise LifecycleSimulationError("a simulated rejection reason is required")
            order.status = "REJECTED"
        elif event_type in {"PARTIAL_FILL", "FILL"}:
            if order.status not in {"ACCEPTED", "PARTIALLY_FILLED"}:
                raise LifecycleSimulationError("fill requires an accepted non-terminal order")
            quantity = _positive_number(executed_lots, "executed_lots")
            remaining = order.requested_lots - order.filled_lots
            if quantity > remaining + 1e-10:
                raise LifecycleSimulationError("simulated fill exceeds remaining requested volume")
            if event_type == "FILL" and not math.isclose(quantity, remaining, rel_tol=0.0, abs_tol=1e-10):
                raise LifecycleSimulationError("FILL must consume the exact remaining volume")
            if event_type == "PARTIAL_FILL" and quantity >= remaining - 1e-10:
                raise LifecycleSimulationError("PARTIAL_FILL must leave a positive remaining volume")
            order.filled_lots = round(order.filled_lots + quantity, 10)
            order.status = "FILLED" if math.isclose(order.filled_lots, order.requested_lots, rel_tol=0.0, abs_tol=1e-10) else "PARTIALLY_FILLED"
        elif event_type == "CANCEL":
            if order.status not in {"ACCEPTED", "PARTIALLY_FILLED"}:
                raise LifecycleSimulationError("CANCEL requires an accepted non-terminal order")
            order.status = "PARTIALLY_FILLED_CANCELLED" if order.filled_lots > 0 else "CANCELLED"
        elif event_type == "EXPIRE":
            if order.status not in {"ACCEPTED", "PARTIALLY_FILLED"}:
                raise LifecycleSimulationError("EXPIRE requires an accepted non-terminal order")
            order.status = "PARTIALLY_FILLED_EXPIRED" if order.filled_lots > 0 else "EXPIRED"
        else:
            raise LifecycleSimulationError("unsupported simulated event type")
        self._event_ids[event_id] = event_digest
        self._append_event(order, event_type, payload)
        return self.get_order(order_id)

    def disconnect(self) -> dict[str, Any]:
        """Mark unresolved states UNKNOWN; no automatic retry or duplicate submission."""
        self.connected = False
        for order in self._orders.values():
            if order.status not in TERMINAL_STATES and order.status != "UNKNOWN":
                order.pre_disconnect_status = order.status
                order.status = "UNKNOWN"
                self._append_event(order, "CHANNEL_DISCONNECTED", {"previous_status": order.pre_disconnect_status})
        return self.status()

    def reconnect(self) -> dict[str, Any]:
        """Restore only the simulated channel; UNKNOWN orders remain blocked pending reconciliation."""
        self.connected = True
        self._append_global_event("CHANNEL_RECONNECTED", {"orders_requiring_reconciliation": [
            item.order_id for item in self._orders.values() if item.status == "UNKNOWN"
        ]})
        return self.status()

    def reconcile(
        self,
        order_id: str,
        *,
        event_id: str,
        broker_status: str,
        cumulative_filled_lots: float,
        simulated_broker_order_id: str,
    ) -> dict[str, Any]:
        """Resolve UNKNOWN from explicit simulated broker fixture state, never from inference."""
        order = self._get(order_id)
        if not self.connected:
            raise LifecycleSimulationError("reconciliation requires a reconnected simulated channel")
        if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", event_id):
            raise LifecycleSimulationError("event_id must be 8-128 safe characters")
        if not isinstance(simulated_broker_order_id, str) or not simulated_broker_order_id.startswith("SIM-BROKER-"):
            raise LifecycleSimulationError("only simulated broker identifiers are accepted")
        filled = _positive_number(cumulative_filled_lots, "cumulative_filled_lots", allow_zero=True)
        payload = {
            "order_id": order_id, "event_id": event_id, "broker_status": broker_status,
            "cumulative_filled_lots": filled, "simulated_broker_order_id": simulated_broker_order_id,
        }
        event_digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
        prior = self._event_ids.get(event_id)
        if prior:
            if prior != event_digest:
                raise LifecycleSimulationError("event_id replayed with conflicting content")
            return self.get_order(order_id)
        if order.status != "UNKNOWN":
            raise LifecycleSimulationError("only UNKNOWN orders require reconciliation")
        if filled > order.requested_lots + 1e-10 or filled + 1e-10 < order.filled_lots:
            raise LifecycleSimulationError("reconciliation volume is inconsistent with requested/prior fill")
        allowed = {"ACCEPTED", "PARTIALLY_FILLED", "FILLED", "REJECTED", "CANCELLED", "EXPIRED"}
        if broker_status not in allowed:
            raise LifecycleSimulationError("unsupported simulated reconciliation status")
        if broker_status == "ACCEPTED" and filled != 0:
            raise LifecycleSimulationError("ACCEPTED reconciliation cannot report fills")
        if broker_status == "PARTIALLY_FILLED" and not (0 < filled < order.requested_lots):
            raise LifecycleSimulationError("PARTIALLY_FILLED requires a partial cumulative fill")
        if broker_status == "FILLED" and not math.isclose(filled, order.requested_lots, rel_tol=0.0, abs_tol=1e-10):
            raise LifecycleSimulationError("FILLED requires the full requested volume")
        if broker_status == "REJECTED" and filled != 0:
            raise LifecycleSimulationError("REJECTED cannot report executed volume")
        if broker_status in {"CANCELLED", "EXPIRED"} and filled >= order.requested_lots:
            raise LifecycleSimulationError("cancelled/expired order cannot be fully filled")
        order.filled_lots = round(filled, 10)
        if broker_status in {"CANCELLED", "EXPIRED"} and filled > 0:
            order.status = "PARTIALLY_FILLED_" + broker_status
        else:
            order.status = broker_status
        order.simulated_broker_order_id = simulated_broker_order_id
        order.pre_disconnect_status = None
        self._event_ids[event_id] = event_digest
        self._append_event(order, "RECONCILED", payload)
        return self.get_order(order_id)

    def get_order(self, order_id: str) -> dict[str, Any]:
        order = self._get(order_id)
        return {
            "simulator_id": SIMULATOR_ID,
            "simulation_only": True,
            "broker_connection": "NONE",
            "live_routing": "FORBIDDEN",
            "order_id": order.order_id,
            "idempotency_key": order.idempotency_key,
            "intent_sha256": order.intent_sha256,
            "symbol": order.symbol,
            "direction": order.direction,
            "requested_lots": order.requested_lots,
            "filled_lots": order.filled_lots,
            "remaining_lots": round(order.requested_lots - order.filled_lots, 10),
            "status": order.status,
            "simulated_broker_order_id": order.simulated_broker_order_id,
            "pre_disconnect_status": order.pre_disconnect_status,
            "events": _copy(order.events),
        }

    def status(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for order in self._orders.values():
            counts[order.status] = counts.get(order.status, 0) + 1
        return {
            "simulator_id": SIMULATOR_ID, "simulation_only": True,
            "broker_connection": "NONE", "connected_fixture_channel": self.connected,
            "live_routing": "FORBIDDEN", "orders": len(self._orders),
            "orders_requiring_reconciliation": counts.get("UNKNOWN", 0),
            "status_counts": counts, "event_count": len(self._event_chain),
            "event_chain_sha256": self._last_event_hash,
        }

    def export_event_chain(self) -> list[dict[str, Any]]:
        return _copy(self._event_chain)

    def _get(self, order_id: str) -> _Order:
        if not isinstance(order_id, str) or order_id not in self._orders:
            raise LifecycleSimulationError("unknown simulated order id")
        return self._orders[order_id]

    def _append_event(self, order: _Order, event_type: str, payload: dict[str, Any]) -> None:
        self._append_global_event(event_type, {"order_id": order.order_id, **payload})
        order.events.append(_copy(self._event_chain[-1]))

    def _append_global_event(self, event_type: str, payload: dict[str, Any]) -> None:
        body = {
            "sequence": len(self._event_chain) + 1,
            "simulator_id": SIMULATOR_ID,
            "source": SIMULATED_SOURCE,
            "event_type": event_type,
            "payload": payload,
            "previous_event_sha256": self._last_event_hash,
        }
        digest = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
        record = {**body, "event_sha256": digest}
        self._event_chain.append(record)
        self._last_event_hash = digest
