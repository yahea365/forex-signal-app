"""Fail-closed compiler from registered hypothesis bindings to sandbox DSL."""
from __future__ import annotations

from typing import Any
from app.research.sandbox import DSL_VERSION, validate_program

SUPPORTED_BINDINGS = {
    "momentum_threshold": {
        "operator": "momentum_threshold",
        "window_parameter": "short_window",
        "threshold_bps": 5.0,
        "hold_bars": 1,
    },
}


def compile_invention(specification: dict[str, Any], *,
                      parameter_values: dict[str, int] | None = None,
                      costs_bps: dict[str, float] | None = None,
                      train_fraction: float = 0.7) -> dict[str, Any]:
    """Compile only a registered, explicit binding; never parse free-form expressions."""
    if not isinstance(specification, dict):
        raise ValueError("registered invention specification is required")
    binding = specification.get("sandbox_binding")
    if not isinstance(binding, dict):
        raise ValueError("this invention has no approved sandbox binding; expression remains specification-only")
    operator = binding.get("operator")
    expected = SUPPORTED_BINDINGS.get(operator)
    if expected is None or binding != expected:
        raise ValueError("sandbox binding is unknown or differs from the compiler allow-list")
    family = specification.get("family")
    parameter_space = specification.get("parameter_space")
    if family not in {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}:
        raise ValueError("unknown invention family")
    if not isinstance(parameter_space, dict):
        raise ValueError("invention parameter space is missing")
    parameter_name = binding["window_parameter"]
    allowed_windows = parameter_space.get(parameter_name)
    if not isinstance(allowed_windows, list) or not allowed_windows:
        raise ValueError("bound parameter is not declared by this invention")
    parameter_values = parameter_values or {}
    if set(parameter_values) - {parameter_name}:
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
