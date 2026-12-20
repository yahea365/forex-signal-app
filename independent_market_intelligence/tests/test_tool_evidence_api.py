from fastapi.testclient import TestClient
import app.main as main
from app.main import app
from app.research.tool_evidence_registry import ToolEvidenceRegistry


def test_tool_evidence_api_append_and_segment_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TOOL_EVIDENCE",
                        ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite")))
    client = TestClient(app)
    record = {
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "tool": "indicator-a", "effective_oos_n": 50,
        "independent_date_clusters": 14, "net_expectancy_lcb_bps": 0.2,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
    }
    posted = client.post("/api/research/tools/evidence", json={"evidence": record})
    assert posted.status_code == 200
    assert posted.json()["promotion"] == "FORBIDDEN"
    listed = client.get("/api/research/tools/evidence",
                         params={"family": "SCALP", "session": "LONDON"})
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["evidence"]["tool"] == "indicator-a"


def test_tool_evidence_api_rejects_raw_data_and_invalid_input(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TOOL_EVIDENCE",
                        ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite")))
    client = TestClient(app)
    r = client.post("/api/research/tools/evidence",
                    json={"evidence": {"family": "SCALP", "returns": [1, 2]}})
    assert r.status_code == 422


def test_tool_evidence_api_reports_validation_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "TOOL_EVIDENCE",
                        ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite")))
    client = TestClient(app)
    r = client.post("/api/research/tools/evidence", json={"evidence": {"family": "SCALP"}})
    assert r.status_code == 422


def test_ledger_selector_uses_exact_segment_and_fail_closed(tmp_path, monkeypatch):
    registry = ToolEvidenceRegistry(str(tmp_path / "evidence.sqlite"))
    registry.append({
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING",
        "tool": "indicator-a", "effective_oos_n": 50,
        "independent_date_clusters": 14, "net_expectancy_lcb_bps": 0.2,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
    })
    monkeypatch.setattr(main, "TOOL_EVIDENCE", registry)
    client = TestClient(app)
    result = client.get("/api/research/tools/select-from-ledger", params={
        "family": "SCALP", "session": "LONDON", "regime": "TRENDING"
    })
    assert result.status_code == 200
    assert result.json()["selected_tool"] == "indicator-a"
    assert result.json()["operational_promotion"] == "FORBIDDEN"
    empty = client.get("/api/research/tools/select-from-ledger", params={
        "family": "SWING", "session": "LONDON", "regime": "TRENDING"
    })
    assert empty.json()["selected_tool"] == "BASELINE_ONLY"


def test_oos_attribution_api_returns_segments_but_never_promotion():
    client = TestClient(app)
    body = {
        "family": "SCALP", "tool": "indicator-a",
        "observations": [
            {"timestamp": "2026-01-05T08:00:00Z", "net_return": 0.001},
            {"timestamp": "2026-01-05T14:00:00Z", "net_return": -0.0002},
        ],
        "regime_by_timestamp": {
            "2026-01-05T08:00:00Z": "TRENDING",
            "2026-01-05T14:00:00Z": "RANGING",
        },
        "costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
    }
    result = client.post("/api/research/tools/attribute-oos", json=body)
    assert result.status_code == 200
    assert len(result.json()["segments"]) == 2
    assert result.json()["raw_oos_observations_persisted"] is False
    assert result.json()["promotion"] == "FORBIDDEN"
    assert result.json()["confidence_bound_status"].startswith("NOT_COMPUTED")


def test_oos_attribution_api_rejects_bad_timestamp():
    client = TestClient(app)
    result = client.post("/api/research/tools/attribute-oos", json={
        "family": "SCALP", "tool": "indicator-a",
        "observations": [{"timestamp": "not-a-time", "net_return": 0.1}],
    })
    assert result.status_code == 422


def test_news_validation_and_window_api():
    client = TestClient(app)
    event = {
        "event_id": "cpi-x", "timestamp": "2026-01-05T13:30:00Z",
        "currency": "USD", "impact": "HIGH", "title": "CPI",
    }
    validated = client.post("/api/research/news/validate", json={
        "events": [event], "snapshot_timestamp": "2026-01-05T14:00:00Z",
        "feed_complete": True, "provider_id": "provider-x",
        "dataset_id": "dataset-1", "licence_reference": "licence-ref",
    })
    assert validated.status_code == 200
    assert validated.json()["feed_status"] == "VALID_ASOF_COMPLETE"
    window = client.post("/api/research/news/high-impact-window", json={
        "events": [event], "now_timestamp": "2026-01-05T13:10:00Z",
    })
    assert window.status_code == 200
    assert window.json()["high_impact_window_active"] is True


def test_news_api_rejects_future_event_lookahead():
    client = TestClient(app)
    result = client.post("/api/research/news/validate", json={
        "events": [{
            "event_id": "future", "timestamp": "2026-01-05T15:00:00Z",
            "currency": "USD", "impact": "HIGH", "title": "CPI",
        }],
        "snapshot_timestamp": "2026-01-05T14:00:00Z",
        "feed_complete": True, "provider_id": "provider-x",
        "dataset_id": "dataset-1", "licence_reference": "licence-ref",
    })
    assert result.status_code == 200
    assert result.json()["feed_status"] == "INCOMPLETE_OR_INVALID"
