import pytest

from app.research.signal_capacity import build_daily_signal_capacity_plan, daily_signal_targets


def _candidate(candidate_id, family="SCALP", win_rate=0.73, **overrides):
    item = {
        "candidate_id": candidate_id, "family": family,
        "metrics": {"win_rate": win_rate, "mean_net_expectancy_bps": 1.4},
        "scientific_gates": {
            "mathematical_validity": "PASS", "statistical_validity": "PASS",
            "data_sufficiency": "PASS", "temporal_oos": "PASS",
            "net_economic_validity": "PASS",
        },
        "independent_forward_validation": True, "calibration_status": "VALIDATED",
        "all_in_costs_reconciled": True, "independent_oos_evidence_ref": "oos-ledger:receipt-001",
    }
    item.update(overrides)
    return item


def test_daily_targets_and_event_driven_turning_point_policy():
    policy = daily_signal_targets()
    assert policy["daily_targets"]["SCALP"] == {"minimum": 15, "maximum": 20, "unit": "per_day"}
    assert policy["daily_targets"]["SWING"]["minimum"] == 1
    assert policy["daily_targets"]["SWING"]["maximum"] == 3
    assert policy["daily_targets"]["MULTI_DAY"]["minimum"] == 1
    assert policy["daily_targets"]["MULTI_DAY"]["maximum"] == 1
    assert policy["turning_point"]["mode"] == "EVENT_DRIVEN_NO_DAILY_QUOTA"
    assert policy["two_week_sprint"]["sprint_days"] == 14
    assert policy["two_week_sprint"]["quality_target"]["calibrated_win_rate_strictly_above"] == 0.70
    assert policy["signal_emission"] == "DISABLED"


def test_shortfall_is_reported_without_fabricating_or_lowering_quality():
    result = build_daily_signal_capacity_plan([_candidate("one")])
    scalp = result["daily_family_status"]["SCALP"]
    assert scalp["qualified_count"] == 1
    assert scalp["status"] == "BELOW_TARGET_NO_FILLER"
    assert scalp["shortfall_to_minimum"] == 19
    assert result["quality_shortfall_is_not_a_permission_to_lower_threshold"] is True


def test_win_rate_must_be_strictly_above_seventy_and_all_gates_must_pass():
    borderline = _candidate("borderline", win_rate=0.70)
    gate_fail = _candidate("gate-fail")
    gate_fail["scientific_gates"]["temporal_oos"] = "NOT_EVALUATED"
    result = build_daily_signal_capacity_plan([borderline, gate_fail])
    assert result["counts"]["SCALP"] == 0
    assert len(result["not_counted_candidates"]) == 2
    assert "WIN_RATE_NOT_STRICTLY_ABOVE_70_PERCENT" in result["not_counted_candidates"][0]["reasons"]
    assert "GATE_NOT_PASSED:temporal_oos" in result["not_counted_candidates"][1]["reasons"]


def test_turning_point_requires_buy_at_floor_or_sell_at_ceiling():
    good = _candidate("tp-buy", family="FUTURE_TURNING_POINT",
                      turning_point_location="FLOOR", direction="BUY",
                      location_confirmation=True, reversal_confirmation=True)
    bad = _candidate("tp-wrong", family="FUTURE_TURNING_POINT",
                     turning_point_location="FLOOR", direction="SELL",
                     location_confirmation=True, reversal_confirmation=True)
    result = build_daily_signal_capacity_plan([good, bad])
    assert result["counts"]["FUTURE_TURNING_POINT"] == 1
    assert result["turning_point"]["qualified_event_driven_count"] == 1
    assert "TURNING_POINT_DIRECTION_LOCATION_MISMATCH" in result["not_counted_candidates"][0]["reasons"]


def test_duplicate_ids_and_unknown_families_are_rejected():
    with pytest.raises(ValueError, match="unique"):
        build_daily_signal_capacity_plan([_candidate("same"), _candidate("same")])
    with pytest.raises(ValueError, match="unknown"):
        build_daily_signal_capacity_plan([_candidate("bad", family="UNKNOWN")])
