from app.research.autonomy import (
    build_autonomous_research_cycle, diagnose_research_needs,
    evaluate_invention_readiness,
)
from app.research.invention import generate_inventions
from app.research.adaptive_tools import select_research_tools


def test_diagnostic_routes_missing_tools_into_invention_loop():
    from datetime import datetime, timezone
    result = build_autonomous_research_cycle("SCALP", "LONDON", "TRANSITION", now=datetime(2026, 12, 23, 12, tzinfo=timezone.utc))
    assert result["mode"] == "AUTONOMOUS_RESEARCH_GOVERNANCE"
    assert result["diagnostic"]["needs"]
    assert result["inventions_generated"] == 8
    assert {x["target_need"] for x in result["inventions"]} <= {
        x["code"] for x in result["diagnostic"]["needs"]
    }
    assert all("GAP_MODULE[" in x["expression_dsl"] for x in result["inventions"])
    assert all(x["status"] == "BLOCKED_INSUFFICIENT_EVIDENCE"
               for x in result["invention_evaluations"])
    assert result["cycle_status"] == "RESEARCH_ONLY_NO_PRODUCTION_PROMOTION"


def test_invention_evaluator_never_promotes_to_production():
    proposal = generate_inventions("SWING", 1)[0]
    blocked = evaluate_invention_readiness(proposal, {})
    assert blocked["status"] == "BLOCKED_INSUFFICIENT_EVIDENCE"
    assert blocked["production_promotion"] == "FORBIDDEN"
    evidence = {
        "mathematical_validity": True, "statistical_validity": True,
        "data_sufficiency": True, "temporal_oos": True,
        "net_economic_validity": True, "effective_oos_n": 50,
        "independent_date_clusters": 12,
        "immutable_dataset_fingerprint": "sha256:abc",
        "baseline_comparison": "report://baseline",
        "purged_walk_forward_report": "report://walk-forward",
        "untouched_holdout_report": "report://holdout",
        "all_in_cost_model": "cost-model:v1",
        "multiple_testing_report": "report://multipletest",
        "adversarial_review": "review://independent",
        "oos_win_rate": 0.72,
        "pre_registered_win_rate_target": 0.65,
        "net_expectancy_lcb_bps": 0.25,
    }
    ready = evaluate_invention_readiness(proposal, evidence)
    assert ready["status"] == "READY_FOR_SANDBOX_EXPERIMENT"
    assert ready["production_promotion"] == "FORBIDDEN"
    assert ready["evaluator_role"] == "INVENTION-EVALUATOR-001"
    assert ready["assessment_type"] == "PRELIMINARY_EVIDENCE_INTAKE_SCREEN"
    assert ready["independent_review_required"] is True
    assert ready["final_scientific_certification"] == "NOT_GRANTED"


def test_adaptive_tool_selection_is_segmented_and_fail_closed():
    base = {
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "effective_oos_n": 60, "independent_date_clusters": 15,
        "net_expectancy_lcb_bps": 0.4, "all_costs_included": True,
        "temporal_holdout_passed": True, "multiple_testing_adjusted": True,
        "independent_review_passed": True, "provenance_verified": True,
    }
    result = select_research_tools("SCALP", "LONDON", "TRENDING", [
        {**base, "tool": "tool_a"},
        {**base, "tool": "tool_b", "family": "SWING"},
        {**base, "tool": "tool_c", "net_expectancy_lcb_bps": -0.1},
    ])
    assert result["selected_tool"] == "tool_a"
    assert result["eligible_tools"] == ["tool_a"]
    empty = select_research_tools("SCALP", "LONDON", "TRENDING", [])
    assert empty["selected_tool"] == "BASELINE_ONLY"
    nan_result = select_research_tools("SCALP", "LONDON", "TRENDING", [
        {**base, "tool": "nan_tool", "net_expectancy_lcb_bps": float("nan")}
    ])
    assert nan_result["selected_tool"] == "BASELINE_ONLY"


def test_diagnostic_rejects_unknown_context_and_bad_win_rate():
    try:
        diagnose_research_needs("UNKNOWN")
        assert False
    except ValueError:
        pass
    try:
        diagnose_research_needs("SWING", observed={"win_rate": 1.2})
        assert False
    except ValueError:
        pass



def test_nightly_autonomous_review_runs_diagnostic_inventor_and_evaluator(tmp_path):
    from datetime import datetime, timezone
    from app.research.autonomy import run_autonomous_review

    class SignalStore:
        def list(self, limit=500):
            return [
                {"family": "SCALP", "status": "HIT_SL"},
                {"family": "SCALP", "status": "HIT_TP"},
            ]

    class ExperimentStore:
        def list(self, limit=500):
            return []

    report = run_autonomous_review(
        SignalStore(), ExperimentStore(), str(tmp_path),
        now=datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc),
    )
    assert report["mode"] == "AUTONOMOUS_RESEARCH_REVIEW_ONLY"
    assert report["inventions_persisted"] == 32
    assert len(report["autonomous_research_cycles"]) == 4
    assert all(
        item["status"] == "BLOCKED_INSUFFICIENT_EVIDENCE"
        for cycle in report["autonomous_research_cycles"]
        for item in cycle["invention_evaluations"]
    )


