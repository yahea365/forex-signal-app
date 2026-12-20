from datetime import datetime, timedelta, timezone

import pytest

from app.research.probability_calibration import (
    evaluate_probability_calibration, evaluate_ledger_probability_calibration,
)
from app.research.outcome_ledger import OutcomeLedger
from app.research.outcome_api import _validate_probability_forecast


def _observations(n=240):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for index in range(n):
        predicted = start + timedelta(hours=index)
        # Deterministic varied probabilities and outcomes for reproducible metrics.
        probability = 0.8 if index % 4 in (0, 1, 2) else 0.2
        label = index % 4 in (0, 1)
        rows.append({
            "candidate_id": f"candidate-{index}",
            "predicted_probability": probability,
            "net_profitable": label,
            "prediction_generated_at": predicted.isoformat(),
            "outcome_observed_at": (predicted + timedelta(minutes=5)).isoformat(),
            "date_cluster": predicted.date().isoformat(),
        })
    return rows


def test_oos_calibration_reports_brier_logloss_and_reliability():
    result = evaluate_probability_calibration(
        _observations(), model_id="SCALP-EURUSD-LONDON", model_version="v1"
    )
    assert result["observations"] == 240
    assert result["positive_net_outcomes"] == 120
    assert result["negative_or_zero_net_outcomes"] == 120
    assert result["brier_score"] >= 0
    assert result["log_loss"] > 0
    assert 0 <= result["expected_calibration_error"] <= 1
    assert len(result["reliability_bins"]) == 10
    assert result["calibration_status"] == "NOT_CERTIFIED"
    assert result["model_promotion"] == "FORBIDDEN"
    assert result["signal_authorization"] == "DISABLED"


def test_small_samples_never_claim_calibration():
    result = evaluate_probability_calibration(
        _observations(30), model_id="SWING-GBPUSD-NY", model_version="v1"
    )
    assert result["evidence_status"] == "INSUFFICIENT_SAMPLE_FOR_CALIBRATION_ASSESSMENT"


@pytest.mark.parametrize("mutator, message", [
    (lambda rows: rows[0].update(predicted_probability=1.1), "probability"),
    (lambda rows: rows[0].update(net_profitable=2), "net_profitable"),
    (lambda rows: rows[0].update(outcome_observed_at=rows[0]["prediction_generated_at"]), "strictly after"),
    (lambda rows: rows[1].update(candidate_id=rows[0]["candidate_id"]), "unique"),
    (lambda rows: rows[0].update(date_cluster=""), "date_cluster"),
])
def test_invalid_or_leaky_observations_are_rejected(mutator, message):
    rows = _observations(30)
    mutator(rows)
    with pytest.raises(ValueError, match=message):
        evaluate_probability_calibration(rows, model_id="test", model_version="v1")


def test_prediction_rows_must_be_chronological():
    rows = _observations(30)
    rows[1]["prediction_generated_at"] = rows[0]["prediction_generated_at"]
    with pytest.raises(ValueError, match="ordered"):
        evaluate_probability_calibration(rows, model_id="test", model_version="v1")


def test_invalid_bins_and_model_identity_are_rejected():
    rows = _observations(30)
    with pytest.raises(ValueError, match="bins"):
        evaluate_probability_calibration(rows, model_id="test", model_version="v1", bins=1)
    with pytest.raises(ValueError, match="model_id"):
        evaluate_probability_calibration(rows, model_id="", model_version="v1")



