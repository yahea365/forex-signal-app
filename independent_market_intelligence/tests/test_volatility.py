import math
import pytest

from app.research.volatility import fit_garch11, fit_local_level_kalman


def returns():
    return [0.0004*math.sin(i*1.7)+0.0002*math.cos(i*0.31) for i in range(240)]


def test_garch11_returns_stationary_conditional_variance_forecast():
    result=fit_garch11(returns())
    assert result["model"]=="garch_1_1"
    assert result["status"]=="RESEARCH_ONLY"
    assert result["alpha"]>=0 and result["beta"]>=0
    assert result["persistence"]<0.995
    assert result["next_conditional_variance_forecast"]>0
    assert result["grid_candidates_evaluated"]>0


def test_local_level_kalman_returns_filtered_state_and_forecast():
    result=fit_local_level_kalman(returns())
    assert result["model"]=="local_level_kalman_state_space"
    assert result["status"]=="RESEARCH_ONLY"
    assert result["process_variance"]>0
    assert result["observation_variance"]>0
    assert result["next_observation_variance_forecast"]>0
    assert result["grid_candidates_evaluated"]==11


def test_volatility_models_reject_invalid_samples():
    with pytest.raises(ValueError):
        fit_garch11([0.01]*59)
    with pytest.raises(ValueError):
        fit_local_level_kalman([0.01]*80)
    with pytest.raises(ValueError):
        fit_garch11([0.01]*59+[float("nan")])
