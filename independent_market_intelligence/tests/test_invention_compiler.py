import copy
import hashlib
import json

import pytest

from app.research.invention import generate_inventions
from app.research.invention_compiler import compile_invention, verify_invention_identity


def baseline(family="SCALP"):
    return next(x for x in generate_inventions(family, limit=9)
                if x["name"] == "bounded_momentum_baseline")


def test_compiler_maps_only_registered_baseline_parameter_to_restricted_dsl():
    spec = baseline("SWING")
    program = compile_invention(
        spec, spec["invention_id"], {"short_window": 8},
        {"spread": 0.4, "commission": 0.1, "slippage": 0.2, "swap": 0.3},
        train_fraction=0.65,
    )
    assert program == {
        "dsl_version": "imi-sandbox-dsl-v1",
        "operator": "momentum_threshold",
        "window": 8,
        "threshold_bps": 5.0,
        "hold_bars": 1,
        "train_fraction": 0.65,
        "costs_bps": {"spread": 0.4, "commission": 0.1,
                      "slippage": 0.2, "swap": 0.3},
    }


def test_compiler_rejects_specification_only_templates():
    spec = generate_inventions("SCALP", limit=1)[0]
    assert spec["execution_status"] == "SPECIFICATION_ONLY_NOT_EXECUTABLE"
    with pytest.raises(ValueError, match="specification-only"):
        compile_invention(spec, spec["invention_id"], {"short_window": 3})


def test_compiler_rejects_tampered_specification_and_wrong_id():
    spec = baseline()
    tampered = copy.deepcopy(spec)
    tampered["falsifiable_hypothesis"] = "tampered"
    with pytest.raises(ValueError, match="hash verification"):
        compile_invention(tampered, spec["invention_id"], {"short_window": 3})
    with pytest.raises(ValueError, match="identity mismatch"):
        verify_invention_identity(spec, "0" * 64)


@pytest.mark.parametrize("parameters", [
    {},
    {"short_window": 4},
    {"short_window": True},
    {"short_window": 3, "long_window": 30},
])
def test_compiler_rejects_missing_out_of_space_or_unbound_parameters(parameters):
    spec = baseline()
    with pytest.raises(ValueError):
        compile_invention(spec, spec["invention_id"], parameters)


def test_compiler_rejects_binding_tampering_and_bad_costs():
    spec = baseline()
    spec["sandbox_binding"]["operator"] = "python_exec"
    canonical = json.dumps({k:v for k,v in spec.items() if k != "invention_id"},
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    spec["invention_id"] = hashlib.sha256(canonical.encode()).hexdigest()
    with pytest.raises(ValueError, match="operator"):
        compile_invention(spec, spec["invention_id"], {"short_window": 3})

    spec = baseline()
    with pytest.raises(ValueError, match="spread"):
        compile_invention(spec, spec["invention_id"], {"short_window": 3},
                          {"spread": -1})
