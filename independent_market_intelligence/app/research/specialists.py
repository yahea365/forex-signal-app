"""Six transparent, deterministic research specialists.

The reviewers are separate evidence gates, not six external AI models.
A unanimous pass permits human review only; it never promotes or deploys.
"""
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ReviewFinding:
    specialist: str
    verdict: str
    findings: tuple[str, ...]


ROLES = (
    "Data Steward",
    "Quant Statistician",
    "Microstructure Researcher",
    "Signal Engineer",
    "Risk & Execution Reviewer",
    "Adversarial Auditor",
)


def _has_true(evidence: dict, key: str) -> bool:
    return evidence.get(key) is True


def _costs_verified(evidence: dict) -> bool:
    costs = evidence.get("cost_components_bps")
    keys = ("spread_bps", "commission_bps", "slippage_bps", "swap_bps")
    return (
        isinstance(costs, dict)
        and all(isinstance(costs.get(k), (int, float)) and not isinstance(costs.get(k), bool)
                and costs[k] >= 0 for k in keys)
        and _has_true(evidence, "cost_model_verified")
    )


def review_candidate(candidate: dict, evidence: dict | None = None):
    """Compatibility interface used by the shadow signal director."""
    evidence = evidence or {}
    findings = []
    data_ok = (
        candidate.get("data_status") == "VALID"
        and all(candidate.get(k) for k in ("source", "source_timestamp", "snapshot_id"))
        and _has_true(evidence, "provider_identity_verified")
        and _has_true(evidence, "data_license_approved")
        and _has_true(evidence, "snapshot_checksum_verified")
    )
    findings.append(ReviewFinding("Data Steward", "PASS" if data_ok else "BLOCK",
        () if data_ok else ("Verified provider, approved license, valid provenance and checksum are required.",)))

    stat_ok = (
        _has_true(evidence, "statistical_validity")
        and _has_true(evidence, "multiple_testing_controlled")
        and _has_true(evidence, "confidence_interval_reported")
    )
    findings.append(ReviewFinding("Quant Statistician", "PASS" if stat_ok else "BLOCK",
        () if stat_ok else ("Statistical inference, multiplicity control and uncertainty reporting are required.",)))

    micro_ok = _has_true(evidence, "microstructure_review") and _costs_verified(evidence)
    findings.append(ReviewFinding("Microstructure Researcher", "PASS" if micro_ok else "BLOCK",
        () if micro_ok else ("Verified spread, commission, slippage, swap and execution effects are required.",)))

    signal_ok = bool(candidate.get("rationale")) and candidate.get("family") in {
        "SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"
    } and _has_true(evidence, "causal_feature_check_passed")
    findings.append(ReviewFinding("Signal Engineer", "PASS" if signal_ok else "BLOCK",
        () if signal_ok else ("A valid family contract, rationale and causal feature audit are required.",)))

    risk_ok = (
        _has_true(evidence, "net_economic_validity")
        and _has_true(evidence, "risk_review")
        and isinstance(evidence.get("net_oos_return"), (int, float))
        and evidence["net_oos_return"] > 0
    )
    findings.append(ReviewFinding("Risk & Execution Reviewer", "PASS" if risk_ok else "BLOCK",
        () if risk_ok else ("Positive independently measured net-of-cost evidence and risk review are required.",)))

    adversarial_ok = (
        _has_true(evidence, "adversarial_review")
        and _has_true(evidence, "future_leakage_test_passed")
        and _has_true(evidence, "untouched_holdout_used")
    )
    findings.append(ReviewFinding("Adversarial Auditor", "PASS" if adversarial_ok else "BLOCK",
        () if adversarial_ok else ("Independent adversarial review, leakage test and untouched holdout are required.",)))
    return findings


def review_research_case(case: dict[str, Any]) -> dict[str, Any]:
    """Evaluate the six specialist gates and produce a fail-closed council report."""
    if not isinstance(case, dict):
        raise ValueError("research case must be an object")
    candidate = {
        "family": case.get("family"),
        "data_status": "VALID" if _has_true(case, "snapshot_checksum_verified") else "UNVERIFIED",
        "source": case.get("source"),
        "source_timestamp": case.get("source_timestamp"),
        "snapshot_id": case.get("snapshot_id"),
        "rationale": case.get("hypothesis"),
    }
    evidence = dict(case)
    evidence["statistical_validity"] = (
        _has_true(case, "statistical_test_passed")
        and isinstance(case.get("oos_trades"), int) and case["oos_trades"] >= 30
    )
    evidence["microstructure_review"] = _has_true(case, "execution_assumptions_documented")
    evidence["net_economic_validity"] = (
        _has_true(case, "cost_model_verified")
        and isinstance(case.get("net_oos_return"), (int, float))
        and case["net_oos_return"] > 0
    )
    evidence["risk_review"] = _has_true(case, "risk_review_passed")
    evidence["adversarial_review"] = _has_true(case, "adversarial_review_passed")
    findings = review_candidate(candidate, evidence)
    blocked = [item.specialist for item in findings if item.verdict != "PASS"]
    return {
        "council": "IMI_SIX_SPECIALIST_COUNCIL",
        "reviewer_count": len(findings),
        "reviewers": [asdict(item) for item in findings],
        "blocked_specialists": blocked,
        "disposition": "BLOCKED" if blocked else "ELIGIBLE_FOR_INDEPENDENT_HUMAN_REVIEW",
        "promotion": "DISABLED",
        "trading": "DISABLED",
        "notice": "Rule-based specialist checks, not six external AI models or a proof of profitability.",
    }
