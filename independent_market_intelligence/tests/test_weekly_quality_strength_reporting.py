from app.research.weekly_quality_office import build_weekly_quality_report


def test_weekly_quality_report_separates_strengths_from_corrective_actions():
    report = build_weekly_quality_report([], [])
    assert report["management_summary"]["families_with_documented_process_strengths"] == 0
    assert report["management_summary"]["predictive_accuracy_assessed"] is False
    for family in report["families"].values():
        assert family["strengths"] == []
        assert family["reinforcement_actions"]
        assert family["status"] == "NO_WEEKLY_EVIDENCE"