def test_autonomous_research_cycle_pauses_only_invention_on_christmas():
    from datetime import datetime, timezone
    paused = build_autonomous_research_cycle(
        "SCALP", "LONDON", "TRENDING",
        now=datetime(2026, 12, 25, 12, tzinfo=timezone.utc),
    )
    assert paused["cycle_status"] == "INVENTION_PAUSED_BY_RESEARCH_CALENDAR"
    assert paused["inventions_generated"] == 0
    assert paused["diagnostic"]["family"] == "SCALP"
    assert paused["invention_status"]["inventor_enabled"] is False


def test_nightly_review_keeps_auditing_but_pauses_all_invention_on_christmas(tmp_path):
    from datetime import datetime, timezone
    from app.research.autonomy import run_autonomous_review

    class SignalStore:
        def list(self, limit=500):
            return [{"family": "SCALP", "status": "HIT_TP"}]

    class ExperimentStore:
        def list(self, limit=500):
            return []

    report = run_autonomous_review(
        SignalStore(), ExperimentStore(), str(tmp_path),
        now=datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc),
    )
    assert report["mode"] == "AUTONOMOUS_RESEARCH_REVIEW_ONLY"
    assert report["invention_status"]["inventor_enabled"] is False
    assert report["inventions_persisted"] == 0
    assert report["family_reviews"]["SCALP"]["signals"] == 1
    assert report["proposals"] == []

def test_nightly_inventor_keeps_session_regime_and_event_types_separate(tmp_path):
    from datetime import datetime, timezone
    from app.research.autonomy import run_autonomous_review

    class SignalStore:
        def list(self, limit=500):
            return [
                {"family": "SCALP", "status": "HIT_TP", "session": "LONDON",
                 "regime": "TRENDING", "event_context": "PRE_RELEASE", "event_type": "CPI"},
                {"family": "SCALP", "status": "HIT_SL", "session": "NEW_YORK",
                 "regime": "HIGH_VOLATILITY", "event_context": "RELEASE", "event_type": "NFP"},
            ]

    class ExperimentStore:
        def list(self, limit=500):
            return []

    report = run_autonomous_review(
        SignalStore(), ExperimentStore(), str(tmp_path),
        now=datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc),
    )
    scalp = report["family_reviews"]["SCALP"]["segment_reviews"]
    assert len(scalp) == 2
    assert {(x["session"], x["regime"], x["event_context"], x["event_type"])
            for x in scalp} == {
        ("LONDON", "TRENDING", "PRE_RELEASE", "CPI"),
        ("NEW_YORK", "HIGH_VOLATILITY", "RELEASE", "NFP"),
    }
    assert len({x["diagnostic_id"] for x in scalp}) == 2
    assert report["inventions_persisted"] == 32
    assert sum(x["inventor_budget_allocated"] for x in scalp) == 1
    assert sum(x["inventions_generated"] for x in scalp) == 8



def test_segment_invention_budget_is_bounded_and_diagnostics_are_retained(tmp_path):
    from datetime import datetime, timezone
    from app.research.autonomy import run_autonomous_review

    class SignalStore:
        def list(self, limit=500):
            return [
                {"family": "SCALP", "status": "HIT_TP", "session": "LONDON",
                 "regime": "TRENDING", "event_context": "PRE_RELEASE", "event_type": f"INDICATOR_{i}"}
                for i in range(20)
            ]

    class ExperimentStore:
        def list(self, limit=500):
            return []

    report = run_autonomous_review(
        SignalStore(), ExperimentStore(), str(tmp_path),
        now=datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc),
    )
    segments = report["family_reviews"]["SCALP"]["segment_reviews"]
    assert len(segments) == 20
    assert sum(item["inventions_generated"] for item in segments) == 8
    assert sum(item["inventor_budget_allocated"] for item in segments) == 1
    assert report["inventions_persisted"] <= 32


def test_diagnostic_only_segment_budget_does_not_invent():
    from datetime import datetime, timezone
    from app.research.autonomy import build_autonomous_research_cycle

    result = build_autonomous_research_cycle(
        "SCALP", "LONDON", "TRENDING",
        event_context="RELEASE", event_type="CPI", invention_limit=0, now=datetime(2026, 12, 23, 12, tzinfo=timezone.utc),
    )
    assert result["cycle_status"] == "DIAGNOSTIC_ONLY_SEGMENT_BUDGET"
    assert result["diagnostic"]["event_type"] == "CPI"
    assert result["inventions_generated"] == 0
    assert result["inventions"] == []


def test_nightly_review_uses_shared_api_invention_ledgers(tmp_path):
    from datetime import datetime, timezone
    from app.research.autonomy import run_autonomous_review

    class SignalStore:
        def list(self, limit=500):
            return [{"family": "SCALP", "status": "HIT_TP", "session": "LONDON"}]

    class ExperimentStore:
        def list(self, limit=500):
            return []

    class RecordingLedger:
        def __init__(self):
            self.items = []
        def add_many(self, items):
            self.items.extend(items)
        def record(self, invention_id, evidence, assessment):
            self.items.append({"invention_id": invention_id, "assessment": assessment})

    inventions = RecordingLedger()
    assessments = RecordingLedger()
    report = run_autonomous_review(
        SignalStore(), ExperimentStore(), str(tmp_path),
        now=datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc),
        invention_registry=inventions, assessment_registry=assessments,
    )
    assert report["inventions_persisted"] == 32
    assert len(inventions.items) == 32
    assert len(assessments.items) == 32
