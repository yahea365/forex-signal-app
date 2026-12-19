"""Bounded declarative invention of new analytical tool hypotheses.

The composer creates versioned, allow-listed rule graphs; it never emits arbitrary
Python, executes orders, or promotes a hypothesis into an operational strategy.
"""
from __future__ import annotations
from hashlib import sha256
import json
from math import isfinite

DSL_VERSION="imi-tool-dsl-v1"
FAMILIES={"SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}
SESSIONS={"ASIA","LONDON","NEW_YORK","LONDON_NEW_YORK_OVERLAP","ROLLOVER_OR_QUIET"}
FEATURES={"EMA_ALIGNMENT","MOMENTUM_Z","ATR_PCT","RSI","RANGE_COMPRESSION",
          "WICK_REJECTION","SESSION_VOLATILITY_PERCENTILE","DXY_RETURN_Z","SPREAD_BPS"}
OPS={"gt","gte","lt","lte"}

def _condition(feature,op,value):
    return {"feature":feature,"operator":op,"threshold":float(value)}

def invent_tool_candidates(family:str,session:str,regime:str,
        available_features:list[str],max_candidates:int=8)->list[dict]:
    family=str(family).upper(); session=str(session).upper()
    regime=str(regime).upper()
    if family not in FAMILIES: raise ValueError("unknown research family")
    if session not in SESSIONS: raise ValueError("unknown market session")
    if not isinstance(available_features,list): raise ValueError("available_features must be a list")
    available={str(x).upper() for x in available_features}
    unknown=available-FEATURES
    if unknown: raise ValueError("unsupported features: "+", ".join(sorted(unknown)))
    if isinstance(max_candidates,bool) or not isinstance(max_candidates,int) or not 1<=max_candidates<=16:
        raise ValueError("max_candidates must be between 1 and 16")
    session_momentum={"ASIA":1.0,"LONDON":0.7,"NEW_YORK":0.75,
                      "LONDON_NEW_YORK_OVERLAP":0.6,"ROLLOVER_OR_QUIET":1.2}[session]
    templates=[]
    def add(name,required,buy,sell,why):
        if set(required).issubset(available):
            templates.append({"name":name,"required_features":sorted(required),
                "buy_rules":buy,"sell_rules":sell,"research_rationale":why})
    if family in {"SCALP","SWING"}:
        add("SESSION_NORMALIZED_MOMENTUM",
            {"MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS"},
            [_condition("MOMENTUM_Z","gte",session_momentum),
             _condition("SESSION_VOLATILITY_PERCENTILE","gte",0.15),
             _condition("SESSION_VOLATILITY_PERCENTILE","lte",0.95),
             _condition("SPREAD_BPS","lte",2.5)],
            [_condition("MOMENTUM_Z","lte",-session_momentum),
             _condition("SESSION_VOLATILITY_PERCENTILE","gte",0.15),
             _condition("SESSION_VOLATILITY_PERCENTILE","lte",0.95),
             _condition("SPREAD_BPS","lte",2.5)],
            "Tests momentum against the session's own normalized distribution and explicit spread ceiling.")
    if family in {"SWING","MULTI_DAY","SCALP"}:
        add("TREND_PULLBACK_CONFIRMATION",
            {"EMA_ALIGNMENT","MOMENTUM_Z","ATR_PCT"},
            [_condition("EMA_ALIGNMENT","gte",0.2),_condition("MOMENTUM_Z","gte",0.35),
             _condition("ATR_PCT","gte",0.0001),_condition("ATR_PCT","lte",0.03)],
            [_condition("EMA_ALIGNMENT","lte",-0.2),_condition("MOMENTUM_Z","lte",-0.35),
             _condition("ATR_PCT","gte",0.0001),_condition("ATR_PCT","lte",0.03)],
            "Tests whether directional structure plus renewed normalized momentum improves continuation timing.")
    if family in {"SCALP","FUTURE_TURNING_POINT","SWING"}:
        add("FAILED_IMPULSE_REVERSAL",
            {"WICK_REJECTION","MOMENTUM_Z","RSI"},
            [_condition("WICK_REJECTION","gte",0.65),_condition("MOMENTUM_Z","lte",-0.25),
             _condition("RSI","lte",35)],
            [_condition("WICK_REJECTION","lte",-0.65),_condition("MOMENTUM_Z","gte",0.25),
             _condition("RSI","gte",65)],
            "Tests rejection plus momentum deceleration as a turning-point hypothesis; OHLC proxies require validation.")
    if family in {"SWING","MULTI_DAY"}:
        add("CROSS_ASSET_USD_CONTEXT",
            {"DXY_RETURN_Z","EMA_ALIGNMENT","MOMENTUM_Z"},
            [_condition("EMA_ALIGNMENT","gte",0.2),_condition("MOMENTUM_Z","gte",0.3),
             _condition("DXY_RETURN_Z","lte",0.0)],
            [_condition("EMA_ALIGNMENT","lte",-0.2),_condition("MOMENTUM_Z","lte",-0.3),
             _condition("DXY_RETURN_Z","gte",0.0)],
            "Tests DXY as a supporting context variable, not a hard veto or standalone directional signal.")
    if family in {"SCALP","SWING"}:
        add("COMPRESSION_RELEASE_CONFIRMATION",
            {"RANGE_COMPRESSION","MOMENTUM_Z","ATR_PCT","SPREAD_BPS"},
            [_condition("RANGE_COMPRESSION","lte",0.35),
             _condition("MOMENTUM_Z","gte",0.5),
             _condition("ATR_PCT","gte",0.0001),
             _condition("ATR_PCT","lte",0.03),
             _condition("SPREAD_BPS","lte",2.5)],
            [_condition("RANGE_COMPRESSION","lte",0.35),
             _condition("MOMENTUM_Z","lte",-0.5),
             _condition("ATR_PCT","gte",0.0001),
             _condition("ATR_PCT","lte",0.03),
             _condition("SPREAD_BPS","lte",2.5)],
            "Tests whether normalized momentum after measured range compression adds information about directional release; the thresholds are hypotheses, not validated cutoffs.")
        add("VOLATILITY_EXPANSION_MOMENTUM",
            {"ATR_PCT","SESSION_VOLATILITY_PERCENTILE","MOMENTUM_Z","SPREAD_BPS"},
            [_condition("SESSION_VOLATILITY_PERCENTILE","gte",0.60),
             _condition("SESSION_VOLATILITY_PERCENTILE","lte",0.98),
             _condition("ATR_PCT","gte",0.0001),
             _condition("ATR_PCT","lte",0.03),
             _condition("MOMENTUM_Z","gte",0.8),
             _condition("SPREAD_BPS","lte",2.5)],
            [_condition("SESSION_VOLATILITY_PERCENTILE","gte",0.60),
             _condition("SESSION_VOLATILITY_PERCENTILE","lte",0.98),
             _condition("ATR_PCT","gte",0.0001),
             _condition("ATR_PCT","lte",0.03),
             _condition("MOMENTUM_Z","lte",-0.8),
             _condition("SPREAD_BPS","lte",2.5)],
            "Tests whether session-relative volatility expansion and stronger momentum distinguish continuation from noisy high-volatility conditions.")
    if family in {"SCALP","SWING","FUTURE_TURNING_POINT"}:
        add("RANGE_EXTREME_REJECTION",
            {"RSI","WICK_REJECTION","RANGE_COMPRESSION","SPREAD_BPS"},
            [_condition("RSI","lte",30),
             _condition("WICK_REJECTION","gte",0.65),
             _condition("RANGE_COMPRESSION","lte",0.55),
             _condition("SPREAD_BPS","lte",2.5)],
            [_condition("RSI","gte",70),
             _condition("WICK_REJECTION","lte",-0.65),
             _condition("RANGE_COMPRESSION","lte",0.55),
             _condition("SPREAD_BPS","lte",2.5)],
            "Tests a bounded extreme-plus-rejection setup using signed OHLC wick proxies; it does not prove a liquidity sweep or market-maker intent.")

    if not templates:
        return []
    output=[]
    for template in templates[:max_candidates]:
        payload={"dsl_version":DSL_VERSION,"family":family,"session":session,
            "market_regime":regime,"tool_name":template["name"],
            "required_features":template["required_features"],
            "buy_rules":template["buy_rules"],"sell_rules":template["sell_rules"]}
        canonical=json.dumps(payload,sort_keys=True,separators=(",",":"))
        tool_id="IMI-"+sha256(canonical.encode()).hexdigest()[:16].upper()
        output.append({**payload,"tool_id":tool_id,
            "research_rationale":template["research_rationale"],
            "status":"HYPOTHESIS_ONLY","operational_eligibility":"NOT_ELIGIBLE",
            "execution":"DISABLED",
            "required_gates":["mathematical_validity","statistical_validity",
                "data_sufficiency","temporal_oos","net_economic_after_costs"],
            "validation_plan":["freeze this exact DSL and parameter set before testing",
                "compare with incumbent on matched chronological OOS cases",
                "stratify by session, regime, pair and timeframe",
                "include spread, commission, slippage and swap",
                "apply multiple-testing correction and independent review"]})
    return output

def evaluate_tool_spec(spec:dict,features:dict)->dict:
    """Evaluate one declarative research hypothesis against a single feature snapshot."""
    if not isinstance(spec,dict) or spec.get("dsl_version")!=DSL_VERSION:
        raise ValueError("unsupported or missing tool DSL version")
    if not isinstance(features,dict): raise ValueError("features must be an object")
    required=spec.get("required_features")
    if not isinstance(required,list) or not required: raise ValueError("tool spec requires feature names")
    normalized={}
    for name in required:
        if name not in FEATURES: raise ValueError("tool spec contains an unsupported feature")
        value=features.get(name)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(float(value)):
            return {"tool_id":spec.get("tool_id"),"direction":"WAIT",
                "status":"FEATURE_UNAVAILABLE","missing_or_invalid_feature":name,
                "operational_signal":False}
        normalized[name]=float(value)
    def matches(rules):
        if not isinstance(rules,list) or not rules: raise ValueError("each direction requires non-empty rules")
        for rule in rules:
            if not isinstance(rule,dict) or rule.get("feature") not in normalized or rule.get("operator") not in OPS:
                raise ValueError("invalid rule in tool spec")
            threshold=rule.get("threshold")
            if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not isfinite(float(threshold)):
                raise ValueError("rule threshold must be finite")
            value=normalized[rule["feature"]]; threshold=float(threshold); op=rule["operator"]
            ok={"gt":value>threshold,"gte":value>=threshold,
                "lt":value<threshold,"lte":value<=threshold}[op]
            if not ok: return False
        return True
    buy=matches(spec.get("buy_rules")); sell=matches(spec.get("sell_rules"))
    direction="BUY" if buy and not sell else "SELL" if sell and not buy else "WAIT"
    status="RESEARCH_CONDITION_MATCHED" if direction!="WAIT" else "NO_UNAMBIGUOUS_MATCH"
    return {"tool_id":spec.get("tool_id"),"direction":direction,"status":status,
        "operational_signal":False,"execution":"DISABLED",
        "note":"A matched rule is a research candidate only; it is not a forecast or trade instruction."}
