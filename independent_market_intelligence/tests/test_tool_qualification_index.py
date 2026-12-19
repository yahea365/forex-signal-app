import pytest
from app.research.tool_qualification_index import calculate_tool_qualification_index

def good():
    return {"oos_sample_size":180,"candidate_oos_trade_count":150,"incumbent_oos_trade_count":150,"baseline_brier":0.24,"candidate_brier":0.03,
      "baseline_net_expectancy_bps":1.0,"candidate_net_expectancy_bps":40.0,
      "calibration_error":0.01,"max_drawdown_pct":1.0,
      "fold_net_improvements_bps":[5.2,7.1,4.8],
      "all_trading_costs_included":True,"leakage_and_overlap_checked":True,
      "preregistration_id":"PR-1","data_snapshot_id":"SNAP-1"}

def test_single_index_qualifies_strong_candidate_for_review_only():
    result=calculate_tool_qualification_index(good())
    assert result["index"]=="TOOL_QUALIFICATION_INDEX"
    assert result["score_0_to_100"]>=75
    assert result["all_gates_passed"] is True
    assert result["status"]=="QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW"
    assert result["policy"]["automatic_tool_switch"]=="DISABLED"

def test_high_score_cannot_hide_missing_costs_or_leakage_checks():
    data=good(); data["all_trading_costs_included"]=False
    data["leakage_and_overlap_checked"]=False
    result=calculate_tool_qualification_index(data)
    assert result["status"]=="BLOCKED_MISSING_EVIDENCE"
    assert result["all_gates_passed"] is False

def test_negative_net_expectancy_fails_even_if_other_metrics_are_good():
    data=good(); data["candidate_net_expectancy_bps"]=-0.2
    result=calculate_tool_qualification_index(data)
    assert result["hard_gates"]["positive_net_expectancy"] is False
    assert result["all_gates_passed"] is False

def test_unstable_folds_fail_gate():
    data=good(); data["fold_net_improvements_bps"]=[2,-1,-2]
    result=calculate_tool_qualification_index(data)
    assert result["hard_gates"]["temporal_stability"] is False

def test_small_sample_is_not_qualified():
    data=good(); data["oos_sample_size"]=45; data["candidate_oos_trade_count"]=30; data["incumbent_oos_trade_count"]=30
    result=calculate_tool_qualification_index(data)
    assert result["status"]=="INSUFFICIENT_OOS_SAMPLE"

@pytest.mark.parametrize("field,value",[
    ("candidate_brier",float("nan")),("max_drawdown_pct",float("inf")),
    ("calibration_error",-0.1),("baseline_net_expectancy_bps",True)])
def test_invalid_metrics_are_rejected(field,value):
    data=good(); data[field]=value
    with pytest.raises(ValueError): calculate_tool_qualification_index(data)

def test_requires_multiple_chronological_folds():
    data=good(); data["fold_net_improvements_bps"]=[1]
    with pytest.raises(ValueError): calculate_tool_qualification_index(data)


def test_coverage_retention_penalizes_severe_signal_supply_collapse_without_fixed_target():
    data=good()
    data["candidate_oos_trade_count"]=30
    result=calculate_tool_qualification_index(data)
    assert result["components"]["coverage_retention"]==20.0
    assert result["sample"]["candidate_coverage_pct"] < result["sample"]["incumbent_coverage_pct"]
    assert result["policy"]["automatic_tool_switch"]=="DISABLED"


def test_invalid_trade_counts_are_rejected():
    data=good()
    data["candidate_oos_trade_count"]=181
    with pytest.raises(ValueError):
        calculate_tool_qualification_index(data)
