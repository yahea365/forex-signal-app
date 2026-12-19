import math
import pytest

from app.research.comparison import compare_research_families


def test_four_family_comparison_reports_uncertainty_and_holm_pairs():
    samples={
        "SCALP":[0.001+0.0001*math.sin(i) for i in range(80)],
        "SWING":[0.0002+0.0001*math.sin(i*1.1) for i in range(80)],
        "MULTI_DAY":[0.0005+0.0001*math.sin(i*0.9) for i in range(80)],
        "FUTURE_TURNING_POINT":[-0.0002+0.0001*math.sin(i*1.3) for i in range(80)],
    }
    horizons={"SCALP":1,"SWING":3,"MULTI_DAY":12,"FUTURE_TURNING_POINT":3}
    result=compare_research_families(samples,horizons,n_resamples=299,seed=5)
    assert result["status"]=="RESEARCH_ONLY"
    assert result["metric"]=="net_log_return_per_held_input_bar"
    assert len(result["pairwise_comparisons"])==6
    assert result["bootstrap_probability_of_highest_mean_per_bar"]["SCALP"]>0.5
    assert all("holm_adjusted_p_value" in pair for pair in result["pairwise_comparisons"])


def test_comparison_excludes_families_with_insufficient_oos_samples():
    samples={"SCALP":[0.001]*40,"SWING":[0.0002]*40,
             "MULTI_DAY":[0.0003]*4}
    result=compare_research_families(samples,
        {"SCALP":1,"SWING":3,"MULTI_DAY":12},n_resamples=199)
    assert result["excluded_families"]["MULTI_DAY"]=="fewer than 8 OOS trades"
    assert len(result["pairwise_comparisons"])==1


def test_comparison_fails_closed_with_only_one_eligible_family():
    with pytest.raises(ValueError):
        compare_research_families({"SCALP":[0.001]*20,"SWING":[0.001]*4},
            {"SCALP":1,"SWING":3},n_resamples=199)


def test_comparison_reproducibility_metadata_and_invalid_inputs():
    samples={"SCALP":[0.001]*20,"SWING":[0.0002]*20}
    result=compare_research_families(samples,{"SCALP":1,"SWING":3},
        n_resamples=199,seed=77)
    assert result["bootstrap_seed"]==77
    assert result["eligible_family_count"]==2
    assert result["pairwise_test_count"]==1
    with pytest.raises(ValueError):
        compare_research_families(samples,{"SCALP":True,"SWING":3},n_resamples=199)
    with pytest.raises(ValueError):
        compare_research_families(samples,{"SCALP":1,"SWING":3},n_resamples=199,seed=1.5)
    result=compare_research_families(
        {"SCALP":"0.001,0.002","SWING":[0.0002]*20,
         "MULTI_DAY":[0.0003]*20},
        {"SCALP":1,"SWING":3,"MULTI_DAY":12},n_resamples=199)
    assert result["excluded_families"]["SCALP"].startswith("returns must be a list")
    assert result["eligible_family_count"]==2


def test_paired_common_timeline_bootstrap_preserves_zero_trade_bars_and_reproducibility():
    from app.research.comparison import compare_aligned_research_families

    timeline = list(range(60))
    samples = {
        "SCALP": [[ts, 0.001 if ts % 6 == 0 else 0.0] for ts in timeline],
        "SWING": [[ts, 0.0004 if ts % 5 == 0 else 0.0] for ts in timeline],
        "MULTI_DAY": [[ts, 0.0007 if ts % 10 == 0 else 0.0] for ts in timeline],
        "FUTURE_TURNING_POINT": [[ts, -0.0001 if ts % 4 == 0 else 0.0] for ts in timeline],
    }
    horizons = {"SCALP": 1, "SWING": 3, "MULTI_DAY": 12, "FUTURE_TURNING_POINT": 3}
    first = compare_aligned_research_families(samples, horizons, n_resamples=199, seed=91)
    second = compare_aligned_research_families(samples, horizons, n_resamples=199, seed=91)
    assert first == second
    assert first["method"] == "paired_common_timeline_circular_block_bootstrap"
    assert first["aligned_oos_bar_count"] == 60
    assert first["family_summaries"]["SCALP"]["oos_trades"] == 10
    assert first["family_summaries"]["SCALP"]["aligned_oos_bars"] == 60
    assert len(first["pairwise_comparisons"]) == 6
    assert "same resampled circular block indices" in first["dependence_policy"]


def test_paired_common_timeline_rejects_misaligned_or_unsorted_timestamps():
    from app.research.comparison import compare_aligned_research_families

    base = [[ts, 0.001 if ts % 2 == 0 else 0.0] for ts in range(24)]
    other = [[ts, 0.0005 if ts % 3 == 0 else 0.0] for ts in range(24)]
    horizons = {"SCALP": 1, "SWING": 3}
    shifted = [[ts + 1, value] for ts, value in other]
    with pytest.raises(ValueError, match="same OOS timestamp axis"):
        compare_aligned_research_families(
            {"SCALP": base, "SWING": shifted}, horizons, n_resamples=199
        )
    unsorted = list(reversed(other))
    with pytest.raises(ValueError, match="strictly increasing"):
        compare_aligned_research_families(
            {"SCALP": base, "SWING": unsorted}, horizons, n_resamples=199
        )
