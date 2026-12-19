import pytest
import hashlib
import json
from app.research.compiler import compile_invention
from app.research.invention import generate_inventions
from app.research.sandbox import DSL_VERSION


def test_generated_bounded_baseline_compiles_to_versioned_sandbox_program():
    for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
        spec=next(x for x in generate_inventions(family,limit=32)
                  if x["name"]=="bounded_momentum_baseline")
        program=compile_invention(
            spec,
            parameter_values={"short_window":spec["parameter_space"]["short_window"][-1]},
            costs_bps={"spread":0.4,"commission":0.2,"slippage":0.3,"swap":0.1},
            folds=4,
        )
        assert program["dsl_version"]==DSL_VERSION
        assert program["operator"]=="momentum_threshold"
        assert program["folds"]==4
        assert program["window"]==spec["parameter_space"]["short_window"][-1]
        assert sum(program["costs_bps"].values())==pytest.approx(1.0)


def test_free_form_hypothesis_remains_non_compilable():
    spec=generate_inventions("SCALP",limit=1)[0]
    assert "sandbox_binding" not in spec or spec["sandbox_binding"] is None
    with pytest.raises(ValueError,match="no approved sandbox binding"):
        compile_invention(spec)


def test_compiler_rejects_parameter_space_expansion_and_binding_tampering():
    spec=next(x for x in generate_inventions("SCALP",limit=32)
              if x["name"]=="bounded_momentum_baseline")
    with pytest.raises(ValueError,match="outside the preregistered"):
        compile_invention(spec,parameter_values={"short_window":999})
    altered={**spec,"sandbox_binding":{**spec["sandbox_binding"],"operator":"python_exec"}}
    with pytest.raises(ValueError,match="identity checksum mismatch"):
        compile_invention(altered)


def test_compiler_rejects_extra_parameter_and_invalid_costs():
    spec=next(x for x in generate_inventions("SWING",limit=32)
              if x["name"]=="bounded_momentum_baseline")
    with pytest.raises(ValueError,match="outside the registered"):
        compile_invention(spec,parameter_values={"short_window":5,"long_window":90})
    with pytest.raises(ValueError):
        compile_invention(spec,costs_bps={"spread":-1})


def test_compiler_rejects_expression_binding_semantic_mismatch_even_with_valid_identity():
    spec=next(x for x in generate_inventions("SCALP",limit=32)
              if x["name"]=="bounded_momentum_baseline")
    spec["expression_dsl"]="PRICE > 0"
    canonical=json.dumps({k:v for k,v in spec.items() if k!="invention_id"},
                         sort_keys=True,separators=(",",":"),ensure_ascii=False)
    spec["invention_id"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with pytest.raises(ValueError,match="does not semantically match"):
        compile_invention(spec)


def test_compiler_rejects_re_signed_noncanonical_parameter_space_and_status():
    spec=next(x for x in generate_inventions("SCALP",limit=32)
              if x["name"]=="bounded_momentum_baseline")
    altered={**spec,"parameter_space":{**spec["parameter_space"],
                                      "short_window":[3,5,8,13]}}
    canonical=json.dumps({k:v for k,v in altered.items() if k!="invention_id"},
                         sort_keys=True,separators=(",",":"),ensure_ascii=False)
    altered["invention_id"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with pytest.raises(ValueError,match="canonical family grammar"):
        compile_invention(altered)

    non_executable={**spec,"execution_status":"SPECIFICATION_ONLY_NOT_EXECUTABLE"}
    canonical=json.dumps({k:v for k,v in non_executable.items() if k!="invention_id"},
                         sort_keys=True,separators=(",",":"),ensure_ascii=False)
    non_executable["invention_id"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with pytest.raises(ValueError,match="specification-only"):
        compile_invention(non_executable)
