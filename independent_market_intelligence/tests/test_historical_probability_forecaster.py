from datetime import datetime, timedelta, timezone

from app.research.historical_probability_forecaster import (
    MIN_TRAINING_OBSERVATIONS,
    build_historical_probability_forecast,
)
from app.research.outcome_api import _validate_probability_forecast


APPROVED = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"


class FakeLedger:
    def __init__(self):
        self.events = []

    def verify(self):
        return {"valid": True}

    def all_events(self):
        return list(self.events)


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
            "created_at": "2026-12-20T15:00:00+00:00", "payload": candidate,
        })
        ledger.events.append({
            "event_type": "OUTCOME_RESOLVED", "candidate_id": candidate_id,
            "created_at": "2026-12-20T15:01:00+00:00", "payload": outcome,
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
        "probability": 0.6,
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
