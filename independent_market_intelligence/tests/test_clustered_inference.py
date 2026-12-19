import pytest

from app.research.clustered_inference import cluster_bootstrap_mean


def test_cluster_bootstrap_resamples_whole_clusters_and_is_reproducible():
    observations = [
        {"cluster_id": f"day-{day}", "value": value}
        for day, pair in enumerate([(1, 3), (2, 4), (3, 5), (4, 6), (5, 7),
                                    (6, 8), (7, 9), (8, 10), (9, 11), (10, 12)])
        for value in pair
    ]
    first = cluster_bootstrap_mean(observations, replicates=500)
    second = cluster_bootstrap_mean(observations, replicates=500)
    assert first == second
    assert first["status"] == "ESTIMATED"
    assert first["cluster_count"] == 10
    assert first["observation_count"] == 20
    assert first["lower"] <= first["mean"] <= first["upper"]
    assert first["resampling_unit"] == "cluster_id"


def test_cluster_bootstrap_refuses_to_claim_interval_with_too_few_clusters():
    result = cluster_bootstrap_mean(
        [{"cluster_id": "same-day", "value": value} for value in range(100)],
        replicates=500,
    )
    assert result["status"] == "INSUFFICIENT_INDEPENDENT_CLUSTERS"
    assert result["cluster_count"] == 1
    assert result["lower"] is None
    assert result["upper"] is None


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), "1"])
def test_cluster_bootstrap_rejects_nonfinite_or_non_numeric_values(bad):
    with pytest.raises(ValueError, match="finite numbers"):
        cluster_bootstrap_mean(
            [{"cluster_id": f"d-{i}", "value": bad} for i in range(10)],
            replicates=500,
        )


def test_cluster_bootstrap_rejects_invalid_cluster_and_configuration():
    with pytest.raises(ValueError, match="cluster identifiers"):
        cluster_bootstrap_mean([{"cluster_id": "", "value": 1}], replicates=500)
    with pytest.raises(ValueError, match="replicates"):
        cluster_bootstrap_mean([], replicates=100)
