from app.research.weekly_organization_review import build_weekly_organization_review

def test_weekly_review_reports_weak_family_volume_gap_and_advisory_recipients():
    report=build_weekly_organization_review(nightly_reports=[{"id":"night-1"}],
        family_health={"SCALP":{"matured_win_rate_pct":62,"matured_sample_size":80,
            "net_expectancy_r":-0.1,"issued_count":8,"daily_target":15}},
        tool_index={"records":[]},invention_queue=[{"idea_id":"idea-1"}],
        ai_gateway_status="DISABLED_NOT_CONFIGURED",market_data_status="PARTIAL")
    assert report["weak_families"][0]["family"]=="SCALP"
    assert report["volume_gaps"][0]["shortfall"]==7
    assert report["recipients"]==["CHIEF_DECISION_ENGINEER","EXTERNAL_AI_ADVISOR"]
    assert report["auto_tool_retirement"] is False
    assert report["live_execution_enabled"] is False

def test_weekly_review_does_not_flag_small_sample_as_measured_weakness():
    report=build_weekly_organization_review(nightly_reports=[],family_health={
        "SWING":{"matured_win_rate_pct":30,"matured_sample_size":5,"net_expectancy_r":-1,
                 "issued_count":2,"daily_target":2}},tool_index={"records":[]},invention_queue=[],
        ai_gateway_status="DISABLED",market_data_status="UNVERIFIED")
    assert report["weak_families"]==[]
