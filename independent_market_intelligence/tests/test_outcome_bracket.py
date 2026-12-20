from datetime import datetime, timezone, timedelta
import pytest
from app.research.outcome_bracket import resolve_bracket_outcome


def candidate(side="BUY"):
    return {"candidate_id":"bracket-1","symbol":"EURUSD","timeframe":"M5",
            "decision_time":"2026-01-01T00:10:00Z","horizon_bars":3,
            "prediction":{"direction":side,"stop_loss_price":1.0990 if side=="BUY" else 1.1020,
                          "take_profit_price":1.1020 if side=="BUY" else 1.0990},
            "cost_model_bps":{"spread_bps":1,"commission_bps":0.5,"slippage_bps":0.5,"swap_bps":0}}


def snapshot(bars):
    start=datetime(2026,1,1,0,10,tzinfo=timezone.utc)
    return {"snapshot_id":"later","checksum_sha256":"b"*64,"symbol":"EURUSD","timeframe":"M5",
            "source_timestamp":"2026-01-01T00:40:00Z",
            "candles":[{"timestamp":(start+timedelta(minutes=5*i)).isoformat(),
                        "open":o,"high":h,"low":l,"close":c}
                       for i,(o,h,l,c) in enumerate(bars)]}


def test_target_hit_uses_target_price_and_deducts_costs():
    r=resolve_bracket_outcome(candidate(),snapshot([(1.1,1.1002,1.0998,1.1001),
      (1.1001,1.1022,1.1,1.1018),(1.1018,1.102,1.101,1.1015),(1.1015,1.1018,1.101,1.1012)]))
    assert r["exit_reason"]=="TARGET_FILLED_AT_LIMIT" and r["exit_price"]==pytest.approx(1.102)
    assert r["net_return_bps"]==pytest.approx(r["gross_return_bps"]-2)


def test_stop_hit_is_resolved_at_stop_level():
    r=resolve_bracket_outcome(candidate(),snapshot([(1.1,1.1002,1.0998,1.1001),
      (1.1001,1.1005,1.0988,1.099),(1.099,1.1,1.0989,1.0995),(1.0995,1.1,1.099,1.0998)]))
    assert r["exit_reason"]=="STOP_FILLED_AT_LEVEL" and r["exit_price"]==pytest.approx(1.099)
    assert r["net_return_bps"]<0


def test_both_barriers_same_bar_are_ambiguous_not_guessed():
    r=resolve_bracket_outcome(candidate(),snapshot([(1.1,1.1002,1.0998,1.1001),
      (1.1001,1.1022,1.0988,1.1),(1.1,1.1002,1.0998,1.1001),(1.1001,1.1002,1.0998,1.1001)]))
    assert r["status"]=="AMBIGUOUS_INTRABAR_UNRESOLVED" and not r["performance_eligible"]


def test_stop_gap_fills_at_worse_open():
    r=resolve_bracket_outcome(candidate(),snapshot([(1.1,1.1002,1.0998,1.1001),
      (1.1001,1.1005,1.0995,1.1002),(1.098,1.0985,1.0975,1.0982),(1.0982,1.0988,1.098,1.0985)]))
    assert r["exit_reason"]=="STOP_GAP_FILLED_AT_OPEN" and r["exit_price"]==pytest.approx(1.098)


def test_target_gap_is_not_credited_better_than_limit():
    r=resolve_bracket_outcome(candidate(),snapshot([(1.1,1.1002,1.0998,1.1001),
      (1.1001,1.1005,1.0995,1.1002),(1.103,1.1035,1.1025,1.1032),(1.1032,1.1035,1.1028,1.1033)]))
    assert r["exit_reason"]=="TARGET_GAP_CREDITED_AT_LIMIT" and r["exit_price"]==pytest.approx(1.102)


def test_short_side_uses_mirrored_barrier_logic():
    r=resolve_bracket_outcome(candidate("SELL"),snapshot([(1.101,1.1012,1.1008,1.101),
      (1.101,1.1012,1.1008,1.101),(1.0988,1.099,1.098,1.0985),(1.0985,1.099,1.098,1.0988)]))
    assert r["exit_reason"]=="TARGET_GAP_CREDITED_AT_LIMIT" and r["exit_price"]==pytest.approx(1.099)


def test_invalid_bracket_geometry_rejected():
    c=candidate(); c["prediction"]["stop_loss_price"]=1.101
    with pytest.raises(ValueError,match="BUY bracket"):
        resolve_bracket_outcome(c,snapshot([(1.1,1.1002,1.0998,1.1001),
          (1.1001,1.1002,1.0998,1.1001),(1.1001,1.1002,1.0998,1.1001),
          (1.1001,1.1002,1.0998,1.1001)]))


def test_inconsistent_ohlc_rejected():
    s=snapshot([(1.1,1.1002,1.0998,1.1001),(1.1001,1.1002,1.0998,1.1001),
      (1.1001,1.1002,1.0998,1.1001),(1.1001,1.1002,1.0998,1.1001)])
    s["candles"][1]["high"]=1.099
    with pytest.raises(ValueError,match="inconsistent OHLC"):
        resolve_bracket_outcome(candidate(),s)


def test_intrabar_policy_cannot_be_set_to_stop_first_guess():
    with pytest.raises(ValueError,match="unsupported ambiguous_bar_policy"):
        resolve_bracket_outcome(candidate(),snapshot([(1.1,1.1002,1.0998,1.1001),
          (1.1001,1.1002,1.0998,1.1001),(1.1001,1.1002,1.0998,1.1001),
          (1.1001,1.1002,1.0998,1.1001)]),ambiguous_bar_policy="STOP_FIRST")


def test_early_barrier_can_resolve_before_full_horizon_is_observed():
    data = snapshot([
        (1.1000,1.1002,1.0998,1.1001),
        (1.1001,1.1022,1.1000,1.1018),
    ])
    data["source_timestamp"] = "2026-01-01T00:15:00Z"
    result = resolve_bracket_outcome(candidate(), data)
    assert result["status"] == "RESOLVED"
    assert result["exit_reason"] == "TARGET_FILLED_AT_LIMIT"


def test_unhit_barriers_with_incomplete_horizon_remain_pending():
    data = snapshot([
        (1.1000,1.1002,1.0998,1.1001),
        (1.1001,1.1005,1.0995,1.1002),
    ])
    data["source_timestamp"] = "2026-01-01T00:15:00Z"
    with pytest.raises(ValueError, match="horizon has not elapsed"):
        resolve_bracket_outcome(candidate(), data)
