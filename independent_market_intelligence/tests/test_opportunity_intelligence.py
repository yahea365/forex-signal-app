from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.research.opportunity_intelligence import (
    arbitrate_opportunities,
    discover_opportunities,
    evaluate_oos_trades,
    invent_hypotheses,
)


def _snapshot():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for i in range(180):
        close = 1.1 + i * 0.00002 + (0.00003 if i % 7 < 4 else -0.00002)
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close - 0.00001,
            "high": close + 0.00003,
            "low": close - 0.00003,
            "close": close,
        })
    return SimpleNamespace(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="licensed-provider", source_timestamp=candles[-1]["timestamp"],
        snapshot_id="snapshot-1", validate=lambda: None,
    )


def _trades(n=40):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = []
    for i in range(n):
        entry = start + timedelta(days=i)
        gross = 4.0 if i % 4 else -2.0
        result.append({
            "entry_timestamp": entry.isoformat(),
            "exit_timestamp": (entry + timedelta(minutes=5)).isoformat(),
            "date_cluster": entry.date().isoformat(),
            "fold": i // 10 + 1,
            "gross_return_bps": gross,
            "spread_bps": 0.5,
            "commission_bps": 0.25,
            "slippage_bps": 0.25,
            "swap_bps": 0.0,
        })
    return result


def test_discovery_returns_four_diagnostic_lanes_not_signals():
    result = discover_opportunities(_snapshot())
    assert len(result["opportunities"]) == 4
    assert {item["family"] for item in result["opportunities"]} == {
        "SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"
    }
    assert all(item["status"] == "DISCOVERED_RESEARCH_CANDIDATE" for item in result["opportunities"])
    assert all(item["score_semantics"] == "HEURISTIC_PRIORITY_NOT_PROBABILITY" for item in result["opportunities"])
    assert result["production_execution"] == "DISABLED"


def test_inventor_is_bounded_deterministic_and_non_executable():
    first = invent_hypotheses(_snapshot(), family="SCALP", limit=4)
    second = invent_hypotheses(_snapshot(), family="SCALP", limit=4)
    assert first == second
    assert len(first) == 4
    assert len({item["invention_id"] for item in first}) == 4
    assert all(item["execution_status"] == "SPECIFICATION_ONLY_NOT_EXECUTABLE" for item in first)
    assert all(item["promotion_status"] == "FORBIDDEN_PENDING_INDEPENDENT_VALIDATION" for item in first)


def test_oos_evaluator_reconciles_costs_and_estimates_only_with_minimum_evidence():
    result = evaluate_oos_trades(_trades())
    assert result["trade_count"] == 40
    assert result["independent_date_clusters"] == 40
    assert result["all_in_costs_reconciled"] is True
    assert result["estimated_probability_positive_net_expectancy"] is not None
    assert result["calibration"] == "NOT_CALIBRATED"
    assert result["promotion"] == "FORBIDDEN"


def test_oos_evaluator_does_not_emit_probability_for_small_sample():
    result = evaluate_oos_trades(_trades(12))
    assert result["estimated_probability_positive_net_expectancy"] is None
    assert result["evidence_status"] == "INSUFFICIENT_FOR_PROBABILITY_ESTIMATE"


def test_oos_evaluator_rejects_cost_or_timestamp_tampering():
    bad = _trades()
    bad[0]["net_return_bps"] = 999
    with pytest.raises(ValueError, match="does not reconcile"):
        evaluate_oos_trades(bad)
    bad = _trades()
    bad[1]["entry_timestamp"] = "2026-01-01T00:00:00"
    with pytest.raises(ValueError, match="timezone"):
        evaluate_oos_trades(bad)


def test_chief_arbitration_preserves_all_candidates_and_builds_pareto_frontier():
    result = arbitrate_opportunities([
        {"candidate_id": "a", "metrics": {"mean_net_expectancy_bps": 3, "win_rate": .65,
          "positive_fold_fraction": .8, "max_drawdown_bps": 10, "trade_count": 40}},
        {"candidate_id": "b", "metrics": {"mean_net_expectancy_bps": 1, "win_rate": .55,
          "positive_fold_fraction": .6, "max_drawdown_bps": 20, "trade_count": 20}},
        {"candidate_id": "c", "metrics": {"mean_net_expectancy_bps": 4, "win_rate": .6,
          "positive_fold_fraction": .9, "max_drawdown_bps": 30, "trade_count": 50}},
    ])
    assert result["candidate_count"] == 3
    assert len(result["candidates"]) == 3
    assert result["candidates"][0]["pareto_optimal"] is True
    assert result["quota_policy"] == "NO_FORCED_SIGNAL_COUNT"


def test_arbitration_rejects_duplicate_candidate_ids():
    with pytest.raises(ValueError, match="unique"):
        arbitrate_opportunities([
            {"candidate_id": "same", "metrics": {}},
            {"candidate_id": "same", "metrics": {}},
        ])
