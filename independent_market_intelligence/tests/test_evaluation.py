import math
from datetime import datetime, timezone, timedelta
import pytest
from app.research.evaluation import evaluate_walk_forward
from app.research.registry import ExperimentRegistry

def snapshot(n=420):
    candles=[]
    price=1.1
    for i in range(n):
        op=price
        change=0.00015 + 0.0005*math.sin(i/8)
        close=op*(1+change)
        candles.append({"timestamp":(datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(minutes=i)).isoformat(),"open":op,"high":max(op,close)*1.0002,
                        "low":min(op,close)*0.9998,"close":close})
        price=close
    return {"symbol":"EURUSD","timeframe":"M5","source":"synthetic-test-fixture","source_timestamp":"2026-12-19T10:00:00Z",
            "snapshot_id":"fixture-001","candles":candles}

def test_walk_forward_runs_multiple_out_of_sample_folds():
    result=evaluate_walk_forward(snapshot(),"SCALP",cost_bps=2,min_oos_trades=1,folds=3)
    assert result["folds"]>=2
    assert result["oos_trades"]>0
    assert result["cost_bps_round_trip"]==2
    assert result["test_data_blocked"] is True
    assert result["evidence"]["data_sufficiency"] is False
    assert result["economic_costs_complete"] is False
    assert result["evidence"]["net_economic_validity"] is False
    assert result["status"] in {"RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW","REJECTED_OR_INSUFFICIENT"}

def test_explicit_cost_components_are_recorded():
    costs={"spread_bps":1.0,"commission_bps":0.5,"slippage_bps":1.0,"swap_bps":0.5}
    result=evaluate_walk_forward(snapshot(),"SWING",cost_bps=sum(costs.values()),
        min_oos_trades=1,folds=3,cost_components=costs)
    assert result["economic_costs_complete"] is True
    assert result["cost_bps_round_trip"]==3.0
    assert result["cost_components_bps"]==costs

def test_invalid_provenance_rejected():
    data=snapshot(); data["snapshot_id"]=""
    with pytest.raises(ValueError):evaluate_walk_forward(data,"SWING")

def test_timezone_required():
    data=snapshot(); data["source_timestamp"]="2026-12-19T10:00:00"
    with pytest.raises(ValueError):evaluate_walk_forward(data,"SWING")

def test_insufficient_data_rejected():
    with pytest.raises(ValueError):evaluate_walk_forward(snapshot(60),"SWING")

def test_experiment_registry_persists(tmp_path):
    registry=ExperimentRegistry(str(tmp_path/"lab.db"))
    item={"family":"SCALP","symbol":"EURUSD","snapshot_id":"snap","status":"REJECTED_OR_INSUFFICIENT"}
    saved=registry.save(item)
    assert registry.list()[0]["experiment_id"]==saved["experiment_id"]

def test_walk_forward_rejects_non_finite_and_boolean_ohlc():
    data=snapshot()
    data["candles"][10]["close"]=float("nan")
    with pytest.raises(ValueError):
        evaluate_walk_forward(data,"SCALP")
    data=snapshot()
    data["candles"][10]["open"]=True
    with pytest.raises(ValueError):
        evaluate_walk_forward(data,"SCALP")


def test_walk_forward_rejects_cost_component_sum_mismatch_and_infinity():
    costs={"spread_bps":1.0,"commission_bps":0.5,"slippage_bps":1.0,"swap_bps":0.5}
    with pytest.raises(ValueError,match="must equal the sum"):
        evaluate_walk_forward(snapshot(),"SWING",cost_bps=2.0,
            min_oos_trades=1,folds=3,cost_components=costs)
    bad=dict(costs)
    bad["swap_bps"]=float("inf")
    with pytest.raises(ValueError,match="finite"):
        evaluate_walk_forward(snapshot(),"SWING",cost_bps=3.0,
            min_oos_trades=1,folds=3,cost_components=bad)
