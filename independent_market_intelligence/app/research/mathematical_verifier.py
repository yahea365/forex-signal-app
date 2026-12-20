"""Restricted, deterministic server-side verifier for registered math theorems.

This module verifies only explicitly allowlisted theorem contracts. It is not a
general theorem prover and must never infer correctness from caller booleans.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

VERIFIER_ID = "imi-restricted-math-verifier"
VERIFIER_VERSION = "1.0.0"
PROOF_CONTRACT_VERSION = "imi-math-proof-v1"
LOG_RETURN_THEOREM_ID = "log-return-telescoping-v1"
LOG_RETURN_METHOD_ID = "log-return-telescoping-v1"
LOG_RETURN_METHOD_DEFINITION = (
    "imi-math-method-v1\n"
    "method_id=log-return-telescoping-v1\n"
    "formula=log(P_t/P_(t-1))\n"
    "claim=sum(log(P_i/P_(i-1)))=log(P_n/P_0)\n"
    "domain=all_prices_strictly_positive"
)
ABSOLUTE_TOLERANCE = 1e-10


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def verifier_manifest() -> dict[str, Any]:
    return {
        "verifier_id": VERIFIER_ID,
        "verifier_version": VERIFIER_VERSION,
        "proof_contract_version": PROOF_CONTRACT_VERSION,
        "supported_theorems": [{
            "theorem_id": LOG_RETURN_THEOREM_ID,
            "method_id": LOG_RETURN_METHOD_ID,
            "method_definition": LOG_RETURN_METHOD_DEFINITION,
            "status": "SUPPORTED_RESTRICTED_IDENTITY",
        }],
        "general_purpose_theorem_prover": False,
        "unsupported_claims": "BLOCKED",
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
    }


def verify_mathematical_claim(artifact: dict[str, Any],
                              preregistration: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verify one allowlisted log-return identity against finite positive prices.

    The canonical method definition is fixed in server code. Proof inputs are
    bound to its SHA-256 identity. No caller-supplied tolerance or pass flag is
    accepted. Numerical evaluation is deterministic within a fixed tolerance;
    this is a restricted identity check, not arbitrary symbolic proof.
    """
    base = {
        "verifier_id": VERIFIER_ID,
        "verifier_version": VERIFIER_VERSION,
        "proof_contract_version": PROOF_CONTRACT_VERSION,
        "verified": False,
        "theorem_id": None,
        "method_sha256": None,
        "proof_sha256": None,
        "observations": 0,
        "max_absolute_error": None,
        "absolute_tolerance": ABSOLUTE_TOLERANCE,
        "limitations": ["restricted allowlisted theorem; not a general theorem prover"],
    }
    if not isinstance(artifact, dict):
        return {**base, "reason": "artifact must be an object"}
    definition = artifact.get("method_definition")
    digest = artifact.get("method_sha256")
    if (artifact.get("method_id") != LOG_RETURN_METHOD_ID or
        definition != LOG_RETURN_METHOD_DEFINITION or
        not isinstance(digest, str) or
        hashlib.sha256(LOG_RETURN_METHOD_DEFINITION.encode("utf-8")).hexdigest() != digest.lower()):
        return {**base, "reason": "method identity is not the exact server-registered theorem definition"}
    if preregistration is not None:
        if not isinstance(preregistration, dict):
            return {**base, "reason": "frozen preregistration must be an object"}
        prereg_method = preregistration.get("method_id")
        prereg_digest = preregistration.get("method_sha256")
        # A supplied frozen preregistration is a binding contract, not optional
        # metadata. Missing or malformed fields must not silently disable binding.
        if prereg_method != LOG_RETURN_METHOD_ID:
            return {**base, "reason": "frozen preregistration method_id does not match verifier theorem"}
        if (not isinstance(prereg_digest, str) or len(prereg_digest) != 64 or
            any(char not in "0123456789abcdefABCDEF" for char in prereg_digest) or
            prereg_digest.lower() != digest.lower()):
            return {**base, "reason": "frozen preregistration method digest does not match verifier theorem"}
    proof = artifact.get("mathematical_proof")
    if (not isinstance(proof, dict) or
        set(proof) != {"contract_version", "theorem_id", "method_sha256", "prices", "log_returns"} or
        proof.get("contract_version") != PROOF_CONTRACT_VERSION):
        return {**base, "reason": "mathematical_proof must match the exact versioned proof contract"}
    if proof.get("theorem_id") != LOG_RETURN_THEOREM_ID:
        return {**base, "reason": "theorem_id is not supported"}
    if proof.get("method_sha256") != digest.lower():
        return {**base, "reason": "proof certificate is not bound to the method digest"}
    prices, claimed = proof.get("prices"), proof.get("log_returns")
    if not isinstance(prices, list) or len(prices) < 2 or len(prices) > 200000:
        return {**base, "reason": "prices must contain 2..200000 observations"}
    if not isinstance(claimed, list) or len(claimed) != len(prices) - 1:
        return {**base, "reason": "log_returns must contain exactly one value per price transition"}
    numeric_prices, numeric_claimed = [], []
    for value in prices:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            return {**base, "reason": "all prices must be finite and strictly positive"}
        numeric_prices.append(float(value))
    for value in claimed:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return {**base, "reason": "all claimed log returns must be finite numbers"}
        numeric_claimed.append(float(value))
    calculated = [math.log(numeric_prices[i]) - math.log(numeric_prices[i - 1])
                  for i in range(1, len(numeric_prices))]
    errors = [abs(a - b) for a, b in zip(calculated, numeric_claimed)]
    telescoped = math.fsum(calculated)
    endpoint = math.log(numeric_prices[-1]) - math.log(numeric_prices[0])
    max_error = max(errors, default=0.0)
    identity_error = abs(telescoped - endpoint)
    verified = max_error <= ABSOLUTE_TOLERANCE and identity_error <= ABSOLUTE_TOLERANCE
    proof_sha = _sha256(proof)
    return {
        **base,
        "verified": verified,
        "theorem_id": LOG_RETURN_THEOREM_ID,
        "method_sha256": digest.lower(),
        "proof_sha256": proof_sha,
        "observations": len(numeric_prices),
        "max_absolute_error": max(max_error, identity_error),
        "identity_error": identity_error,
        "reason": None if verified else "numeric identity residual exceeds the fixed verifier tolerance",
        "domain_checks": {"finite_prices": True, "strictly_positive_prices": True,
                          "aligned_returns": True},
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
    }
