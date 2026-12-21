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
    assert response.json()["payload"]["feature_provenance"]["status"] == "TEMPORAL_ORDER_VALIDATED"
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


def test_opportunity_discovery_is_automatically_preregistered_once(monkeypatch, tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "discovery-outcomes.sqlite3"))
    monkeypatch.setattr(outcome_api, "LEDGER", ledger)
    for key, value in {
        "IMI_SPREAD_BPS": "1", "IMI_COMMISSION_BPS": "0.5",
        "IMI_SLIPPAGE_BPS": "0.5", "IMI_SWAP_BPS": "0",
        "IMI_APPROVED_DATA_SOURCES": "licensed-vendor",
    }.items():
        monkeypatch.setenv(key, value)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    price = 1.1
    for index in range(120):
        close = price + 0.00001
        candles.append({"timestamp": (start + timedelta(minutes=5*index)).isoformat(),
                        "open": price, "high": close + 0.0001,
                        "low": price - 0.0001, "close": close})
        price = close
    raw_snapshot = {
        "snapshot_id": "discovery-snapshot-1", "symbol": "EURUSD", "timeframe": "M5",
        "source": "licensed-vendor", "source_license_ref": "license-1",
        "provider_dataset_id": "eurusd-m5-v1",
        "source_timestamp": "2026-01-01T10:00:00Z", "candles": candles,
    }
    normalized, digest, _ = SnapshotRegistry.normalize_and_validate(raw_snapshot)
    snapshot = {**normalized, "checksum_sha256": digest}
    opportunities = [
        {"family": "SCALP", "candidate_direction": "BUY",
         "diagnostic_priority_score": 0.7, "research_thesis": "test"},
        {"family": "SWING", "candidate_direction": "SELL",
         "diagnostic_priority_score": 0.6, "research_thesis": "test"},
        {"family": "MULTI_DAY", "candidate_direction": "WAIT",
         "diagnostic_priority_score": 0.2, "research_thesis": "abstain"},
        {"family": "FUTURE_TURNING_POINT", "candidate_direction": "BUY",
         "diagnostic_priority_score": 0.5, "research_thesis": "test"},
    ]
    first = outcome_api.register_discovery_candidates(snapshot, opportunities)
    second = outcome_api.register_discovery_candidates(snapshot, opportunities)
    assert first["registered"] == 4
    assert second["registered"] == 0
    assert second["already_registered"] == 4
    items = ledger.list(limit=10, event_type="CANDIDATE_REGISTERED")
    assert len(items) == 4
    abstain = next(item["payload"] for item in items
                   if item["payload"]["family"] == "MULTI_DAY")
    assert abstain["prediction"]["direction"] == "ABSTAIN"
    assert abstain["gate_status"]["statistical_validity"] == "NOT_EVALUATED"
    assert abstain["data_provenance"]["status"] == "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"
    assert abstain["feature_provenance"]["status"] == "TEMPORAL_ORDER_VALIDATED"


def test_opportunity_discovery_does_not_register_without_complete_costs(monkeypatch, tmp_path):
    monkeypatch.setattr(outcome_api, "LEDGER", OutcomeLedger(str(tmp_path / "no-costs.sqlite3")))
    for key in ("IMI_SPREAD_BPS", "IMI_COMMISSION_BPS", "IMI_SLIPPAGE_BPS", "IMI_SWAP_BPS"):
        monkeypatch.delenv(key, raising=False)
    result = outcome_api.register_discovery_candidates(
        {"snapshot_id": "s1", "checksum_sha256": "a" * 64,
         "symbol": "EURUSD", "timeframe": "M5",
         "source_timestamp": "2026-01-01T00:00:00Z"},
        [{"family": "SCALP", "candidate_direction": "WAIT"}],
    )
    assert result["status"] == "SKIPPED_COST_MODEL_NOT_CONFIGURED"
    assert result["registered"] == 0


