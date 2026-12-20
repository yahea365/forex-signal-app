import math
import pytest

from app.research.supervised import evaluate_supervised_models


def test_cart_and_mlp_use_chronological_purged_evaluation():
    values=[0.0004*math.sin(i*0.17)+0.0001*math.cos(i*0.61) for i in range(500)]
    result=evaluate_supervised_models(values,horizon=3,lookback=12,seed=13,mlp_epochs=20)
    assert result["status"]=="RESEARCH_ONLY"
    assert result["test_rows"]>=10
    assert result["train_target_end_origin"] < result["validation_first_origin"]
    assert result["validation_target_end_origin"] < result["test_first_origin"]
    assert result["train_validation_purge_gap_observations"] == 3
    assert result["validation_test_purge_gap_observations"] == 3
    assert result["purge_gap_observations"] == 3
    for model in result["models"].values():
        assert math.isfinite(model["metrics"]["mae"])
        assert 0<=model["metrics"]["directional_accuracy"]<=1


def test_supervised_models_reject_short_or_invalid_series():
    with pytest.raises(ValueError):
        evaluate_supervised_models([0.01]*80)
    with pytest.raises(ValueError):
        evaluate_supervised_models([0.01]*119+[float("nan")])


def test_supervised_features_use_only_pre_origin_returns_and_targets_use_next_horizon():
    from app.research.supervised import _build_dataset
    values=[0.001*i for i in range(160)]
    x1,y1,origins=_build_dataset(values,lookback=12,horizon=3)
    origin=80
    index=origins.index(origin)
    changed=list(values)
    changed[origin+3:]=[999.0]*(len(changed)-origin-3)
    x2,y2,_=_build_dataset(changed,lookback=12,horizon=3)
    assert x1[index] == x2[index]
    assert y1[index] == y2[index]
    changed=list(values)
    changed[origin]=values[origin]+0.5
    x3,y3,_=_build_dataset(changed,lookback=12,horizon=3)
    assert x1[index] == x3[index]
    assert y1[index] != y3[index]


@pytest.mark.parametrize("kwargs", [
    {"horizon": True}, {"lookback": True}, {"mlp_epochs": True},
])
def test_supervised_parameters_reject_boolean_integer_aliases(kwargs):
    values=[0.0001*math.sin(i*0.1) for i in range(180)]
    with pytest.raises(ValueError):
        evaluate_supervised_models(values,**kwargs)


def test_supervised_returns_reject_boolean_values():
    with pytest.raises(ValueError):
        evaluate_supervised_models([0.001]*119+[True])
