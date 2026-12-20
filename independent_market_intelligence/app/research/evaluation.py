from __future__ import annotations
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from math import sqrt, log, isfinite
import os
from statistics import mean, pstdev
from typing import Any
from app.research.dependence import dependence_diagnostics
from app.research.bootstrap import moving_block_bootstrap_mean
from app.research.multiple_testing import adjust_pvalues
from app.research.regimes import fit_gaussian_hmm
from app.research.volatility import fit_garch11, fit_local_level_kalman
from app.research.spectral import signal_processing_diagnostics
from app.research.supervised import evaluate_supervised_models
from app.research.changepoint import bayesian_online_changepoint

FAMILIES=("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")
PARAMETER_GRID={
    "SCALP":((3,6),(4,8),(5,10),(6,12)),
    "SWING":((5,12),(8,18),(10,24),(12,30)),
    "MULTI_DAY":((10,30),(15,45),(20,60),(25,75)),
    "FUTURE_TURNING_POINT":((3,8),(4,10),(5,12),(6,15)),
}
HOLD_BARS={"SCALP":1,"SWING":3,"MULTI_DAY":12,"FUTURE_TURNING_POINT":3}

@dataclass(frozen=True)
class EvaluationResult:
    family:str
    symbol:str
    timeframe:str
    bars:int
    hold_bars:int
    folds:int
    candidate_count:int
    selected_parameters:list[dict[str,int]]
    oos_trades:int
    gross_return:float
    estimated_cost:float
    net_return:float
    win_rate:float|None
    profit_factor:float|None
    sharpe_per_trade:float|None
    max_drawdown:float
    baseline_net_return:float
    evidence:dict[str,bool]
    gate_reasons:list[str]
    status:str

def _validate(candles):
    if len(candles)<120:
        raise ValueError("At least 120 OHLC candles are required for walk-forward research")
    previous=None
    for i,c in enumerate(candles):
        for key in ("open","high","low","close"):
            value=c.get(key)
            if type(value) not in (int,float) or not isfinite(value) or value<=0:
                raise ValueError(f"Invalid finite positive {key} at candle {i}")
        if c["high"]<max(c["open"],c["close"],c["low"]) or c["low"]>min(c["open"],c["close"],c["high"]):
            raise ValueError(f"Invalid OHLC range at candle {i}")
        ts=c.get("timestamp")
        if type(ts) in (int,float) and isfinite(ts):
            ts_order=float(ts)
        elif isinstance(ts,str):
            try:
                parsed_ts=datetime.fromisoformat(ts.replace("Z","+00:00"))
                if parsed_ts.tzinfo is None:raise ValueError("timezone offset required")
                ts_order=parsed_ts.timestamp()
            except ValueError as exc:
                raise ValueError(f"Invalid timezone-aware candle timestamp at {i}") from exc
        else:
            raise ValueError(f"Invalid candle timestamp at {i}")
        if previous is not None and ts_order<=previous:
            raise ValueError("Candles must have strictly increasing timestamps")
        previous=ts_order
    return previous

def _signal(closes,index,fast,slow,family):
    if index<slow:return 0
    f=mean(closes[index-fast+1:index+1])
    s=mean(closes[index-slow+1:index+1])
    if family=="FUTURE_TURNING_POINT":
        prior=closes[index-2]-closes[index-5]
        recent=closes[index]-closes[index-2]
        return 1 if prior<0<recent else (-1 if prior>0>recent else 0)
    if family=="SCALP":
        momentum=closes[index]/closes[index-3]-1
        return 1 if f>s and momentum>0 else (-1 if f<s and momentum<0 else 0)
    return 1 if closes[index]>f>s else (-1 if closes[index]<f<s else 0)

def _timestamp_epoch(value):
    if isinstance(value, (int, float)):
        return float(value)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.timestamp()


