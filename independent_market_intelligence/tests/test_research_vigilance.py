from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.data.snapshot_registry import SnapshotRegistry
from app.research.evaluator_feedback import EvaluatorFeedbackStore
from app.research.performance_memory import PerformanceMemoryStore
from app.research.research_need_store import ResearchNeedStore
from app.research.tool_hypothesis_registry import ToolHypothesisRegistry
from app.research.vigilance import (
    ResearchVigilanceWorker, VigilanceStateStore,
    start_research_vigilance, stop_research_vigilance,
)


class FakeProvider:
    configured = True
    PROVIDER_ID = "TEST_PROVIDER"

    def __init__(self):
        self.current = self._snapshot("VIG-SNAP-1")

    @staticmethod
    def _snapshot(snapshot_id):
        start = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
        candles = []
        for i in range(130):
            close = 1.10 + i * 0.0001
            candles.append({
                "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
                "open": close - 0.00005, "high": close + 0.0001,
                "low": close - 0.0001, "close": close,
            })
        return SimpleNamespace(
            snapshot_id=snapshot_id, symbol="EURUSD", timeframe="M5",
            source="TEST_PROVIDER", source_timestamp=candles[-1]["timestamp"],
            candles=tuple(candles),
        )

    def latest(self, symbol, timeframe, outputsize):
        return self.current


def make_worker(tmp_path, provider=None):
    provider = provider or FakeProvider()
    state = VigilanceStateStore(str(tmp_path / "vigilance.sqlite3"))
    return ResearchVigilanceWorker(
        provider,
        SnapshotRegistry(str(tmp_path / "snapshots.sqlite3")),
        PerformanceMemoryStore(str(tmp_path / "performance.sqlite3")),
        ResearchNeedStore(str(tmp_path / "needs.sqlite3")),
        ToolHypothesisRegistry(str(tmp_path / "hypotheses.sqlite3")),
        EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3")),
        state,
        symbols=["EURUSD"], timeframe="M5", outputsize=130,
        timestamp_semantics="BAR_CLOSE",
        source_license_review_status="APPROVED_BY_OPERATOR",
        source_license_reference="operator-reviewed-source-licence",
    )


def test_vigilance_worker_processes_new_snapshot_once_and_deduplicates(tmp_path):
    worker = make_worker(tmp_path)
    first = worker.run_once()
    assert first["status"] == "COMPLETED"
    assert first["items"][0]["status"] == "PROCESSED_RESEARCH_ONLY"
    assert first["items"][0]["evaluation"] == "NOT_RUN"
    assert first["trade_execution"] == "DISABLED"

    second = worker.run_once()
    assert second["status"] == "COMPLETED"
    assert second["items"][0]["status"] == "SKIPPED_NO_NEW_SNAPSHOT"
    state = worker.state_store.status()
    assert len(state["processed_snapshots"]) == 1
    assert len(state["recent_runs"]) == 2


def test_vigilance_worker_processes_new_snapshot_version(tmp_path):
    provider = FakeProvider()
    worker = make_worker(tmp_path, provider)
    worker.run_once()
    provider.current = provider._snapshot("VIG-SNAP-2")
    result = worker.run_once()
    assert result["items"][0]["snapshot_id"] == "VIG-SNAP-2"
    assert result["items"][0]["status"] == "PROCESSED_RESEARCH_ONLY"


def test_vigilance_worker_requires_operator_source_review_and_explicit_semantics(tmp_path):
    provider = FakeProvider()
    state = VigilanceStateStore(str(tmp_path / "state.sqlite3"))
    args = (
        provider, SnapshotRegistry(str(tmp_path / "s.sqlite3")),
        PerformanceMemoryStore(str(tmp_path / "p.sqlite3")),
        ResearchNeedStore(str(tmp_path / "n.sqlite3")),
        ToolHypothesisRegistry(str(tmp_path / "h.sqlite3")),
        EvaluatorFeedbackStore(str(tmp_path / "f.sqlite3")), state,
    )
    with pytest.raises(ValueError, match="operator source-license"):
        ResearchVigilanceWorker(
            *args, symbols=["EURUSD"], timeframe="M5", outputsize=130,
            timestamp_semantics="BAR_CLOSE",
            source_license_review_status="PENDING",
            source_license_reference="operator-reviewed-source-licence",
        )
    with pytest.raises(ValueError, match="explicit BAR_OPEN or BAR_CLOSE"):
        ResearchVigilanceWorker(
            *args, symbols=["EURUSD"], timeframe="M5", outputsize=130,
            timestamp_semantics="",
            source_license_review_status="APPROVED_BY_OPERATOR",
            source_license_reference="operator-reviewed-source-licence",
        )


