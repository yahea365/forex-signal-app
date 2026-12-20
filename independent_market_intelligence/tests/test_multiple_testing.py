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
        adjust_pvalues([0.01],"invalid")


from app.research.multiple_testing import evaluate_preregistered_family


def family():
    return [
        {"hypothesis_id": "h-a", "p_value": 0.001, "evidence_sha256": "a" * 64},
        {"hypothesis_id": "h-b", "p_value": 0.02, "evidence_sha256": "b" * 64},
        {"hypothesis_id": "h-c", "p_value": 0.15, "evidence_sha256": "c" * 64},
    ]


def test_preregistered_family_requires_every_registered_method():
    with pytest.raises(ValueError, match="complete registered family"):
        evaluate_preregistered_family(
            family()[:2], method="holm", alpha=0.05,
            expected_family_ids=["h-a", "h-b", "h-c"],
        )


def test_preregistered_family_rejects_unregistered_method():
    candidates = family()
    candidates[2]["hypothesis_id"] = "posthoc-h"
    with pytest.raises(ValueError, match="unregistered"):
        evaluate_preregistered_family(
            candidates, method="holm", alpha=0.05,
            expected_family_ids=["h-a", "h-b", "h-c"],
        )


def test_complete_family_assessment_is_fingerprinted_and_research_only():
    result = evaluate_preregistered_family(
        family(), method="holm", alpha=0.05,
        expected_family_ids=["h-a", "h-b", "h-c"],
    )
    assert result["family_complete"] is True
    assert len(result["assessment_sha256"]) == 64
    assert result["promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"
    assert result["results"][0]["adjusted_p_value"] == pytest.approx(0.003)


def test_duplicate_hypothesis_fails_closed():
    candidates = family()
    candidates[1]["hypothesis_id"] = "h-a"
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_preregistered_family(
            candidates, method="holm", alpha=0.05,
            expected_family_ids=["h-a", "h-b", "h-c"],
        )


@pytest.mark.parametrize("invalid", [True, False, "0.01", None, float("nan"), float("inf"), -0.01, 1.01])
def test_adjust_pvalues_rejects_non_numeric_or_invalid_probability_inputs(invalid):
    with pytest.raises(ValueError, match="p-values"):
        adjust_pvalues([0.01, invalid])


def test_adjust_pvalues_rejects_non_list_and_non_string_method():
    with pytest.raises(ValueError, match="p-values"):
        adjust_pvalues((0.01, 0.02))
    with pytest.raises(ValueError, match="method"):
        adjust_pvalues([0.01, 0.02], method=None)


def test_preregistered_family_rejects_boolean_probability():
    candidates = family()
    candidates[0]["p_value"] = True
    with pytest.raises(ValueError, match="finite p-value"):
        evaluate_preregistered_family(
            candidates, method="holm", alpha=0.05,
            expected_family_ids=["h-a", "h-b", "h-c"],
        )


def test_familywise_digest_uses_canonical_utf8_for_unicode_hypothesis_ids():
    import hashlib
    import json
    candidates = [
        {"hypothesis_id":"بازگشت-روند","evidence_sha256":"a"*64,"p_value":0.01},
        {"hypothesis_id":"اتساع-نوسان","evidence_sha256":"b"*64,"p_value":0.20},
    ]
    result = evaluate_preregistered_family(
        candidates,method="holm",alpha=0.05,
        expected_family_ids=["بازگشت-روند","اتساع-نوسان"],
    )
    payload = dict(result)
    observed = payload.pop("assessment_sha256")
    expected = hashlib.sha256(
        json.dumps(payload,sort_keys=True,separators=(",",":"),
                   ensure_ascii=False,allow_nan=False).encode("utf-8")
    ).hexdigest()
    assert observed == expected
