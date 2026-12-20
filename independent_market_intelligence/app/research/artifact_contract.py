"""Versioned identity contract for research method artifacts.

A declared digest is not trusted by itself: it must match the canonical
method-definition text carried in the assessment artifact.
"""
from __future__ import annotations

import hashlib
from typing import Any

ARTIFACT_CONTRACT_VERSION = "imi-method-artifact-v1"
MAX_METHOD_DEFINITION_BYTES = 1_000_000


def validate_method_identity(artifact: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if artifact.get("artifact_contract_version") != ARTIFACT_CONTRACT_VERSION:
        reasons.append(f"artifact_contract_version must be {ARTIFACT_CONTRACT_VERSION}")

    method_id = artifact.get("method_id")
    if not isinstance(method_id, str) or not method_id.strip():
        reasons.append("method_id must be a non-empty stable identifier")

    dsl_version = artifact.get("dsl_version")
    if not isinstance(dsl_version, str) or not dsl_version.strip():
        reasons.append("dsl_version must be declared")

    definition = artifact.get("method_definition")
    if not isinstance(definition, str) or not definition.strip():
        reasons.append("canonical method_definition text is required")
    elif len(definition.encode("utf-8")) > MAX_METHOD_DEFINITION_BYTES:
        reasons.append("method_definition exceeds the one-megabyte contract limit")

    digest = artifact.get("method_sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        char not in "0123456789abcdef" for char in digest.lower()
    ):
        reasons.append("method_sha256 must be a 64-character hexadecimal SHA-256")
    elif isinstance(definition, str) and definition.strip():
        actual = hashlib.sha256(definition.encode("utf-8")).hexdigest()
        if digest.lower() != actual:
            reasons.append("method_sha256 does not match canonical method_definition")

    return not reasons, reasons