def _return_observations(candles,family,params,start,end,cost_bps,hold_bars):
    closes=[float(c["close"]) for c in candles]
    outcomes=[]
    upper=min(end-hold_bars,len(candles)-hold_bars)
    for i in range(max(start,params[1]),upper,hold_bars):
        direction=_signal(closes,i,params[0],params[1],family)
        if not direction:continue
        entry=float(candles[i+1]["open"])
        exit_price=float(candles[i+hold_bars]["close"])
        gross=direction*(exit_price/entry-1)
        ts=candles[i+1]["timestamp"]
        epoch = _timestamp_epoch(ts)
        cluster=datetime.fromtimestamp(epoch,timezone.utc).date().isoformat()
        outcomes.append((gross-(cost_bps/10000.0),cluster,epoch,i+1))
    return outcomes

def _returns(candles,family,params,start,end,cost_bps,hold_bars):
    return [value for value,_,_,_ in _return_observations(
        candles,family,params,start,end,cost_bps,hold_bars)]

def _drawdown(returns):
    equity=peak=1.0; worst=0.0
    for value in returns:
        equity*=1+value; peak=max(peak,equity)
        if peak:worst=max(worst,(peak-equity)/peak)
    return worst

def evaluate_walk_forward(snapshot:dict[str,Any],family:str,cost_bps:float=2.0,
                          min_oos_trades:int=30,folds:int=3,
                          cost_components:dict[str,float]|None=None,
                          parameter_candidates:tuple[tuple[int,int],...]|None=None,
                          include_return_samples:bool=False)->dict:
    family=family.upper()
    if family not in FAMILIES:raise ValueError("Unknown research family")
    if isinstance(cost_bps,bool) or not isinstance(cost_bps,(int,float)) or not isfinite(cost_bps) or cost_bps<0 or cost_bps>400:
        raise ValueError("total cost_bps must be between 0 and 400")
    if not isinstance(folds,int) or folds<2 or folds>8:
        raise ValueError("folds must be between 2 and 8")
    if not isinstance(min_oos_trades,int) or min_oos_trades<1:
        raise ValueError("min_oos_trades must be positive")
    candles=snapshot.get("candles",[]); last_candle_timestamp=_validate(candles)
    if not all(snapshot.get(k) for k in ("symbol","timeframe","source","source_timestamp","snapshot_id")):
        raise ValueError("Snapshot symbol, timeframe and provenance are required")
    try:
        parsed=datetime.fromisoformat(str(snapshot["source_timestamp"]).replace("Z","+00:00"))
        if parsed.tzinfo is None:raise ValueError("timezone offset is required")
    except ValueError as exc:
        raise ValueError("source_timestamp must be timezone-aware ISO-8601") from exc
    if parsed.timestamp()<last_candle_timestamp:
        raise ValueError("source_timestamp cannot precede the latest candle timestamp")
    n=len(candles); block=max(20,n//(folds+2)); all_oos=[]; oos_clusters=[]; selected=[]
    aligned_oos_returns={}
    hold=HOLD_BARS[family]; grid=parameter_candidates or PARAMETER_GRID[family]
    if not grid or len(grid)>64 or any(not isinstance(p,tuple) or len(p)!=2 or p[0]<2 or p[0]>=p[1] or p[1]>150 for p in grid):
        raise ValueError("Parameter candidate set is invalid or exceeds 64 candidates")
    if len(set(grid))!=len(grid):
        raise ValueError("Parameter candidate set must not contain duplicates")
    candidate_oos={params:[] for params in grid}
    candidate_oos_records={params:[] for params in grid}
    regime_diagnostics=[]
    temporal_fold_boundaries=[]
    fold_oos_summaries=[]
    for fold in range(folds):
        train_end=block*(fold+2); test_start=train_end; test_end=min(test_start+block,n)
        if test_end-test_start<=hold+10:continue
        latest_train_signal_origin=train_end-hold-1
        latest_train_label_end_index=latest_train_signal_origin+hold
        first_oos_signal_origin=test_start
        first_oos_entry_index=test_start+1
        purge_gap_origins=first_oos_signal_origin-latest_train_signal_origin-1
        if latest_train_label_end_index>=first_oos_signal_origin or purge_gap_origins<hold:
            raise ValueError("walk-forward training labels overlap OOS or purge gap is insufficient")
        temporal_fold_boundaries.append({
            "fold":fold,
            "train_end_index_exclusive":train_end,
            "latest_possible_train_signal_origin":latest_train_signal_origin,
            "latest_train_label_end_index":latest_train_label_end_index,
            "first_oos_signal_origin":first_oos_signal_origin,
            "first_oos_entry_index":first_oos_entry_index,
            "test_end_index_exclusive":test_end,
            "purge_gap_observations":purge_gap_origins,
            "label_overlap":False,
            "verified":True,
        })
        # Fit the hidden-state model on training returns only. Its posterior is
        # diagnostic context and never votes on or blocks the strategy result.
        training_returns_all=[
            log(float(candles[i]["close"])/float(candles[i-1]["close"]))
            for i in range(1,train_end)
        ]
        # Bound the research fit window while preserving the latest contiguous
        # training segment; no OOS observation is used by any fitted model.
        training_returns=training_returns_all[-10000:]
        try:
            regime=fit_gaussian_hmm(training_returns,states=2)
        except ValueError as exc:
            regime={"status":"UNAVAILABLE","reason":str(exc)}
        try:
            garch=fit_garch11(training_returns)
        except ValueError as exc:
            garch={"status":"UNAVAILABLE","reason":str(exc)}
        try:
            state_space=fit_local_level_kalman(training_returns)
        except ValueError as exc:
            state_space={"status":"UNAVAILABLE","reason":str(exc)}
        try:
            spectral=signal_processing_diagnostics(training_returns[-2048:])
        except ValueError as exc:
            spectral={"status":"UNAVAILABLE","reason":str(exc)}
        try:
            supervised=evaluate_supervised_models(training_returns,horizon=3,lookback=12)
        except ValueError as exc:
            supervised={"status":"UNAVAILABLE","reason":str(exc)}
        try:
            changepoint=bayesian_online_changepoint(
                training_returns,expected_run_length=200,max_run_length=300)
        except ValueError as exc:
            changepoint={"status":"UNAVAILABLE","reason":str(exc)}
        regime_diagnostics.append({"fold":fold,"training_end_index_exclusive":train_end,
                                   "training_observations_available":len(training_returns_all),
                                   "fit_window_observations":len(training_returns),
                                   "model":regime,"garch":garch,"state_space":state_space,
                                   "signal_processing":spectral,"supervised_models":supervised,
                                   "bayesian_changepoint":changepoint})
        ranked=[]
        for params in grid:
            train=_returns(candles,family,params,max(params[1],0),train_end,cost_bps,hold)
            ranked.append((sum(train),params))
        best=max(ranked,key=lambda x:x[0])[1]
        selected.append({"fast":best[0],"slow":best[1]})
        observations=_return_observations(candles,family,best,test_start,test_end,cost_bps,hold)
        fold_values=[value for value,_,_,_ in observations]
        fold_oos_summaries.append({
            "fold": fold,
            "test_start_index": test_start,
            "test_end_index_exclusive": test_end,
            "selected_parameters": {"fast": best[0], "slow": best[1]},
            "oos_trade_count": len(fold_values),
            "net_return_sum": sum(fold_values),
            "mean_net_return": mean(fold_values) if fold_values else None,
            "win_rate": sum(value > 0 for value in fold_values) / len(fold_values) if fold_values else None,
            "positive_outcomes": sum(value > 0 for value in fold_values),
            "negative_outcomes": sum(value < 0 for value in fold_values),
            "flat_outcomes": sum(value == 0 for value in fold_values),
            "interpretation": "DESCRIPTIVE_FOLD_RESULT_NOT_INDEPENDENT_CONFIRMATION",
        })
        fold_aligned={_timestamp_epoch(candles[i]["timestamp"]):0.0
                      for i in range(test_start,test_end)}
        for value,cluster,epoch,_bar_index in observations:
            all_oos.append(value)
            oos_clusters.append(cluster)
            if epoch not in fold_aligned:
                raise ValueError("OOS trade timestamp is outside its common test fold")
            fold_aligned[epoch] += value
        if set(aligned_oos_returns).intersection(fold_aligned):
            raise ValueError("walk-forward OOS folds contain overlapping timestamps")
        aligned_oos_returns.update(fold_aligned)
        # Test every pre-declared candidate on the same untouched fold. Holm
        # correction below controls family-wise error across this search grid.
        for candidate in grid:
            candidate_observations=_return_observations(
                candles,family,candidate,test_start,test_end,cost_bps,hold)
            candidate_oos[candidate].extend(value for value,_,_,_ in candidate_observations)
            for value,cluster,epoch,bar_index in candidate_observations:
                gross_bps=(value+cost_bps/10000.0)*10000.0
                candidate_oos_records[candidate].append({
                    "fold":fold,
                    "bar_index":bar_index,
                    "timestamp":candles[bar_index]["timestamp"],
                    "gross_return_bps":gross_bps,
                    "net_return_bps":value*10000.0,
                    "date_cluster":cluster,
                })
    baseline=[]
    for fold in range(folds):
        start=block*(fold+2); end=min(start+block,n)
        for i in range(start,end-hold,hold):
            baseline.append((float(candles[i+hold]["close"])/float(candles[i+1]["open"])-1)-cost_bps/10000)
    gross=sum(all_oos)+(len(all_oos)*cost_bps/10000)
    net=sum(all_oos); cost=len(all_oos)*cost_bps/10000
    wins=[x for x in all_oos if x>0]; losses=[x for x in all_oos if x<0]
    pf=(sum(wins)/abs(sum(losses))) if losses and sum(losses)!=0 else None
    sd=pstdev(all_oos) if len(all_oos)>1 else 0
    sharpe=(mean(all_oos)/sd*sqrt(len(all_oos))) if sd>0 else None
    dependence=dependence_diagnostics(all_oos,oos_clusters) if len(all_oos)>=2 else {
        "observations":len(all_oos),"effective_sample_size":float(len(all_oos)),
        "temporal_design_effect":1.0,"cluster_design_effect":1.0,
        "combined_design_effect":1.0,"cluster_count":len(set(oos_clusters)),
        "estimated_cluster_icc":0.0,"hac_max_lag":0,
        "autocorrelation":[],"hac_standard_error":None,
        "cluster_robust_standard_error":None,
        "conservative_robust_standard_error":None,
        "dependence_aware_t_statistic":None}
    enough=(len(all_oos)>=min_oos_trades and
            dependence["effective_sample_size"]>=min_oos_trades)
    positive=net>0; baseline_net=sum(baseline)
    robust_t=dependence["dependence_aware_t_statistic"]
    candidate_bootstrap={}
    candidate_p_values=[]
    candidate_keys=[]
    for index,candidate in enumerate(grid):
        values=candidate_oos[candidate]
        key=f"{candidate[0]}:{candidate[1]}"
        if len(values)>=8:
            stats=moving_block_bootstrap_mean(
                values,n_resamples=999,seed=1729+index)
            candidate_bootstrap[key]=stats
            candidate_p_values.append(stats["one_sided_p_value"])
            candidate_keys.append(key)
        else:
            candidate_bootstrap[key]={"method":"not_run","observations":len(values),
                                     "reason":"at least 8 OOS observations required"}
    adjusted=adjust_pvalues(candidate_p_values,"holm")
    adjusted_by_key=dict(zip(candidate_keys,adjusted))
    selected_keys=sorted({f'{item["fast"]}:{item["slow"]}' for item in selected})
    selected_adjusted=[adjusted_by_key.get(key,1.0) for key in selected_keys]
    selected_lower_bounds=[
        candidate_bootstrap[key]["confidence_interval"][0]
        for key in selected_keys
        if key in candidate_bootstrap and "confidence_interval" in candidate_bootstrap[key]
    ]
    selected_holm_p=max(selected_adjusted) if selected_adjusted else 1.0
    # The API evaluates all four research families; Bonferroni across families
    # composes with within-family Holm correction to control overall FWER.
    adjusted_p=min(1.0,selected_holm_p*len(FAMILIES))
    conservative_ci_lower=min(selected_lower_bounds) if selected_lower_bounds else None
    bootstrap_screen=(bool(selected_keys) and len(selected_adjusted)==len(selected_keys)
                      and adjusted_p<=0.05 and conservative_ci_lower is not None
                      and conservative_ci_lower>0)
    statistical_screen=(dependence["effective_sample_size"]>=30 and
                        dependence["cluster_inference_available"] and
                        robust_t is not None and robust_t>=2.8 and bootstrap_screen)
    required_costs=("spread_bps","commission_bps","slippage_bps","swap_bps")
    costs_complete=(
        isinstance(cost_components,dict)
        and all(
            key in cost_components
            and not isinstance(cost_components[key],bool)
            and isinstance(cost_components[key],(int,float))
            and isfinite(cost_components[key])
            and 0 <= cost_components[key] <= 100
            for key in required_costs
        )
        and abs(sum(float(cost_components[key]) for key in required_costs)-float(cost_bps)) <= 1e-9
    )
    source_label=str(snapshot["source"]).strip()
    source_key=source_label.casefold()
    approved_sources={item.strip().casefold() for item in
        os.getenv("IMI_APPROVED_DATA_SOURCES","").split(",") if item.strip()}
    provenance_complete=(
        isinstance(snapshot.get("source_license_ref"),str) and bool(snapshot["source_license_ref"].strip())
        and isinstance(snapshot.get("provider_dataset_id"),str) and bool(snapshot["provider_dataset_id"].strip())
        and source_key in approved_sources
    )
    test_data_blocked=(not provenance_complete or
        source_key.startswith(("synthetic","test-","fixture","demo")) or "synthetic" in source_key)
    evidence={
      "mathematical_validity":True,
      "statistical_validity":statistical_screen,
      "data_sufficiency":len(candles)>=120 and enough and not test_data_blocked,
      "temporal_oos":len(selected)>=2 and enough,
      "net_economic_validity":costs_complete and positive and net>baseline_net
    }
    reasons=[k for k,v in evidence.items() if not v]
    result=EvaluationResult(family,snapshot["symbol"],snapshot["timeframe"],n,hold,len(selected),len(grid),
      selected,len(all_oos),gross,cost,net,(len(wins)/len(all_oos) if all_oos else None),
      pf,sharpe,_drawdown(all_oos),baseline_net,evidence,reasons,
      "RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW" if not reasons else "REJECTED_OR_INSUFFICIENT")
    out=asdict(result)
    out.update({"source":snapshot["source"],"source_timestamp":snapshot["source_timestamp"],
                "snapshot_id":snapshot["snapshot_id"],"hac_t_statistic":robust_t,
                "dependence_diagnostics":dependence,
                "temporal_fold_boundaries":temporal_fold_boundaries,
                "fold_oos_summaries":fold_oos_summaries,
                "fold_summary_semantics":"DESCRIPTIVE_ONLY_NO_FOLD_IS_AN_INDEPENDENT_CONFIRMATORY_STUDY",
                "markov_regime_research":{"status":"RESEARCH_ONLY","folds":regime_diagnostics,
                    "fit_scope":"latest contiguous training window only; no OOS observations enter parameter fitting",
                    "maximum_fit_window_observations":10000,
                    "decision_role":"diagnostic only; not a signal vote or evidence-gate override"},
                "block_bootstrap":{"method":"circular_moving_block_bootstrap","resamples":999,
                    "candidate_results":candidate_bootstrap,"selected_candidate_keys":selected_keys,
                    "selected_candidates_holm_adjusted_p_value":selected_holm_p,
                    "four_family_bonferroni_adjusted_p_value":adjusted_p,
                    "family_hypothesis_count":len(FAMILIES),
                    "conservative_selected_ci_lower":conservative_ci_lower,
                    "familywise_alpha":0.05,"screen_pass":bootstrap_screen,
                    "correction":"Holm within parameter grid, then Bonferroni across all four research families"},
                "cost_bps_round_trip":cost_bps,"cost_components_bps":cost_components,
                "economic_costs_complete":costs_complete,"test_data_blocked":test_data_blocked,
                "disclaimer":"Research-only walk-forward estimate; not a live forecast or profitability guarantee."})
    if include_return_samples:
        out["oos_return_samples"]=list(all_oos)
        out["oos_aligned_returns"]=[[timestamp, aligned_oos_returns[timestamp]]
                                    for timestamp in sorted(aligned_oos_returns)]
        out["candidate_oos_evidence"]=[
            {"fast":candidate[0],"slow":candidate[1],
             "observations":candidate_oos_records[candidate]}
            for candidate in grid
        ]
    return out
