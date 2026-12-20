from datetime import datetime, timedelta, timezone

from app.research.historical_probability_forecaster import (
    MIN_TRAINING_OBSERVATIONS,
    build_historical_probability_forecast,
)
from app.research.outcome_api import _validate_probability_forecast, register_discovery_candidates
from app.data.snapshot_registry import SnapshotRegistry


APPROVED = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"


class FakeLedger:
    def __init__(self):
        self.events = []

    def verify(self):
        return {"valid": True}

    def all_events(self, event_type=None):
        return [event for event in self.events
                if event_type is None or event["event_type"] == event_type]

    def get_candidate(self, candidate_id):
        return next((event for event in self.events
                     if event["event_type"] == "CANDIDATE_REGISTERED"
                     and event["candidate_id"] == candidate_id), None)

    def append(self, event_type, candidate_id, payload):
        if self.get_candidate(candidate_id) is not None:
            return {"status": "ALREADY_RECORDED"}
        event = {
            "event_type": event_type, "candidate_id": candidate_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        self.events.append(event)
        return {"status": "RECORDED", **event}


def _seed(ledger, *, count=MIN_TRAINING_OBSERVATIONS, family="SCALP",
          symbol="EURUSD", session="LONDON", future_exit_at=None, start_index=0):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(start_index, start_index + count):
        candidate_id = f"candidate-{index}"
        decision = base + timedelta(days=index // 8, minutes=index % 8)
        exit_time = decision + timedelta(hours=1)
        if future_exit_at is not None and index == start_index + count - 1:
            exit_time = future_exit_at
        candidate = {
            "candidate_id": candidate_id,
            "family": family,
            "symbol": symbol,
            "decision_time": decision.isoformat(),
            "prediction": {"direction": "BUY"},
            "market_context": {"session": session},
            "data_provenance": {"status": APPROVED},
        }
        outcome = {
            "candidate_id": candidate_id,
            "status": "RESOLVED",
            "net_return_bps": 2.0 if index % 4 else -1.0,
            "exit_timestamp": exit_time.isoformat(),
            "outcome_data_provenance": {"status": APPROVED},
        }
        ledger.events.append({
            "event_type": "CANDIDATE_REGISTERED", "candidate_id": candidate_id,
            "created_at": (decision + timedelta(seconds=1)).isoformat(),
            "payload": candidate,
        })
        ledger.events.append({
            "event_type": "OUTCOME_RESOLVED", "candidate_id": candidate_id,
            "created_at": (exit_time + timedelta(seconds=1)).isoformat(),
            "payload": outcome,
        })


def test_historical_baseline_forecast_uses_only_approved_prior_data(tmp_path):
    ledger = FakeLedger()
    _seed(ledger)
    decision_time = "2027-01-01T00:00:00+00:00"
    forecast = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time=decision_time,
    )
    assert forecast is not None
    assert forecast["target"] == "NET_PROFIT"
    assert forecast["estimator"] == "BETA_BINOMIAL_NET_WIN_BASELINE_V1"
    assert forecast["training_sample_count"] == MIN_TRAINING_OBSERVATIONS
    assert forecast["training_date_clusters"] >= 20
    assert forecast["training_scope"] == "FAMILY_SYMBOL_SESSION"
    assert forecast["calibration_status"] == "NOT_CALIBRATED"
    assert forecast["generated_at"] == decision_time
    assert len(forecast["training_data_sha256"]) == 64
    validated = _validate_probability_forecast(forecast, decision_time, "BUY")
    assert validated["training_sample_count"] == MIN_TRAINING_OBSERVATIONS


def test_historical_forecaster_abstains_when_sample_is_insufficient(tmp_path):
    ledger = FakeLedger()
    _seed(ledger, count=MIN_TRAINING_OBSERVATIONS - 1)
    result = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time="2027-01-01T00:00:00+00:00",
    )
    assert result is None


def test_historical_forecaster_excludes_outcomes_after_cutoff(tmp_path):
    ledger = FakeLedger()
    _seed(
        ledger,
        count=MIN_TRAINING_OBSERVATIONS,
        future_exit_at=datetime(2027, 1, 2, tzinfo=timezone.utc),
    )
    result = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time="2027-01-01T00:00:00+00:00",
    )
    assert result is None


def test_historical_forecaster_never_pools_other_families_or_symbols(tmp_path):
    ledger = FakeLedger()
    _seed(ledger, family="SWING", symbol="EURUSD")
    _seed(ledger, family="SCALP", symbol="GBPUSD", start_index=200)
    result = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time="2027-01-01T00:00:00+00:00",
    )
    assert result is None


def test_historical_forecaster_falls_back_only_within_same_family_and_symbol(tmp_path):
    ledger = FakeLedger()
    _seed(ledger, count=150, session="LONDON")
    _seed(ledger, count=50, session="NEW_YORK", start_index=150)
    result = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="ASIA",
        decision_time="2027-01-01T00:00:00+00:00",
    )
    assert result is not None
    assert result["training_scope"] == "FAMILY_SYMBOL"
    assert result["training_sample_count"] == 200


