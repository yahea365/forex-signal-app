from types import SimpleNamespace
from app.research.decision_council import ChiefDecisionEngineer, classify_session


def _snapshot():
    candles = []
    base = 1.1
    for i in range(150):
        close = base + i * 0.0001
        candles.append({
            "timestamp": i + 1,
            "open": close - 0.00002, "high": close + 0.00005,
            "low": close - 0.00005, "close": close,
        })
    return SimpleNamespace(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="licensed-provider", source_timestamp="2026-01-01T12:30:00+00:00",
        snapshot_id="test-snapshot", validate=lambda: None,
    )


def _passed_evidence():
    return {
        "mathematical_validity": True, "statistical_validity": True,
        "data_sufficiency": True, "temporal_oos": True,
        "net_economic_validity": True,
        "cross_asset_asof_valid": True, "microstructure_review": True,
        "session_evidence": True, "risk_review": True, "adversarial_review": True,
        "oos_win_rate": 0.72, "win_rate_target": 0.65,
        "effective_oos_n": 80, "independent_date_clusters": 20,
        "net_expectancy_lcb_bps": 0.25,
    }


def test_chief_engineer_is_single_arbiter_and_all_lanes_fail_closed():
    result = ChiefDecisionEngineer().decide(_snapshot())
    assert result["decision_authority"] == "CHIEF_DECISION_ENGINEER_ONLY"
    assert result["final_count"] == 0
    assert result["approved_shadow_signal_families"] == []
    assert set(result["family_lanes"]) == {
        "SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"
    }
    assert all(x["final_direction"] == "WAIT" for x in result["family_lanes"].values())
    assert all(x["gate_result"]["approved"] is False for x in result["family_lanes"].values())
    assert result["production_execution"] == "DISABLED"
    for lane in result["family_lanes"].values():
        assert lane["market_context"]["session"] == "LONDON"
        assert lane["market_context"]["regime"] != ""
        assert lane["market_context"]["event_context"] == "UNKNOWN"


def test_family_lanes_use_independent_evidence_not_majority_vote():
    result = ChiefDecisionEngineer().decide(
        _snapshot(),
        evidence_by_family={"SCALP": _passed_evidence()},
        news_feed_verified=True, macro_feed_verified=True,
    )
    assert result["family_lanes"]["SCALP"]["gate_result"]["approved"] is True
    assert result["family_lanes"]["SCALP"]["decision"] == "APPROVED_SHADOW_SIGNAL"
    assert result["family_lanes"]["SWING"]["gate_result"]["approved"] is False
    assert result["family_lanes"]["SWING"]["final_direction"] == "WAIT"


def test_future_timestamped_news_or_macro_blocks_feed_validation():
    result = ChiefDecisionEngineer().decide(
        _snapshot(),
        evidence_by_family={"SCALP": _passed_evidence()},
        news=[{"timestamp": "2026-01-02T00:00:00+00:00"}],
        macro=[{"timestamp": "2026-01-01T11:00:00+00:00"}],
        news_feed_verified=True, macro_feed_verified=True,
    )
    assert result["market_context"]["news_items_asof_valid"] is False
    assert result["market_context"]["macro_items_asof_valid"] is True
    assert result["market_context"]["high_impact_event_window_active"] is False
    assert result["family_lanes"]["SCALP"]["final_direction"] in {"BUY", "SELL"}


def test_session_classification_uses_iana_timezones_and_daylight_saving():
    assert classify_session("2026-01-01T08:00:00+00:00") == "LONDON"
    assert classify_session("2026-01-01T12:30:00+00:00") == "LONDON"
    assert classify_session("2026-01-01T13:00:00+00:00") == "OVERLAP"
    assert classify_session("2026-07-01T11:00:00+00:00") == "LONDON"
    assert classify_session("2026-07-01T12:00:00+00:00") == "OVERLAP"
    assert classify_session("2026-01-01T00:00:00+00:00") == "ASIA"
    assert classify_session("2026-01-01T22:30:00+00:00") == "OFF_HOURS"
    assert classify_session("invalid") == "UNKNOWN"


def test_context_specialists_do_not_universally_veto_without_event_risk():
    result = ChiefDecisionEngineer().decide(
        _snapshot(),
        evidence_by_family={"SCALP": _passed_evidence()},
        news_feed_verified=False, macro_feed_verified=False,
    )
    lane = result["family_lanes"]["SCALP"]
    assert lane["final_direction"] in {"BUY", "SELL"}
    assert lane["context_specialists_are_vetoes"] is False
    assert lane["event_model_gate"]["required"] is False


def test_future_scheduled_high_impact_event_is_asof_valid_and_has_dedicated_gate():
    event = {
        "event_id": "cpi", "timestamp": "2026-01-01T11:00:00Z",
        "published_at": "2026-01-01T11:00:00Z",
        "scheduled_at": "2026-01-01T12:45:00Z",
        "impact": "HIGH", "currency": "USD", "title": "CPI",
    }
    blocked = ChiefDecisionEngineer().decide(
        _snapshot(), evidence_by_family={"SCALP": _passed_evidence()},
        news=[event], news_feed_verified=True, macro_feed_verified=True,
    )
    lane = blocked["family_lanes"]["SCALP"]
    assert blocked["market_context"]["news_items_asof_valid"] is True
    assert blocked["market_context"]["high_impact_event_window_active"] is True
    assert lane["event_model_gate"]["required"] is True
    assert lane["event_model_gate"]["passed"] is False
    assert lane["final_direction"] == "WAIT"

    evidence = _passed_evidence()
    evidence["event_model_validated"] = True
    evidence["event_risk_assessed"] = True
    allowed = ChiefDecisionEngineer().decide(
        _snapshot(), evidence_by_family={"SCALP": evidence},
        news=[event], news_feed_verified=True, macro_feed_verified=True,
    )
    assert allowed["family_lanes"]["SCALP"]["event_model_gate"]["passed"] is True
    assert allowed["family_lanes"]["SCALP"]["final_direction"] in {"BUY", "SELL"}


