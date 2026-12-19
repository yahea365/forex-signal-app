import math
import pytest

from app.research.bootstrap import moving_block_bootstrap_mean


def test_block_bootstrap_is_reproducible_and_reports_positive_effect():
    values=[0.01 + 0.001*math.sin(index/3) for index in range(120)]
    first=moving_block_bootstrap_mean(values,n_resamples=399,seed=41)
    second=moving_block_bootstrap_mean(values,n_resamples=399,seed=41)
    assert first==second
    assert first["method"]=="circular_moving_block_bootstrap"
    assert first["block_length"]>=2
    assert first["confidence_interval"][0]>0
    assert first["one_sided_p_value"]<=0.05


def test_block_bootstrap_preserves_ordered_block_metadata():
    result=moving_block_bootstrap_mean([float(i) for i in range(32)],
        block_length=4,n_resamples=199,seed=9)
    assert result["block_length"]==4
    assert result["observations"]==32
    assert len(result["confidence_interval"])==2


def test_block_bootstrap_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        moving_block_bootstrap_mean([1.0]*7)
    with pytest.raises(ValueError):
        moving_block_bootstrap_mean([1.0,float("nan")]+[1.0]*8)
    with pytest.raises(ValueError):
        moving_block_bootstrap_mean([1.0]*10,n_resamples=20)
