from datetime import datetime, timedelta, timezone

import pytest

from app.research.central_brain import (
    FAMILIES, analyze_context, forecast_path, market_session, run_central_brain,
)


def candles_for(symbol="EURUSD", count=100, slope=0.00015):
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = []
    price = 1.10 if symbol != "USDJPY" else 150.0
    for i in range(count):
        close = price * (1 + slope * i)
        open_ = price * (1 + slope * max(0, i - 1))
        high = max(open_, close) * 1.0002
        low = min(open_, close) * 0.9998
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": open_, "high": high, "low": low, "close": close,
        })
    return rows


def test_session_uses_timezone_aware_timestamp_and_reports_overlap():
    assert market_session("2026-12-19T14:00:00Z") == "LONDON_NEW_YORK_OVERLAP"
    with pytest.raises(ValueError):
        market_session("2026-12-19T14:00:00")


def test_context_and_path_scenarios_are_bounded_and_labeled_research_only():
    rows = candles_for()
    context, features = analyze_context("EURUSD", rows)
    path = forecast_path(context, features)
    assert context.symbol == "EURUSD"
    assert context.observations == len(rows)
    assert len(path["central_path"]) == 3
    assert path["status"] == "RESEARCH_ONLY_UNVALIDATED"
    assert path["invalidation_band"][0] < path["reference_price"] < path["invalidation_band"][1]


def test_central_brain_keeps_four_families_independent_and_no_forced_signals():
    result = run_central_brain({
        "EURUSD": candles_for("EURUSD"),
        "GBPUSD": candles_for("GBPUSD", slope=0.0001),
        "USDJPY": candles_for("USDJPY", slope=-0.0001),
    })
    assert result["trading"] == "DISABLED"
    assert len(result["family_assessments"]) == 12
    assert set(result["family_counts"]) == set(FAMILIES)
    assert result["candidate_budget"]["selected"] <= 12
    assert result["cross_pair_context"]["policy"] == "CONTEXT_ONLY_NO_HARD_VETO"
    assert result["cross_pair_context"]["consensus"] == "USD_WEAK"
    assert result["cross_pair_context"]["agreement_ratio"] == 1.0
    assert set(result["future_path_scenarios"]) == {"EURUSD", "GBPUSD", "USDJPY"}
    invention = result["research_invention_lab"]
    assert invention["status"] == "HYPOTHESIS_GENERATION_ONLY"
    assert invention["proposal_count"] == len(invention["proposals"])
    assert all(x["maturity"] == "HYPOTHESIS_ONLY" for x in invention["proposals"])
    assert all(x["operational_eligibility"] == "NOT_ELIGIBLE" for x in invention["proposals"])


def test_central_brain_rejects_bad_or_insufficient_data():
    with pytest.raises(ValueError):
        run_central_brain({"EURUSD": candles_for(count=30)})
    with pytest.raises(ValueError):
        run_central_brain({"AUDUSD": candles_for()})


def test_candidate_budget_does_not_force_signals():
    flat = candles_for(slope=0.0)
    result = run_central_brain({"EURUSD": flat})
    assert result["candidate_budget"]["selected"] == 0



def test_behavioral_engine_detects_expansion_rejection_and_raises_stress():
    rows = candles_for()
    for row in rows[-10:]:
        center = row["close"]
        row["high"] = center * 1.0015
        row["low"] = center * 0.9985
    context, features = analyze_context("EURUSD", rows)
    assert context.behavior == "EXPANSION_WITH_REJECTION"
    assert context.market_stress >= 65
    result = run_central_brain({"EURUSD": rows})
    assessments = result["family_assessments"]
    assert all(item["threshold"] >= 61 for item in assessments)


def test_behavioral_profile_reports_momentum_range_and_wick_metrics():
    result = run_central_brain({"EURUSD": candles_for()})
    profile = result["behavioral_profiles"]["EURUSD"]
    assert profile["behavior"] in {
        "DIRECTIONAL_IMPULSE", "MIXED_TRANSITION", "RANGE_COMPRESSION",
        "WICK_REJECTION", "CHOPPY_ROTATION", "EXPANSION_WITH_REJECTION"
    }
    assert 0 <= profile["wick_rejection_ratio"] <= 1
    assert profile["range_expansion_ratio"] >= 0
    assert isinstance(profile["momentum_shift"], float)



def test_six_market_specialists_are_independent_and_missing_feeds_abstain():
    result = run_central_brain({"EURUSD": candles_for()})
    reports = result["specialist_reports"]["EURUSD"]
    assert len(reports) == 6
    assert reports[0]["specialist"] == "PRICE_STRUCTURE"
    assert reports[0]["status"] == "AVAILABLE"
    assert reports[1]["specialist"] == "MACROECONOMICS"
    assert reports[1]["status"] == "EVIDENCE_PENDING"
    assert reports[2]["specialist"] == "NEWS_AND_EVENTS"
    assert reports[2]["status"] == "EVIDENCE_PENDING"
    assert reports[3]["specialist"] == "LIQUIDITY_MICROSTRUCTURE"
    assert reports[3]["status"] == "EVIDENCE_PENDING"
    assert reports[4]["specialist"] == "QUANTITATIVE_STATISTICS"
    assert reports[4]["status"] == "AVAILABLE"
    assert reports[5]["specialist"] == "ADAPTIVE_MARKET_BEHAVIOR"
    assert reports[5]["status"] == "AVAILABLE"
    assert reports[5]["market_pressure_state"] in {
        "PANIC_OR_SHOCK_PROXY", "FAILED_CHASE_OR_SWEEP_PROXY",
        "TREND_FOLLOWING_PRESSURE", "COMPRESSION_AND_WAIT", "INDECISION_OR_ROTATION"
    }


