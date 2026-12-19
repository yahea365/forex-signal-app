"""Single composite Tool Qualification Index (TQI) for frozen research candidates.

The index balances forecast skill, net economics, temporal stability, calibration,
drawdown and signal-supply retention. It is a screening score, never a production
promotion or trade signal.
"""
from __future__ import annotations
from math import isfinite, tanh
from statistics import mean

TQI_VERSION="TQI-1.1"
WEIGHTS={"forecast_skill":30.0,"net_economics":25.0,
         "temporal_stability":15.0,"calibration":15.0,
         "drawdown_control":10.0,"coverage_retention":5.0}


def _number(value,name,minimum=None,maximum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number")
    value=float(value)
    if minimum is not None and value<minimum: raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value>maximum: raise ValueError(f"{name} must be <= {maximum}")
    return value


def calculate_tool_qualification_index(metrics:dict)->dict:
    """Return one comparable score and explicit pass/fail gates for a frozen candidate."""
    if not isinstance(metrics,dict): raise ValueError("metrics must be an object")
    n=metrics.get("oos_sample_size")
    if isinstance(n,bool) or not isinstance(n,int) or n<0: raise ValueError("oos_sample_size must be a non-negative integer")
    candidate_trades=metrics.get("candidate_oos_trade_count")
    incumbent_trades=metrics.get("incumbent_oos_trade_count")
    for value,name in ((candidate_trades,"candidate_oos_trade_count"),(incumbent_trades,"incumbent_oos_trade_count")):
        if isinstance(value,bool) or not isinstance(value,int) or not 0<=value<=n:
            raise ValueError(f"{name} must be an integer between 0 and oos_sample_size")
    brier_base=_number(metrics.get("baseline_brier"),"baseline_brier",0,1)
    brier_candidate=_number(metrics.get("candidate_brier"),"candidate_brier",0,1)
    baseline_net=_number(metrics.get("baseline_net_expectancy_bps"),"baseline_net_expectancy_bps")
    candidate_net=_number(metrics.get("candidate_net_expectancy_bps"),"candidate_net_expectancy_bps")
    calibration=_number(metrics.get("calibration_error"),"calibration_error",0,1)
    drawdown=_number(metrics.get("max_drawdown_pct"),"max_drawdown_pct",0,100)
    folds=metrics.get("fold_net_improvements_bps")
    if not isinstance(folds,list) or len(folds)<2:
        raise ValueError("fold_net_improvements_bps must contain at least two chronological OOS folds")
    fold_values=[_number(x,f"fold_net_improvements_bps[{i}]") for i,x in enumerate(folds)]
    costs=metrics.get("all_trading_costs_included") is True
    leakage=metrics.get("leakage_and_overlap_checked") is True
    prereg=bool(str(metrics.get("preregistration_id") or "").strip())
    snapshot=bool(str(metrics.get("data_snapshot_id") or "").strip())
    forecast_skill=max(0.0,min(1.0,(brier_base-brier_candidate)/max(brier_base,1e-12)))
    net_score=0.5+0.5*tanh((candidate_net-baseline_net)/20.0)
    stability=sum(x>0 for x in fold_values)/len(fold_values)
    calibration_score=max(0.0,1.0-calibration/0.25)
    drawdown_score=max(0.0,1.0-drawdown/20.0)
    candidate_coverage=candidate_trades/n if n else 0.0
    incumbent_coverage=incumbent_trades/n if n else 0.0
    coverage_retention=min(1.0,candidate_trades/incumbent_trades) if incumbent_trades else 0.0
    components={
        "forecast_skill":round(100*forecast_skill,2),
        "net_economics":round(100*net_score,2),
        "temporal_stability":round(100*stability,2),
        "calibration":round(100*calibration_score,2),
        "drawdown_control":round(100*drawdown_score,2),
        "coverage_retention":round(100*coverage_retention,2),
    }
    score=round(sum(components[k]*WEIGHTS[k]/100 for k in WEIGHTS),2)
    gates={
        "minimum_oos_sample":n>=100,
        "trading_costs_included":costs,
        "leakage_and_overlap_checked":leakage,
        "preregistered":prereg,
        "source_snapshot_identified":snapshot,
        "candidate_has_oos_trades":candidate_trades>0,
        "incumbent_has_oos_trades":incumbent_trades>0,
        "positive_net_expectancy":candidate_net>0,
        "beats_incumbent_net_expectancy":candidate_net>baseline_net,
        "temporal_stability":stability>=2/3,
        "forecast_skill_positive":brier_candidate<brier_base,
        "drawdown_within_screening_limit":drawdown<20.0,
    }
    passed=all(gates.values())
    if not costs or not leakage or not prereg or not snapshot:
        status="BLOCKED_MISSING_EVIDENCE"
    elif n<100:
        status="INSUFFICIENT_OOS_SAMPLE"
    elif not passed:
        status="NOT_QUALIFIED"
    elif score>=75:
        status="QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW"
    else:
        status="PROMISING_BUT_BELOW_REVIEW_SCORE"
    return {
        "index":"TOOL_QUALIFICATION_INDEX","version":TQI_VERSION,
        "score_0_to_100":score,"components":components,"weights_pct":WEIGHTS,
        "hard_gates":gates,"all_gates_passed":passed,"status":status,
        "sample":{"oos":n,"candidate_trades":candidate_trades,"incumbent_trades":incumbent_trades,
            "candidate_coverage_pct":round(100*candidate_coverage,2),
            "incumbent_coverage_pct":round(100*incumbent_coverage,2),
            "folds":len(fold_values),"positive_folds":sum(x>0 for x in fold_values)},
        "comparison":{"baseline_brier":brier_base,"candidate_brier":brier_candidate,
            "baseline_net_expectancy_bps":baseline_net,"candidate_net_expectancy_bps":candidate_net,
            "mean_fold_net_improvement_bps":round(mean(fold_values),4),
            "coverage_retention_ratio":round(coverage_retention,4)},
        "policy":{"operational_promotion":"DISABLED","automatic_tool_switch":"DISABLED",
            "signal_generation":"DISABLED","trade_execution":"DISABLED",
            "interpretation":"A compact research screening index, not proof of future profitability. Coverage retention is relative to the incumbent, not a target signal count."},
    }
