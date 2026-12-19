from datetime import datetime, timezone
from types import SimpleNamespace

from app.research.market_specialists import build_six_specialist_reports


def context(symbol="EURUSD"):
    return SimpleNamespace(
        symbol=symbol, trend_strength=0.6, directional_efficiency=0.7,
        atr_fraction=0.001, market_stress=15, behavior="DIRECTIONAL_IMPULSE",
        regime="TRENDING",
    )


def features():
    closes=[1.0+i*0.001 for i in range(25)]
    return {
        "closes":closes,
        "highs":[value*1.001 for value in closes],
        "lows":[value*0.999 for value in closes],
        "drift_20":0.02,
        "atr":0.002,
        "as_of_timestamp":"2026-12-20T00:00:00+00:00",
    }


def stamp():
    return datetime.now(timezone.utc).isoformat()


def by_name(reports):
    return {row["specialist"]:row for row in reports}


def test_macro_specialist_uses_base_quote_rate_and_yield_signs():
    reports=by_name(build_six_specialist_reports(context(),features(),macro_context={
        "source":"test-rates","source_timestamp":stamp(),
        "policy_rate_differential":1.0,"yield_differential":0.5,
        "next_central_bank_event":"FOMC",
    }))
    assert reports["MACROECONOMICS"]["directional_view"]=="BUY"
    assert reports["MACROECONOMICS"]["status"]=="INPUTS_PRESENT_UNVERIFIED"


def test_macro_specialist_abstains_when_rate_and_yield_signals_diverge():
    reports=by_name(build_six_specialist_reports(context(),features(),macro_context={
        "source":"test-rates","source_timestamp":stamp(),
        "policy_rate_differential":1.0,"yield_differential":-0.5,
        "next_central_bank_event":"FOMC",
    }))
    assert reports["MACROECONOMICS"]["directional_view"]=="NEUTRAL"


def test_news_specialist_maps_released_currency_surprises_to_pair_direction():
    issued=stamp()
    reports=by_name(build_six_specialist_reports(context("EURUSD"),features(),news_context={
        "source":"test-calendar","source_timestamp":issued,
        "events":[
            {"event_timestamp":issued,"actual_published_at":issued,"currency":"EUR","impact":"HIGH","actual":3.0,"consensus":2.0},
            {"event_timestamp":issued,"actual_published_at":issued,"currency":"USD","impact":"HIGH","actual":1.0,"consensus":2.0},
            {"event_timestamp":issued,"actual_published_at":issued,"currency":"JPY","impact":"HIGH","actual":4.0,"consensus":1.0},
        ],
    }))
    assert reports["NEWS_AND_EVENTS"]["directional_view"]=="BUY"
    assert len(reports["NEWS_AND_EVENTS"]["evidence"])==2
    assert reports["NEWS_AND_EVENTS"]["status"]=="INPUTS_PRESENT_UNVERIFIED"


def test_news_specialist_ignores_future_events_and_abstains_if_no_released_data():
    reports=by_name(build_six_specialist_reports(context(),features(),news_context={
        "source":"test-calendar","source_timestamp":"2026-12-19T10:00:00+00:00",
        "events":[{"event_timestamp":"2026-12-19T11:00:00+00:00","currency":"EUR",
                   "impact":"HIGH","actual":3.0,"consensus":2.0}],
    }))
    assert reports["NEWS_AND_EVENTS"]["directional_view"]=="UNKNOWN"


def test_microstructure_specialist_requires_valid_liquidity_and_bounded_imbalance():
    reports=by_name(build_six_specialist_reports(context(),features(),microstructure_context={
        "source":"test-broker","source_timestamp":stamp(),"spread_bps":0.8,
        "tick_volume":1200,"liquidity_state":"NORMAL","order_flow_imbalance":-0.4,
    }))
    assert reports["LIQUIDITY_MICROSTRUCTURE"]["directional_view"]=="SELL"
    assert reports["LIQUIDITY_MICROSTRUCTURE"]["status"]=="INPUTS_PRESENT_UNVERIFIED"
    invalid=by_name(build_six_specialist_reports(context(),features(),microstructure_context={
        "source":"test-broker","source_timestamp":stamp(),"spread_bps":0.8,
        "tick_volume":1200,"liquidity_state":"NORMAL","order_flow_imbalance":2.0,
    }))
    assert invalid["LIQUIDITY_MICROSTRUCTURE"]["status"]=="EVIDENCE_PENDING"


def test_missing_external_data_remains_explicit_abstention():
    reports=by_name(build_six_specialist_reports(context(),features()))
    assert reports["MACROECONOMICS"]["status"]=="EVIDENCE_PENDING"
    assert reports["NEWS_AND_EVENTS"]["status"]=="EVIDENCE_PENDING"
    assert reports["LIQUIDITY_MICROSTRUCTURE"]["status"]=="EVIDENCE_PENDING"



def test_external_source_newer_than_market_asof_is_rejected():
    reports=by_name(build_six_specialist_reports(context(),features(),macro_context={
        "source":"future-rates","source_timestamp":"2026-12-21T00:00:00+00:00",
        "policy_rate_differential":1.0,"yield_differential":0.5,
        "next_central_bank_event":"FOMC",
    }))
    assert reports["MACROECONOMICS"]["status"] == "EVIDENCE_PENDING"
    assert reports["MACROECONOMICS"]["directional_view"] == "UNKNOWN"
    assert "lookahead" in reports["MACROECONOMICS"]["reason"].lower()


def test_news_source_newer_than_market_asof_is_rejected_to_prevent_lookahead():
    reports=by_name(build_six_specialist_reports(context(),features(),news_context={
        "source":"future-calendar","source_timestamp":"2026-12-21T00:00:00+00:00",
        "events":[{
            "event_timestamp":"2026-12-19T10:00:00+00:00",
            "currency":"EUR","impact":"HIGH","actual":3.0,"consensus":2.0,
        }],
    }))
    assert reports["NEWS_AND_EVENTS"]["status"] == "EVIDENCE_PENDING"
    assert reports["NEWS_AND_EVENTS"]["directional_view"] == "UNKNOWN"
    assert "lookahead" in reports["NEWS_AND_EVENTS"]["reason"].lower()
