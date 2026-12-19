import pytest

from app.research.behavioral_invention import market_behavior_features, propose_adaptive_hypotheses


def candles(mode="trend", n=80):
    result=[]
    price=1.1
    for i in range(n):
        if mode=="trend":
            o=price
            c=price+0.0007
            h=c+0.0002
            l=o-0.0002
        elif mode=="compression":
            o=price
            c=price+(0.00003 if i%2 else -0.00003)
            h=max(o,c)+0.00004
            l=min(o,c)-0.00004
        else:
            o=price
            c=price-0.00005
            h=o+0.0007
            l=c-0.0001
        result.append({"open":o,"high":h,"low":l,"close":c})
        price=c
    return result


def test_behavior_features_are_explainable_and_not_emotion_claims():
    report=market_behavior_features(candles())
    assert report["behavior"] in {"RANGE_COMPRESSION","DIRECTIONAL_IMPULSE","WICK_REJECTION",
                                  "EXPANSION_WITH_REJECTION","CHOPPY_ROTATION","MIXED_TRANSITION"}
    assert "interpretation_limit" in report
    assert "trader emotion" in report["interpretation_limit"]


def test_invention_generates_falsifiable_shadow_hypotheses():
    behavior=market_behavior_features(candles("compression"))
    result=propose_adaptive_hypotheses("EURUSD",behavior,"LONDON","LOW_VOLATILITY")
    assert result["proposal_count"] > 0
    assert all(p["maturity"]=="HYPOTHESIS_ONLY" for p in result["proposals"])
    assert all(p["operational_eligibility"]=="NOT_ELIGIBLE" for p in result["proposals"])
    assert all(p["model_change_authorized"] is False for p in result["proposals"])
    assert all(len(p["counter_hypotheses"]) >= 2 for p in result["proposals"])


def test_behavior_invention_rejects_unknown_pair_and_label():
    with pytest.raises(ValueError):
        propose_adaptive_hypotheses("AUDUSD",{"behavior":"RANGE_COMPRESSION"},"LONDON","RANGE")
    with pytest.raises(ValueError):
        propose_adaptive_hypotheses("EURUSD",{"behavior":"HAPPY_MARKET"},"LONDON","RANGE")


def test_only_selected_horizons_generate_proposals():
    behavior=market_behavior_features(candles("compression"))
    result=propose_adaptive_hypotheses("GBPUSD",behavior,"ASIA","RANGING",("SCALP",))
    assert all(p["family"]=="SCALP" for p in result["proposals"])
