from datetime import datetime, timedelta, timezone
import pytest

from app.research.forecast_outcome_ledger import (
    ForecastOutcomeLedger, create_forecast_snapshot, evaluate_completed_path,
)


def forecast(**overrides):
    record = {
        "forecast_id": "f-001", "issued_at": "2026-12-19T08:00:00+00:00",
        "symbol": "EURUSD", "family": "SWING", "session": "LONDON",
        "anchor_price": 1.1000, "horizon_bars": 3, "timeframe": "M5", "specialist_id": "PRICE_STRUCTURE",
        "data_source": "vendor-feed", "data_version": "v1",
        "scenarios": ["CONTINUATION"],
    }
    record.update(overrides)
    return record


def bars(n=3, start="2026-12-19T08:05:00+00:00"):
    t = datetime.fromisoformat(start)
    out = []
    for i in range(n):
        p = 1.1000 + (i + 1) * 0.0005
        out.append({"timestamp": (t + timedelta(minutes=5*i)).isoformat(),
                    "open": p - 0.0001, "high": p + 0.0002,
                    "low": p - 0.0002, "close": p})
    return out


def test_snapshot_is_point_in_time_and_does_not_invent_probabilities():
    snap = create_forecast_snapshot(forecast())
    assert snap["status"] == "FORECAST_ISSUED_AWAITING_HORIZON"
    assert snap["probabilities"] is None
    assert snap["model_promotion"] == "DISABLED"


def test_rejects_timezone_naive_issue_time_and_bad_metadata():
    with pytest.raises(ValueError):
        create_forecast_snapshot(forecast(issued_at="2026-12-19T08:00:00"))
    with pytest.raises(ValueError):
        create_forecast_snapshot(forecast(symbol="BTCUSD"))


def test_evaluation_waits_until_full_horizon_and_only_uses_future_bars():
    with pytest.raises(ValueError, match="horizon is not complete"):
        evaluate_completed_path(forecast(), bars(2))
    outcome = evaluate_completed_path(forecast(), bars(3))
    assert outcome["realized_path_direction"] == "UP"
    assert outcome["timeframe"] == "M5"
    assert outcome["specialist_id"] == "PRICE_STRUCTURE"
    assert outcome["terminal_move_bps"] > 0
    assert outcome["brier_score"] is None
    assert outcome["operational_update"] == "DISABLED"


def test_rejects_candle_at_or_before_issue_and_nonchronological_data():
    early = bars()
    early[0]["timestamp"] = "2026-12-19T07:59:00+00:00"
    with pytest.raises(ValueError, match="strictly after"):
        evaluate_completed_path(forecast(), early)
    unordered = bars()
    unordered[2]["timestamp"] = unordered[1]["timestamp"]
    with pytest.raises(ValueError, match="chronological"):
        evaluate_completed_path(forecast(), unordered)


def test_rejects_invalid_ohlc_and_nonpositive_price():
    bad = bars()
    bad[0]["high"] = 0.5
    with pytest.raises(ValueError, match="inconsistent OHLC"):
        evaluate_completed_path(forecast(), bad)


def test_ledger_idempotency_and_unknown_forecast_guard(tmp_path):
    store = ForecastOutcomeLedger(str(tmp_path / "ledger.sqlite"))
    assert store.add_forecast(forecast())["inserted"]
    assert store.add_forecast(forecast())["duplicate_ignored"]
    with pytest.raises(ValueError, match="different immutable content"):
        store.add_forecast(forecast(anchor_price=1.101))
    with pytest.raises(ValueError, match="unknown forecast"):
        store.close_forecast("missing", bars())
    result = store.close_forecast("f-001", bars())
    assert result["inserted"]
    repeated = store.close_forecast("f-001", bars())
    assert repeated["duplicate_ignored"]
    assert repeated["already_closed"]
    changed = bars()
    changed[-1]["close"] = 1.0900
    assert store.close_forecast("f-001", changed)["outcome"] == result["outcome"]
    assert len(store.list_forecasts()) == 1
    assert len(store.list_outcomes()) == 1


def test_forecast_families_and_pairs_are_preserved_not_merged():
    one = create_forecast_snapshot(forecast(forecast_id="a", family="SCALP"))
    two = create_forecast_snapshot(forecast(forecast_id="b", family="MULTI_DAY", symbol="GBPUSD"))
    assert (one["family"], one["symbol"]) == ("SCALP", "EURUSD")
    assert (two["family"], two["symbol"]) == ("MULTI_DAY", "GBPUSD")


def test_expected_path_direction_scoring_and_error_label():
    snap = forecast(expected_path_direction="DOWN")
    outcome = evaluate_completed_path(snap, bars(3))
    assert outcome["directional_hit"] is False
    assert outcome["directional_error_category"] == "DIRECTIONAL_MISS_DOWN_VS_UP"


