from app.research.optimizer import next_parameter_generation

def test_optimizer_generates_bounded_valid_parameter_candidates():
    parents=[{"family":"SWING","selected_parameters":[{"fast":8,"slow":18}]}]
    candidates=next_parameter_generation("SWING",parents,limit=20)
    assert 4<=len(candidates)<=20
    assert all(2<=fast<slow<=150 for fast,slow in candidates)

def test_optimizer_rejects_unknown_family():
    import pytest
    with pytest.raises(ValueError):next_parameter_generation("UNKNOWN")
