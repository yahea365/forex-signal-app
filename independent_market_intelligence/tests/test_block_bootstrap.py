import pytest

from app.research.block_bootstrap import circular_block_bootstrap_mean


def test_block_bootstrap_is_reproducible_and_returns_lower_bound():
    values = [1.5 + (i % 5) * 0.1 for i in range(100)]
    first = circular_block_bootstrap_mean(
        values, target_bps=0.1, alpha=0.05, replicates=1000,
        block_length=5, seed=20261220,
    )
    second = circular_block_bootstrap_mean(
        values, target_bps=0.1, alpha=0.05, replicates=1000,
        block_length=5, seed=20261220,
    )
    assert first == second
    assert first["reproducible"] is True
    assert first["lower_confidence_bound_bps"] > 0.1
    assert first["target_exceeded_by_lower_bound"] is True


@pytest.mark.parametrize("replicates", [0, 999])
def test_bootstrap_rejects_too_few_replicates(replicates):
    with pytest.raises(ValueError, match="replicates"):
        circular_block_bootstrap_mean(
            [1.0] * 100, target_bps=0.0, alpha=0.05,
            replicates=replicates, block_length=5, seed=7,
        )


def test_bootstrap_rejects_invalid_block_length():
    with pytest.raises(ValueError, match="block_length"):
        circular_block_bootstrap_mean(
            [1.0] * 100, target_bps=0.0, alpha=0.05,
            replicates=1000, block_length=1, seed=7,
        )


def test_bootstrap_rejects_nonfinite_observations():
    values = [1.0] * 100
    values[3] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        circular_block_bootstrap_mean(
            values, target_bps=0.0, alpha=0.05,
            replicates=1000, block_length=5, seed=7,
        )
