import math
import pytest

from app.research.regimes import fit_gaussian_hmm


def test_gaussian_hmm_returns_valid_bayesian_filter_probabilities():
    values=[]
    for index in range(240):
        scale=0.0002 if index<120 else 0.0015
        values.append(scale*math.sin(index*1.71)+scale*0.2*math.cos(index*0.37))
    result=fit_gaussian_hmm(values,states=2)
    assert result["model"]=="gaussian_markov_hidden_state_model"
    assert result["status"]=="RESEARCH_ONLY"
    assert result["observations"]==240
    assert result["state_variances"]==sorted(result["state_variances"])
    assert sum(result["last_observation_posterior"])==pytest.approx(1.0)
    assert sum(result["next_observation_state_probabilities"])==pytest.approx(1.0)
    assert all(sum(row)==pytest.approx(1.0) for row in result["transition_matrix"])
    assert result["parameter_estimation"]=="deterministic_em_maximum_likelihood"


def test_three_state_hmm_has_ordered_low_mid_high_states():
    values=[0.0001*math.sin(i) if i<100 else
            (0.0005*math.sin(i*1.7) if i<200 else 0.002*math.sin(i*2.1))
            for i in range(300)]
    result=fit_gaussian_hmm(values,states=3,max_iter=80)
    assert result["state_labels"]==["LOW_VOLATILITY","MID_VOLATILITY","HIGH_VOLATILITY"]
    assert len(result["state_means"])==3
    assert len(result["transition_matrix"])==3


def test_hmm_rejects_insufficient_or_constant_returns():
    with pytest.raises(ValueError):
        fit_gaussian_hmm([0.01]*39)
    with pytest.raises(ValueError):
        fit_gaussian_hmm([0.01]*80)
    with pytest.raises(ValueError):
        fit_gaussian_hmm([math.sin(i) for i in range(80)],states=4)
