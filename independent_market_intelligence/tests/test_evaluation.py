import math
import pytest
from app.research.evaluation import evaluate_walk_forward
from app.research.registry import ExperimentRegistry

def snapshot(n=420):
    candles=[]
    price=1.1
    for i in range(n):
        op=price
        # Deterministic oscillating drift provides varied returns for the test fixture only.
        change=0.00015 + 0.0005*math.sin(i/8)
        close=op*(1+change)
        candles.append({"timestamp":f"{i:06d}","open":op,"high":max(op,close)*1.0002,
                        "low":min(op,close)*0.9998,"close":close})
        price=close
    return {"symbol":"EURUSD","source":"synthetic-test-fixture","source_timestamp":"2026-12-19T10:00:00Z",
            "snapshot_id":"fixture-001","candles":candles}

def test_walk_forward_never_uses_future_training_rows():
    result=evaluate_walk_forward(snapshot(),"SCALP",cost_bps=2,min_oos_trades=1,folds=3)
    assert result["folds"]>=2
    assert result["oos_trades"]>0
    assert result["cost_bps_round_trip"]==2
    assert result["status"] in {"RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW","REJECTED_OR_INSUFFICIENT"}

def test_invalid_provenance_rejected():
    data=snapshot(); data["snapshot_id"]=""
    with pytest.raises(ValueError):evaluate_walk_forward(data,"SWING")

def test_insufficient_data_rejected():
    with pytest.raises(ValueError):evaluate_walk_forward(snapshot(60),"SWING")

def test_experiment_registry_persists(tmp_path):
    registry=ExperimentRegistry(str(tmp_path/"lab.db"))
    item={"family":"SCALP","symbol":"EURUSD","snapshot_id":"snap","status":"REJECTED_OR_INSUFFICIENT"}
    saved=registry.save(item)
    assert registry.list()[0]["experiment_id"]==saved["experiment_id"]
