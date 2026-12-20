"""Fail-closed scientific acceptance gates."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GateResult:
    approved: bool
    reasons: tuple[str, ...]


REQUIRED_GATES = {
    "mathematical_validity": "mathematical validity not demonstrated",
    "statistical_validity": "statistical validity not demonstrated",
    "data_sufficiency": "data/information sufficiency not demonstrated",
    "temporal_oos": "temporal out-of-sample validation not demonstrated",
    "net_economic_validity": "net economic validity after all costs not demonstrated",
}


def acceptance_gates(evidence: Mapping[str, Any] | None) -> GateResult:
    """Fail closed: only a mapping with literal True for every gate can pass.

    Truthy values, non-mapping payloads, and missing keys are not evidence.
    The caller remains responsible for independently attesting provenance;
    this function only enforces the shape and strict Boolean semantics.
    """
    if not isinstance(evidence, Mapping):
        return GateResult(False, tuple(
            f"{message} (evidence payload is not a mapping)"
            for message in REQUIRED_GATES.values()
        ))
    failures = tuple(
        message for key, message in REQUIRED_GATES.items()
        if evidence.get(key) is not True
    )
    return GateResult(not failures, failures)
