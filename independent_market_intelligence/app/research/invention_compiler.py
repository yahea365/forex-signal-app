"""Compile only explicitly bound, versioned hypotheses into the restricted sandbox DSL.

This compiler never parses or evaluates free-form expression text. A hypothesis is
compilable only when its immutable specification hash is valid and it carries an
explicit, allow-listed sandbox binding.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from app.research.sandbox import DSL_VERSION, validate_program

ALLOWED_BINDING_FIELDS = {
    "operator", "window_parameter", "threshold_bps", "hold_bars"
}


def verify_invention_identity(specification: dict[str, Any], invention_id: str) -> None:
    if not isinstance(specification, dict) or not isinstance(invention_id, str):
        raise ValueError("invalid invention specification or identity")
    canonical_spec = dict(specification)
    supplied_id = canonical_spec.pop("invention_id", None)
    if supplied_id != invention_id or len(invention_id) != 64:
        raise ValueError("invention identity mismatch")
    canonical = json.dumps(
        canonical_spec, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False,
    )
    expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not hashlib.compare_digest(expected, invention_id):
        raise ValueError("invention specification hash verification failed")


def compile_invention(
    specification: dict[str, Any],
    invention_id: str,
    parameters: dict[str, Any] | None = None,
    costs_bps: dict[str, float] | None = None,
    train_fraction: float = 0.7,
) -> dict[str, Any]:
    """Compile a bound baseline; arbitrary expression strings are never executed."""
    verify_invention_identity(specification, invention_id)
    if specification.get("execution_status") != "SANDBOX_COMPILABLE_RESEARCH_ONLY":
        raise ValueError("invention is specification-only and has no approved sandbox binding")
    binding = specification.get("sandbox_binding")
    if not isinstance(binding, dict) or set(binding) != ALLOWED_BINDING_FIELDS:
        raise ValueError("invention sandbox binding is missing or contains unsupported fields")
    operator = binding.get("operator")
    if operator != "momentum_threshold":
        raise ValueError("invention binding operator is not compiler-approved")
    parameter_name = binding.get("window_parameter")
    parameter_space = specification.get("parameter_space")
    if not isinstance(parameter_name, str) or not isinstance(parameter_space, dict):
        raise ValueError("invention parameter space is invalid")
    allowed_values = parameter_space.get(parameter_name)
    if not isinstance(allowed_values, list) or not allowed_values:
        raise ValueError("bound parameter is absent from the declared parameter space")
    parameters = {} if parameters is None else parameters
    if not isinstance(parameters, dict) or set(parameters) - {parameter_name}:
        raise ValueError("only the declared bound parameter may be supplied")
    if parameter_name not in parameters:
        raise ValueError(f"parameter {parameter_name} must be selected explicitly")
    selected_window = parameters[parameter_name]
    if isinstance(selected_window, bool) or selected_window not in allowed_values:
        raise ValueError(f"{parameter_name} must be one of the declared values {allowed_values}")
    program = {
        "dsl_version": DSL_VERSION,
        "operator": operator,
        "window": selected_window,
        "threshold_bps": binding["threshold_bps"],
        "hold_bars": binding["hold_bars"],
        "train_fraction": train_fraction,
        "costs_bps": costs_bps or {},
    }
    return validate_program(program)