def test_outcome_performance_api_returns_descriptive_metrics_only(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    ledger = outcome_api.LEDGER
    decision = {
        "candidate_id": "performance-candidate", "family": "SCALP",
        "symbol": "EURUSD", "timeframe": "M5", "horizon_bars": 1,
        "engine_version": "engine-v1", "scanner_version": "scanner-v1",
        "market_context": {"regime": "TRENDING", "session": "LONDON"},
        "data_provenance": {"status": "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"},
    }
    outcome = {
        "candidate_id": "performance-candidate", "status": "RESOLVED",
        "net_return_bps": 2.5, "direction_correct": True,
        "exit_timestamp": "2026-01-01T10:00:00Z",
        "outcome_data_provenance": {"status": "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"},
    }
    ledger.append("CANDIDATE_REGISTERED", decision["candidate_id"], decision)
    ledger.append("OUTCOME_RESOLVED", outcome["candidate_id"], outcome)
    response = client.get("/api/research/outcomes/performance?min_trades=1&min_independent_date_clusters=1")
    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["eligible_outcome_count"] == 1
    assert payload["groups"][0]["mean_net_return_bps"] == 2.5
    assert payload["scientific_approval"] == "NOT_GRANTED"
    assert payload["automatic_promotion"] == "DISABLED"
    assert payload["trading"] == "DISABLED"


def test_candidate_rejects_feature_that_arrived_after_decision_time(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("decision-temporal", 120, "2026-01-01T10:00:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "decision-temporal",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 2,
        "prediction": {"direction": "BUY"},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
        "feature_provenance": [{
            "feature_name": "late_macro_revision", "source_id": "macro-feed-1",
            "source_sha256": "a" * 64, "event_time": "2026-01-01T09:00:00Z",
            "available_at": "2026-01-01T10:01:00Z",
            "revision_available_at": "2026-01-01T10:01:00Z",
        }],
    })
    assert response.status_code == 422
    assert "not available" in response.json()["detail"]


def test_candidate_with_stop_and_target_selects_bracket_protocol(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("bracket-decision", 120, "2026-01-01T10:00:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "bracket-decision",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 3,
        "prediction": {"direction": "BUY", "stop_loss_price": 1.099,
                       "take_profit_price": 1.102},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert response.status_code == 201
    assert response.json()["payload"]["evaluation_protocol"] == "OHLC_BRACKET_CONSERVATIVE_V1"


def test_candidate_rejects_partial_bracket_definition(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("partial-bracket", 120, "2026-01-01T10:00:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "partial-bracket",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 3,
        "prediction": {"direction": "BUY", "stop_loss_price": 1.099},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert response.status_code == 422
    assert "must be supplied together" in response.json()["detail"]


def test_bracket_candidate_cannot_be_resolved_through_fixed_horizon_endpoint(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("bracket-fixed-guard", 120, "2026-01-01T10:00:00Z"))
    registered = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "bracket-fixed-guard",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 2,
        "prediction": {"direction": "BUY", "stop_loss_price": 1.099,
                       "take_profit_price": 1.102},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert registered.status_code == 201
    candidate_id = registered.json()["candidate_id"]
    response = client.post(
        f"/api/research/outcomes/candidates/{candidate_id}/resolve",
        json={"outcome_snapshot_id": "bracket-fixed-guard"},
    )
    assert response.status_code == 409
    assert "resolve-bracket" in response.json()["detail"]


def test_bracket_resolution_api_uses_registered_protocol_and_server_snapshot(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    decision = _snapshot("bracket-api-decision", 120, "2026-01-01T10:00:00Z")
    outcome_api.SNAPSHOTS.save(decision)
    registered = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "bracket-api-decision",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 3,
        "prediction": {"direction": "BUY", "stop_loss_price": 1.105,
                       "take_profit_price": 1.108},
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert registered.status_code == 201
    candidate_id = registered.json()["candidate_id"]

    later = _snapshot("bracket-api-outcome", 123, "2026-01-01T10:15:00Z")
    entry = later["candles"][121]["open"]
    later["candles"][121] = {
        "timestamp": later["candles"][121]["timestamp"],
        "open": entry, "high": entry + 0.0002,
        "low": entry - 0.0002, "close": entry + 0.0001,
    }
    later["candles"][122] = {
        "timestamp": later["candles"][122]["timestamp"],
        "open": entry + 0.0001, "high": 1.1085,
        "low": entry + 0.00005, "close": 1.1082,
    }
    outcome_api.SNAPSHOTS.save(later)
    response = client.post(
        f"/api/research/outcomes/candidates/{candidate_id}/resolve-bracket",
        json={"outcome_snapshot_id": "bracket-api-outcome"},
    )
    assert response.status_code == 200
    assert response.json()["payload"]["status"] == "RESOLVED"
    assert response.json()["payload"]["exit_reason"] == "TARGET_FILLED_AT_LIMIT"
    assert response.json()["payload"]["net_return_bps"] is not None
    repeated = client.post(
        f"/api/research/outcomes/candidates/{candidate_id}/resolve-bracket",
        json={"outcome_snapshot_id": "bracket-api-outcome"},
    )
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "ALREADY_RESOLVED"


def test_walk_forward_endpoint_builds_partitions_from_immutable_ledger(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    for index in range(6):
        day = index + 1
        decision = f"2026-01-{day:02d}T10:00:00Z"
        candidate_id = f"wf-{index}"
        candidate = {
            "candidate_id": candidate_id, "family": "SCALP",
            "decision_time": decision, "horizon_bars": 2,
            "feature_provenance": {"features": [{
                "feature_name": "SNAPSHOT_OHLC", "source_id": f"src-{index}",
                "source_sha256": "a" * 64, "event_time": decision,
                "feature_kind": "OBSERVED", "available_at": decision,
                "revision_available_at": decision,
            }]},
        }
        outcome_api.LEDGER.append("CANDIDATE_REGISTERED", candidate_id, candidate)
        if index < 4:
            outcome_api.LEDGER.append("OUTCOME_RESOLVED", candidate_id, {
                "candidate_id": candidate_id, "status": "RESOLVED",
                "exit_timestamp": f"2026-01-{day:02d}T10:05:00Z",
            })
    response = client.get(
        "/api/research/outcomes/walk-forward",
        params={"n_splits": 1, "min_train_size": 2, "test_size": 2},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["protocol"] == "EXPANDING_WALK_FORWARD_PURGED_EMBARGOED_V1"
    assert payload["folds"][0]["train_count"] == 4
    assert payload["folds"][0]["test_candidate_ids"] == ["wf-4", "wf-5"]
    assert payload["performance_evaluation"] == "NOT_PERFORMED"
    assert payload["automatic_promotion"] == "DISABLED"


def test_walk_forward_performance_endpoint_evaluates_only_test_fold_outcomes(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    approved = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"
    protocol = "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE"
    for index in range(8):
        day = index + 1
        decision = f"2026-01-{day:02d}T10:00:00Z"
        candidate_id = f"wf-performance-{index}"
        candidate = {
            "candidate_id": candidate_id, "family": "SCALP",
            "symbol": "EURUSD", "timeframe": "M5", "horizon_bars": 2,
            "decision_time": decision, "engine_version": "e1",
            "scanner_version": "s1", "policy_version": "p1",
            "evaluation_protocol": protocol,
            "feature_provenance": {"features": [{
                "feature_name": "SNAPSHOT_OHLC", "source_id": f"src-{index}",
                "source_sha256": "a" * 64, "event_time": decision,
                "available_at": decision, "revision_available_at": decision,
                "feature_kind": "OBSERVED",
            }]},
            "data_provenance": {"status": approved},
        }
        outcome_provenance = approved if index == 6 else "UNVERIFIED_PROVENANCE"
        outcome_api.LEDGER.append("CANDIDATE_REGISTERED", candidate_id, candidate)
        outcome_api.LEDGER.append("OUTCOME_RESOLVED", candidate_id, {
            "candidate_id": candidate_id, "status": "RESOLVED",
            "net_return_bps": 2.0, "direction_correct": True,
            "exit_timestamp": f"2026-01-{day:02d}T10:05:00Z",
            "resolution_method": protocol,
            "outcome_data_provenance": {"status": outcome_provenance},
        })
    response = client.get(
        "/api/research/outcomes/walk-forward/performance",
        params={"n_splits": 1, "min_train_size": 3, "test_size": 2,
                "min_eligible_outcomes": 1, "min_independent_date_clusters": 1},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "TEMPORAL_FOLD_OUTCOMES_EVALUATED_DESCRIPTIVELY"
    group = payload["fold_results"][0]["groups"][0]
    assert group["test_candidate_count"] == 2
    assert group["eligible_outcome_count"] == 1
    assert group["unverified_provenance_count"] == 1
    assert payload["scientific_status"] == "RESEARCH_ONLY"
    assert payload["trading"] == "DISABLED"



def test_probability_calibration_endpoint_reads_only_frozen_ledger_forecasts(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    decision = "2026-05-01T10:00:00+00:00"
    outcome_time = "2026-05-01T11:00:00+00:00"
    outcome_api.LEDGER.append("CANDIDATE_REGISTERED", "calibration-candidate", {
        "candidate_id": "calibration-candidate", "family": "SCALP",
        "symbol": "EURUSD", "decision_time": decision,
        "market_context": {"session": "LONDON"},
        "prediction": {
            "direction": "BUY",
            "probability_forecast": {
                "probability": 0.7, "model_id": "test-model",
                "model_version": "v1", "target": "NET_PROFIT",
                "generated_at": decision,
            },
        },
    })
    outcome_api.LEDGER.append("OUTCOME_RESOLVED", "calibration-candidate", {
        "candidate_id": "calibration-candidate", "net_return_bps": 3.0,
        "exit_timestamp": outcome_time,
    })
    response = client.get("/api/research/outcomes/calibration")
    assert response.status_code == 200
    payload = response.json()
    assert payload["forecast_records_seen"] == 1
    assert payload["model_context_reports"][0]["model_id"] == "test-model"
    assert payload["model_context_reports"][0]["observations"] == 1
    assert payload["model_context_reports"][0]["calibration_status"] == "NOT_CERTIFIED"
    assert payload["trading"] == "DISABLED"


def test_candidate_registration_rejects_probability_forecast_from_future(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    outcome_api.SNAPSHOTS.save(_snapshot("decision-probability", 120, "2026-01-01T10:00:00Z"))
    response = client.post("/api/research/outcomes/candidates", json={
        "family": "SCALP", "snapshot_id": "decision-probability",
        "decision_time": "2026-01-01T10:00:00Z", "horizon_bars": 2,
        "prediction": {
            "direction": "BUY",
            "probability_forecast": {
                "probability": (150 + 1.0) / (200 + 2.0),
                "model_id": "imi.empirical_net_profit_baseline.scalp.eurusd",
                "model_version": "v1", "target": "NET_PROFIT",
                "generated_at": "2026-01-01T10:00:01Z",
                "estimator": "BETA_BINOMIAL_NET_WIN_BASELINE_V1",
                "training_sample_count": 200, "training_positive_count": 150,
                "training_nonpositive_count": 50, "training_date_clusters": 20,
                "training_cutoff": "2026-01-01T00:00:00Z",
                "training_scope": "FAMILY_SYMBOL_SESSION",
                "training_data_sha256": "a" * 64,
                "calibration_status": "NOT_CALIBRATED",
                "scientific_status": "RESEARCH_BASELINE_ONLY",
            },
        },
        "cost_model_bps": {"spread_bps": 1, "commission_bps": 0.5,
                           "slippage_bps": 0.5, "swap_bps": 0},
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
    })
    assert response.status_code == 422
    assert "after decision_time" in response.json()["detail"]



def _calibration_window(prefix, start_day, shifted=False, n=240):
    rows = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=start_day)
    for index in range(n):
        predicted = start + timedelta(days=index)
        label = index % 2 == 0
        probability = (0.95 if shifted else (0.7 if label else 0.3))
        rows.append({
            "candidate_id": f"{prefix}-{index}",
            "predicted_probability": probability,
            "net_profitable": label,
            "prediction_generated_at": predicted.isoformat(),
            "outcome_observed_at": (predicted + timedelta(minutes=5)).isoformat(),
            "date_cluster": predicted.date().isoformat(),
        })
    return rows


def test_probability_drift_endpoint_is_authenticated_and_diagnostic_only(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    response = client.post("/api/research/outcomes/calibration/drift", json={
        "baseline_observations": _calibration_window("base", 0),
        "current_observations": _calibration_window("current", 241, shifted=True),
        "model_id": "imi.scalp.eurusd",
        "model_version": "v1",
        "preregistration_id": "prereg-001",
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "DRIFT_REVIEW_REQUIRED"
    assert payload["preregistration_verification"] == "CALLER_SUPPLIED_ID_NOT_EXTERNALLY_VERIFIED"
    assert payload["model_promotion"] == "FORBIDDEN"
    assert payload["signal_authorization"] == "DISABLED"
    assert payload["trading"] == "DISABLED"


def test_probability_drift_endpoint_rejects_overlapping_windows(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    baseline = _calibration_window("base", 0)
    response = client.post("/api/research/outcomes/calibration/drift", json={
        "baseline_observations": baseline,
        "current_observations": _calibration_window("current", 200),
        "model_id": "imi.scalp.eurusd",
        "model_version": "v1",
        "preregistration_id": "prereg-001",
    })
    assert response.status_code == 422
    assert "strictly after" in response.json()["detail"]
