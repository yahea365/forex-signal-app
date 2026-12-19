from datetime import datetime, timedelta, timezone

import pytest

from app.research.tool_evidence_evaluator import evaluate_tool_evidence


def sample_payload(count=120):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(count):
        issued = start + timedelta(minutes=2 * i)
        resolved = issued + timedelta(minutes=1)
        outcome = i % 2
        rows.append({
            "event_id": f"event-{i}",
            "is_oos": True,
            "issued_at": issued.isoformat(),
            "resolved_at": resolved.isoformat(),
            "fold_id": f"fold-{i // 40 + 1}",
            "outcome": outcome,
            "candidate_probability": 0.9 if outcome else 0.1,
            "baseline_probability": 0.5,
            "candidate_active": True,
            "baseline_active": True,
            "candidate_gross_return_bps": 5.0,
            "baseline_gross_return_bps": 2.0,
            "spread_bps": 0.2,
            "commission_bps": 0.1,
            "slippage_bps": 0.1,
            "swap_bps": 0.1,
        })
    return {
        "candidate_id": "candidate-A",
        "incumbent_id": "incumbent-A",
        "preregistration_id": "PR-2026-001",
        "data_snapshot_id": "SNAP-2026-001",
        "observations": rows,
    }


def test_computes_oos_metrics_and_returns_single_tqi():
    result = evaluate_tool_evidence(sample_payload())
    assert result["evidence_source"] == "COMPUTED_FROM_FROZEN_CHRONOLOGICAL_OOS_OBSERVATIONS"
    assert result["metrics"]["oos_sample_size"] == 120
    assert result["metrics"]["candidate_net_expectancy_bps"] == pytest.approx(4.5)
    assert result["metrics"]["baseline_net_expectancy_bps"] == pytest.approx(1.5)
    assert result["metrics"]["candidate_coverage_pct"] == 100
    assert result["hard_gates"]["trading_costs_included"] is True
    assert result["hard_gates"]["leakage_and_overlap_checked"] is True
    assert result["policy"]["automatic_tool_switch"] == "DISABLED"


def test_rejects_overlapping_or_out_of_order_oos_intervals():
    payload = sample_payload()
    payload["observations"][1]["issued_at"] = payload["observations"][0]["resolved_at"]
    with pytest.raises(ValueError, match="non-overlapping"):
        evaluate_tool_evidence(payload)


def test_rejects_repeated_event_ids():
    payload = sample_payload()
    payload["observations"][1]["event_id"] = payload["observations"][0]["event_id"]
    with pytest.raises(ValueError, match="unique"):
        evaluate_tool_evidence(payload)


def test_rejects_missing_cost_component():
    payload = sample_payload()
    del payload["observations"][0]["swap_bps"]
    with pytest.raises(ValueError, match="swap_bps"):
        evaluate_tool_evidence(payload)


def test_requires_both_tools_to_trade_in_each_chronological_fold():
    payload = sample_payload()
    for row in payload["observations"][:40]:
        row["candidate_active"] = False
    with pytest.raises(ValueError, match="each fold"):
        evaluate_tool_evidence(payload)


def test_rejects_insufficient_oos_rows():
    with pytest.raises(ValueError, match="between 100"):
        evaluate_tool_evidence(sample_payload(99))
