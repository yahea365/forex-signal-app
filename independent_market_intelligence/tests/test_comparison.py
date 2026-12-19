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