def test_ledger_calibration_joins_only_frozen_forecasts_to_resolved_net_outcomes(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "probability-ledger.sqlite3"))
    start = datetime(2026, 2, 1, tzinfo=timezone.utc)
    for index in range(30):
        decision = start + timedelta(days=index)
        candidate_id = f"forecast-{index}"
        ledger.append("CANDIDATE_REGISTERED", candidate_id, {
            "candidate_id": candidate_id,
            "family": "SCALP",
            "symbol": "EURUSD",
            "decision_time": decision.isoformat(),
            "market_context": {"session": "LONDON"},
            "prediction": {
                "direction": "BUY",
                "probability_forecast": {
                    "probability": 0.65,
                    "model_id": "scalp-eurusd",
                    "model_version": "v1",
                    "target": "NET_PROFIT",
                    "generated_at": decision.isoformat(),
                },
            },
        })
        exit_time = decision + timedelta(hours=1)
        ledger.append("OUTCOME_RESOLVED", candidate_id, {
            "candidate_id": candidate_id,
            "net_return_bps": 2.0 if index % 2 == 0 else -1.0,
            "exit_timestamp": exit_time.isoformat(),
        })
    pending_id = "forecast-pending"
    decision = start + timedelta(days=31)
    ledger.append("CANDIDATE_REGISTERED", pending_id, {
        "candidate_id": pending_id, "family": "SCALP", "symbol": "EURUSD",
        "decision_time": decision.isoformat(),
        "market_context": {"session": "LONDON"},
        "prediction": {
            "direction": "BUY",
            "probability_forecast": {
                "probability": 0.7, "model_id": "scalp-eurusd",
                "model_version": "v1", "target": "NET_PROFIT",
                "generated_at": decision.isoformat(),
            },
        },
    })
    result = evaluate_ledger_probability_calibration(ledger)
    assert result["forecast_records_seen"] == 31
    assert result["forecast_records_pending"] == 1
    assert len(result["model_context_reports"]) == 1
    report = result["model_context_reports"][0]
    assert report["model_id"] == "scalp-eurusd"
    assert report["observations"] == 30
    assert report["evidence_status"] == "INSUFFICIENT_SAMPLE_FOR_CALIBRATION_ASSESSMENT"
    assert result["signal_authorization"] == "DISABLED"


def test_ledger_calibration_rejects_forecast_generated_after_decision(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "invalid-forecast-ledger.sqlite3"))
    decision = datetime(2026, 3, 1, tzinfo=timezone.utc)
    ledger.append("CANDIDATE_REGISTERED", "bad-forecast", {
        "candidate_id": "bad-forecast", "family": "SWING", "symbol": "GBPUSD",
        "decision_time": decision.isoformat(),
        "prediction": {
            "direction": "BUY",
            "probability_forecast": {
                "probability": 0.8, "model_id": "swing-gbpusd",
                "model_version": "v1", "target": "NET_PROFIT",
                "generated_at": (decision + timedelta(seconds=1)).isoformat(),
            },
        },
    })
    with pytest.raises(RuntimeError, match="after candidate decision"):
        evaluate_ledger_probability_calibration(ledger)



def test_candidate_probability_forecast_requires_model_identity_and_point_in_time():
    decision = "2026-04-01T10:00:00+00:00"
    forecast = {
        "probability": (146 + 1.0) / (200 + 2.0),
        "model_id": "imi.empirical_net_profit_baseline.scalp.eurusd",
        "model_version": "v2", "target": "NET_PROFIT",
        "generated_at": "2026-04-01T09:59:59+00:00",
        "estimator": "BETA_BINOMIAL_NET_WIN_BASELINE_V1",
        "training_sample_count": 200, "training_positive_count": 146,
        "training_nonpositive_count": 54, "training_date_clusters": 20,
        "training_cutoff": "2026-04-01T00:00:00+00:00",
        "training_scope": "FAMILY_SYMBOL_SESSION",
        "training_data_sha256": "a" * 64,
        "calibration_status": "NOT_CALIBRATED",
        "scientific_status": "RESEARCH_BASELINE_ONLY",
    }
    assert _validate_probability_forecast(forecast, decision, "BUY") == forecast
    with pytest.raises(ValueError, match="NET_PROFIT"):
        _validate_probability_forecast({**forecast, "target": "DIRECTION"}, decision, "BUY")
    with pytest.raises(ValueError, match="after decision_time"):
        _validate_probability_forecast({
            **forecast, "generated_at": "2026-04-01T10:00:01+00:00"
        }, decision, "BUY")
    with pytest.raises(ValueError, match="ABSTAIN"):
        _validate_probability_forecast(forecast, decision, "ABSTAIN")
