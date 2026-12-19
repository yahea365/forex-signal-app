import math

import pytest

from app.research.bootstrap_power import bootstrap_power_analysis


def test_block_bootstrap_power_is_deterministic_and_reports_uncertainty():
    pilot = [math.sin(index * 0.73) * 0.4 for index in range(120)]
    first = bootstrap_power_analysis(
        pilot, minimum_detectable_effect_bps=1.5,
        n_resamples=499, max_sample_size=128, seed=77,
    )
    second = bootstrap_power_analysis(
        pilot, minimum_detectable_effect_bps=1.5,
        n_resamples=499, max_sample_size=128, seed=77,
    )
    assert first == second
    assert first["method"] == "two_sided_circular_moving_block_bootstrap_power_location_shift"
    assert first["tested_sample_sizes"]
    assert all(0 <= row["estimated_power"] <= 1 for row in first["tested_sample_sizes"])
    assert all(row["monte_carlo_standard_error"] >= 0 for row in first["tested_sample_sizes"])
    assert first["status"] in {
        "TARGET_REACHED_ON_TESTED_GRID",
        "TARGET_NOT_REACHED_WITHIN_MAX_SAMPLE_SIZE",
    }


def test_block_bootstrap_power_rejects_bad_pilot_and_settings():
    with pytest.raises(ValueError):
        bootstrap_power_analysis([1.0] * 19, minimum_detectable_effect_bps=1.0)
    with pytest.raises(ValueError):
        bootstrap_power_analysis([1.0] * 30, minimum_detectable_effect_bps=1.0)
    with pytest.raises(ValueError):
        bootstrap_power_analysis([float("nan")] * 30, minimum_detectable_effect_bps=1.0)
    with pytest.raises(ValueError):
        bootstrap_power_analysis([float(i % 3) for i in range(30)],
                                 minimum_detectable_effect_bps=1.0,
                                 n_resamples=100)


def test_bootstrap_power_endpoint_preregisters_fingerprint_without_raw_pilot():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    pilot = [math.sin(index * 0.73) * 0.4 for index in range(80)]
    response = client.post("/api/research/power/bootstrap-plan", json={
        "pilot_returns_bps": pilot,
        "minimum_detectable_effect_bps": 1.5,
        "n_resamples": 499,
        "max_sample_size": 64,
        "seed": 91,
    })
    assert response.status_code == 200
    item = response.json()
    assert item["assumptions"]["pilot_observations"] == len(pilot)
    assert len(item["assumptions"]["pilot_sha256"]) == 64
    assert "pilot_returns_bps" not in item["assumptions"]
    assert item["initial_plan"]["pilot_sha256"] == item["assumptions"]["pilot_sha256"]
    assert item["status"] == "PREREGISTERED_BEFORE_FINAL_OOS_ASSESSMENT"


def test_bootstrap_plan_cannot_be_assessed_as_normal_power_and_nonfinite_is_422():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    bad_payload = (
        '{"pilot_returns_bps":[' + ",".join(["NaN"] * 25) +
        '],"minimum_detectable_effect_bps":1.0,"n_resamples":499,'
        '"max_sample_size":20}'
    )
    bad = client.post(
        "/api/research/power/bootstrap-plan",
        content=bad_payload,
        headers={"content-type": "application/json"},
    )
    assert bad.status_code == 422

    pilot = [math.sin(index * 0.73) * 0.4 for index in range(40)]
    created = client.post("/api/research/power/bootstrap-plan", json={
        "pilot_returns_bps": pilot,
        "minimum_detectable_effect_bps": 1.5,
        "n_resamples": 499,
        "max_sample_size": 20,
    })
    assert created.status_code == 200
    analysis_id = created.json()["analysis_id"]
    assessed = client.post(
        f"/api/research/power/{analysis_id}/assess",
        json={"observed_n": 10},
    )
    assert assessed.status_code == 422