def test_repeated_errors_create_scoped_hypothesis_only_not_live_change():
    from app.research.forecast_outcome_ledger import propose_research_from_path_errors
    rows = [{
        "family":"SCALP","symbol":"EURUSD","session":"LONDON",
        "directional_hit":False,"directional_error_category":"DIRECTIONAL_MISS_DOWN_VS_UP",
    } for _ in range(10)]
    report = propose_research_from_path_errors(rows, min_pattern_sample=10)
    assert report["proposal_count"] == 1
    proposal = report["proposals"][0]
    assert proposal["status"] == "HYPOTHESIS_ONLY_NOT_VALIDATED"
    assert proposal["model_change_authorized"] is False
    assert proposal["operational_promotion"] == "DISABLED"


def test_error_proposal_does_not_merge_other_family_pair_or_session():
    from app.research.forecast_outcome_ledger import propose_research_from_path_errors
    rows = [{
        "family":"SCALP","symbol":"EURUSD","session":"LONDON",
        "directional_hit":False,"directional_error_category":"MISS",
    } for _ in range(5)] + [{
        "family":"SWING","symbol":"GBPUSD","session":"ASIA",
        "directional_hit":False,"directional_error_category":"MISS",
    } for _ in range(5)]
    report = propose_research_from_path_errors(rows, min_pattern_sample=5)
    assert report["proposal_count"] == 2
    assert len({tuple(p["scope"].values()) for p in report["proposals"]}) == 2


def test_atr_normalized_path_metrics_only_when_issue_atr_is_supplied():
    outcome = evaluate_completed_path(forecast(anchor_atr=0.001), bars(3))
    assert outcome["terminal_move_atr"] is not None
    assert outcome["max_favorable_excursion_atr"] > 0
    assert outcome["max_adverse_excursion_atr"] > 0  # Rising fixture stays above anchor.
    without_atr = evaluate_completed_path(forecast(), bars(3))
    assert without_atr["terminal_move_atr"] is None
    assert without_atr["max_favorable_excursion_atr"] is None


def test_rejects_nonpositive_or_boolean_anchor_atr():
    with pytest.raises(ValueError, match="anchor_atr must be positive"):
        create_forecast_snapshot(forecast(anchor_atr=0))
    with pytest.raises(ValueError, match="anchor_atr must be positive"):
        create_forecast_snapshot(forecast(anchor_atr=True))


def test_rejects_unregistered_specialist_identity():
    with pytest.raises(ValueError, match="six registered market specialists or the final evidence arbiter"):
        create_forecast_snapshot(forecast(specialist_id="MADE_UP_SPECIALIST"))


def test_specialist_batch_insert_is_atomic_on_immutable_id_conflict(tmp_path):
    store=ForecastOutcomeLedger(str(tmp_path / "ledger.sqlite"))
    store.add_forecast(forecast(forecast_id="already-there"))
    batch=[
        forecast(forecast_id="new-before-conflict"),
        forecast(forecast_id="already-there",anchor_price=1.101),
    ]
    with pytest.raises(ValueError,match="different immutable content"):
        store.add_forecasts(batch)
    ids={row["forecast_id"] for row in store.list_forecasts()}
    assert ids=={"already-there"}


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_non_finite_future_ohlc_values(bad_value):
    bad = bars()
    bad[0]["close"] = bad_value
    with pytest.raises(ValueError, match="invalid close"):
        evaluate_completed_path(forecast(), bad)


@pytest.mark.parametrize("bad_threshold", [float("nan"), float("inf"), float("-inf")])
def test_rejects_non_finite_flat_threshold(bad_threshold):
    with pytest.raises(ValueError, match="flat_threshold_bps"):
        evaluate_completed_path(forecast(), bars(), flat_threshold_bps=bad_threshold)


def test_final_evidence_arbiter_is_a_registered_forecast_owner():
    from app.research.forecast_outcome_ledger import create_forecast_snapshot
    row = {
        "forecast_id":"arbiter-owner-001",
        "issued_at":"2026-12-19T10:00:00+00:00",
        "symbol":"EURUSD","family":"SCALP","session":"LONDON",
        "anchor_price":1.1,"horizon_bars":1,
        "data_source":"fixture","data_version":"v1",
        "specialist_id":"IMI_FINAL_EVIDENCE_ARBITER",
        "decision_owner":"IMI_FINAL_EVIDENCE_ARBITER",
        "specialist_directional_view":"WAIT","specialist_abstained":True,
        "expected_path_direction":None,
    }
    normalized=create_forecast_snapshot(row)
    assert normalized["specialist_id"]=="IMI_FINAL_EVIDENCE_ARBITER"
    assert normalized["specialist_abstained"] is True
    assert normalized["specialist_directional_view"]=="UNKNOWN"
