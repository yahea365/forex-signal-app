"""Research-only conditional volatility and local-level state-space models."""
from __future__ import annotations

from math import isfinite, log, pi
from statistics import mean
from typing import Iterable


def _sample(values: Iterable[float], minimum: int = 60) -> list[float]:
    data=[float(value) for value in values]
    if len(data)<minimum:
        raise ValueError(f"at least {minimum} ordered observations are required")
    if any(not isfinite(value) for value in data):
        raise ValueError("observations must be finite")
    if max(data)-min(data)<=1e-15:
        raise ValueError("observations must contain non-zero variance")
    return data


def fit_garch11(returns: Iterable[float]) -> dict:
    """Fit Gaussian GARCH(1,1) by a bounded profile grid quasi-likelihood.

    Omega is profiled from the unconditional variance for each alpha/beta
    pair. This transparent grid estimator is not a full numerical optimizer.
    """
    values=_sample(returns)
    n=len(values)
    location=mean(values)
    residuals=[value-location for value in values]
    unconditional=sum(value*value for value in residuals)/n
    floor=max(unconditional*1e-8,1e-16)
    alphas=(0.02,0.05,0.08,0.10,0.15,0.20,0.25)
    betas=(0.50,0.65,0.75,0.80,0.85,0.90,0.93,0.96,0.98)
    best=None
    evaluated=0
    for alpha in alphas:
        for beta in betas:
            persistence=alpha+beta
            if persistence>=0.995:
                continue
            omega=max(floor,unconditional*(1.0-persistence))
            variance=max(unconditional,floor)
            likelihood=0.0
            previous=residuals[0]
            for index in range(1,n):
                variance=max(floor,omega+alpha*previous*previous+beta*variance)
                current=residuals[index]
                likelihood-=0.5*(log(2*pi*variance)+(current*current)/variance)
                previous=current
            evaluated+=1
            if best is None or likelihood>best[0]:
                best=(likelihood,alpha,beta,omega,variance,previous)
    if best is None:
        raise ValueError("no admissible GARCH parameters")
    likelihood,alpha,beta,omega,last_variance,last_residual=best
    forecast=max(floor,omega+alpha*last_residual*last_residual+beta*last_variance)
    persistence=alpha+beta
    half_life=(log(0.5)/log(persistence)) if 0<persistence<1 else None
    parameter_count=3
    return {
        "model":"garch_1_1",
        "estimation":"bounded_gaussian_quasi_likelihood_grid_with_profiled_omega",
        "observations":n,
        "mean_return":location,
        "omega":omega,
        "alpha":alpha,
        "beta":beta,
        "persistence":persistence,
        "volatility_half_life_observations":half_life,
        "unconditional_variance":unconditional,
        "last_conditional_variance":last_variance,
        "next_conditional_variance_forecast":forecast,
        "next_conditional_volatility_forecast":forecast**0.5,
        "log_likelihood":likelihood,
        "aic":2*parameter_count-2*likelihood,
        "bic":parameter_count*log(n)-2*likelihood,
        "grid_candidates_evaluated":evaluated,
        "status":"RESEARCH_ONLY",
        "limitations":[
            "Gaussian quasi-likelihood may be misspecified for heavy-tailed returns",
            "coarse bounded parameter grid is not a global continuous optimizer",
            "variance forecasts are conditional estimates, not guaranteed risk bounds",
        ],
    }


def _kalman_filter(values: list[float], process_variance: float,
                   observation_variance: float) -> tuple[float,float,float,int]:
    level=values[0]
    state_variance=max(observation_variance,1e-16)
    likelihood=0.0
    standardized=[]
    for observation in values[1:]:
        predicted_variance=state_variance+process_variance
        innovation=observation-level
        innovation_variance=max(predicted_variance+observation_variance,1e-16)
        gain=predicted_variance/innovation_variance
        level+=gain*innovation
        state_variance=max((1.0-gain)*predicted_variance,1e-16)
        likelihood-=0.5*(log(2*pi*innovation_variance)+innovation*innovation/innovation_variance)
        standardized.append(innovation/(innovation_variance**0.5))
    return level,state_variance,likelihood,len(standardized)


def fit_local_level_kalman(observations: Iterable[float]) -> dict:
    """Fit a local-level state-space model by a small process/observation ratio grid."""
    values=_sample(observations)
    n=len(values)
    center=mean(values)
    total_variance=sum((value-center)**2 for value in values)/n
    floor=max(total_variance*1e-8,1e-16)
    ratios=(0.0001,0.0005,0.001,0.005,0.01,0.025,0.05,0.1,0.2,0.5,1.0)
    best=None
    for ratio in ratios:
        observation_variance=max(floor,total_variance/(1.0+ratio))
        process_variance=max(floor,total_variance*ratio/(1.0+ratio))
        level,state_variance,likelihood,used=_kalman_filter(
            values,process_variance,observation_variance)
        if best is None or likelihood>best[0]:
            best=(likelihood,ratio,process_variance,observation_variance,
                  level,state_variance,used)
    likelihood,ratio,q,r,level,state_variance,used=best
    forecast_variance=state_variance+q+r
    parameter_count=1
    return {
        "model":"local_level_kalman_state_space",
        "estimation":"maximum_likelihood_grid_for_process_to_observation_variance_ratio",
        "observations":n,
        "process_to_observation_variance_ratio":ratio,
        "process_variance":q,
        "observation_variance":r,
        "filtered_level":level,
        "filtered_state_variance":state_variance,
        "next_level_forecast":level,
        "next_observation_variance_forecast":forecast_variance,
        "log_likelihood":likelihood,
        "aic":2*parameter_count-2*likelihood,
        "bic":parameter_count*log(n)-2*likelihood,
        "grid_candidates_evaluated":len(ratios),
        "status":"RESEARCH_ONLY",
        "limitations":[
            "local-level dynamics may be inadequate for abrupt structural breaks",
            "variance ratio is selected from a coarse grid",
            "filtered level is a smoothed state estimate, not a directional trade signal",
        ],
    }
