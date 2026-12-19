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


def test_failed_impulse_reversal_uses_opposite_signed_wicks_for_buy_and_sell():
    specs=invent_tool_candidates("FUTURE_TURNING_POINT","LONDON","REVERSAL",
        ["WICK_REJECTION","MOMENTUM_Z","RSI"])
    spec=next(x for x in specs if x["tool_name"]=="FAILED_IMPULSE_REVERSAL")
    buy=evaluate_tool_spec(spec,{"WICK_REJECTION":0.8,"MOMENTUM_Z":-0.5,"RSI":25})
    sell=evaluate_tool_spec(spec,{"WICK_REJECTION":-0.8,"MOMENTUM_Z":0.5,"RSI":75})
    assert buy["direction"]=="BUY"
    assert sell["direction"]=="SELL"


def test_composer_expands_scientific_hypothesis_families_with_existing_features():
    features = ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
                "EMA_ALIGNMENT", "ATR_PCT", "WICK_REJECTION", "RSI",
                "DXY_RETURN_Z", "RANGE_COMPRESSION"]
    specs = invent_tool_candidates("SCALP", "LONDON", "TRENDING", features)
    names = {item["tool_name"] for item in specs}
    assert {"COMPRESSION_RELEASE_CONFIRMATION", "VOLATILITY_EXPANSION_MOMENTUM",
            "RANGE_EXTREME_REJECTION"} <= names
    assert len({item["tool_id"] for item in specs}) == len(specs)
    assert all(item["status"] == "HYPOTHESIS_ONLY" for item in specs)


def test_new_compression_and_rejection_hypotheses_are_directionally_symmetric():
    features = ["RANGE_COMPRESSION", "MOMENTUM_Z", "ATR_PCT", "SPREAD_BPS",
                "RSI", "WICK_REJECTION", "SESSION_VOLATILITY_PERCENTILE"]
    specs = invent_tool_candidates("SCALP", "LONDON", "TRENDING", features)
    compression = next(x for x in specs if x["tool_name"] == "COMPRESSION_RELEASE_CONFIRMATION")
    rejection = next(x for x in specs if x["tool_name"] == "RANGE_EXTREME_REJECTION")
    buy = evaluate_tool_spec(compression, {
        "RANGE_COMPRESSION": 0.2, "MOMENTUM_Z": 0.8, "ATR_PCT": 0.005, "SPREAD_BPS": 1.0,
    })
    sell = evaluate_tool_spec(compression, {
        "RANGE_COMPRESSION": 0.2, "MOMENTUM_Z": -0.8, "ATR_PCT": 0.005, "SPREAD_BPS": 1.0,
    })
    assert buy["direction"] == "BUY"
    assert sell["direction"] == "SELL"
    assert evaluate_tool_spec(rejection, {
        "RSI": 25, "WICK_REJECTION": 0.8, "RANGE_COMPRESSION": 0.3, "SPREAD_BPS": 1.0,
    })["direction"] == "BUY"
    assert evaluate_tool_spec(rejection, {
        "RSI": 75, "WICK_REJECTION": -0.8, "RANGE_COMPRESSION": 0.3, "SPREAD_BPS": 1.0,
    })["direction"] == "SELL"
