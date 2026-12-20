from app.research.adaptive_tools import select_research_tools

FAMILY = "SCALP"
SESSION = "LONDON"
REGIME = "TRENDING"


def valid(tool="alpha", **overrides):
    record = {
        "tool": tool, "family": FAMILY, "session": SESSION, "regime": REGIME,
        "effective_oos_n": 80, "independent_date_clusters": 20,
        "net_expectancy_lcb_bps": 0.4,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
    }
    record.update(overrides)
    return record


def test_selects_best_supported_tool_only_in_exact_segment():
    result = select_research_tools(FAMILY, SESSION, REGIME, [
        valid("alpha", net_expectancy_lcb_bps=0.4),
        valid("beta", net_expectancy_lcb_bps=0.8),
        valid("swing-only", family="SWING", net_expectancy_lcb_bps=8),
    ])
    assert result["selected_tool"] == "beta"
    assert result["eligible_tools"] == ["beta", "alpha"]
    assert result["operational_promotion"] == "FORBIDDEN"


def test_missing_cost_holdout_multiplicity_or_review_blocks_selection():
    for field in ("all_costs_included", "temporal_holdout_passed",
                  "multiple_testing_adjusted", "independent_review_passed",
                  "provenance_verified"):
        result = select_research_tools(FAMILY, SESSION, REGIME,
                                       [valid("unsafe", **{field: False})])
        assert result["selected_tool"] == "BASELINE_ONLY"
        assert result["rejected_tools"][0]["reasons"]


def test_bad_samples_and_nonpositive_confidence_bound_fail_closed():
    records = [
        valid("small", effective_oos_n=2),
        valid("few-dates", independent_date_clusters=1),
        valid("negative", net_expectancy_lcb_bps=-0.1),
        valid("nan", net_expectancy_lcb_bps=float("nan")),
    ]
    result = select_research_tools(FAMILY, SESSION, REGIME, records)
    assert result["selected_tool"] == "BASELINE_ONLY"
    assert len(result["rejected_tools"]) == 4


def test_malformed_and_duplicate_records_are_rejected():
    result = select_research_tools(FAMILY, SESSION, REGIME,
                                   [valid("dup"), valid("dup"), None])
    assert result["selected_tool"] == "BASELINE_ONLY"
    assert any("duplicate_tool_evidence_record" in x["reasons"]
               for x in result["rejected_tools"])
    assert any("malformed_evidence_record" in x["reasons"]
               for x in result["rejected_tools"])


def test_selector_does_not_borrow_across_session_or_regime():
    result = select_research_tools(FAMILY, SESSION, REGIME, [
        valid("asia", session="ASIA"),
        valid("range", regime="RANGING"),
    ])
    assert result["selected_tool"] == "BASELINE_ONLY"


def test_invalid_selector_inputs_raise():
    for args in (("INVALID", SESSION, REGIME),
                 (FAMILY, "INVALID", REGIME),
                 (FAMILY, SESSION, "INVALID")):
        try:
            select_research_tools(*args)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid segmentation accepted")


def test_tool_selection_is_exact_to_event_window_and_does_not_borrow():
    records = [
        valid("pre-release-tool", event_context="PRE_RELEASE", net_expectancy_lcb_bps=0.7),
        valid("no-event-tool", event_context="NO_EVENT", net_expectancy_lcb_bps=9.0),
        valid("post-release-tool", event_context="POST_RELEASE", net_expectancy_lcb_bps=8.0),
    ]
    result = select_research_tools(
        FAMILY, SESSION, REGIME, records, event_context="PRE_RELEASE"
    )
    assert result["selected_tool"] == "pre-release-tool"
    assert result["eligible_tools"] == ["pre-release-tool"]
    assert result["event_context"] == "PRE_RELEASE"


def test_tool_selection_does_not_borrow_across_economic_indicator_types():
    records = [
        valid("cpi-tool", event_context="PRE_RELEASE", event_type="CPI",
              net_expectancy_lcb_bps=0.6),
        valid("nfp-tool", event_context="PRE_RELEASE", event_type="NFP",
              net_expectancy_lcb_bps=9.0),
    ]
    result = select_research_tools(
        FAMILY, SESSION, REGIME, records,
        event_context="PRE_RELEASE", event_type="CPI",
    )
    assert result["selected_tool"] == "cpi-tool"
    assert result["eligible_tools"] == ["cpi-tool"]
    assert result["event_type"] == "CPI"
