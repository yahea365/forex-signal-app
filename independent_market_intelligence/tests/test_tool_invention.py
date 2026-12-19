import pytest
from app.research.tool_invention import invent_tool_candidates,evaluate_tool_spec

def test_composer_creates_bounded_hypotheses_for_family_and_session():
    features=["MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS",
              "EMA_ALIGNMENT","ATR_PCT","WICK_REJECTION","RSI","DXY_RETURN_Z"]
    london=invent_tool_candidates("SCALP","LONDON","TRENDING",features)
    asia=invent_tool_candidates("SCALP","ASIA","TRENDING",features)
    assert london and len(london)<=8
    assert london[0]["tool_id"]!=asia[0]["tool_id"]
    assert all(x["status"]=="HYPOTHESIS_ONLY" and x["operational_eligibility"]=="NOT_ELIGIBLE" for x in london)

def test_composer_requires_known_features_and_valid_context():
    with pytest.raises(ValueError): invent_tool_candidates("UNKNOWN","LONDON","TRENDING",[])
    with pytest.raises(ValueError): invent_tool_candidates("SCALP","UNKNOWN","TRENDING",[])
    with pytest.raises(ValueError): invent_tool_candidates("SCALP","LONDON","TRENDING",["MAGIC_FEATURE"])

def test_tool_dsl_evaluator_returns_research_candidate_not_signal():
    spec=invent_tool_candidates("SCALP","LONDON","TRENDING",
        ["MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS"])[0]
    result=evaluate_tool_spec(spec,{"MOMENTUM_Z":1.1,
        "SESSION_VOLATILITY_PERCENTILE":0.5,"SPREAD_BPS":1.0})
    assert result["direction"]=="BUY"
    assert result["operational_signal"] is False
    assert result["execution"]=="DISABLED"

def test_missing_or_nonfinite_features_fail_closed_to_wait():
    spec=invent_tool_candidates("SCALP","LONDON","TRENDING",
        ["MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS"])[0]
    result=evaluate_tool_spec(spec,{"MOMENTUM_Z":float("nan"),
        "SESSION_VOLATILITY_PERCENTILE":0.5,"SPREAD_BPS":1.0})
    assert result["direction"]=="WAIT"
    assert result["status"]=="FEATURE_UNAVAILABLE"

def test_conflicting_directional_rules_do_not_emit_direction():
    spec=invent_tool_candidates("SCALP","LONDON","TRENDING",
        ["MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS"])[0]
    spec["sell_rules"]=spec["buy_rules"]
    result=evaluate_tool_spec(spec,{"MOMENTUM_Z":1.1,
        "SESSION_VOLATILITY_PERCENTILE":0.5,"SPREAD_BPS":1.0})
    assert result["direction"]=="WAIT"
