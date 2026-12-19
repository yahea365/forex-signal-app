import math
import pytest

from app.research.dependence import dependence_diagnostics, power_analysis
from app.research.power_registry import PowerRegistry


def test_positive_autocorrelation_reduces_effective_sample_size():
    values=[]
    x=0.0
    for i in range(500):
        x=0.85*x + math.sin(i*12.9898)*0.2
        values.append(x)
    result=dependence_diagnostics(values,max_lag=20)
    assert result["effective_sample_size"] < result["observations"]
    assert result["temporal_design_effect"] > 1
    assert result["hac_max_lag"] == 20


def test_clustered_observations_inflate_cluster_design_effect():
    values=[]
    labels=[]
    for group in range(30):
        common=math.sin(group*1.1)*2
        for member in range(8):
            values.append(common + math.cos(member*1.7)*0.05)
            labels.append(f"session-{group}")
    result=dependence_diagnostics(values,labels,max_lag=5)
    assert result["cluster_count"] == 30
    assert result["cluster_design_effect"] > 1
    assert result["effective_sample_size"] < len(values)


def test_power_plan_inflates_raw_sample_for_dependence():
    iid=power_analysis(observed_n=0,standard_deviation_bps=10,
        minimum_detectable_effect_bps=2,alpha=0.05,target_power=0.8)
    dependent=power_analysis(observed_n=100,standard_deviation_bps=10,
        minimum_detectable_effect_bps=2,alpha=0.05,target_power=0.8,
        temporal_design_effect=2.5,cluster_size=10,intracluster_correlation=0.2)
    assert dependent["required_raw_n"] > iid["required_raw_n"]
    assert dependent["sample_requirement_met"] is False
    assert dependent["observed_effective_n"] < 100
    assert dependent["assumptions_preregistered"] is True


def test_invalid_dependence_inputs_fail_closed():
    with pytest.raises(ValueError):
        dependence_diagnostics([1.0, float("nan")])
    with pytest.raises(ValueError):
        dependence_diagnostics([1.0, 2.0, 3.0], ["one"])
    with pytest.raises(ValueError):
        power_analysis(observed_n=10,standard_deviation_bps=0,
            minimum_detectable_effect_bps=1)


def test_power_preregistration_and_assessment_are_persisted(tmp_path):
    registry=PowerRegistry(str(tmp_path/"power.db"))
    assumptions={"alpha":0.05,"target_power":0.8,"minimum_detectable_effect_bps":2.0}
    plan={"required_raw_n":100}
    prereg=registry.preregister(assumptions,plan)
    loaded=registry.get(prereg["analysis_id"])
    assert loaded["assumptions"]==assumptions
    assessment=registry.record_assessment(prereg["analysis_id"],{"sample_requirement_met":False})
    assert assessment["analysis_id"]==prereg["analysis_id"]
    assert len(registry.list())==1
