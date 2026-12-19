from __future__ import annotations
from dataclasses import asdict, dataclass
from datetime import datetime
from math import sqrt, isfinite
from statistics import mean, pstdev
from typing import Any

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
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0:
                raise ValueError(f"Invalid {key} at candle {i}")
        if c["high"]<max(c["open"],c["close"],c["low"]) or c["low"]>min(c["open"],c["close"],c["high"]):
            raise ValueError(f"Invalid OHLC range at candle {i}")
        ts=c.get("timestamp")
        if isinstance(ts,(int,float)) and not isinstance(ts,bool) and isfinite(ts):
            ts_order=float(ts)
        elif isinstance(ts,str):
            try:
                parsed_ts=datetime.fromisoformat(ts.replace("Z","+00:00"))
                if parsed_ts.tzinfo is None or parsed_ts.utcoffset() is None:raise ValueError("timezone offset required")
                ts_order=parsed_ts.timestamp()
            except ValueError as exc:
                raise ValueError(f"Invalid timezone-aware candle timestamp at {i}") from exc
        else:
            raise ValueError(f"Invalid candle timestamp at {i}")
        if previous is not None and ts_order<=previous:
            raise ValueError("Candles must have strictly increasing timestamps")
        previous=ts_order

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

def _returns(candles,family,params,start,end,cost_bps,hold_bars):
    closes=[float(c["close"]) for c in candles]
    outcomes=[]
    # Signal at close i; enter at next open; exit after family-specific hold bars.
    # Trades do not overlap. end is exclusive, including the exit candle.
    upper=min(end-hold_bars,len(candles)-hold_bars)
    for i in range(max(start,params[1]),upper,hold_bars):
        direction=_signal(closes,i,params[0],params[1],family)
        if not direction:continue
        entry=candles[i+1]["open"]
        exit_price=candles[i+hold_bars]["close"]
        gross=direction*(float(exit_price)/float(entry)-1)
        outcomes.append(gross-(cost_bps/10000.0))
    return outcomes

def _hac_tstat(values,max_lag=5):
    n=len(values)
    if n<2:return None
    mu=mean(values); centered=[x-mu for x in values]
    long_run=sum(x*x for x in centered)/n
    for lag in range(1,min(max_lag,n-1)+1):
        covariance=sum(centered[i]*centered[i-lag] for i in range(lag,n))/n
        long_run+=2*(1-lag/(max_lag+1))*covariance
    if long_run<=0:return None
    return mu/sqrt(long_run/n)

def _drawdown(returns):
    equity=peak=1.0; worst=0.0
    for value in returns:
        equity*=1+value; peak=max(peak,equity)
        if peak:worst=max(worst,(peak-equity)/peak)
    return worst

def evaluate_walk_forward(snapshot:dict[str,Any],family:str,cost_bps:float=2.0,
                          min_oos_trades:int=30,folds:int=3,
                          cost_components:dict[str,float]|None=None,
                          parameter_candidates:tuple[tuple[int,int],...]|None=None)->dict:
    family=family.upper()
    if family not in FAMILIES:raise ValueError("Unknown research family")
    if isinstance(cost_bps,bool) or not isinstance(cost_bps,(int,float)) or not isfinite(cost_bps) or cost_bps<0 or cost_bps>400:
        raise ValueError("total cost_bps must be between 0 and 400")
    candles=snapshot.get("candles",[]); _validate(candles)
    if not all(snapshot.get(k) for k in ("symbol","timeframe","source","source_timestamp","snapshot_id")):
        raise ValueError("Snapshot symbol, timeframe and provenance are required")
    try:
        parsed=datetime.fromisoformat(str(snapshot["source_timestamp"]).replace("Z","+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:raise ValueError("timezone offset is required")
    except ValueError as exc:
        raise ValueError("source_timestamp must be timezone-aware ISO-8601") from exc
    n=len(candles); block=max(20,n//(folds+2)); all_oos=[]; selected=[]
    hold=HOLD_BARS[family]; grid=parameter_candidates or PARAMETER_GRID[family]
    if not grid or len(grid)>64 or any(not isinstance(p,tuple) or len(p)!=2 or type(p[0]) is not int or type(p[1]) is not int or p[0]<2 or p[0]>=p[1] or p[1]>150 for p in grid):
        raise ValueError("Parameter candidate set is invalid or exceeds 64 candidates")
    for fold in range(folds):
        train_end=block*(fold+2)
        test_start=train_end
        test_end=min(test_start+block,n)
        if test_end-test_start<=hold+10:continue
        ranked=[]
        for params in grid:
            train=_returns(candles,family,params,max(params[1],0),train_end,cost_bps,hold)
            ranked.append((sum(train),params))
        best=max(ranked,key=lambda x:x[0])[1]
        selected.append({"fast":best[0],"slow":best[1]})
        all_oos.extend(_returns(candles,family,best,test_start,test_end,cost_bps,hold))
    baseline=[]
    for fold in range(folds):
        start=block*(fold+2)
        end=min(start+block,n)
        for i in range(start,end-hold,hold):
            baseline.append((float(candles[i+hold]["close"])/float(candles[i+1]["open"])-1)-cost_bps/10000)
    gross=sum(all_oos)+(len(all_oos)*cost_bps/10000)
    net=sum(all_oos); cost=len(all_oos)*cost_bps/10000
    wins=[x for x in all_oos if x>0]; losses=[x for x in all_oos if x<0]
    pf=(sum(wins)/abs(sum(losses))) if losses and sum(losses)!=0 else None
    sd=pstdev(all_oos) if len(all_oos)>1 else 0
    sharpe=(mean(all_oos)/sd*sqrt(len(all_oos))) if sd>0 else None
    enough=len(all_oos)>=min_oos_trades; positive=net>0
    baseline_net=sum(baseline); hac_t=_hac_tstat(all_oos)
    statistical_screen=(len(all_oos)>=50 and hac_t is not None and hac_t>=2.8)
    required_costs=("spread_bps","commission_bps","slippage_bps","swap_bps")
    costs_complete=False
    if cost_components is not None:
        if not isinstance(cost_components,dict):
            raise ValueError("cost_components must be an object")
        if all(key in cost_components for key in required_costs):
            normalized_costs={}
            for key in required_costs:
                value=cost_components[key]
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<0:
                    raise ValueError(f"{key} must be finite and non-negative")
                normalized_costs[key]=float(value)
            component_total=sum(normalized_costs.values())
            if abs(component_total-float(cost_bps))>1e-6:
                raise ValueError("cost_bps must equal the sum of spread, commission, slippage and swap")
            costs_complete=True
    source_label=str(snapshot["source"]).strip().lower()
    test_data_blocked=(source_label.startswith(("synthetic","test-","fixture","demo")) or "synthetic" in source_label)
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
                "snapshot_id":snapshot["snapshot_id"],"hac_t_statistic":hac_t,
                "cost_bps_round_trip":cost_bps,"cost_components_bps":cost_components,
                "economic_costs_complete":costs_complete,
                "test_data_blocked":test_data_blocked,
                "disclaimer":"Research-only walk-forward estimate; not a live forecast or profitability guarantee."})
    return out
