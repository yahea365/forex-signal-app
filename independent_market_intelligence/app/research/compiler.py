"""Fail-closed compiler from registered hypothesis bindings to sandbox DSL."""
from __future__ import annotations

from typing import Any
import hashlib
import hmac
import json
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



def verify_invention_identity(specification: dict[str, Any]) -> None:
    if not isinstance(specification, dict):
        raise ValueError("registered invention specification is required")
    canonical_spec = dict(specification)
    supplied_id = canonical_spec.pop("invention_id", None)
    if (not isinstance(supplied_id, str) or len(supplied_id) != 64
            or any(ch not in "0123456789abcdef" for ch in supplied_id)):
        raise ValueError("invention identity is missing or malformed")
    try:
        canonical = json.dumps(canonical_spec, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("invention specification is not canonical finite JSON") from exc
    expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(expected, supplied_id):
        raise ValueError("invention identity checksum mismatch")


def compile_invention(specification: dict[str, Any], *,
                      parameter_values: dict[str, int] | None = None,
                      costs_bps: dict[str, float] | None = None,
                      train_fraction: float = 0.7,
                      folds: int = 3) -> dict[str, Any]:
    """Compile only a registered, explicit binding; never parse free-form expressions."""
    verify_invention_identity(specification)
    if specification.get("grammar_version") != GRAMMAR_VERSION:
        raise ValueError("invention grammar version is not supported")
    if specification.get("execution_status") != "SANDBOX_COMPILABLE_RESEARCH_ONLY":
        raise ValueError("invention is specification-only and has no approved sandbox binding")
    binding = specification.get("sandbox_binding")
    if not isinstance(binding, dict):
        raise ValueError("this invention has no approved sandbox binding; expression remains specification-only")
    operator = binding.get("operator")
    expected = SUPPORTED_BINDINGS.get(operator)
    if expected is None or binding != expected:
        raise ValueError("sandbox binding is unknown or differs from the compiler allow-list")
    if (specification.get("name") != "bounded_momentum_baseline"
            or specification.get("expression_dsl") !=
            "MOMENTUM(short_window) >= threshold OR MOMENTUM(short_window) <= -threshold"):
        raise ValueError("registered expression does not semantically match the allow-listed sandbox binding")
    family = specification.get("family")
    parameter_space = specification.get("parameter_space")
    if family not in FAMILIES:
        raise ValueError("unknown invention family")
    if not isinstance(parameter_space, dict):
        raise ValueError("invention parameter space is missing")
    if parameter_space != WINDOWS[family]:
        raise ValueError("invention parameter space differs from the canonical family grammar")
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
        "folds": folds,
        "costs_bps": costs_bps or {},
    }
    return validate_program(program)
