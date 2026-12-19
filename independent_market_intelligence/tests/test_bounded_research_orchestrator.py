import pytest

from app.research.bounded_research_orchestrator import run_bounded_research_cycle


def obs(accepted=True, outcome="WIN", net=2.0):
    return {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
            "market_regime_at_issue": "TRENDING", "timeframe": "M5",
            "accepted": accepted, "outcome": outcome, "net_return_bps": net}


def test_cycle_is_finite_deterministic_and_shadow_only():
    rows = [obs() for _ in range(100)]
    rows += [obs(False, "REJECTED_TP", 0) for _ in range(6)]
    features = ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
                "EMA_ALIGNMENT", "ATR_PCT", "RANGE_COMPRESSION"]
    first = run_bounded_research_cycle(rows, [], features)
    second = run_bounded_research_cycle(rows, [], features)
    assert first["cycle_id"] == second["cycle_id"]
    assert first["invention"]["proposal_count"] <= 40
    assert first["evaluation"] == "NOT_RUN"
    assert first["trade_execution"] == "DISABLED"


def test_cycle_enforces_small_budgets():
    with pytest.raises(ValueError):
        run_bounded_research_cycle([], [], [], max_needs=21)
    with pytest.raises(ValueError):
        run_bounded_research_cycle([], [], [], max_candidates_per_need=3)


def test_cycle_never_invents_from_insufficient_sample():
    result = run_bounded_research_cycle([obs()], [], ["MOMENTUM_Z"])
    assert result["need_report"]["needs"][0]["need_type"] == "EVIDENCE_GAP"
    assert result["invention"]["proposal_count"] == 0
