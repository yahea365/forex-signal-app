import pytest
from app.research.gates import REQUIRED_GATES, acceptance_gates


def _all_true():
    return {key: True for key in REQUIRED_GATES}


def test_all_five_literal_true_gates_are_accepted():
    result = acceptance_gates(_all_true())
    assert result.approved is True
    assert result.reasons == ()


@pytest.mark.parametrize("value", [1, "true", "yes", [], {}, None, 0, False])
def test_truthy_and_non_boolean_values_never_satisfy_gate(value):
    evidence = _all_true()
    evidence["statistical_validity"] = value
    result = acceptance_gates(evidence)
    assert result.approved is False
    assert "statistical validity not demonstrated" in result.reasons


@pytest.mark.parametrize("evidence", [None, [], (), "all true", 1, 0])
def test_non_mapping_evidence_fails_closed(evidence):
    result = acceptance_gates(evidence)
    assert result.approved is False
    assert len(result.reasons) == len(REQUIRED_GATES)
    assert all("evidence payload is not a mapping" in reason for reason in result.reasons)


def test_missing_gate_and_extra_unrecognized_fields_do_not_pass():
    evidence = _all_true()
    del evidence["net_economic_validity"]
    evidence["approved"] = True
    result = acceptance_gates(evidence)
    assert result.approved is False
    assert result.reasons == ("net economic validity after all costs not demonstrated",)


def test_mapping_subclass_is_supported_but_values_remain_strict():
    from types import MappingProxyType
    assert acceptance_gates(MappingProxyType(_all_true())).approved is True
