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
    assert len(result["fold_oos_summaries"]) == result["folds"]
    assert all(item["interpretation"] == "DESCRIPTIVE_FOLD_RESULT_NOT_INDEPENDENT_CONFIRMATION"
               for item in result["fold_oos_summaries"])
    assert sum(item["oos_trade_count"] for item in result["fold_oos_summaries"]) == result["oos_trades"]
    assert len(result["temporal_fold_boundaries"]) == result["folds"]
    for boundary in result["temporal_fold_boundaries"]:
        assert boundary["verified"] is True
        assert boundary["label_overlap"] is False
        assert boundary["latest_train_label_end_index"] < boundary["first_oos_signal_origin"]
        assert boundary["purge_gap_observations"] >= result["hold_bars"]
    assert result["cost_bps_round_trip"]==2
    assert result["test_data_blocked"] is True
    assert result["evidence"]["data_sufficiency"] is False
    assert result["economic_costs_complete"] is False
    assert result["evidence"]["net_economic_validity"] is False
    assert result["block_bootstrap"]["method"]=="circular_moving_block_bootstrap"
    assert result["block_bootstrap"]["family_hypothesis_count"]==4
    assert result["block_bootstrap"]["correction"].startswith("Holm")
    assert result["markov_regime_research"]["status"]=="RESEARCH_ONLY"
    assert result["markov_regime_research"]["fit_scope"].startswith("latest contiguous training window")
    assert len(result["markov_regime_research"]["folds"])>=2
    for fold in result["markov_regime_research"]["folds"]:
        assert fold["fit_window_observations"]<=10000
        assert fold["garch"]["status"]=="RESEARCH_ONLY"
        assert fold["state_space"]["status"]=="RESEARCH_ONLY"
        assert fold["signal_processing"]["status"]=="RESEARCH_ONLY"
        assert fold["signal_processing"]["decision_role"].startswith("descriptive diagnostics only")
        assert fold["supervised_models"]["status"]=="RESEARCH_ONLY"
        assert fold["supervised_models"]["test_rows"]>=10
        assert fold["supervised_models"]["preprocessing_fit_scope"]=="training segment only"
        assert fold["bayesian_changepoint"]["status"]=="RESEARCH_ONLY"
        assert fold["bayesian_changepoint"]["observations"]==fold["fit_window_observations"]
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


def test_invalid_or_duplicate_candidate_grids_fail_closed():
    data=snapshot()
    with pytest.raises(ValueError):
        evaluate_walk_forward(data,"SCALP",parameter_candidates=[[3,6],[4,8]])
    with pytest.raises(ValueError):
        evaluate_walk_forward(data,"SCALP",parameter_candidates=[(3,6),(3,6)])


def test_oos_return_samples_are_opt_in_and_match_trade_count():
    data=snapshot()
    normal=evaluate_walk_forward(data,"SCALP",min_oos_trades=1,folds=3)
    detailed=evaluate_walk_forward(data,"SCALP",min_oos_trades=1,folds=3,
                                   include_return_samples=True)
    assert "oos_return_samples" not in normal
    assert len(detailed["oos_return_samples"])==detailed["oos_trades"]


def test_source_timestamp_cannot_precede_latest_market_candle():
    data=snapshot()
    data["source_timestamp"]="2025-12-31T23:59:00Z"
    with pytest.raises(ValueError,match="cannot precede"):
        evaluate_walk_forward(data,"SCALP")


def test_aligned_oos_return_stream_covers_every_test_bar_and_is_opt_in():
    data=snapshot()
    normal=evaluate_walk_forward(data,"SCALP",min_oos_trades=1,folds=3)
    detailed=evaluate_walk_forward(data,"SCALP",min_oos_trades=1,folds=3,
                                   include_return_samples=True)
    assert "oos_aligned_returns" not in normal
    aligned=detailed["oos_aligned_returns"]
    assert len(aligned)==252
    timestamps=[row[0] for row in aligned]
    returns=[row[1] for row in aligned]
    assert timestamps==sorted(timestamps)
    assert len(set(timestamps))==len(timestamps)
    assert all(math.isfinite(value) for value in returns)
    assert any(value==0.0 for value in returns)
    assert detailed["oos_trades"]==len(detailed["oos_return_samples"])


def test_data_sufficiency_requires_allowlisted_source_license_and_dataset(monkeypatch):
    data=snapshot()
    data["source"]="vendor-feed"
    data["source_license_ref"]="contract-2026-001"
    data["provider_dataset_id"]="eurusd-m5-history-v3"
    monkeypatch.delenv("IMI_APPROVED_DATA_SOURCES",raising=False)
    blocked=evaluate_walk_forward(data,"SCALP",min_oos_trades=1,folds=3,
        cost_components={"spread_bps":1,"commission_bps":0.2,"slippage_bps":0.5,"swap_bps":0.1})
    assert blocked["test_data_blocked"] is True
    assert blocked["evidence"]["data_sufficiency"] is False
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES","vendor-feed")
    approved=evaluate_walk_forward(data,"SCALP",min_oos_trades=1,folds=3,
        cost_components={"spread_bps":1,"commission_bps":0.2,"slippage_bps":0.5,"swap_bps":0.1})
    assert approved["test_data_blocked"] is False
    assert approved["evidence"]["data_sufficiency"] is True


@pytest.mark.parametrize("bad_value",[float("nan"),float("inf"),True])
def test_direct_evaluator_rejects_nonfinite_or_boolean_ohlc(bad_value):
    data=snapshot()
    data["candles"][10]["close"]=bad_value
    with pytest.raises(ValueError,match="finite positive"):
        evaluate_walk_forward(data,"SCALP")


@pytest.mark.parametrize("bad_timestamp",[float("nan"),float("inf"),True])
def test_direct_evaluator_rejects_invalid_numeric_timestamps(bad_timestamp):
    data=snapshot()
    data["candles"][10]["timestamp"]=bad_timestamp
    with pytest.raises(ValueError,match="timestamp"):
        evaluate_walk_forward(data,"SCALP")


@pytest.mark.parametrize("bad_cost", [float("nan"), float("inf"), True, -0.1, 100.1])
def test_evaluator_rejects_or_blocks_invalid_cost_components(bad_cost):
    data = snapshot()
    costs = {"spread_bps": 1.0, "commission_bps": 0.5,
             "slippage_bps": 1.0, "swap_bps": 0.5}
    costs["spread_bps"] = bad_cost
    result = evaluate_walk_forward(data, "SCALP", cost_bps=3.0,
                                   min_oos_trades=1, folds=3,
                                   cost_components=costs)
    assert result["economic_costs_complete"] is False
    assert result["evidence"]["net_economic_validity"] is False


def test_evaluator_blocks_cost_component_total_mismatch():
    data = snapshot()
    costs = {"spread_bps": 1.0, "commission_bps": 0.5,
             "slippage_bps": 1.0, "swap_bps": 0.5}
    result = evaluate_walk_forward(data, "SCALP", cost_bps=2.0,
                                   min_oos_trades=1, folds=3,
                                   cost_components=costs)
    assert result["economic_costs_complete"] is False
    assert result["evidence"]["net_economic_validity"] is False


@pytest.mark.parametrize("bad_total", [True, float("nan"), float("inf")])
def test_evaluator_rejects_boolean_or_nonfinite_total_cost(bad_total):
    with pytest.raises(ValueError, match="total cost_bps"):
        evaluate_walk_forward(snapshot(), "SCALP", cost_bps=bad_total)
