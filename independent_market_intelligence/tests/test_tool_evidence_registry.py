import json
import sqlite3
import pytest
from app.research.tool_evidence_registry import ToolEvidenceRegistry


def record(**overrides):
    item = {
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "tool": "indicator-x", "effective_oos_n": 50,
        "independent_date_clusters": 14, "net_expectancy_lcb_bps": 0.3,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
    }
    item.update(overrides)
    return item


def test_append_only_fingerprinted_segmented_evidence(tmp_path):
    db = tmp_path / "tools.sqlite"
    registry = ToolEvidenceRegistry(str(db))
    first = registry.append(record())
    second = registry.append(record(net_expectancy_lcb_bps=0.4))
    assert first["evidence_id"] != second["evidence_id"]
    assert first["evidence_fingerprint"] != second["evidence_fingerprint"]
    assert registry.list(family="SCALP", session="LONDON", regime="TRENDING", limit=20)
    assert len(registry.list()) == 2
    assert first["promotion"] == "FORBIDDEN"


@pytest.mark.parametrize("bad", [
    {"returns": [0.1, 0.2]}, {"trades": [{"pnl": 3}]},
    {"candles": [{"close": 1.0}]}, {"raw_data": "secret"},
])
def test_registry_refuses_raw_samples(bad, tmp_path):
    item = record()
    item.update(bad)
    with pytest.raises(ValueError):
        ToolEvidenceRegistry(str(tmp_path / "db.sqlite")).append(item)


def test_invalid_and_nonfinite_evidence_rejected(tmp_path):
    registry = ToolEvidenceRegistry(str(tmp_path / "db.sqlite"))
    with pytest.raises(ValueError):
        registry.append(record(effective_oos_n=True))
    with pytest.raises(ValueError):
        registry.append(record(net_expectancy_lcb_bps=float("nan")))
    with pytest.raises(ValueError):
        registry.append({"family": "SCALP"})


def test_database_records_are_append_only_summaries(tmp_path):
    path = str(tmp_path / "db.sqlite")
    registry = ToolEvidenceRegistry(path)
    result = registry.append(record())
    with sqlite3.connect(path) as db:
        row = db.execute("SELECT evidence_fingerprint,evidence_json FROM tool_evidence").fetchone()
    assert row[0] == result["evidence_fingerprint"]
    parsed = json.loads(row[1])
    assert "returns" not in parsed and "candles" not in parsed


def test_event_context_is_persisted_and_can_be_filtered_exactly(tmp_path):
    registry = ToolEvidenceRegistry(str(tmp_path / "event-tools.sqlite"))
    base = {
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "tool": "event-alpha", "effective_oos_n": 80,
        "independent_date_clusters": 20, "net_expectancy_lcb_bps": 0.6,
        "event_context": "PRE_RELEASE",
    }
    registry.append(base)
    registry.append({**base, "tool": "normal-alpha", "event_context": "NO_EVENT"})
    pre = registry.list("SCALP", "LONDON", "TRENDING", limit=20, event_context="PRE_RELEASE")
    assert len(pre) == 1
    assert pre[0]["evidence"]["tool"] == "event-alpha"


def test_event_type_is_persisted_and_filtered_exactly(tmp_path):
    registry = ToolEvidenceRegistry(str(tmp_path / "event-types.sqlite"))
    base = {
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "tool": "indicator-tool", "effective_oos_n": 80,
        "independent_date_clusters": 20, "net_expectancy_lcb_bps": 0.6,
        "event_context": "PRE_RELEASE", "event_type": "CPI",
    }
    registry.append(base)
    registry.append({**base, "tool": "nfp-tool", "event_type": "NFP"})
    cpi = registry.list("SCALP", "LONDON", "TRENDING", limit=20,
                        event_context="PRE_RELEASE", event_type="CPI")
    assert len(cpi) == 1
    assert cpi[0]["evidence"]["tool"] == "indicator-tool"
