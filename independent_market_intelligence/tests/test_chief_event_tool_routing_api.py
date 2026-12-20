from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

import app.main as main
from app.data.snapshot_registry import SnapshotRegistry
from app.research.specialist_evidence_registry import SpecialistEvidenceRegistry


def test_chief_routes_only_event_segment_tools_to_matching_family(tmp_path, monkeypatch):
    snapshots = SnapshotRegistry(str(tmp_path / "snapshots.sqlite"))
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for i in range(120):
        price = 1.1 + i * 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": price, "high": price + 0.00002,
            "low": price - 0.00002, "close": price + 0.00001,
        })
    payload = {
        "snapshot_id": "chief-pre-release-tool-routing",
        "symbol": "EURUSD", "timeframe": "M5", "source": "licensed-test-provider",
        "source_timestamp": (start + timedelta(minutes=601)).isoformat(),
        "source_license_ref": "test-license", "provider_dataset_id": "test-dataset",
        "candles": candles,
    }
    snapshots.save(payload)
    context_payload = {**payload,
        "snapshot_id": "chief-context-h1", "timeframe": "H1",
        "source_timestamp": (start + timedelta(minutes=600)).isoformat(),
    }
    snapshots.save(context_payload)
    monkeypatch.setattr(main, "SNAPSHOTS", snapshots)
    monkeypatch.setattr(main, "SPECIALIST_EVIDENCE",
        SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite")))

    class ToolEvidence:
        def list(self, family, session, regime, limit=500, event_context=None, event_type=None):
            if family != "SCALP" or event_context != "PRE_RELEASE" or event_type != "CPI":
                return []
            evidence = {
                "family": family, "session": session, "regime": regime,
                "event_context": event_context, "event_type": event_type,
                "tool": "pre-release-model-v3",
                "effective_oos_n": 80, "independent_date_clusters": 20,
                "net_expectancy_lcb_bps": 0.6,
                "all_costs_included": True, "temporal_holdout_passed": True,
                "multiple_testing_adjusted": True, "independent_review_passed": True,
                "provenance_verified": True,
            }
            return [{"evidence_id": "tool-evidence-1", "evidence": evidence}]

    monkeypatch.setattr(main, "TOOL_EVIDENCE", ToolEvidence())
    event = {
        "event_id": "cpi-routing", "timestamp": (start + timedelta(minutes=580)).isoformat(),
        "published_at": (start + timedelta(minutes=580)).isoformat(),
        "scheduled_at": (start + timedelta(minutes=616)).isoformat(),
        "impact": "HIGH", "currency": "USD", "title": "CPI", "event_type": "CPI",
    }
    response = TestClient(main.app).post(
        "/api/research/decision/chief-pre-release-tool-routing",
        json={"news": [event], "news_feed_verified": True,
              "context_snapshot_ids": ["chief-context-h1"],
              "expected_context_timeframes": ["H1", "H4"]},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["market_context"]["event_context"] == "PRE_RELEASE"
    assert result["multi_timeframe_scan"]["status"] == "PARTIAL"
    assert result["multi_timeframe_scan"]["timeframe_count"] == 2
    assert result["multi_timeframe_scan"]["missing_context_timeframes"] == ["H4"]
    assert result["family_lanes"]["SCALP"]["adaptive_tool_selection"]["selected_tool"] == "pre-release-model-v3"
    assert result["family_lanes"]["SCALP"]["adaptive_tool_evidence_ids"] == ["tool-evidence-1"]
    assert result["family_lanes"]["SWING"]["adaptive_tool_selection"]["selected_tool"] == "BASELINE_ONLY"
