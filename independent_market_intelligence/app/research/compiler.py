"""Fail-closed compiler from immutable registered hypotheses to sandbox DSL."""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from app.research.sandbox import DSL_VERSION, validate_program
from app.research.invention import FAMILIES, GRAMMAR_VERSION, WINDOWS

SUPPORTED_BINDINGS = {
    "momentum_threshold": {
        "operator": "momentum_threshold",
        "window_parameter": "short_window",
        "threshold_bps": 5.0,
        "hold_bars": 1,
    },
}
FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}


def verify_invention_identity(specification: dict[str, Any],
                              invention_id: str | None = None) -> str:
    """Verify the canonical SHA-256 ID before trusting any executable binding."""
    if not isinstance(specification, dict):
        raise ValueError("registered invention specification is required")
    canonical_spec = dict(specification)
    embedded_id = canonical_spec.pop("invention_id", None)
    expected_id = invention_id or embedded_id
    if not isinstance(expected_id, str) or len(expected_id) != 64 or embedded_id != expected_id:
        raise ValueError("invention identity mismatch")
    canonical = json.dumps(canonical_spec, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False)
    actual_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(actual_id, expected_id):
        raise ValueError("invention specification hash verification failed")
    return expected_id


def compile_invention(specification: dict[str, Any], *,
                      invention_id: str | None = None,
                      parameter_values: dict[str, int] | None = None,
                      costs_bps: dict[str, float] | None = None,
                      train_fraction: float = 0.7) -> dict[str, Any]:
    """Compile only a registered, hash-verified binding; never parse free-form expressions."""
    verify_invention_identity(specification, invention_id)
    if specification.get("execution_status") != "SANDBOX_COMPILABLE_RESEARCH_ONLY":
        raise ValueError("this invention is specification-only and has no approved sandbox binding")
    if specification.get("grammar_version") != GRAMMAR_VERSION:
        raise ValueError("invention grammar version is not supported")
    if specification.get("execution_status") != "SANDBOX_COMPILABLE_RESEARCH_ONLY":
        raise ValueError("invention is specification-only and cannot be compiled")
    binding = specification.get("sandbox_binding")
    if not isinstance(binding, dict):
        raise ValueError("this invention has no approved sandbox binding; expression remains specification-only")
    operator = binding.get("operator")
    expected = SUPPORTED_BINDINGS.get(operator)
    if expected is None or binding != expected:
        raise ValueError("sandbox binding is unknown or differs from the compiler allow-list")
    family = specification.get("family")
    parameter_space = specification.get("parameter_space")
    if family not in FAMILIES:
        raise ValueError("unknown invention family")
    if not isinstance(parameter_space, dict):
        raise ValueError("invention parameter space is missing")
    parameter_name = binding["window_parameter"]
    allowed_windows = parameter_space.get(parameter_name)
    if not isinstance(allowed_windows, list) or not allowed_windows:
        raise ValueError("bound parameter is not declared by this invention")
    parameter_values = {} if parameter_values is None else parameter_values
    if not isinstance(parameter_values, dict) or set(parameter_values) - {parameter_name}:
        raise ValueError("compiler received parameters outside the registered binding")
    window = parameter_values.get(parameter_name, allowed_windows[0])
    if isinstance(window, bool) or not isinstance(window, int) or window not in allowed_windows:
        raise ValueError("selected window is outside the preregistered parameter space")
    program = {
        "dsl_version": DSL_VERSION,
        "operator": operator,
        "window": window,
        "threshold_bps": binding["threshold_bps"],
        "hold_bars": binding["hold_bars"],
        "train_fraction": train_fraction,
        "costs_bps": costs_bps or {},
    }
    return validate_program(program)
