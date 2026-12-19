import pytest

from app.research.need_driven_inventor import invent_from_need_report


def report(need_type="REVERSAL_DETECTION_GAP", status="RESEARCH_NEEDED",
           required=None, family="FUTURE_TURNING_POINT"):
    return {"mode": "DETERMINISTIC_RESEARCH_NEED_DETECTION", "needs": [{
        "need_id": "NEED-123", "need_type": need_type, "status": status,
        "context": {"family": family, "symbol": "EURUSD", "session": "LONDON",
                    "market_regime": "REVERSAL", "timeframe": "M5"},
        "required_features": required or ["WICK_REJECTION", "MOMENTUM_Z", "RSI"],
    }]}


def test_reversal_need_generates_only_allowlisted_hypothesis_with_lineage():
    result = invent_from_need_report(report(), [
        "WICK_REJECTION", "MOMENTUM_Z", "RSI", "ATR_PCT", "EMA_ALIGNMENT"
    ])
    assert result["proposal_count"] >= 1
    proposal = result["proposals"][0]
    assert proposal["tool_name"] == "FAILED_IMPULSE_REVERSAL"
    assert proposal["need_id"] == "NEED-123"
    assert proposal["version_lineage"]["source_need_id"] == "NEED-123"
    assert proposal["status"] == "HYPOTHESIS_ONLY"
    assert proposal["operational_eligibility"] == "NOT_ELIGIBLE"
    assert proposal["execution"] == "DISABLED"


def test_insufficient_evidence_need_is_never_sent_to_inventor():
    result = invent_from_need_report(report(status="INSUFFICIENT_EVIDENCE"), [
        "WICK_REJECTION", "MOMENTUM_Z", "RSI"
    ])
    assert result["proposal_count"] == 0
    assert result["skipped_needs"][0]["reason"] == "NEED_NOT_ELIGIBLE_FOR_INVENTION"


def test_missing_required_feature_blocks_invention_without_relaxing_need():
    result = invent_from_need_report(report(), ["WICK_REJECTION", "MOMENTUM_Z"])
    assert result["proposal_count"] == 0
    assert result["skipped_needs"][0]["missing_features"] == ["RSI"]


def test_unknown_feature_and_invalid_limits_are_rejected():
    with pytest.raises(ValueError):
        invent_from_need_report(report(), ["WICK_REJECTION", "UNSAFE_FEATURE"])
    with pytest.raises(ValueError):
        invent_from_need_report(report(), ["WICK_REJECTION"], max_candidates_per_need=99)


def test_need_report_schema_is_required():
    with pytest.raises(ValueError):
        invent_from_need_report({"needs": []}, [])


def test_evaluator_revision_creates_new_child_fingerprint_not_same_parent():
    revision = report(
        need_type="EVALUATOR_REVISION",
        required=["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS"],
        family="SCALP",
    )
    revision["needs"][0]["parent_tool_id"] = "IMI-OLD-PARENT"
    revision["needs"][0]["evaluator_feedback_id"] = "FB-REV-1"
    result = invent_from_need_report(revision, [
        "MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
        "EMA_ALIGNMENT", "ATR_PCT", "WICK_REJECTION", "RSI",
    ])
    assert result["proposal_count"] >= 1
    assert all(item["tool_id"] != "IMI-OLD-PARENT" for item in result["proposals"])
    assert all(item["version_lineage"]["version"] == 2 for item in result["proposals"])
    assert all(item["version_lineage"]["source_evaluator_feedback_id"] == "FB-REV-1"
               for item in result["proposals"])


def test_exact_rejected_fingerprints_are_not_reinvented():
    need = report(
        need_type="NEGATIVE_NET_ECONOMICS",
        required=["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS"],
        family="SCALP",
    )
    features = ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
                "EMA_ALIGNMENT", "ATR_PCT", "WICK_REJECTION", "RSI"]
    first = invent_from_need_report(need, features)
    rejected_ids = {item["tool_id"] for item in first["proposals"]}
    second = invent_from_need_report(need, features, blocked_tool_ids=rejected_ids)
    assert second["proposal_count"] == 0
    assert second["skipped_needs"][0]["reason"] == "NO_COMPATIBLE_ALLOWLISTED_TEMPLATE"


def test_forecast_error_need_routes_to_reversal_hypothesis_templates():
    need = report(
        need_type="DIRECTIONAL_FORECAST_ERROR",
        required=["WICK_REJECTION", "MOMENTUM_Z", "RSI"],
        family="FUTURE_TURNING_POINT",
    )
    result = invent_from_need_report(need, ["WICK_REJECTION", "MOMENTUM_Z", "RSI"])
    assert result["proposal_count"] == 1
    assert result["proposals"][0]["tool_name"] == "FAILED_IMPULSE_REVERSAL"