def test_external_specialist_inputs_are_not_claimed_verified():
    result = run_central_brain(
        {"EURUSD": candles_for()},
        specialist_inputs={"EURUSD": {
            "macro": {
                "source": "example-feed", "source_timestamp": "2026-12-01T08:15:00Z",
                "policy_rate_differential": 1.0, "yield_differential": 0.5,
                "next_central_bank_event": "2026-12-20T10:00:00Z",
            }
        }},
    )
    macro = result["specialist_reports"]["EURUSD"][1]
    assert macro["status"] == "INPUTS_PRESENT_UNVERIFIED"
    assert macro["directional_view"] == "BUY"
    assert "unverified" in macro["caution"].lower()



def test_invention_lab_produces_falsifiable_hypotheses_not_strategies():
    from app.research.invention_lab import invent_hypotheses

    context, features = analyze_context("EURUSD", candles_for())
    proposals = invent_hypotheses(
        {"EURUSD": context}, {"EURUSD": features},
        {"consensus": "MIXED_OR_INSUFFICIENT", "available_symbols": ["EURUSD"]},
    )
    assert all(item["maturity"] == "HYPOTHESIS_ONLY" for item in proposals)
    assert all(item["operational_eligibility"] == "NOT_ELIGIBLE" for item in proposals)
    assert all(len(item["required_gates"]) == 5 for item in proposals)
    assert len({item["hypothesis_id"] for item in proposals}) == len(proposals)


def test_candidate_supply_monitor_tracks_volume_quality_and_budget_without_forcing():
    result = run_central_brain({
        "EURUSD": candles_for("EURUSD"),
        "GBPUSD": candles_for("GBPUSD", slope=0.0001),
        "USDJPY": candles_for("USDJPY", slope=-0.0001),
    }, max_candidates=4)
    monitor = result["candidate_supply_quality_monitor"]
    assert monitor["assessed_combinations"] == 12
    assert monitor["passed_quality_floor_before_budget"] >= monitor["selected_after_budget"]
    assert monitor["selected_after_budget"] == 4
    assert monitor["not_selected_due_to_budget"] == (
        monitor["passed_quality_floor_before_budget"] - 4
    )
    assert len(monitor["by_symbol_family"]) == 12
    assert monitor["volume_policy"] == "REPORT_REAL_OPPORTUNITIES; NEVER_LOWER_QUALITY_FLOOR_OR_FORCE_SIGNAL"
    assert all("session" in row and "evidence_margin" in row
               for row in monitor["by_symbol_family"].values())


def test_supply_monitor_reports_zero_when_no_family_passes_floor():
    result = run_central_brain({"EURUSD": candles_for(slope=0.0)})
    monitor = result["candidate_supply_quality_monitor"]
    assert monitor["passed_quality_floor_before_budget"] == 0
    assert monitor["selected_after_budget"] == 0
    assert all(not row["passed_floor"] for row in monitor["by_symbol_family"].values())


def test_central_brain_rejects_non_finite_ohlc_and_timestamps():
    rows=candles_for()
    rows[40]["close"]=float("nan")
    with pytest.raises(ValueError,match="invalid OHLC"):
        analyze_context("EURUSD",rows)
    rows=candles_for()
    rows[40]["high"]=float("inf")
    with pytest.raises(ValueError,match="invalid OHLC"):
        analyze_context("EURUSD",rows)
    with pytest.raises(ValueError,match="finite"):
        market_session(float("nan"))
    with pytest.raises(ValueError):
        market_session(True)


def test_central_brain_rejects_out_of_range_unix_timestamp():
    with pytest.raises(ValueError,match="supported datetime range"):
        market_session(1e100)



def test_future_dated_external_macro_evidence_is_rejected_against_market_snapshot():
    result = run_central_brain(
        {"EURUSD": candles_for()},
        specialist_inputs={"EURUSD": {
            "macro": {
                "source": "future-feed", "source_timestamp": "2026-12-19T10:00:00Z",
                "policy_rate_differential": 1.0, "yield_differential": 0.5,
                "next_central_bank_event": "2026-12-20T10:00:00Z",
            }
        }},
    )
    macro = result["specialist_reports"]["EURUSD"][1]
    assert macro["status"] == "EVIDENCE_PENDING"
    assert macro["directional_view"] == "UNKNOWN"
    assert "lookahead" in macro["reason"].lower()
