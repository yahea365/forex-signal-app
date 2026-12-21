from datetime import datetime, timedelta, timezone

import pytest

from app.research.probability_drift import DriftAssessmentError, assess_probability_drift


def window(start_day, *, shifted=False, n=240, prefix="baseline"):
    rows = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=start_day)
    for index in range(n):
        predicted = start + timedelta(days=index)
        label = index % 2 == 0
        probability = (0.95 if shifted else 0.7) if index % 2 == 0 else (0.95 if shifted else 0.3)
        rows.append({
            "candidate_id": f"{prefix}-{index}",
            "predicted_probability": probability,
            "net_profitable": label,
            "prediction_generated_at": predicted.isoformat(),
            "outcome_observed_at": (predicted + timedelta(minutes=5)).isoformat(),
            "date_cluster": predicted.date().isoformat(),
        })
    return rows


def assess(**overrides):
    args = {
        "baseline_observations": window(0),
        "current_observations": window(241, prefix="current"),
        "model_id": "imi.scalp.eurusd",
        "model_version": "v1",
        "preregistration_id": "prereg-drift-001",
    }
    args.update(overrides)
    return assess_probability_drift(**args)


def test_drift_report_is_descriptive_and_never_promotes_model():
    result = assess()
    assert result["status"] == "NO_CONFIGURED_REVIEW_THRESHOLD_EXCEEDED"
    assert result["review_flags"] == []
    assert result["calibration_status"] == "NOT_CERTIFIED"
    assert result["independent_replication"] == "REQUIRED"
    assert result["model_promotion"] == "FORBIDDEN"
    assert result["signal_authorization"] == "DISABLED"
    assert result["trading"] == "DISABLED"


def test_distribution_and_brier_shift_raise_review_flags_only():
    result = assess(current_observations=window(241, shifted=True, prefix="current"))
    assert result["status"] == "DRIFT_REVIEW_REQUIRED"
    assert "predicted_probability_distribution_shift" in result["review_flags"]
    assert "brier_degradation" in result["review_flags"]
    assert result["model_promotion"] == "FORBIDDEN"


def test_baseline_and_current_must_be_disjoint_and_sequential():
    baseline = window(0)
    repeated = [dict(row) for row in baseline]
    with pytest.raises(DriftAssessmentError, match="reuse candidate_id"):
        assess(current_observations=repeated)
    overlap = window(200, prefix="current")
    with pytest.raises(DriftAssessmentError, match="strictly after"):
        assess(current_observations=overlap)


def test_both_windows_require_minimum_oos_evidence():
    with pytest.raises(DriftAssessmentError, match="at least 200"):
        assess(current_observations=window(241, n=80, prefix="current"))


@pytest.mark.parametrize("changes", [
    {"model_id": ""},
    {"model_version": ""},
    {"preregistration_id": ""},
    {"bins": 1},
    {"psi_review_threshold": 0},
])
def test_invalid_drift_assessment_contract_is_rejected(changes):
    with pytest.raises(DriftAssessmentError):
        assess(**changes)


def test_duplicate_candidate_ids_inside_window_are_rejected():
    rows = window(0)
    rows[1]["candidate_id"] = rows[0]["candidate_id"]
    with pytest.raises(DriftAssessmentError, match="unique candidate_id"):
        assess(baseline_observations=rows)


def test_unhashable_candidate_id_is_rejected_as_input_error():
    rows = window(0)
    rows[0]["candidate_id"] = ["not", "a", "scalar"]
    with pytest.raises(DriftAssessmentError, match="non-empty candidate_id"):
        assess(baseline_observations=rows)