def test_unverified_news_records_cannot_activate_event_gate():
    event = {
        "event_id": "unverified", "timestamp": "2026-01-01T11:00:00Z",
        "published_at": "2026-01-01T11:00:00Z",
        "scheduled_at": "2026-01-01T12:45:00Z",
        "impact": "HIGH", "currency": "USD", "title": "CPI",
    }
    result = ChiefDecisionEngineer().decide(
        _snapshot(), evidence_by_family={"SCALP": _passed_evidence()},
        news=[event], news_feed_verified=False,
    )
    assert result["market_context"]["high_impact_event_window_active"] is False
    assert result["family_lanes"]["SCALP"]["event_model_gate"]["required"] is False


def test_external_specialist_dissent_is_visible_but_never_a_vote():
    record = {
        "evidence_id": "evidence-1", "response_sha256": "a" * 64,
        "output": {
            "family": "SCALP", "role": "REVERSAL",
            "assessment": "CONTRADICT", "calibration_status": "UNCALIBRATED",
            "findings": ["Reversal evidence conflicts with the trend hypothesis."],
            "dissent": ["Potential exhaustion risk."], "assumptions": [],
        },
    }
    result = ChiefDecisionEngineer().decide(
        _snapshot(), evidence_by_family={"SCALP": _passed_evidence()},
        news_feed_verified=False, specialist_evidence=[record],
    )
    lane = result["family_lanes"]["SCALP"]
    assert lane["external_specialist_count"] == 1
    assert lane["chief_attention_flags"] == ["EXTERNAL_SPECIALIST_DISSENT_REQUIRES_CHIEF_REVIEW"]
    assert lane["external_specialist_semantics"] == "ADVISORY_CONTEXT_NOT_VOTES_OR_AUTOMATIC_VETOES"
    assert lane["final_direction"] in {"BUY", "SELL"}


def test_directional_opportunities_are_retained_without_relaxing_approval_gates():
    result = ChiefDecisionEngineer().decide(_snapshot())
    assert result["directional_opportunity_count"] >= 1
    assert result["retained_research_candidate_count"] >= 1
    assert result["final_count"] == 0
    for lane in result["family_lanes"].values():
        if lane["has_directional_opportunity"]:
            assert lane["opportunity_status"] == "RESEARCH_CANDIDATE_GATE_INCOMPLETE"
            assert lane["final_direction"] == "WAIT"
            assert lane["decision"] == "RESEARCH_CANDIDATE_RETAINED"


def test_event_type_falls_back_to_published_indicator_title_for_segment_isolation():
    event = {
        "event_id": "cpi-fallback", "timestamp": "2026-01-01T11:00:00Z",
        "published_at": "2026-01-01T11:00:00Z",
        "scheduled_at": "2026-01-01T12:45:00Z",
        "impact": "HIGH", "currency": "USD", "title": "US CPI",
    }
    result = ChiefDecisionEngineer().decide(
        _snapshot(), evidence_by_family={"SCALP": _passed_evidence()},
        news=[event], news_feed_verified=True,
    )
    assert result["market_context"]["event_type"] == "US CPI"


def test_risk_exit_specialist_is_advisory_and_does_not_veto_horizon_candidate():
    result = ChiefDecisionEngineer().decide(
        _snapshot(), evidence_by_family={"SCALP": _passed_evidence()},
        news_feed_verified=False, macro_feed_verified=False,
    )
    lane = result["family_lanes"]["SCALP"]
    assert lane["candidate_direction"] in {"BUY", "SELL"}
    assert lane["risk_exit_plan"]["engine_id"] == "RISK-EXIT-ENGINE-001"
    assert "Risk & Exit Engineer" not in lane["failed_critical_specialists"]
    assert lane["final_direction"] in {"BUY", "SELL"}
    assert "OPPOSING_DIRECTIONS_ARE_ALLOWED" in result["cross_horizon_policy"]


def test_empty_news_and_macro_lists_never_validate_as_complete_feeds():
    result = ChiefDecisionEngineer().decide(
        _snapshot(), news=[], macro=[],
        news_feed_verified=True, macro_feed_verified=True,
    )
    assert result["market_context"]["news_items_asof_valid"] is False
    assert result["market_context"]["macro_items_asof_valid"] is False
    assert result["market_context"]["event_context"] == "UNKNOWN"
    assert result["market_context"]["event_type"] == "UNKNOWN"


def test_truthy_non_boolean_feed_attestations_are_not_accepted():
    result = ChiefDecisionEngineer().decide(
        _snapshot(), news=[{"timestamp": "2026-01-01T11:00:00Z"}],
        macro=[{"timestamp": "2026-01-01T11:00:00Z"}],
        news_feed_verified=1, macro_feed_verified="yes",
    )
    assert result["market_context"]["news_items_asof_valid"] is False
    assert result["market_context"]["macro_items_asof_valid"] is False
