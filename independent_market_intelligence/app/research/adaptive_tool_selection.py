"""Evidence-gated, session-conditioned challenger selection.

This module nominates research challengers for independent review only. It never
changes an operational strategy, model, threshold, or signal-generation path.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime
from math import sqrt, isfinite, comb
from statistics import NormalDist, mean, stdev
from typing import Any

FIELDS=("family","symbol","session","market_regime_at_issue","timeframe")

def _holm(values):
    ordered=sorted(values.items(), key=lambda item:item[1])
    out={}; running=0.0; count=len(ordered)
    for rank,(key,p) in enumerate(ordered):
        running=max(running,min(1.0,(count-rank)*p))
        out[key]=running
    return out

def recommend_session_tool_challengers(observations:list[dict[str,Any]],
        min_sample:int=100,min_folds:int=3,min_improvement_bps:float=0.25)->dict:
    if not isinstance(observations,list): raise ValueError("observations must be a list")
    if isinstance(min_sample,bool) or not isinstance(min_sample,int) or min_sample<30:
        raise ValueError("min_sample must be an integer of at least 30")
    if isinstance(min_folds,bool) or not isinstance(min_folds,int) or min_folds<2:
        raise ValueError("min_folds must be an integer of at least 2")
    if isinstance(min_improvement_bps,bool) or not isinstance(min_improvement_bps,(int,float)) or not isfinite(float(min_improvement_bps)) or min_improvement_bps<0:
        raise ValueError("min_improvement_bps must be finite and non-negative")
    groups=defaultdict(lambda:defaultdict(dict))
    ignored={"not_oos":0,"missing_preregistration_or_snapshot":0,"incomplete":0,"duplicate_case_tool":0,"mismatched_case_provenance":0}
    for i,row in enumerate(observations):
        if not isinstance(row,dict): raise ValueError(f"observation {i} must be an object")
        role=str(row.get("tool_role") or "").upper()
        if role not in {"CHAMPION","CHALLENGER"}:
            ignored["incomplete"]+=1; continue
        if row.get("is_oos") is not True:
            ignored["not_oos"]+=1; continue
        if not row.get("preregistration_id") or not row.get("data_snapshot_id"):
            ignored["missing_preregistration_or_snapshot"]+=1; continue
        case=str(row.get("evaluation_case_id") or "").strip()
        tool=str(row.get("tool_id") or "").strip().upper()
        net=row.get("net_return_bps"); fold=str(row.get("oos_fold_id") or "").strip()
        closed=row.get("closed_at")
        if not case or not tool or not fold or isinstance(net,bool) or not isinstance(net,(int,float)) or not isfinite(float(net)) or not isinstance(closed,str):
            ignored["incomplete"]+=1; continue
        try:
            dt=datetime.fromisoformat(closed.replace("Z","+00:00"))
            if dt.tzinfo is None or dt.utcoffset() is None: raise ValueError()
        except ValueError as exc:
            raise ValueError(f"observation {i} closed_at must be timezone-aware ISO-8601") from exc
        context=[]
        for field in FIELDS:
            value=str(row.get(field) or "").strip().upper()
            if not value: raise ValueError(f"observation {i} requires {field}")
            context.append(value)
        key=tuple(context)
        if case in groups[key][(role,tool)]:
            ignored["duplicate_case_tool"]+=1; continue
        groups[key][(role,tool)][case]={"net":float(net),"fold":fold,"snapshot":str(row["data_snapshot_id"])}
    reports=[]
    global_pvalues={}
    for context,records in sorted(groups.items()):
        champions=sorted(t for role,t in records if role=="CHAMPION")
        challengers=sorted(t for role,t in records if role=="CHALLENGER")
        if len(champions)!=1:
            reports.append({"context":dict(zip(FIELDS,context)),"status":"BLOCKED_AMBIGUOUS_OR_MISSING_CHAMPION","champion_count":len(champions),"challengers":[],"operational_switch_authorized":False})
            continue
        champion=records[("CHAMPION",champions[0])]
        candidates=[]; pvalues={}
        for tool in challengers:
            challenger=records[("CHALLENGER",tool)]
            common=set(champion)&set(challenger)
            matched=sorted(k for k in common if champion[k]["fold"]==challenger[k]["fold"] and champion[k]["snapshot"]==challenger[k]["snapshot"])
            ignored["mismatched_case_provenance"]+=len(common)-len(matched)
            diffs=[challenger[k]["net"]-champion[k]["net"] for k in matched]
            n=len(diffs); folds=sorted({challenger[k]["fold"] for k in matched})
            fold_means={f:mean([challenger[k]["net"]-champion[k]["net"] for k in matched if challenger[k]["fold"]==f]) for f in folds}
            delta=mean(diffs) if diffs else None
            se=stdev(diffs)/sqrt(n) if n>1 and stdev(diffs)>0 else None
            positive=sum(value>0 for value in diffs)
            negative=sum(value<0 for value in diffs)
            non_tied=positive+negative
            if non_tied==0:
                p=1.0
            elif non_tied<=2000:
                p=sum(comb(non_tied,k) for k in range(positive,non_tied+1))/(2**non_tied)
            else:
                z=(positive-non_tied/2-0.5)/sqrt(non_tied/4)
                p=1-NormalDist().cdf(z)
            pvalues[tool]=p
            family_test_key="|".join(context)+"::"+tool
            global_pvalues[family_test_key]=p
            candidate_mean=mean([challenger[k]["net"] for k in matched]) if matched else None
            incumbent_mean=mean([champion[k]["net"] for k in matched]) if matched else None
            candidates.append({"tool_id":tool,"matched_oos_cases":n,"oos_folds":folds,
                "mean_challenger_net_bps":candidate_mean,"mean_champion_net_bps":incumbent_mean,
                "mean_paired_improvement_bps":delta,"paired_standard_error_bps":se,
                "one_sided_p_value":p,"paired_test":"EXACT_ONE_SIDED_SIGN_TEST","fold_mean_improvements_bps":fold_means,
                "sample_sufficient":n>=min_sample and len(folds)>=min_folds,
                "temporal_consistency":bool(fold_means) and all(v>0 for v in fold_means.values()),
                "positive_net_expectancy":candidate_mean is not None and candidate_mean>0,
                "minimum_improvement_met":delta is not None and delta>=min_improvement_bps,
                "operational_switch_authorized":False})
        for item in candidates:
            item["_holm_family_test_key"]="|".join(context)+"::"+item["tool_id"]
        candidates.sort(key=lambda x:(x["shadow_review_eligible"],x["mean_paired_improvement_bps"] if x["mean_paired_improvement_bps"] is not None else float("-inf")),reverse=True)
        reports.append({"context":dict(zip(FIELDS,context)),"status":"CHALLENGERS_EVALUATED",
            "champion_tool_id":champions[0],"challengers":candidates,
            "review_candidate":next((x["tool_id"] for x in candidates if x["shadow_review_eligible"]),None),
            "operational_switch_authorized":False})
    # Correct across every observed context/tool comparison in this analysis batch,
    # not separately within each session/regime. Unrun hypotheses cannot be inferred
    # from observations; a complete preregistered family is still required for final claims.
    globally_adjusted=_holm(global_pvalues)
    for report in reports:
        for item in report.get("challengers",[]):
            key=item.pop("_holm_family_test_key")
            adjusted=globally_adjusted[key]
            item["holm_adjusted_p_value"]=adjusted
            item["statistical_improvement_supported"]=adjusted<0.05
            item["shadow_review_eligible"]=all((item["sample_sufficient"],item["temporal_consistency"],
                item["positive_net_expectancy"],item["minimum_improvement_met"],item["statistical_improvement_supported"]))
            item["status"]="READY_FOR_INDEPENDENT_REVIEW" if item["shadow_review_eligible"] else "INSUFFICIENT_OR_UNCONFIRMED_EVIDENCE"
        report["challengers"].sort(key=lambda x:(x.get("shadow_review_eligible",False),
            x.get("mean_paired_improvement_bps") if x.get("mean_paired_improvement_bps") is not None else float("-inf")),reverse=True)
        report["review_candidate"]=next((x["tool_id"] for x in report.get("challengers",[]) if x.get("shadow_review_eligible")),None)
    return {"mode":"PREREGISTERED_SESSION_CONDITIONED_CHALLENGER_RESEARCH","contexts":reports,
        "context_count":len(reports),"minimum_matched_oos_cases":min_sample,
        "minimum_positive_oos_folds":min_folds,"minimum_mean_improvement_bps":float(min_improvement_bps),
        "ignored_records":ignored,
        "multiple_testing":"HOLM_BONFERRONI_ACROSS_ALL_OBSERVED_CONTEXT_TOOL_TESTS_IN_THIS_BATCH",
        "multiple_testing_test_count":len(global_pvalues),
        "multiple_testing_limitation":"UNRUN_HYPOTHESES_ARE_NOT_INFERRED; FINAL_CONFIRMATORY_CLAIMS_REQUIRE A COMPLETE PREREGISTERED_FAMILY INCLUDING PENDING TESTS",
        "review_only":True,"operational_switch_authorized":False,"automatic_model_update":False,
        "limitations":["Matched OOS cases and chronological folds must be genuinely independent.",
        "Preregistration and snapshot IDs are references, not independent authentication.",
        "Statistical screening is not proof of future profitability or causal superiority.",
        "Independent review and a separate release decision are required before operational change."]}
