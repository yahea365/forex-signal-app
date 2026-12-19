import pytest

from app.research.tool_hypothesis_registry import ToolHypothesisRegistry
from app.research.tool_invention import invent_tool_candidates


def proposal():
    spec = invent_tool_candidates("SCALP", "LONDON", "TRENDING", [
        "MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
    ])[0]
    spec.update({
        "need_id": "NEED-REG-1",
        "version_lineage": {"version": 1, "parent_tool_id": None,
                            "source_need_id": "NEED-REG-1",
                            "source_evaluator_feedback_id": None,
                            "content_identity": spec["tool_id"]},
        "preregistration_required": True,
        "independent_evaluation_required": True,
    })
    return spec


def test_hypothesis_registry_is_immutable_and_idempotent(tmp_path):
    store = ToolHypothesisRegistry(str(tmp_path / "hypotheses.sqlite3"))
    first = store.add_many([proposal()])
    second = store.add_many([proposal()])
    assert first["inserted"] == 1
    assert second["duplicates_ignored"] == 1
    assert store.count() == 1
    assert store.list()[0]["status"] == "HYPOTHESIS_ONLY"


def test_same_tool_can_have_distinct_need_lineage_events(tmp_path):
    store = ToolHypothesisRegistry(str(tmp_path / "hypotheses.sqlite3"))
    first = proposal()
    second = proposal()
    second["need_id"] = "NEED-REG-2"
    second["version_lineage"]["source_need_id"] = "NEED-REG-2"
    assert first["tool_id"] == second["tool_id"]
    assert store.add_many([first, second])["inserted"] == 2
    assert len(store.list(tool_id=first["tool_id"])) == 2


@pytest.mark.parametrize("change", [
    {"status": "ACCEPTED"},
    {"operational_eligibility": "ELIGIBLE"},
    {"execution": "ENABLED"},
])
def test_registry_rejects_non_hypothesis_or_operational_proposals(tmp_path, change):
    store = ToolHypothesisRegistry(str(tmp_path / "hypotheses.sqlite3"))
    item = proposal()
    item.update(change)
    with pytest.raises(ValueError):
        store.add_many([item])


def test_registry_rejects_mutated_dsl_fingerprint(tmp_path):
    store = ToolHypothesisRegistry(str(tmp_path / "hypotheses.sqlite3"))
    item = proposal()
    item["buy_rules"][0]["threshold"] += 0.1
    with pytest.raises(ValueError, match="fingerprint"):
        store.add_many([item])
