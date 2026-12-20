from datetime import datetime, timezone
from pathlib import Path
from app.research.gates import acceptance_gates
from app.research.director import ResearchDirector
from app.research.specialists import review_candidate
from app.research.experiment_lab import propose_experiment
from app.audit.daily import build_daily_audit

class EmptyStore:
    def list(self, limit=500): return []

def test_all_five_gates_fail_closed():
    result=acceptance_gates({})
    assert result.approved is False
    assert len(result.reasons)==5

def test_missing_provider_never_fabricates_direction():
    result=ResearchDirector().run(symbols=("EURUSD",))
    assert len(result["items"])==4
    assert all(x["direction"]=="WAIT" for x in result["items"])
    assert all(x["data_status"]=="NO_DATA" for x in result["items"])

def test_six_specialists_block_unproven_candidate():
    candidate={"family":"SCALP","data_status":"NO_DATA","rationale":"test"}
    findings=review_candidate(candidate)
    assert len(findings)==6
    assert any(x.verdict=="BLOCK" for x in findings)

def test_experiment_proposal_is_shadow_only(tmp_path):
    proposal=propose_experiment("SWING","Observed stop-loss cluster",str(tmp_path))
    assert proposal["status"]=="WAITING_FOR_DATA"
    assert proposal["execution_mode"]=="ISOLATED_SHADOW_ONLY"
    assert (Path(tmp_path)/(proposal["experiment_id"]+".json")).exists()

def test_audit_uses_berlin_timezone_and_reviews_store():
    report=build_daily_audit(EmptyStore(),datetime(2026,12,19,21,30,tzinfo=timezone.utc))
    assert report["timezone"]=="Europe/Berlin"
    assert report["scheduled_local_time"]=="22:30"
    assert report["signals_reviewed"]==0
    assert report["per_family"]["SCALP"]["observed_win_rate"] is None


def test_audit_reports_session_event_and_tool_segments(tmp_path):
    from datetime import datetime, timezone
    from app.audit.daily import build_daily_audit

    class SegmentedStore:
        def list(self, limit=500):
            return [
                {"family": "SCALP", "status": "HIT_TP",
                 "created_at": "2026-12-20T08:00:00+00:00",
                 "regime": "TRENDING", "event_context": "PRE_RELEASE",
                 "event_type": "CPI", "tool_id": "event-momentum-v2"},
                {"family": "SCALP", "status": "HIT_SL",
                 "created_at": "2026-12-20T08:05:00+00:00",
                 "regime": "TRENDING", "event_context": "PRE_RELEASE",
                 "event_type": "CPI", "tool_id": "event-momentum-v2"},
            ]

    report = build_daily_audit(
        SegmentedStore(), datetime(2026, 12, 20, 20, 0, tzinfo=timezone.utc),
        scheduled_local_time="21:45",
    )
    assert report["scheduled_local_time"] == "21:45"
    assert report["segment_reviews"][0]["session"] == "LONDON"
    assert report["segment_reviews"][0]["event_context"] == "PRE_RELEASE"
    assert report["segment_reviews"][0]["event_type"] == "CPI"
    assert report["tool_attribution"][0]["event_type"] == "CPI"
    assert report["tool_attribution"][0]["tool_id"] == "event-momentum-v2"
    assert report["tool_attribution"][0]["observed_win_rate"] == 0.5
