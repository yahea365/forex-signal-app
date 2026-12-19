import copy
import hashlib
import json

import pytest
from app.research.compiler import compile_invention
from app.research.invention import generate_inventions
from app.research.sandbox import DSL_VERSION


def baseline(family="SCALP"):
    return next(x for x in generate_inventions(family,limit=32)
                if x["name"]=="bounded_momentum_baseline")


def resign(spec):
    payload={k:v for k,v in spec.items() if k!="invention_id"}
    canonical=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    spec["invention_id"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return spec


def test_generated_bounded_baseline_compiles_to_versioned_sandbox_program():
    for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
        spec=baseline(family)
        program=compile_invention(
            spec, invention_id=spec["invention_id"],
            parameter_values={"short_window":spec["parameter_space"]["short_window"][-1]},
            costs_bps={"spread":0.4,"commission":0.2,"slippage":0.3,"swap":0.1},
        )
        assert program["dsl_version"]==DSL_VERSION
        assert program["operator"]=="momentum_threshold"
        assert program["window"]==spec["parameter_space"]["short_window"][-1]
        assert sum(program["costs_bps"].values())==pytest.approx(1.0)


def test_free_form_hypothesis_remains_non_compilable():
    spec=generate_inventions("SCALP",limit=1)[0]
    with pytest.raises(ValueError,match="specification-only|no approved sandbox binding"):
        compile_invention(spec)


def test_compiler_rejects_parameter_space_expansion_and_binding_tampering():
    spec=baseline()
    expanded=copy.deepcopy(spec)
    expanded["parameter_space"]["short_window"].append(999)
    resign(expanded)
    with pytest.raises(ValueError,match="outside the preregistered"):
        compile_invention(expanded,parameter_values={"short_window":999})

    altered=copy.deepcopy(spec)
    altered["sandbox_binding"]["operator"]="python_exec"
    resign(altered)
    with pytest.raises(ValueError,match="unknown or differs"):
        compile_invention(altered)


def test_compiler_rejects_extra_parameter_and_invalid_costs():
    spec=baseline("SWING")
    with pytest.raises(ValueError,match="outside the registered"):
        compile_invention(spec,parameter_values={"short_window":5,"long_window":90})
    with pytest.raises(ValueError):
        compile_invention(spec,costs_bps={"spread":-1})


def test_compiler_rejects_tampered_specification_and_wrong_registered_id():
    spec=baseline()
    tampered=copy.deepcopy(spec)
    tampered["falsifiable_hypothesis"]="modified after registration"
    with pytest.raises(ValueError,match="hash verification"):
        compile_invention(tampered)
    with pytest.raises(ValueError,match="identity mismatch"):
        compile_invention(spec,invention_id="0"*64)
