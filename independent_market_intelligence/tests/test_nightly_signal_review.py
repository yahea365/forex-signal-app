from app.research.nightly_signal_review import build_nightly_signal_review

def test_nightly_review_reports_matured_results_and_routes_to_chief_ai():
    items=[{"signal_id":str(i),"family":"SCALP","tool_id":"tool-a",
            "outcome":"WIN" if i<22 else "LOSS","net_r":0.8 if i<22 else -1.0}
           for i in range(30)]
    report=build_nightly_signal_review(matured_outcomes=items,
        issued_counts={"SCALP":12},target_counts={"SCALP":18},data_costs_validated=True)
    assert report["execution_status"]=="REVIEW_DATA_PROCESSED"
    assert report["families"]["SCALP"]["matured_count"]==30
    assert report["report_recipients"]==["CHIEF_DECISION_ENGINEER","EXTERNAL_AI_ADVISOR"]
    assert report["volume_gaps"]["SCALP"]["shortfall"]==6
    assert report["quality_status"]=="MEASURED"

def test_unmatured_or_invalid_outcomes_are_not_counted_as_wins():
    report=build_nightly_signal_review(matured_outcomes=[
        {"signal_id":"1","family":"SCALP","outcome":"PENDING","net_r":0},
        {"family":"SCALP","outcome":"WIN","net_r":1}],
        issued_counts={},target_counts={},data_costs_validated=False)
    assert report["unresolved_outcomes"]==1
    assert report["invalid_records"]==1
    assert report["overall"]["win_rate_pct"] is None
    assert report["quality_status"]=="NOT_VERIFIABLE"

def test_weak_tool_is_flagged_only_with_minimum_sample_and_no_auto_retirement():
    items=[{"signal_id":str(i),"family":"SWING","tool_id":"weak",
            "outcome":"LOSS","net_r":-1} for i in range(30)]
    report=build_nightly_signal_review(matured_outcomes=items,
        issued_counts={},target_counts={},data_costs_validated=True)
    assert report["weak_tool_ids"]==["weak"]
    assert report["improvement_queue"][0]["action"]=="DIAGNOSE_AND_REPAIR_OR_RECALIBRATE"
    assert report["automatic_tool_retirement"] is False
    assert report["automatic_model_promotion"] is False
