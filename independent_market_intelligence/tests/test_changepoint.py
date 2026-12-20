import math
import pytest

from app.research.changepoint import bayesian_online_changepoint


def test_bayesian_changepoint_detects_distribution_shift():
    values=[0.0001*math.sin(i*1.3) for i in range(100)]
    values.extend([0.006+0.0001*math.sin(i*1.3) for i in range(100,180)])
    result=bayesian_online_changepoint(values,expected_run_length=100,
        max_run_length=300,alert_threshold=0.25)
    assert result["status"]=="RESEARCH_ONLY"
    assert result["observations"]==180
    assert sum(item["probability"] for item in result["last_run_length_posterior_top"])<=1.0+1e-9
    before=max(item["probability"] for item in result["top_change_probabilities"] if item["index"]<90)
    after=max(item["probability"] for item in result["top_change_probabilities"] if item["index"]>=90)
    assert after>=before


def test_bayesian_changepoint_probabilities_are_bounded():
    values=[0.001*math.sin(i*0.7)+0.0002*math.cos(i*0.19) for i in range(80)]
    result=bayesian_online_changepoint(values)
    assert 0<=result["last_change_probability"]<=1
    assert all(0<=item["probability"]<=1 for item in result["top_change_probabilities"])


def test_bayesian_changepoint_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        bayesian_online_changepoint([0.01]*39)
    with pytest.raises(ValueError):
        bayesian_online_changepoint([0.01]*40+[float("nan")])
    with pytest.raises(ValueError):
        bayesian_online_changepoint([0.01*math.sin(i) for i in range(50)],
                                    expected_run_length=1)
