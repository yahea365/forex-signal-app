from datetime import datetime, timezone, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.data.snapshot_registry import SnapshotRegistry
from app.research import outcome_api
from app.research.outcome_ledger import OutcomeLedger


def _snapshot(snapshot_id, count, source_time):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    price = 1.1000
    for index in range(count):
        close = price + 0.00005
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": price, "high": close + 0.0001,
            "low": price - 0.0001, "close": close,
        })
        price = close
    return {
        "snapshot_id": snapshot_id, "symbol": "EURUSD", "timeframe": "M5",
        "source": "licensed-test-vendor", "source_timestamp": source_time,
        "source_license_ref": "test-license", "provider_dataset_id": "test-dataset-v1",
        "candles": candles,
    }


def _client(monkeypatch, tmp_path):
    monkeypatch.setattr(outcome_api, "LEDGER", OutcomeLedger(str(tmp_path / "outcomes.sqlite3")))
    monkeypatch.setattr(outcome_api, "SNAPSHOTS", SnapshotRegistry(str(tmp_path / "snapshots.sqlite3")))
    monkeypatch.setattr(outcome_api, "ENV", "development")
    monkeypatch.setattr(outcome_api, "API_TOKEN", "")
    app = FastAPI()
    app.include_router(outcome_api.router)
    return TestClient(app)


def test_candidate_registration_and_server_side_outcome_resolution(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    decision_snapshot = _snapshot("decision-1", 120, "2026-01-01T10:00:00Z")
    outcome_snapshot = _snapshot("outcome-1", 123, "2026-01-01T10:15:00Z")
    assert client.post("/unused").status_code == 404
    saved = outcome_api.SNAPSHOTS.save(decision_snapshot)
    assert saved["status"] == "STORED"

    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "decision-1",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 2,
        "prediction": {"direction": "BUY", "predicted_return_bps": 5.0},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "engine-1", "scanner_version": "scanner-1",
        "policy_version": "policy-1",
        "gate_status": {"math": "PENDING"},
    })
    assert response.status_code == 201
    candidate_id = response.json()["candidate_id"]
    outcome_api.SNAPSHOTS.save(outcome_snapshot)

    resolved = client.post(
        f"/api/research/outcomes/candidates/{candidate_id}/resolve",
        json={"outcome_snapshot_id": "outcome-1"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["payload"]["status"] == "RESOLVED"
    assert resolved.json()["payload"]["horizon_bars"] == 2
    assert resolved.json()["payload"]["net_return_bps"] is not None

    repeated = client.post(
        f"/api/research/outcomes/candidates/{candidate_id}/resolve",
        json={"outcome_snapshot_id": "outcome-1"},
    )
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "ALREADY_RESOLVED"


def test_candidate_registration_rejects_snapshot_that_was_not_available_yet(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("decision-2", 120, "2026-01-01T10:00:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SWING", "snapshot_id": "decision-2",
        "decision_time": "2026-01-01T09:55:00Z", "horizon_bars": 3,
        "prediction": {"direction": "SELL"},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 1,
                           "slippage_bps": 1, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert response.status_code == 422
    assert "cannot precede" in response.json()["detail"]


def test_candidate_registration_requires_complete_cost_model(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("decision-3", 120, "2026-01-01T10:00:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "MULTI_DAY", "snapshot_id": "decision-3",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 5,
        "prediction": {"direction": "ABSTAIN"},
        "cost_model_bps": {"spread_bps": 1},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert response.status_code == 422
    assert "exactly" in response.json()["detail"]


def test_candidate_registration_is_idempotent_when_key_is_reused(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("decision-idempotent", 120, "2026-01-01T10:00:00Z"))
    payload = {
        "family": "SCALP", "snapshot_id": "decision-idempotent",
        "idempotency_key": "client-request-0001",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 2,
        "prediction": {"direction": "BUY"},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    }
    first = client.post("/api/research/outcomes/candidates", json=payload)
    second = client.post("/api/research/outcomes/candidates", json=payload)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["candidate_id"] == second.json()["candidate_id"]
    assert second.json()["status"] == "ALREADY_RECORDED"

    changed = {**payload, "prediction": {"direction": "SELL"}}
    conflict = client.post("/api/research/outcomes/candidates", json=changed)
    assert conflict.status_code == 409


def test_outcome_snapshot_preloaded_before_candidate_is_rejected(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("decision-preloaded", 120, "2026-01-01T10:00:00Z"))
    outcome_api.SNAPSHOTS.save(_snapshot("outcome-preloaded", 123, "2026-01-01T10:15:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "decision-preloaded",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 2,
        "prediction": {"direction": "BUY"},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    candidate_id = response.json()["candidate_id"]
    rejected = client.post(
        f"/api/research/outcomes/candidates/{candidate_id}/resolve",
        json={"outcome_snapshot_id": "outcome-preloaded"},
    )
    assert rejected.status_code == 422
    assert "after candidate registration" in rejected.json()["detail"]
