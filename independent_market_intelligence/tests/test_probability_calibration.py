from datetime import datetime, timedelta, timezone

import pytest

from app.research.probability_calibration import evaluate_probability_calibration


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
