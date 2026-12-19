import pytest

from app.research.research_need_detector import detect_research_needs


def observation(accepted=True, outcome="WIN", net_return_bps=4.0, family="SCALP",
                symbol="EURUSD", session="LONDON", regime="TRENDING", timeframe="M5"):
    return {"family": family, "symbol": symbol, "session": session,
            "market_regime_at_issue": regime, "timeframe": timeframe,
            "accepted": accepted, "outcome": outcome, "net_return_bps": net_return_bps}


def diagnostic(**kwargs):
    return {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
            "market_regime_at_issue": "TRENDING", "timeframe": "M5", **kwargs}


def test_small_sample_creates_evidence_gap_and_never_requests_invention():
    result = detect_research_needs([observation()] * 10, min_sample=30)
    assert result["need_count"] == 1
    need = result["needs"][0]
    assert need["need_type"] == "EVIDENCE_GAP"
    assert need["status"] == "INSUFFICIENT_EVIDENCE"
    assert need["inventor_action"] == "DO_NOT_INVENT_OR_TUNE_FROM_THIS_SAMPLE"


def test_rejected_to_tp_excess_creates_missed_opportunity_need_only_after_sample_gate():
    rows = [observation() for _ in range(100)]
    rows += [observation(False, "REJECTED_TP", 0), observation(False, "REJECTED_TP", 0)] * 4
    rows += [observation(False, "REJECTED_SL", 0)]
    result = detect_research_needs(rows, min_sample=100)
    assert "MISSED_OPPORTUNITY" in {n["need_type"] for n in result["needs"]}


def test_negative_net_economics_is_flagged_not_auto_corrected():
    rows = [observation(outcome="LOSS", net_return_bps=-2.5) for _ in range(100)]
    result = detect_research_needs(rows)
    need = next(n for n in result["needs"] if n["need_type"] == "NEGATIVE_NET_ECONOMICS")
    assert need["inventor_action"] == "PROPOSE_BOUNDED_HYPOTHESES_ONLY"
    assert result["policy"]["automatic_threshold_changes"] is False


def test_explicit_diagnostics_detect_false_breakouts_and_reversal_misses():
    rows = [observation() for _ in range(100)]
    result = detect_research_needs(rows, [
        diagnostic(false_breakout_count=12, breakout_evaluation_count=30),
        diagnostic(reversal_miss_count=8, reversal_evaluation_count=30),
    ])
    kinds = {n["need_type"] for n in result["needs"]}
    assert "FALSE_BREAKOUTS" in kinds
    assert "REVERSAL_DETECTION_GAP" in kinds


def test_brier_drawdown_and_missing_features_require_explicit_evidence():
    rows = [observation() for _ in range(100)]
    result = detect_research_needs(rows, [
        diagnostic(brier_score=0.31, brier_sample_size=100, drawdown_pct=21, drawdown_trade_count=30, missing_features=["DXY_RETURN_Z"])
    ])
    kinds = {n["need_type"] for n in result["needs"]}
    assert {"CALIBRATION_WEAKNESS", "DRAWDOWN_CONTROL", "DATA_FEATURE_GAP"} <= kinds


def test_contexts_are_never_pooled_across_families_or_sessions():
    rows = [observation() for _ in range(100)]
    rows += [observation(family="SWING", session="ASIA", outcome="LOSS",
                         net_return_bps=-3) for _ in range(100)]
    result = detect_research_needs(rows)
    contexts = {(n["context"]["family"], n["context"]["session"])
                for n in result["needs"] if n["need_type"] == "NEGATIVE_NET_ECONOMICS"}
    assert contexts == {("SWING", "ASIA")}


def test_need_ids_are_deterministic_and_diagnostic_duplicates_are_collapsed():
    rows = [observation() for _ in range(100)]
    diag = [diagnostic(brier_score=0.32), diagnostic(brier_score=0.34)]
    first = detect_research_needs(rows, diag)
    second = detect_research_needs(rows, diag)
    assert [n["need_id"] for n in first["needs"]] == [n["need_id"] for n in second["needs"]]
    assert sum(n["need_type"] == "CALIBRATION_WEAKNESS" for n in first["needs"]) == 1


@pytest.mark.parametrize("bad", [
    observation(family="NOT_A_FAMILY"),
    observation(accepted=False, outcome="WIN"),
    observation(net_return_bps=float("nan")),
])
def test_invalid_observation_contract_fails_closed(bad):
    with pytest.raises(ValueError):
        detect_research_needs([bad])


def test_rejects_unallowlisted_missing_feature_and_invalid_diagnostic_counts():
    rows = [observation() for _ in range(100)]
    with pytest.raises(ValueError):
        detect_research_needs(rows, [diagnostic(missing_features=["ARBITRARY_CODE"])])
    with pytest.raises(ValueError):
        detect_research_needs(rows, [diagnostic(false_breakout_count=8,
                                                breakout_evaluation_count=0)])


def test_empty_evidence_is_not_interpreted_as_good_performance():
    result = detect_research_needs([])
    assert result["need_count"] == 0
    assert result["contexts_examined"] == 0


def test_coverage_loss_relative_to_incumbent_is_flagged_not_silently_accepted():
    rows = [observation() for _ in range(100)]
    result = detect_research_needs(rows, [
        diagnostic(candidate_coverage_pct=25, incumbent_coverage_pct=80, coverage_sample_size=100)
    ])
    need = next(n for n in result["needs"] if n["need_type"] == "OVER_FILTERING_COVERAGE_LOSS")
    assert need["diagnostic_evidence"]["coverage_retention_ratio"] == 0.3125
    assert need["inventor_action"] == "PROPOSE_BOUNDED_HYPOTHESES_ONLY"


def test_coverage_retention_requires_comparable_incumbent_denominator():
    rows = [observation() for _ in range(100)]
    with pytest.raises(ValueError):
        detect_research_needs(rows, [diagnostic(candidate_coverage_pct=20)])
    with pytest.raises(ValueError):
        detect_research_needs(rows, [
            diagnostic(candidate_coverage_pct=20, incumbent_coverage_pct=0)
        ])


def test_forecast_path_miss_cluster_can_trigger_without_trade_sample():
    result = detect_research_needs([], [
        diagnostic.__wrapped__(directional_forecast_miss_count=8,
                               directional_forecast_evaluation_count=30)
    ] if hasattr(diagnostic, "__wrapped__") else [{
        "family": "FUTURE_TURNING_POINT", "symbol": "EURUSD", "session": "LONDON",
        "market_regime_at_issue": "REVERSAL", "timeframe": "M5",
        "directional_forecast_miss_count": 8,
        "directional_forecast_evaluation_count": 30,
    }])
    kinds = {n["need_type"] for n in result["needs"]}
    assert "EVIDENCE_GAP" in kinds
    assert "DIRECTIONAL_FORECAST_ERROR" in kinds


def test_calibration_metric_requires_adequate_sample():
    rows = [observation() for _ in range(100)]
    with pytest.raises(ValueError, match="brier_sample_size"):
        detect_research_needs(rows, [diagnostic(brier_score=0.32, brier_sample_size=20)])
