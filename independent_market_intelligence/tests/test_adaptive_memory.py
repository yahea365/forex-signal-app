import pytest

from app.research.adaptive_memory import summarize_adaptive_memory


def outcome(**overrides):
    row = {
        "family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
        "timeframe": "M5", "horizon_bars": 3,
        "market_regime_at_issue": "TRENDING",
        "market_behavior_at_issue": "DIRECTIONAL_IMPULSE",
        "expected_path_direction": "UP", "realized_path_direction": "UP",
        "terminal_move_bps": 12.0,
    }
    row.update(overrides)
    return row


def test_context_dimensions_are_kept_separate():
    report = summarize_adaptive_memory([
        outcome(),
        outcome(market_regime_at_issue="RANGING",
                market_behavior_at_issue="CHOPPY_ROTATION",
                realized_path_direction="DOWN"),
        outcome(family="SWING"),
        outcome(symbol="GBPUSD"),
        outcome(session="ASIA"),
        outcome(timeframe="H1"),
        outcome(horizon_bars=12),
    ], min_sample=30)
    assert report["group_count"] == 7
    scopes = [g["scope"] for g in report["groups"]]
    assert len({tuple(sorted(scope.items())) for scope in scopes}) == 7


def test_missing_historical_context_is_unknown_not_inferred():
    old = outcome()
    old.pop("market_regime_at_issue")
    old.pop("market_behavior_at_issue")
    old.pop("timeframe")
    report = summarize_adaptive_memory([old])
    scope = report["groups"][0]["scope"]
    assert scope["market_regime_at_issue"] == "UNKNOWN"
    assert scope["market_behavior_at_issue"] == "UNKNOWN"
    assert scope["timeframe"] == "UNKNOWN"


def test_directional_hit_rate_has_uncertainty_and_no_trade_win_rate_claim():
    rows = [outcome() for _ in range(24)] + [
        outcome(realized_path_direction="DOWN") for _ in range(6)
    ]
    report = summarize_adaptive_memory(rows, min_sample=30)
    group = report["groups"][0]
    assert group["directional_hit_rate_descriptive"] == 0.8
    assert group["wilson_95_interval"][0] < 0.8 < group["wilson_95_interval"][1]
    assert group["sample_sufficient_for_review"] is True
    assert group["promotion"] == "DISABLED"
    assert "not executable-trade win rate" in report["interpretation"]


def test_forecasts_without_issue_time_direction_are_not_scored():
    report = summarize_adaptive_memory([outcome(expected_path_direction=None)])
    assert report["group_count"] == 0
    assert report["scored_directional_forecasts"] == 0
    assert report["ignored_without_issue_time_direction"] == 1
    assert report["specialist_activity_group_count"] == 1
    assert report["specialist_activity"][0]["abstentions"] == 1
    assert report["specialist_activity"][0]["directional_forecasts"] == 0
    assert report["specialist_activity"][0]["abstention_rate_descriptive"] == 1.0


@pytest.mark.parametrize("bad", [
    outcome(family="UNKNOWN"), outcome(symbol="AUDUSD"),
    outcome(session="TOKYO"), outcome(horizon_bars=0),
    outcome(expected_path_direction="SIDEWAYS"),
    outcome(specialist_id="UNREGISTERED"),
])
def test_invalid_context_or_labels_are_rejected(bad):
    with pytest.raises(ValueError):
        summarize_adaptive_memory([bad])


def test_small_samples_are_descriptive_and_never_promoted():
    group = summarize_adaptive_memory([outcome()])["groups"][0]
    assert group["review_status"] == "DESCRIPTIVE_ONLY_INSUFFICIENT_SAMPLE"
    assert group["policy_update"] == "DISABLED"
    assert group["promotion"] == "DISABLED"


def test_specialist_performance_is_not_blended_between_roles():
    report = summarize_adaptive_memory([
        outcome(specialist_id="PRICE_STRUCTURE"),
        outcome(specialist_id="QUANTITATIVE_STATISTICS",
                realized_path_direction="DOWN"),
    ])
    assert report["group_count"] == 2
    assert {g["scope"]["specialist_id"] for g in report["groups"]} == {
        "PRICE_STRUCTURE", "QUANTITATIVE_STATISTICS"
    }


def test_specialist_activity_reports_abstention_rate_without_scoring_it():
    report=summarize_adaptive_memory([
        outcome(specialist_id="NEWS_AND_EVENTS",expected_path_direction=None,
                specialist_abstained=True,specialist_directional_view="UNKNOWN"),
        outcome(specialist_id="NEWS_AND_EVENTS",expected_path_direction="UP",
                specialist_abstained=False,specialist_directional_view="BUY"),
        outcome(specialist_id="NEWS_AND_EVENTS",expected_path_direction="DOWN",
                realized_path_direction="UP",specialist_abstained=False,
                specialist_directional_view="SELL"),
    ])
    activity=report["specialist_activity"][0]
    assert activity["closed_specialist_forecasts"]==3
    assert activity["directional_forecasts"]==2
    assert activity["abstentions"]==1
    assert activity["abstention_rate_descriptive"]==pytest.approx(1/3,abs=1e-4)
    assert report["scored_directional_forecasts"]==2


def test_final_arbiter_outcomes_are_isolated_from_specialist_forecasts():
    report=summarize_adaptive_memory([
        outcome(specialist_id="UNKNOWN",decision_owner="IMI_FINAL_EVIDENCE_ARBITER"),
        outcome(specialist_id="PRICE_STRUCTURE",decision_owner="SPECIALIST_EMITTER"),
    ])
    assert report["group_count"]==2
    scopes=[group["scope"] for group in report["groups"]]
    assert {scope["decision_owner"] for scope in scopes}=={
        "IMI_FINAL_EVIDENCE_ARBITER","SPECIALIST_EMITTER"}


def test_specialist_activity_scope_preserves_decision_owner_and_all_context_dimensions():
    report=summarize_adaptive_memory([
        outcome(
            decision_owner="IMI_FINAL_EVIDENCE_ARBITER",
            specialist_id="IMI_FINAL_EVIDENCE_ARBITER",
            family="FUTURE_TURNING_POINT",symbol="GBPUSD",session="ASIA",
            timeframe="H1",horizon_bars=12,
            market_regime_at_issue="RANGING",
            market_behavior_at_issue="WICK_REJECTION",
            expected_path_direction=None,specialist_abstained=True,
        )
    ])
    scope=report["specialist_activity"][0]["scope"]
    assert scope == {
        "decision_owner":"IMI_FINAL_EVIDENCE_ARBITER",
        "specialist_id":"IMI_FINAL_EVIDENCE_ARBITER",
        "family":"FUTURE_TURNING_POINT","symbol":"GBPUSD","session":"ASIA",
        "timeframe":"H1","horizon_bars":12,
        "market_regime_at_issue":"RANGING",
        "market_behavior_at_issue":"WICK_REJECTION",
    }
