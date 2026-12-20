from app.research.risk_exit_engine import build_risk_exit_plan


def _candles(n=40):
    rows = []
    price = 1.1000
    for i in range(n):
        price += 0.00015 if i % 3 else -0.00004
        rows.append({"open": price - 0.0001, "high": price + 0.0010,
                     "low": price - 0.0010, "close": price})
    return rows


def test_risk_exit_plan_is_structural_and_research_only():
    rows = _candles()
    plan = build_risk_exit_plan(family="MULTI_DAY", direction="BUY",
                                entry_price=rows[-1]["close"], candles=rows)
    assert plan["engine_id"] == "RISK-EXIT-ENGINE-001"
    assert plan["status"] in {"RESEARCH_PLAN_AVAILABLE", "NO_VALID_RISK_GEOMETRY"}
    assert plan["position_sizing"].startswith("DISABLED")
    if plan["status"] == "RESEARCH_PLAN_AVAILABLE":
        assert plan["stop_loss"] < plan["entry_price"] < plan["take_profit"]
        assert plan["reward_risk"] >= 1.5
        assert plan["parameters"]["status"].startswith("UNVALIDATED")


def test_family_horizons_have_distinct_volatility_bounds_not_fixed_pip_stops():
    rows = _candles()
    scalp = build_risk_exit_plan(family="SCALP", direction="BUY",
                                 entry_price=rows[-1]["close"], candles=rows)
    multi = build_risk_exit_plan(family="MULTI_DAY", direction="BUY",
                                 entry_price=rows[-1]["close"], candles=rows)
    assert scalp["parameters"]["family_atr_cap"] == 2.2
    assert multi["parameters"]["family_atr_cap"] == 4.0


def test_invalid_or_short_history_fails_closed():
    plan = build_risk_exit_plan(family="SCALP", direction="SELL",
                                entry_price=1.1, candles=_candles(8))
    assert plan["status"] == "UNAVAILABLE"
    assert plan["stop_loss"] is None
    assert plan["take_profit"] is None


def test_unknown_direction_never_generates_exits():
    plan = build_risk_exit_plan(family="SWING", direction="WAIT",
                                entry_price=1.1, candles=_candles())
    assert plan["status"] == "UNAVAILABLE"


def test_invalid_reward_risk_parameters_fail_closed():
    rows = _candles()
    for kwargs in (
        {"min_reward_risk": 0},
        {"min_reward_risk": float("nan")},
        {"max_reward_risk": float("inf")},
        {"min_reward_risk": 2.0, "max_reward_risk": 1.0},
        {"structure_lookback": 0},
        {"structure_lookback": -1},
        {"structure_lookback": 2.5},
        {"structure_lookback": True},
    ):
        plan = build_risk_exit_plan(
            family="SCALP", direction="BUY",
            entry_price=rows[-1]["close"], candles=rows, **kwargs,
        )
        assert plan["status"] == "UNAVAILABLE"
        assert plan["stop_loss"] is None
        assert plan["take_profit"] is None


def test_non_list_and_malformed_ohlc_fail_closed():
    plan = build_risk_exit_plan(
        family="SCALP", direction="BUY", entry_price=1.1, candles=(),
    )
    assert plan["status"] == "UNAVAILABLE"
    rows = _candles()
    rows[-1]["high"] = float("nan")
    plan = build_risk_exit_plan(
        family="SCALP", direction="BUY", entry_price=1.1, candles=rows,
    )
    assert plan["status"] == "UNAVAILABLE"
    assert plan["stop_loss"] is None


def test_infinite_and_boolean_reward_risk_parameters_are_rejected():
    rows = _candles()
    for kwargs in (
        {"min_reward_risk": True},
        {"max_reward_risk": False},
        {"min_reward_risk": float("-inf")},
        {"max_reward_risk": float("nan")},
    ):
        plan = build_risk_exit_plan(
            family="SWING", direction="SELL",
            entry_price=rows[-1]["close"], candles=rows, **kwargs,
        )
        assert plan["status"] == "UNAVAILABLE"