def test_vigilance_scheduler_is_opt_in_and_stops_cleanly(tmp_path):
    provider = FakeProvider()
    args = (
        provider, SnapshotRegistry(str(tmp_path / "s.sqlite3")),
        PerformanceMemoryStore(str(tmp_path / "p.sqlite3")),
        ResearchNeedStore(str(tmp_path / "n.sqlite3")),
        ToolHypothesisRegistry(str(tmp_path / "h.sqlite3")),
        EvaluatorFeedbackStore(str(tmp_path / "f.sqlite3")), tmp_path,
    )
    assert start_research_vigilance(*args, environ={"IMI_ENABLE_RESEARCH_VIGILANCE": "false"}) is None
    enabled = {
        "IMI_ENABLE_RESEARCH_VIGILANCE": "true",
        "IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_STATUS": "APPROVED_BY_OPERATOR",
        "IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_REFERENCE": "operator-reviewed-source-licence",
        "IMI_RESEARCH_VIGILANCE_TIMESTAMP_SEMANTICS": "BAR_CLOSE",
        "IMI_RESEARCH_VIGILANCE_INTERVAL_SECONDS": "3600",
        "IMI_RESEARCH_VIGILANCE_SYMBOLS": "EURUSD",
        "IMI_RESEARCH_VIGILANCE_TIMEFRAME": "M5",
        "IMI_RESEARCH_VIGILANCE_OUTPUTSIZE": "130",
    }
    handle = start_research_vigilance(*args, environ=enabled)
    assert handle is not None
    assert handle[0].running
    stop_research_vigilance(handle)
    assert not handle[0].running


def test_vigilance_worker_enforces_persistent_daily_provider_request_budget(tmp_path):
    worker = make_worker(tmp_path)
    worker.max_provider_requests_per_day = 1
    first = worker.run_once()
    assert first["poll_budget"]["provider_requests_used_today"] == 1
    second = worker.run_once()
    assert second["items"][0]["status"] == "SKIPPED_DAILY_REQUEST_BUDGET"
    assert second["poll_budget"]["provider_requests_used_today"] == 1


def test_vigilance_scheduler_refuses_to_start_without_operator_license_attestation(tmp_path):
    provider = FakeProvider()
    args = (
        provider, SnapshotRegistry(str(tmp_path / "s.sqlite3")),
        PerformanceMemoryStore(str(tmp_path / "p.sqlite3")),
        ResearchNeedStore(str(tmp_path / "n.sqlite3")),
        ToolHypothesisRegistry(str(tmp_path / "h.sqlite3")),
        EvaluatorFeedbackStore(str(tmp_path / "f.sqlite3")), tmp_path,
    )
    config = {
        "IMI_ENABLE_RESEARCH_VIGILANCE": "true",
        "IMI_RESEARCH_VIGILANCE_TIMESTAMP_SEMANTICS": "BAR_CLOSE",
        "IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_REFERENCE": "some-reference",
    }
    assert start_research_vigilance(*args, environ=config) is None


def test_vigilance_status_api_reports_disabled_configuration_without_secrets(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    import app.main as main_module

    monkeypatch.setattr(main_module, "VIGILANCE_HANDLE", None)
    client = TestClient(app)
    response = client.get("/api/research/vigilance/status")
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is False
    assert body["status"] == "DISABLED_OR_NOT_CONFIGURED"
    assert "TWELVEDATA_API_KEY" in body["required_configuration"]
    assert "secret" not in str(body).lower()
    assert body["trade_execution"] == "DISABLED"
