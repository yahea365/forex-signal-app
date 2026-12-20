import hashlib
import math

from app.research.mathematical_verifier import (
    LOG_RETURN_METHOD_DEFINITION, LOG_RETURN_METHOD_ID,
    LOG_RETURN_THEOREM_ID, PROOF_CONTRACT_VERSION,
    verify_mathematical_claim, verifier_manifest,
)


def artifact(prices=None):
    definition = LOG_RETURN_METHOD_DEFINITION
    values = prices or [100.0, 101.0, 99.5, 105.0]
    returns = [math.log(values[i] / values[i - 1]) for i in range(1, len(values))]
    digest = hashlib.sha256(definition.encode()).hexdigest()
    return {
        "method_id": LOG_RETURN_METHOD_ID,
        "method_definition": definition,
        "method_sha256": digest,
        "mathematical_proof": {
            "contract_version": PROOF_CONTRACT_VERSION,
            "theorem_id": LOG_RETURN_THEOREM_ID,
            "method_sha256": digest,
            "prices": values,
            "log_returns": returns,
        },
    }


def test_registered_log_return_identity_verifies_deterministically():
    item = artifact()
    first = verify_mathematical_claim(item, {"method_id": item["method_id"],
                                               "method_sha256": item["method_sha256"]})
    second = verify_mathematical_claim(item)
    assert first["verified"] is True
    assert first["proof_sha256"] == second["proof_sha256"]
    assert first["max_absolute_error"] <= first["absolute_tolerance"]
    assert first["verifier_id"] == "imi-restricted-math-verifier"


def test_unregistered_method_definition_and_caller_boolean_cannot_pass():
    item = artifact()
    item["method_definition"] += "\ncaller_assertion=true"
    item["mathematical_checks"] = {"proof": True}
    assert verify_mathematical_claim(item)["verified"] is False


def test_wrong_method_digest_and_preregistration_binding_fail():
    item = artifact()
    assert verify_mathematical_claim(item, {"method_id": "other",
                                            "method_sha256": item["method_sha256"]})["verified"] is False
    item["mathematical_proof"]["method_sha256"] = "0" * 64
    assert verify_mathematical_claim(item)["verified"] is False


def test_tampered_log_return_is_rejected():
    item = artifact()
    item["mathematical_proof"]["log_returns"][0] += 0.01
    result = verify_mathematical_claim(item)
    assert result["verified"] is False
    assert result["max_absolute_error"] > result["absolute_tolerance"]


def test_invalid_price_domain_and_nonfinite_values_are_rejected():
    item = artifact()
    item["mathematical_proof"]["prices"] = [100.0, 0.0]
    item["mathematical_proof"]["log_returns"] = [0.0]
    assert verify_mathematical_claim(item)["verified"] is False
    item = artifact()
    item["mathematical_proof"]["prices"][1] = float("nan")
    assert verify_mathematical_claim(item)["verified"] is False


def test_manifest_discloses_restricted_scope():
    manifest = verifier_manifest()
    assert manifest["general_purpose_theorem_prover"] is False
    assert manifest["unsupported_claims"] == "BLOCKED"


def test_supplied_preregistration_requires_complete_exact_binding():
    item = artifact()
    assert verify_mathematical_claim(item, {})["verified"] is False
    assert verify_mathematical_claim(item, {
        "method_id": item["method_id"],
    })["verified"] is False
    assert verify_mathematical_claim(item, {
        "method_sha256": item["method_sha256"],
    })["verified"] is False


def test_preregistration_digest_must_be_well_formed_and_match():
    item = artifact()
    method_id = item["method_id"]
    for digest in (None, 12, "not-a-sha256", "0" * 64):
        result = verify_mathematical_claim(item, {
            "method_id": method_id,
            "method_sha256": digest,
        })
        assert result["verified"] is False
    result = verify_mathematical_claim(item, {
        "method_id": method_id,
        "method_sha256": item["method_sha256"].upper(),
    })
    assert result["verified"] is True


def test_non_object_preregistration_fails_closed():
    item = artifact()
    assert verify_mathematical_claim(item, [])["verified"] is False
    assert verify_mathematical_claim(item, "registered")["verified"] is False
