import pytest
from app.research.specialists import review_research_case, ROLES
from app.research.compute_fabric import resolve_worker_count, MAX_BATCH_SIZE, run_cpu_batch


def complete_case():
    return {
        "family": "SWING", "source": "licensed-independent-feed",
        "source_timestamp": "2026-12-19T10:00:00Z", "snapshot_id": "snap-001",
        "hypothesis": "Pre-registered momentum hypothesis",
        "provider_identity_verified": True, "data_license_approved": True,
        "snapshot_checksum_verified": True, "statistical_test_passed": True,
        "multiple_testing_controlled": True, "confidence_interval_reported": True,
        "cost_components_bps": {"spread_bps": 0.8, "commission_bps": 0.2,
            "slippage_bps": 0.3, "swap_bps": 0.1},
        "cost_model_verified": True, "execution_assumptions_documented": True,
        "causal_feature_check_passed": True, "net_oos_return": 0.02,
        "risk_review_passed": True, "adversarial_review_passed": True,
        "future_leakage_test_passed": True, "untouched_holdout_used": True,
        "oos_trades": 80,
    }


def test_six_specialists_are_separate_and_fail_closed():
    result = review_research_case(complete_case())
    assert result["reviewer_count"] == 6
    assert tuple(x["specialist"] for x in result["reviewers"]) == ROLES
    assert result["disposition"] == "ELIGIBLE_FOR_INDEPENDENT_HUMAN_REVIEW"
    assert result["promotion"] == "DISABLED"


def test_unlicensed_data_blocks_data_steward():
    case = complete_case()
    case["data_license_approved"] = False
    result = review_research_case(case)
    assert result["disposition"] == "BLOCKED"
    assert result["reviewers"][0]["verdict"] == "BLOCK"


def test_missing_multiple_testing_control_blocks_statistician():
    case = complete_case()
    case["multiple_testing_controlled"] = False
    result = review_research_case(case)
    assert result["reviewers"][1]["verdict"] == "BLOCK"


def test_incomplete_costs_block_microstructure_reviewer():
    case = complete_case()
    del case["cost_components_bps"]["swap_bps"]
    result = review_research_case(case)
    assert result["reviewers"][2]["verdict"] == "BLOCK"


def test_missing_causal_check_blocks_signal_engineer():
    case = complete_case()
    case["causal_feature_check_passed"] = False
    result = review_research_case(case)
    assert result["reviewers"][3]["verdict"] == "BLOCK"


def test_missing_net_economic_evidence_blocks_risk_reviewer():
    case = complete_case()
    case["net_oos_return"] = -0.01
    result = review_research_case(case)
    assert result["reviewers"][4]["verdict"] == "BLOCK"


def test_missing_holdout_blocks_adversarial_auditor():
    case = complete_case()
    case["untouched_holdout_used"] = False
    result = review_research_case(case)
    assert result["reviewers"][5]["verdict"] == "BLOCK"


def test_compute_worker_count_is_bounded():
    assert resolve_worker_count(1000, 64) == 16
    assert resolve_worker_count(8, 2) == 2
    assert resolve_worker_count(4, 1) == 1
    with pytest.raises(ValueError):
        resolve_worker_count(0, 8)


def _double(value):
    return value * 2


def test_local_compute_batch_preserves_order():
    assert run_cpu_batch(_double, [1, 2, 3], workers=1) == [2, 4, 6]


def test_compute_batch_rejects_unbounded_work():
    with pytest.raises(ValueError):
        run_cpu_batch(_double, range(MAX_BATCH_SIZE + 1), workers=1)
