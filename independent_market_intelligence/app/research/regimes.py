"""Research-only Gaussian Markov regime model with Bayesian filtering.

Parameters are fitted by deterministic EM maximum likelihood. State
probabilities are Bayesian filtering posteriors conditional on those fitted
parameters; this is not full Bayesian parameter uncertainty.
"""
from __future__ import annotations

from math import exp, isfinite, log, pi, sqrt
from statistics import mean
from typing import Iterable


def _validate_returns(values: Iterable[float], states: int) -> list[float]:
    sample=[float(value) for value in values]
    if states not in (2,3):
        raise ValueError("states must be 2 or 3")
    if len(sample)<max(40,states*10):
        raise ValueError("at least 40 ordered returns are required")
    if any(not isfinite(value) for value in sample):
        raise ValueError("returns must be finite")
    if max(sample)-min(sample)<=1e-15:
        raise ValueError("returns must contain non-zero variance")
    return sample


def _emissions(values: list[float], means: list[float], variances: list[float]):
    rows=[]
    offsets=[]
    for value in values:
        logs=[-0.5*(log(2*pi*variances[s])+(value-means[s])**2/variances[s])
              for s in range(len(means))]
        offset=max(logs)
        rows.append([exp(item-offset) for item in logs])
        offsets.append(offset)
    return rows,offsets


def _forward_backward(values, initial, transition, means, variances):
    n=len(values); k=len(means)
    emissions,offsets=_emissions(values,means,variances)
    alpha=[[0.0]*k for _ in range(n)]
    scales=[0.0]*n
    for state in range(k):
        alpha[0][state]=initial[state]*emissions[0][state]
    scales[0]=sum(alpha[0])
    if scales[0]<=0: raise ValueError("HMM forward probability underflow")
    alpha[0]=[value/scales[0] for value in alpha[0]]
    log_likelihood=offsets[0]+log(scales[0])
    for t in range(1,n):
        for state in range(k):
            alpha[t][state]=emissions[t][state]*sum(
                alpha[t-1][prior]*transition[prior][state] for prior in range(k))
        scales[t]=sum(alpha[t])
        if scales[t]<=0: raise ValueError("HMM forward probability underflow")
        alpha[t]=[value/scales[t] for value in alpha[t]]
        log_likelihood+=offsets[t]+log(scales[t])

    beta=[[1.0]*k for _ in range(n)]
    for t in range(n-2,-1,-1):
        for state in range(k):
            beta[t][state]=sum(
                transition[state][next_state]*emissions[t+1][next_state]*
                beta[t+1][next_state] for next_state in range(k))/scales[t+1]

    gamma=[]
    for t in range(n):
        row=[alpha[t][s]*beta[t][s] for s in range(k)]
        total=sum(row)
        gamma.append([value/total for value in row] if total else [1.0/k]*k)

    xi_totals=[[0.0]*k for _ in range(k)]
    for t in range(n-1):
        terms=[[alpha[t][i]*transition[i][j]*emissions[t+1][j]*beta[t+1][j]
                for j in range(k)] for i in range(k)]
        total=sum(sum(row) for row in terms)
        if total>0:
            for i in range(k):
                for j in range(k):
                    xi_totals[i][j]+=terms[i][j]/total
    return gamma,xi_totals,log_likelihood


def fit_gaussian_hmm(
    returns: Iterable[float],
    *,
    states: int = 2,
    max_iter: int = 100,
    tolerance: float = 1e-7,
) -> dict:
    """Fit a 2/3-state Gaussian HMM and forecast next-state probabilities."""
    values=_validate_returns(returns,states)
    if not isinstance(max_iter,int) or not 1<=max_iter<=500:
        raise ValueError("max_iter must be between 1 and 500")
    if not isfinite(tolerance) or tolerance<=0:
        raise ValueError("tolerance must be finite and positive")
    ordered=sorted(values)
    n=len(values); k=states
    means=[ordered[min(n-1,int((s+0.5)*n/k))] for s in range(k)]
    global_mean=mean(values)
    global_variance=sum((value-global_mean)**2 for value in values)/n
    variance_floor=max(global_variance*1e-4,1e-14)
    variances=[max(global_variance,variance_floor)]*k
    initial=[1.0/k]*k
    transition=[[0.92 if i==j else 0.08/(k-1) for j in range(k)] for i in range(k)]
    previous_likelihood=None
    converged=False
    iterations=0

    for iteration in range(1,max_iter+1):
        gamma,xi_totals,likelihood=_forward_backward(
            values,initial,transition,means,variances)
        initial=[max(1e-12,value) for value in gamma[0]]
        initial_total=sum(initial)
        initial=[value/initial_total for value in initial]
        for i in range(k):
            denominator=sum(gamma[t][i] for t in range(n-1))
            if denominator>1e-12:
                row=[max(1e-12,xi_totals[i][j]) for j in range(k)]
                row_total=sum(row)
                transition[i]=[value/row_total for value in row]
            weight=sum(gamma[t][i] for t in range(n))
            if weight>1e-12:
                means[i]=sum(gamma[t][i]*values[t] for t in range(n))/weight
                variances[i]=max(variance_floor,
                    sum(gamma[t][i]*(values[t]-means[i])**2 for t in range(n))/weight)
        iterations=iteration
        if previous_likelihood is not None and abs(likelihood-previous_likelihood)<=tolerance*(1+abs(previous_likelihood)):
            converged=True
            break
        previous_likelihood=likelihood

    gamma,_,likelihood=_forward_backward(values,initial,transition,means,variances)
    # Stable, interpretable state IDs: ascending conditional volatility.
    order=sorted(range(k),key=lambda state:variances[state])
    means=[means[state] for state in order]
    variances=[variances[state] for state in order]
    initial=[initial[state] for state in order]
    transition=[[transition[i][j] for j in order] for i in order]
    posterior=[gamma[-1][state] for state in order]
    next_posterior=[
        sum(posterior[i]*transition[i][j] for i in range(k)) for j in range(k)
    ]
    parameter_count=(k-1)+k*(k-1)+2*k
    aic=2*parameter_count-2*likelihood
    bic=parameter_count*log(n)-2*likelihood
    entropy=-sum(p*log(p) for p in posterior if p>0)
    labels=["LOW_VOLATILITY","HIGH_VOLATILITY"] if k==2 else [
        "LOW_VOLATILITY","MID_VOLATILITY","HIGH_VOLATILITY"]
    return {
        "model":"gaussian_markov_hidden_state_model",
        "parameter_estimation":"deterministic_em_maximum_likelihood",
        "posterior_interpretation":"Bayesian filtering conditional on fitted parameters; parameter uncertainty is not integrated",
        "states":k,
        "state_order":"ascending conditional variance",
        "state_labels":labels,
        "observations":n,
        "iterations":iterations,
        "converged":converged,
        "log_likelihood":likelihood,
        "aic":aic,
        "bic":bic,
        "state_means":means,
        "state_variances":variances,
        "transition_matrix":transition,
        "last_observation_posterior":posterior,
        "next_observation_state_probabilities":next_posterior,
        "posterior_confidence":max(next_posterior),
        "posterior_entropy":entropy,
        "variance_floor":variance_floor,
        "status":"RESEARCH_ONLY",
        "limitations":[
            "Gaussian emissions may be misspecified for heavy-tailed returns",
            "EM maximum-likelihood point estimates do not represent full Bayesian parameter uncertainty",
            "state labels are ordered by fitted variance and are not causal market regimes",
            "fit only on the training segment; never fit on the OOS test segment",
        ],
    }
