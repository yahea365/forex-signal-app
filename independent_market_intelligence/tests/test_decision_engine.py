import pytest
from app.research.decision_engine import arbitrate_all_families


def specialist_reports(price="BUY", quant="BUY"):
    return [
        {"specialist":"PRICE_STRUCTURE","status":"AVAILABLE","directional_view":price},
        {"specialist":"QUANTITATIVE_STATISTICS","status":"AVAILABLE","directional_view":quant},
        {"specialist":"ADAPTIVE_MARKET_BEHAVIOR","status":"AVAILABLE",
         "regime":"TRENDING","behavior":"DIRECTIONAL_IMPULSE",
         "adaptation":"TRACK_TREND_PERSISTENCE"},
        {"specialist":"MACROECONOMICS","status":"EVIDENCE_PENDING","directional_view":"UNKNOWN"},
        {"specialist":"NEWS_AND_EVENTS","status":"EVIDENCE_PENDING","directional_view":"UNKNOWN"},
        {"specialist":"LIQUIDITY_MICROSTRUCTURE","status":"EVIDENCE_PENDING","directional_view":"UNKNOWN"},
    ]


def assessments():
    return [
        {
            "symbol":"EURUSD","family":family,"direction":"BUY","evidence_score":80,
            "threshold":60,"disposition":"RESEARCH_CANDIDATE",
            **({"reversal_evidence":{
                "prior_impulse":-0.004,"recent_impulse":0.001,
                "momentum_shift":0.003,"wick_rejection_ratio":0.61,
                "turn_confirmed":True,
            }} if family == "FUTURE_TURNING_POINT" else {}),
        }
        for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")
    ]


def test_final_arbiter_keeps_four_families_independent_and_fails_closed_for_delivery():
    result=arbitrate_all_families(
        assessments(),
        {"EURUSD":{"session":"LONDON","regime":"TRENDING",
                   "behavior":"DIRECTIONAL_IMPULSE","market_stress":10}},
        {"EURUSD":specialist_reports()},
    )
    assert result["decision_count"]==4
    assert set(result["family_candidate_counts"])=={
        "SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}
    assert all(item["research_verdict"]=="RESEARCH_CANDIDATE"
               for item in result["decisions"])
    assert all(item["audit"]["live_delivery_authorized"] is False
               for item in result["decisions"])
    assert result["execution"]=="DISABLED"


def test_final_arbiter_does_not_double_count_correlated_ohlc_specialists():
    result=arbitrate_all_families(
        assessments(),
        {"EURUSD":{"session":"LONDON","regime":"TRENDING",
                   "behavior":"DIRECTIONAL_IMPULSE","market_stress":10}},
        {"EURUSD":specialist_reports(price="BUY",quant="SELL")},
    )
    assert all(item["research_verdict"]=="CONFLICT" for item in result["decisions"])
    assert all(item["direction"]=="WAIT" for item in result["decisions"])
    assert all(item["technical_consistency"]["conflict"] for item in result["decisions"])


def test_one_family_failure_does_not_veto_other_families():
    rows=assessments()
    rows[0]={**rows[0],"direction":"WAIT","disposition":"WATCHLIST","evidence_score":20}
    result=arbitrate_all_families(
        rows,
        {"EURUSD":{"session":"LONDON","regime":"TRENDING",
                   "behavior":"DIRECTIONAL_IMPULSE","market_stress":10}},
        {"EURUSD":specialist_reports()},
    )
    by_family={row["family"]:row for row in result["decisions"]}
    assert by_family["SCALP"]["research_verdict"]=="WAIT"
    assert by_family["SWING"]["research_verdict"]=="RESEARCH_CANDIDATE"
    assert by_family["MULTI_DAY"]["research_verdict"]=="RESEARCH_CANDIDATE"


def test_missing_external_evidence_is_disclosed_not_fabricated():
    result=arbitrate_all_families(
        assessments(),
        {"EURUSD":{"session":"ASIA","regime":"RANGING",
                   "behavior":"CHOPPY_ROTATION","market_stress":20}},
        {"EURUSD":specialist_reports()},
    )
    first=result["decisions"][0]
    assert first["external_evidence"]["NEWS_AND_EVENTS"]["status"]=="EVIDENCE_PENDING"
    assert first["external_evidence"]["NEWS_AND_EVENTS"]["counts_as_directional_confirmation"] is False
    assert first["audit"]["missing_external_data_policy"]=="DISCLOSE_AND_ABSTAIN; NO_FABRICATION"


def test_final_arbiter_rejects_non_finite_and_boolean_evidence_scores():
    from app.research.decision_engine import arbitrate_family
    context={"session":"LONDON","regime":"TRENDING","behavior":"DIRECTIONAL_IMPULSE"}
    reports=specialist_reports()
    base=assessments()[0]
    for value in (float("nan"),float("inf"),True):
        with pytest.raises(ValueError):
            arbitrate_family({**base,"evidence_score":value},context,reports)
    with pytest.raises(ValueError):
        arbitrate_family({**base,"threshold":False},context,reports)


def test_reversal_family_can_disagree_with_prevailing_trend_when_turn_evidence_is_present():
    from app.research.decision_engine import arbitrate_family
    assessment = {
        "family":"FUTURE_TURNING_POINT", "direction":"SELL",
        "evidence_score":82, "threshold":60, "disposition":"RESEARCH_CANDIDATE",
        "reversal_evidence":{
            "prior_impulse":0.004, "recent_impulse":-0.001,
            "momentum_shift":-0.003, "wick_rejection_ratio":0.61,
            "turn_confirmed":True,
        },
    }
    result = arbitrate_family(assessment, {"session":"LONDON","regime":"TRENDING"},
                              specialist_reports(price="BUY", quant="BUY"))
    assert result["research_verdict"] == "RESEARCH_CANDIDATE"
    assert result["direction"] == "SELL"
    assert result["technical_consistency"]["directional_match_required"] is False


def test_reversal_family_fails_closed_without_its_own_turn_evidence():
    from app.research.decision_engine import arbitrate_family
    assessment = {
        "family":"FUTURE_TURNING_POINT", "direction":"SELL",
        "evidence_score":90, "threshold":55, "disposition":"RESEARCH_CANDIDATE",
    }
    result = arbitrate_family(assessment, {"session":"LONDON","regime":"TRENDING"},
                              specialist_reports(price="BUY", quant="BUY"))
    assert result["research_verdict"] == "WATCHLIST"
    assert result["direction"] == "WAIT"


def test_reversal_family_still_rejects_conflicting_same_source_technical_reports():
    from app.research.decision_engine import arbitrate_family
    assessment = {
        "family":"FUTURE_TURNING_POINT", "direction":"SELL",
        "evidence_score":90, "threshold":55, "disposition":"RESEARCH_CANDIDATE",
        "reversal_evidence":{
            "prior_impulse":0.004, "recent_impulse":-0.001,
            "momentum_shift":-0.003, "wick_rejection_ratio":0.61,
            "turn_confirmed":True,
        },
    }
    result = arbitrate_family(assessment, {"session":"LONDON","regime":"TRENDING"},
                              specialist_reports(price="BUY", quant="SELL"))
    assert result["research_verdict"] == "CONFLICT"
    assert result["direction"] == "WAIT"
