import pytest

from app.research.multiple_testing import adjust_pvalues


def test_holm_controls_familywise_error_and_restores_input_order():
    assert adjust_pvalues([0.01,0.04,0.03],"holm")==pytest.approx([0.03,0.06,0.06])


def test_benjamini_hochberg_adjustment():
    assert adjust_pvalues([0.01,0.04,0.03],"benjamini-hochberg")==pytest.approx([0.03,0.04,0.04])


def test_bonferroni_adjustment():
    assert adjust_pvalues([0.01,0.04,0.03],"bonferroni")==pytest.approx([0.03,0.12,0.09])


def test_multiple_testing_rejects_invalid_values_and_method():
    with pytest.raises(ValueError):
        adjust_pvalues([0.01,1.1])
    with pytest.raises(ValueError):
        adjust_pvalues([0.01],"bonferroni")
