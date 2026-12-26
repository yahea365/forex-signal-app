from app.research.organization_objectives import TWO_WEEK_OBJECTIVE, objective_status

def test_two_week_objective_has_volume_and_quality_targets():
    targets={item.family:(item.minimum_per_day,item.maximum_per_day) for item in TWO_WEEK_OBJECTIVE.signal_targets}
    assert targets["SCALP"]==(15,20)
    assert targets["SWING"]==(1,3)
    assert targets["MULTI_DAY"]==(1,1)
    assert targets["FUTURE_TURNING_POINT"]==(0,None)
    assert TWO_WEEK_OBJECTIVE.target_win_rate_pct==70
    assert "ALL_FOUR_FAMILY_MANAGERS" in TWO_WEEK_OBJECTIVE.mandate_audience
    assert "ALL_FOUR_FAMILY_MANAGERS" in TWO_WEEK_OBJECTIVE.report_recipients
    assert TWO_WEEK_OBJECTIVE.start_date.isoformat() == "2026-12-25"
    assert TWO_WEEK_OBJECTIVE.end_date.isoformat() == "2027-01-08"
    assert "FIFTH_FAMILY_AI_ADVISOR_ALL_LEVELS" in TWO_WEEK_OBJECTIVE.mandate_audience

def test_win_rate_not_claimed_without_matured_valid_data():
    report=objective_status(signals_by_family={"SCALP":18},matured_win_rate_pct=82,
                            matured_sample_size=0,data_and_costs_validated=False)
    assert report["quality_status"]=="NOT_YET_VERIFIABLE"
    assert report["observed_matured_win_rate_pct"] is None
    assert report["win_rate_target_met"] is False

def test_targets_do_not_force_bad_signals_or_enable_execution():
    report=objective_status(signals_by_family={"SCALP":10},matured_win_rate_pct=71,
                            matured_sample_size=100,data_and_costs_validated=True)
    assert report["volume"]["SCALP"]["within_target"] is False
    assert report["must_not_force_low_quality_signals"] is True
    assert report["live_execution_enabled"] is False
    assert report["mandate_audience"] == ["CHIEF_DECISION_ENGINEER", "ALL_FOUR_FAMILY_MANAGERS", "FIFTH_FAMILY_AI_ADVISOR_ALL_LEVELS"]

def test_verified_matured_win_rate_is_reported_with_sample_count():
    report=objective_status(signals_by_family={"SCALP":16,"SWING":2,"MULTI_DAY":1},
                            matured_win_rate_pct=72,matured_sample_size=125,
                            data_and_costs_validated=True)
    assert report["quality_status"]=="MEASURED"
    assert report["win_rate_target_met"] is True
    assert report["matured_sample_size"]==125
