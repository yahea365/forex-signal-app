"""Uncertainty-aware, horizon-normalized comparison of research families."""
from __future__ import annotations

import random
from math import ceil, isfinite, log1p
from statistics import mean

from app.research.multiple_testing import adjust_pvalues


def _block_means(values: list[float], *, resamples: int, seed: int,
                 block_length: int | None = None) -> list[float]:
    n=len(values)
    length=block_length or max(2,ceil(n**(1/3)))
    if not 1<=length<=n:
        raise ValueError("invalid bootstrap block length")
    prefix=[0.0]
    for value in values:
        prefix.append(prefix[-1]+value)
    rng=random.Random(seed)
    draws=[]
    for _ in range(resamples):
        total=0.0; remaining=n
        while remaining:
            take=min(length,remaining)
            start=rng.randrange(n); end=start+take
            if end<=n:
                total+=prefix[end]-prefix[start]
            else:
                total+=(prefix[n]-prefix[start])+prefix[end-n]
            remaining-=take
        draws.append(total/n)
    return draws


def _percentile(values: list[float], probability: float) -> float:
    ordered=sorted(values)
    position=(len(ordered)-1)*probability
    lower=int(position); upper=min(lower+1,len(ordered)-1)
    fraction=position-lower
    return ordered[lower]*(1-fraction)+ordered[upper]*fraction


def compare_research_families(
    return_samples: dict[str,list[float]],
    hold_bars: dict[str,int],
    *,
    n_resamples: int=499,
    seed: int=20261219,
) -> dict:
    """Compare mean net log-return per bar with independent block bootstrap.

    Different holding horizons make per-trade returns incomparable. This
    normalizes each net trade to log-return per held input bar. It still does
    not model portfolio capital usage or cross-family trade overlap.
    """
    if not isinstance(return_samples,dict) or len(return_samples)<2:
        raise ValueError("at least two research families are required")
    if any(not isinstance(family,str) or not family.strip() for family in return_samples):
        raise ValueError("family names must be non-empty strings")
    if not isinstance(hold_bars,dict):
        raise ValueError("hold_bars must be a mapping")
    if not isinstance(n_resamples,int) or isinstance(n_resamples,bool) or not 199<=n_resamples<=5000:
        raise ValueError("n_resamples must be between 199 and 5000")
    if not isinstance(seed,int) or isinstance(seed,bool):
        raise ValueError("seed must be an integer")
    families=sorted(return_samples)
    summaries={}
    distributions={}
    excluded={}
    eligible=[family for family in families
              if family in hold_bars and type(hold_bars[family]) is int and hold_bars[family]>=1]
    for family in families:
        if family not in eligible:
            excluded[family]="missing valid holding horizon"
            continue
        if not isinstance(return_samples[family],(list,tuple)):
            excluded[family]="returns must be a list or tuple of numeric observations"
            continue
        try:
            raw=[float(value) for value in return_samples[family]]
        except (TypeError,ValueError,OverflowError):
            excluded[family]="returns are not a finite numeric sequence"
            continue
        if len(raw)<8:
            excluded[family]="fewer than 8 OOS trades"
            continue
        if any(not isfinite(value) or value<=-1 for value in raw):
            excluded[family]="non-finite return or return <= -100%"
            continue
    eligible=[family for family in eligible if family not in excluded]
    if len(eligible)<2:
        raise ValueError("fewer than two families have enough valid OOS returns for comparison")
    families=eligible
    for index,family in enumerate(families):
        raw=[float(value) for value in return_samples[family]]
        per_bar=[log1p(value)/hold_bars[family] for value in raw]
        draws=_block_means(per_bar,resamples=n_resamples,seed=seed+index)
        distributions[family]=draws
        summaries[family]={
            "oos_trades":len(raw),
            "hold_bars":hold_bars[family],
            "bootstrap_block_length":max(2,ceil(len(per_bar)**(1/3))),
            "mean_net_log_return_per_bar":mean(per_bar),
            "confidence_interval_95":[_percentile(draws,0.025),_percentile(draws,0.975)],
            "bootstrap_standard_error":(
                sum((value-mean(draws))**2 for value in draws)/len(draws)
            )**0.5,
        }

    pairs=[]
    raw_p=[]
    for i,left in enumerate(families):
        for right in families[i+1:]:
            observed=summaries[left]["mean_net_log_return_per_bar"]-summaries[right]["mean_net_log_return_per_bar"]
            null_differences=[
                (a-summaries[left]["mean_net_log_return_per_bar"])-
                (b-summaries[right]["mean_net_log_return_per_bar"])
                for a,b in zip(distributions[left],distributions[right])
            ]
            raw_differences=[a-b for a,b in zip(distributions[left],distributions[right])]
            p=(1+sum(abs(value)>=abs(observed) for value in null_differences))/(n_resamples+1)
            raw_p.append(p)
            pairs.append({"family_a":left,"family_b":right,
                "observed_difference_per_bar":observed,
                "difference_ci_95":[_percentile(raw_differences,0.025),
                                    _percentile(raw_differences,0.975)],
                "two_sided_bootstrap_p_value":p,
                "probability_a_outperforms_b":sum(value>0 for value in raw_differences)/n_resamples})
    adjusted=adjust_pvalues(raw_p,"holm")
    for pair,p in zip(pairs,adjusted):
        pair["holm_adjusted_p_value"]=p
        pair["difference_significant_at_0_05"]=p<=0.05

    top_counts={family:0 for family in families}
    for draw_index in range(n_resamples):
        winner=max(families,key=lambda family:distributions[family][draw_index])
        top_counts[winner]+=1
    return {
        "method":"independent_circular_block_bootstrap_pairwise_family_comparison",
        "metric":"net_log_return_per_held_input_bar",
        "resamples":n_resamples,
        "bootstrap_seed":seed,
        "eligible_family_count":len(families),
        "pairwise_test_count":len(pairs),
        "family_summaries":summaries,
        "excluded_families":excluded,
        "pairwise_comparisons":pairs,
        "holm_familywise_control":f"Holm correction across {len(pairs)} pairwise comparisons among {len(families)} eligible families",
        "bootstrap_probability_of_highest_mean_per_bar":{
            family:top_counts[family]/n_resamples for family in families
        },
        "status":"RESEARCH_ONLY",
        "limitations":[
            "different family trade streams are bootstrapped independently; cross-family overlap is not modeled",
            "per-bar normalization does not model capital occupancy, leverage, turnover or portfolio interactions",
            "block length is a deterministic heuristic and must be pre-registered for confirmatory inference",
            "rank probabilities are uncertainty summaries, not evidence that a family is deployable",
        ],
    }