def test_forecast_validation_rejects_incomplete_or_future_training_provenance():
    base = {
        "probability": (150 + 1.0) / (200 + 2.0),
        "model_id": "imi.empirical_net_profit_baseline.scalp.eurusd",
        "model_version": "v1",
        "target": "NET_PROFIT",
        "generated_at": "2027-01-01T00:00:00Z",
        "estimator": "BETA_BINOMIAL_NET_WIN_BASELINE_V1",
        "training_sample_count": 200,
        "training_positive_count": 150,
        "training_nonpositive_count": 50,
        "training_date_clusters": 20,
        "training_cutoff": "2027-01-01T00:00:00Z",
        "training_scope": "FAMILY_SYMBOL_SESSION",
        "training_data_sha256": "a" * 64,
        "calibration_status": "NOT_CALIBRATED",
        "scientific_status": "RESEARCH_BASELINE_ONLY",
    }
    assert _validate_probability_forecast(base, base["generated_at"], "BUY")["model_version"] == "v1"
    invalid = {**base, "training_cutoff": "2027-01-01T00:00:01Z"}
    try:
        _validate_probability_forecast(invalid, base["generated_at"], "BUY")
    except ValueError as exc:
        assert "cannot follow generation" in str(exc)
    else:
        raise AssertionError("future training cutoff must be rejected")



def test_discovery_candidate_freezes_historical_baseline_when_evidence_is_ready(monkeypatch):
    from app.research import outcome_api

    ledger = FakeLedger()
    _seed(ledger)
    monkeypatch.setattr(outcome_api, "LEDGER", ledger)
    for key, value in {
        "IMI_SPREAD_BPS": "1",
        "IMI_COMMISSION_BPS": "0.5",
        "IMI_SLIPPAGE_BPS": "0.5",
        "IMI_SWAP_BPS": "0",
        "IMI_APPROVED_DATA_SOURCES": "licensed-test-vendor",
    }.items():
        monkeypatch.setenv(key, value)

    start = datetime(2026, 12, 19, tzinfo=timezone.utc)
    candles = []
    price = 1.1
    for index in range(120):
        close = price + 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": price, "high": close + 0.0001,
            "low": price - 0.0001, "close": close,
        })
        price = close
    raw_snapshot = {
        "snapshot_id": "forecast-discovery-snapshot",
        "symbol": "EURUSD", "timeframe": "M5",
        "source": "licensed-test-vendor",
        "source_timestamp": candles[-1]["timestamp"],
        "source_license_ref": "license-v1",
        "provider_dataset_id": "eurusd-m5-test-v1",
        "candles": candles,
    }
    normalized, digest, _ = SnapshotRegistry.normalize_and_validate(raw_snapshot)
    snapshot = {**normalized, "checksum_sha256": digest}
    result = register_discovery_candidates(snapshot, [{
        "family": "SCALP", "candidate_direction": "BUY",
        "diagnostic_priority_score": 0.8,
        "research_thesis": "diagnostic only",
    }])
    assert result["registered"] == 1
    saved = ledger.get_candidate(result["items"][0]["candidate_id"])
    forecast = saved["payload"]["prediction"]["probability_forecast"]
    assert forecast["target"] == "NET_PROFIT"
    assert forecast["training_sample_count"] == 200
    assert forecast["calibration_status"] == "NOT_CALIBRATED"
    assert saved["payload"]["signal_emission"] == "DISABLED"



def test_baseline_model_version_is_frozen_within_utc_month():
    ledger = FakeLedger()
    _seed(ledger)
    first = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time="2026-12-20T10:00:00+00:00",
    )
    later = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time="2026-12-25T10:00:00+00:00",
    )
    assert first["model_version"] == later["model_version"]
    assert first["training_data_sha256"] == later["training_data_sha256"]
    assert first["training_cutoff"] == "2026-12-01T00:00:00+00:00"
    assert first["generated_at"] != later["generated_at"]


def test_forecast_validation_rejects_unproven_probability_and_weak_class_counts():
    minimal = {
        "probability": 0.7, "model_id": "unverified", "model_version": "v1",
        "target": "NET_PROFIT", "generated_at": "2027-01-01T00:00:00Z",
    }
    try:
        _validate_probability_forecast(minimal, minimal["generated_at"], "BUY")
    except ValueError as exc:
        assert "complete frozen training provenance" in str(exc)
    else:
        raise AssertionError("probability without frozen training provenance must be rejected")

    weak = {
        "probability": (5 + 1.0) / (200 + 2.0),
        "model_id": "imi.empirical_net_profit_baseline.scalp.eurusd",
        "model_version": "v1", "target": "NET_PROFIT",
        "generated_at": "2027-01-01T00:00:00Z",
        "estimator": "BETA_BINOMIAL_NET_WIN_BASELINE_V1",
        "training_sample_count": 200, "training_positive_count": 5,
        "training_nonpositive_count": 195, "training_date_clusters": 20,
        "training_cutoff": "2027-01-01T00:00:00Z",
        "training_scope": "FAMILY_SYMBOL_SESSION",
        "training_data_sha256": "a" * 64,
        "calibration_status": "NOT_CALIBRATED",
        "scientific_status": "RESEARCH_BASELINE_ONLY",
    }
    try:
        _validate_probability_forecast(weak, weak["generated_at"], "BUY")
    except ValueError as exc:
        assert "minimum requirements" in str(exc)
    else:
        raise AssertionError("single-class-dominated training evidence must be rejected")


def test_historical_forecaster_excludes_outcome_registered_before_candidate():
    ledger = FakeLedger()
    _seed(ledger)
    candidate_event = next(
        event for event in ledger.events
        if event["event_type"] == "CANDIDATE_REGISTERED"
    )
    outcome_event = next(
        event for event in ledger.events
        if event["event_type"] == "OUTCOME_RESOLVED"
        and event["candidate_id"] == candidate_event["candidate_id"]
    )
    outcome_event["created_at"] = (
        datetime.fromisoformat(candidate_event["created_at"]) - timedelta(seconds=1)
    ).isoformat()
    result = build_historical_probability_forecast(
        ledger, family="SCALP", symbol="EURUSD", session="LONDON",
        decision_time="2027-01-01T00:00:00+00:00",
    )
    assert result is None

