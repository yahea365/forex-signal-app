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


def test_each_family_requests_its_own_horizon_timeframe_without_borrowing():
    from types import SimpleNamespace
    from app.research.director import FAMILY_TIMEFRAMES

    class Provider:
        def __init__(self):
            self.calls = []
        def latest(self, symbol, timeframe):
            self.calls.append((symbol, timeframe))
            return SimpleNamespace(
                symbol=symbol, timeframe=timeframe, source="licensed",
                source_timestamp="2026-12-20T10:00:00+00:00",
                snapshot_id=f"{symbol}-{timeframe}",
                validate=lambda: None,
            )

    class Chief:
        def decide(self, snapshot, **kwargs):
            return {"family_lanes": {
                family: {
                    "final_direction": "WAIT",
                    "candidate_direction": "BUY",
                    "horizon": snapshot.timeframe,
                    "decision": "RESEARCH_CANDIDATE_RETAINED",
                    "specialists": [],
                    "gate_result": {"approved": False},
                } for family in ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
            }, "specialist_scans": {"suite_id": "test-suite"}}

    provider = Provider()
    result = ResearchDirector(provider=provider, chief_engineer=Chief()).run(
        symbols=("EURUSD",),
        family_context_timeframes={family: [] for family in FAMILY_TIMEFRAMES},
    )
    assert provider.calls == [("EURUSD", FAMILY_TIMEFRAMES[family]) for family in
                              ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")]
    assert [item["requested_timeframe"] for item in result["items"]] == ["M5", "H1", "D1", "M15"]
    assert all(item["scanner_suite_id"] == "test-suite" for item in result["items"])
    assert result["trading"] == "DISABLED"


def test_family_timeframe_override_and_legacy_timeframe_are_explicit():
    class Provider:
        def __init__(self):
            self.calls = []
        def latest(self, symbol, timeframe):
            self.calls.append(timeframe)
            return None

    provider = Provider()
    director = ResearchDirector(provider=provider)
    director.run(symbols=("EURUSD",), family_timeframes={"SWING": "H4"})
    assert provider.calls == ["M5", "H4", "D1", "M15"]

    provider.calls.clear()
    director.run(symbols=("EURUSD",), timeframe="M30", family_context_timeframes={family: [] for family in ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")})
    assert provider.calls == ["M30", "M30", "M30", "M30"]


def test_provider_snapshot_timeframe_mismatch_is_rejected_not_reused():
    from types import SimpleNamespace

    class Provider:
        def latest(self, symbol, timeframe):
            return SimpleNamespace(
                symbol=symbol, timeframe="M5", source="licensed",
                source_timestamp="2026-12-20T10:00:00+00:00",
                snapshot_id="wrong-timeframe",
                validate=lambda: None,
            )

    class Chief:
        def decide(self, snapshot):
            raise AssertionError("mismatched snapshot must never reach chief")

    result = ResearchDirector(provider=Provider(), chief_engineer=Chief()).run(
        symbols=("EURUSD",), family_timeframes={"SCALP": "H1"}
    )
    assert result["items"][0]["data_status"] == "INVALID"
    assert result["items"][0]["decision"] == "BLOCKED_INVALID_SNAPSHOT"


def test_research_director_supplies_persisted_external_specialist_evidence_to_chief():
    from types import SimpleNamespace

    snapshot = SimpleNamespace(
        symbol="EURUSD", timeframe="M5", source="licensed",
        source_timestamp="2026-12-20T10:00:00+00:00",
        snapshot_id="specialist-evidence-snapshot",
        validate=lambda: None,
    )

    class Provider:
        def latest(self, symbol, timeframe):
            return snapshot if timeframe == "M5" else None

    record = {
        "evidence_id": "evidence-1",
        "response_sha256": "a" * 64,
        "output": {
            "family": "SCALP", "role": "NEWS",
            "assessment": "CONTRADICT", "calibration_status": "UNVERIFIED",
            "findings": ["test dissent"], "dissent": ["opposes candidate"],
            "assumptions": [],
        },
    }

    class Registry:
        def list(self, snapshot_id=None, family=None, limit=100):
            assert snapshot_id == "specialist-evidence-snapshot"
            assert family == "SCALP"
            return [record]

    class Chief:
        def __init__(self):
            self.received = None
        def decide(self, snapshot, **kwargs):
            self.received = kwargs["specialist_evidence"]
            return {"family_lanes": {
                "SCALP": {
                    "final_direction": "WAIT", "candidate_direction": "BUY",
                    "horizon": "intraday", "decision": "RESEARCH_CANDIDATE_RETAINED",
                    "specialists": [], "gate_result": {"approved": False},
                }
            }, "specialist_scans": {"suite_id": "test-suite"}}

    chief = Chief()
    result = ResearchDirector(
        provider=Provider(), chief_engineer=chief,
        specialist_evidence_registry=Registry(),
    ).run(
        symbols=("EURUSD",),
        family_context_timeframes={family: [] for family in
                                   ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")},
    )
    assert chief.received == [record]
    assert result["items"][0]["family"] == "SCALP"
