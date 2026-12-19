"""Bayesian online change-point detection with Normal-Inverse-Gamma predictive states."""
from __future__ import annotations

from math import exp, isfinite, lgamma, log, log1p, pi
from statistics import mean, pstdev
from typing import Iterable


def _logsumexp(values: list[float]) -> float:
    maximum=max(values)
    return maximum+log(sum(exp(value-maximum) for value in values))


def _predictive_logpdf(value: float, state: tuple[float,float,float,float]) -> float:
    mu,kappa,alpha,beta=state
    degrees=2.0*alpha
    scale2=beta*(kappa+1.0)/(alpha*kappa)
    delta=value-mu
    return (lgamma((degrees+1.0)/2.0)-lgamma(degrees/2.0)
            -0.5*log(degrees*pi*scale2)
            -((degrees+1.0)/2.0)*log1p((delta*delta)/(degrees*scale2)))


def _update(state: tuple[float,float,float,float], value: float):
    mu,kappa,alpha,beta=state
    next_kappa=kappa+1.0
    next_mu=(kappa*mu+value)/next_kappa
    next_alpha=alpha+0.5
    next_beta=beta+(kappa*(value-mu)**2)/(2.0*next_kappa)
    return next_mu,next_kappa,next_alpha,max(next_beta,1e-18)


def bayesian_online_changepoint(
    observations: Iterable[float],
    *,
    expected_run_length: int = 200,
    max_run_length: int = 500,
    alert_threshold: float = 0.5,
) -> dict:
    """Return posterior run-length distribution and online change probabilities."""
    values=[float(value) for value in observations]
    n=len(values)
    if n<40 or any(not isfinite(value) for value in values):
        raise ValueError("at least 40 finite ordered observations are required")
    if not isinstance(expected_run_length,int) or expected_run_length<2:
        raise ValueError("expected_run_length must be an integer >= 2")
    if not isinstance(max_run_length,int) or max_run_length<10:
        raise ValueError("max_run_length must be an integer >= 10")
    if not 0<alert_threshold<1:
        raise ValueError("alert_threshold must be in (0, 1)")
    initial_window=values[:min(20,n)]
    prior_mu=mean(initial_window)
    prior_variance=max(pstdev(initial_window)**2,1e-12)
    alpha0=2.0
    prior=(prior_mu,0.01,alpha0,prior_variance*(alpha0-1.0))
    hazard=1.0/expected_run_length
    run_probabilities=[1.0]
    states=[prior]
    change_probabilities=[]

    for value in values:
        log_growth=[]
        prior_log_predictive=_predictive_logpdf(value,prior)
        log_change=[
            log(max(probability,1e-300))+log(hazard)+prior_log_predictive
            for probability in run_probabilities
        ]
        for probability,state in zip(run_probabilities,states):
            log_pred=_predictive_logpdf(value,state)
            base=log(max(probability,1e-300))+log_pred
            log_growth.append(base+log(1.0-hazard))
        # A change resets the run length, so its predictive density must use
        # the prior, not the existing run-length-specific posterior states.
        change_log=_logsumexp(log_change)
        next_log=[change_log]+log_growth[:max_run_length]
        normalizer=_logsumexp(next_log)
        next_probabilities=[exp(item-normalizer) for item in next_log]
        change_probabilities.append(next_probabilities[0])
        next_states=[_update(prior,value)]
        next_states.extend(_update(state,value) for state in states[:max_run_length])
        run_probabilities=next_probabilities
        states=next_states[:len(run_probabilities)]

    ranked=sorted(enumerate(run_probabilities),key=lambda item:item[1],reverse=True)
    entropy=-sum(probability*log(probability) for probability in run_probabilities if probability>0)
    alerts=[{"index":index,"probability":probability}
            for index,probability in enumerate(change_probabilities)
            if probability>=alert_threshold]
    top_changes=sorted(
        ({"index":index,"probability":probability}
         for index,probability in enumerate(change_probabilities)),
        key=lambda item:item["probability"],reverse=True)[:10]
    return {
        "model":"bayesian_online_changepoint_normal_inverse_gamma",
        "observations":n,
        "expected_run_length_prior":expected_run_length,
        "hazard_probability":hazard,
        "max_run_length_tracked":max_run_length,
        "prior":{"mean":prior_mu,"kappa":prior[1],"alpha":prior[2],"beta":prior[3]},
        "last_change_probability":change_probabilities[-1],
        "last_run_length_posterior_top": [
            {"run_length":run_length,"probability":probability}
            for run_length,probability in ranked[:10]
        ],
        "run_length_posterior_entropy":entropy,
        "alert_threshold":alert_threshold,
        "change_alerts":alerts,
        "top_change_probabilities":top_changes,
        "status":"RESEARCH_ONLY",
        "limitations":[
            "normal-inverse-gamma predictive assumptions may not capture heavy tails or volatility clustering",
            "constant hazard encodes a prior expected regime duration and is not learned from data",
            "change probabilities are conditional on this model and its prior settings",
            "run-length truncation can discard probability mass in very long regimes",
        ],
    }
