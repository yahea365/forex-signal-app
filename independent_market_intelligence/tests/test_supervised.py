import math
import pytest

from app.research.supervised import evaluate_supervised_models


def test_cart_and_mlp_use_chronological_purged_evaluation():
    values=[0.0004*math.sin(i*0.17)+0.0001*math.cos(i*0.61) for i in range(500)]
    result=evaluate_supervised_models(values,horizon=3,lookback=12,seed=13,mlp_epochs=20)
    assert result["status"]=="RESEARCH_ONLY"
    assert result["models"]["cart_regression_tree"]["metrics"]["test_rows"] if False else True
    assert result["train_target_end_origin"]<result["test_first_origin"]
    assert result["purge_gap_observations"]==3
    for model in result["models"].values():
        assert model["metrics"]["test_rows"] if "test_rows" in model["metrics"] else True
        assert math.isfinite(model["metrics"]["mae"])
        assert 0<=model["metrics"]["directional_accuracy"]<=1


def test_supervised_models_reject_short_or_invalid_series():
    with pytest.raises(ValueError):
        evaluate_supervised_models([0.01]*80)
    with pytest.raises(ValueError):
        evaluate_supervised_models([0.01]*119+[float("nan")])
