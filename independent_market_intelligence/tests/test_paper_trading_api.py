import json
import sqlite3

import pytest

from app.research.paper_trading_api import _load, _store, DB_PATH, DATA_DIR


def _approve_family_manager(tmp_path, signal_id, family, snapshot):
    from app.research.family_manager_decision_registry import FamilyManagerDecisionRegistry
    from app.research.organizational import FAMILY_SPECS

    FamilyManagerDecisionRegistry(str(tmp_path / "family_manager_signal_decisions.sqlite3")).append(
        signal_id=signal_id,
        family=family,
        manager_role_id=FAMILY_SPECS[family]["manager_id"],
        decision="APPROVE",
        rationale="Family manager reviewed the candidate-bound immutable snapshot.",
        evidence_refs=[snapshot["snapshot_id"], snapshot["checksum_sha256"]],
        snapshot_id=snapshot["snapshot_id"],
        snapshot_sha256=snapshot["checksum_sha256"],
    )


def test_paper_replay_registry_is_append_only_and_checksum_verified(tmp_path, monkeypatch):
    path = tmp_path / "paper.sqlite3"
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", path)
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    payload = {
        "simulator_id": "IMI-PAPER-SIM-001", "status": "RESEARCH_ONLY",
        "trades_received": 1, "starting_capital_usd": 100.0,
        "ending_equity_usd": 101.0, "net_pnl_usd": 1.0,
    }
    stored = _store(payload)
    assert _load(stored["run_id"]) == stored
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE paper_replays SET ending_equity_usd=0 WHERE run_id=?",
                       (stored["run_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM paper_replays WHERE run_id=?", (stored["run_id"],))
        row = db.execute("SELECT result_json FROM paper_replays WHERE run_id=?",
                         (stored["run_id"],)).fetchone()
        tampered = json.loads(row[0])
        tampered["ending_equity_usd"] = 9999
        db.execute("DROP TRIGGER paper_replays_no_update")
        db.execute("UPDATE paper_replays SET result_json=? WHERE run_id=?",
                   (json.dumps(tampered), stored["run_id"]))
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        _load(stored["run_id"])


def test_replay_api_uses_only_chief_approved_signal_and_later_stored_snapshot(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.chief_decision_registry import ChiefDecisionRegistry
    from app.research.paper_trading_api import PaperReplayInput, create_paper_replay

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "approved-test-provider")
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", tmp_path / "paper.sqlite3")
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    provenance = {
        "symbol": "EURUSD", "timeframe": "M5", "source": "approved-test-provider",
        "source_license_ref": "licence-ref-001", "provider_dataset_id": "dataset-001",
    }
    before = [{
        "timestamp": (base + timedelta(minutes=i)).isoformat(),
        "open": 1.1, "high": 1.1005, "low": 1.0995, "close": 1.1,
    } for i in range(120)]
    after = [{
        "timestamp": (base + timedelta(minutes=120+i)).isoformat(),
        "open": 1.1, "high": 1.103 if i == 59 else 1.1005,
        "low": 1.0995, "close": 1.102 if i == 59 else 1.1,
    } for i in range(120)]
    initial = registry.save({
        **provenance, "snapshot_id": "SNAP-API-INITIAL",
        "source_timestamp": (base + timedelta(minutes=119)).isoformat(), "candles": before,
    })
    registry.save({
        **provenance, "snapshot_id": "SNAP-API-OUTCOME",
        "source_timestamp": (base + timedelta(minutes=239)).isoformat(), "candles": after,
    })
    issued = (base + timedelta(minutes=119)).isoformat()
    signal = {
        "signal_id": "SIGNAL-API-001", "created_at": issued, "family": "SCALP",
        "symbol": "EURUSD", "timeframe": "M5", "direction": "BUY", "entry": 1.1,
        "stop_loss": 1.099, "take_profits": [1.102], "status": "ACTIVE_RULE_BASED_SIGNAL",
        "candidate_state": "PENDING_CHIEF_REVIEW", "snapshot_id": "SNAP-API-INITIAL",
        "snapshot_sha256": initial["checksum_sha256"], "source": "approved-test-provider",
    }

    class FakeStore:
        def get(self, signal_id):
            return signal if signal_id == "SIGNAL-API-001" else None

    monkeypatch.setattr("app.main.STORE", FakeStore())
    _approve_family_manager(tmp_path, "SIGNAL-API-001", "SCALP", initial)
    ChiefDecisionRegistry(str(tmp_path / "chief_signal_decisions.sqlite3")).append(
        signal_id="SIGNAL-API-001", origin_family="SCALP", decision="APPROVE",
        rationale="Chief reviewed the immutable source snapshot; research-only replay.",
        evidence_refs=["SNAP-API-INITIAL", initial["checksum_sha256"], "licence-ref-001", "dataset-001"],
    )
    request = PaperReplayInput(trades=[{
        "signal_id": "SIGNAL-API-001", "outcome_snapshot_id": "SNAP-API-OUTCOME",
        "quote_to_usd_rate_at_exit": 1.0,
        "costs": {"spread_price": 0.0001, "slippage_price_per_side": 0.00001,
                  "commission_usd_round_turn": 0.07, "swap_usd": 0.0},
    }])
    result = create_paper_replay(request, authorization=None)
    assert result["starting_capital_usd"] == 100.0
    assert result["fixed_lot_per_trade"] == 0.01
    assert result["results"][0]["source_snapshot_id"] == "SNAP-API-OUTCOME"
    assert result["results"][0]["provider_dataset_id"] == "dataset-001"
    assert result["results"][0]["status"] == "CLOSED"


def test_replay_api_rejects_caller_supplied_market_candles(tmp_path, monkeypatch):
    from app.research.paper_trading_api import PaperReplayInput, create_paper_replay
    from fastapi import HTTPException

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "provider-a")
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", tmp_path / "paper.sqlite3")
    body = PaperReplayInput(trades=[{"trade_id": "T-X", "candles": []}])
    with pytest.raises(HTTPException) as exc:
        create_paper_replay(body, authorization=None)
    assert exc.value.status_code == 422


def test_registered_signal_portfolio_replay_uses_later_same_provenance_snapshot(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.paper_trading_api import (
        SignalPortfolioReplayInput, replay_registered_signals,
    )

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "approved-test-provider")
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", tmp_path / "paper.sqlite3")
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    provenance = {
        "symbol": "EURUSD", "timeframe": "M5", "source": "approved-test-provider",
        "source_license_ref": "licence-ref-001", "provider_dataset_id": "dataset-001",
    }
    before = [{
        "timestamp": (base + timedelta(minutes=i)).isoformat(),
        "open": 1.1, "high": 1.1005, "low": 1.0995, "close": 1.1,
    } for i in range(120)]
    after = [{
        "timestamp": (base + timedelta(minutes=120+i)).isoformat(),
        "open": 1.1, "high": 1.103 if i == 59 else 1.1005,
        "low": 1.0995, "close": 1.102 if i == 59 else 1.1,
    } for i in range(120)]
    initial_saved = registry.save({
        **provenance, "snapshot_id": "SIGNAL-SNAPSHOT-001",
        "source_timestamp": (base + timedelta(minutes=119)).isoformat(), "candles": before,
    })
    registry.save({
        **provenance, "snapshot_id": "OUTCOME-SNAPSHOT-001",
        "source_timestamp": (base + timedelta(minutes=239)).isoformat(), "candles": after,
    })
    issued = (base + timedelta(minutes=119)).isoformat()
    signal = {
        "id": "SIGNAL-001", "created_at": issued, "family": "SCALP",
        "symbol": "EURUSD", "direction": "BUY", "reference_price": 1.1,
        "stop_loss": 1.099, "targets": [1.102], "data_status": "VALID",
        "status": "ACTIVE", "snapshot_id": "SIGNAL-SNAPSHOT-001",
        "source": "approved-test-provider", "source_timestamp": issued,
    }

    class FakeStore:
        def get(self, signal_id):
            return signal if signal_id == "SIGNAL-001" else None

    monkeypatch.setattr("app.main.STORE", FakeStore())
    _approve_family_manager(tmp_path, "SIGNAL-001", "SCALP", initial_saved)
    from app.research.chief_decision_registry import ChiefDecisionRegistry
    ChiefDecisionRegistry(str(tmp_path / "chief_signal_decisions.sqlite3")).append(
        signal_id="SIGNAL-001", origin_family="SCALP", decision="APPROVE",
        rationale="Chief reviewed the immutable signal evidence; research-only replay.",
        evidence_refs=["SIGNAL-SNAPSHOT-001", initial_saved["checksum_sha256"], "licence-ref-001", "dataset-001"],
    )
    request = SignalPortfolioReplayInput(trades=[{
        "signal_id": "SIGNAL-001", "outcome_snapshot_id": "OUTCOME-SNAPSHOT-001",
        "quote_to_usd_rate_at_exit": 1.0,
        "costs": {"spread_price": 0.0001, "slippage_price_per_side": 0.00001,
                  "commission_usd_round_turn": 0.07, "swap_usd": 0.0},
    }])
    result = replay_registered_signals(request, authorization=None)
    assert result["starting_capital_usd"] == 100.0
    assert result["fixed_lot_per_trade"] == 0.01
    assert result["closed_trades"] == 1
    assert result["results"][0]["exit_reason"] == "TAKE_PROFIT"
    assert result["results"][0]["source_snapshot_id"] == "OUTCOME-SNAPSHOT-001"


def test_registered_signal_replay_rejects_mismatched_provider_identity(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.paper_trading_api import (
        SignalPortfolioReplayInput, replay_registered_signals,
    )
    from fastapi import HTTPException

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "provider-a")
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", tmp_path / "paper.sqlite3")
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    def rows(offset):
        return [{
            "timestamp": (base + timedelta(minutes=offset+i)).isoformat(),
            "open": 1.1, "high": 1.101, "low": 1.099, "close": 1.1,
        } for i in range(120)]
    initial_saved = registry.save({
        "snapshot_id": "SOURCE-001", "symbol": "EURUSD", "timeframe": "M5",
        "source": "provider-a", "source_license_ref": "licence-a",
        "provider_dataset_id": "dataset-a",
        "source_timestamp": (base + timedelta(minutes=119)).isoformat(),
        "candles": rows(0),
    })
    registry.save({
        "snapshot_id": "OUTCOME-001", "symbol": "EURUSD", "timeframe": "M5",
        "source": "provider-b", "source_license_ref": "licence-b",
        "provider_dataset_id": "dataset-b",
        "source_timestamp": (base + timedelta(minutes=239)).isoformat(),
        "candles": rows(120),
    })
    signal = {
        "id": "SIGNAL-002", "created_at": (base + timedelta(minutes=119)).isoformat(),
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY", "reference_price": 1.1,
        "stop_loss": 1.099, "targets": [1.102], "data_status": "VALID",
        "status": "ACTIVE", "snapshot_id": "SOURCE-001", "source": "provider-a",
    }
    class FakeStore:
        def get(self, signal_id): return signal
    monkeypatch.setattr("app.main.STORE", FakeStore())
    _approve_family_manager(tmp_path, "SIGNAL-002", "SCALP", initial_saved)
    from app.research.chief_decision_registry import ChiefDecisionRegistry
    ChiefDecisionRegistry(str(tmp_path / "chief_signal_decisions.sqlite3")).append(
        signal_id="SIGNAL-002", origin_family="SCALP", decision="APPROVE",
        rationale="Chief reviewed the signal source snapshot; test of provenance mismatch.",
        evidence_refs=["SOURCE-001", initial_saved["checksum_sha256"], "licence-a", "dataset-a"],
    )
    request = SignalPortfolioReplayInput(trades=[{
        "signal_id": "SIGNAL-002", "outcome_snapshot_id": "OUTCOME-001",
        "quote_to_usd_rate_at_exit": 1.0,
        "costs": {"spread_price": 0.0001, "slippage_price_per_side": 0.00001,
                  "commission_usd_round_turn": 0.07, "swap_usd": 0.0},
    }])
    with pytest.raises(HTTPException) as exc:
        replay_registered_signals(request, authorization=None)
    assert exc.value.status_code == 422


def test_chief_decision_endpoint_records_only_evidence_bound_four_family_decisions(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.paper_trading_api import ChiefDecisionInput, record_chief_signal_decision

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    stored = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3")).save({
        "snapshot_id": "CHIEF-SNAPSHOT-001", "symbol": "EURUSD", "timeframe": "M5",
        "source": "provider-a", "source_timestamp": (base + timedelta(minutes=119)).isoformat(),
        "source_license_ref": "licence-a", "provider_dataset_id": "dataset-a",
        "candles": [{
            "timestamp": (base + timedelta(minutes=i)).isoformat(),
            "open": 1.1, "high": 1.101, "low": 1.099, "close": 1.1,
        } for i in range(120)],
    })
    signal = {
        "signal_id": "CHIEF-SIGNAL-001", "status": "ACTIVE_RULE_BASED_SIGNAL",
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY",
        "snapshot_id": "CHIEF-SNAPSHOT-001",
    }

    class FakeStore:
        def get(self, signal_id):
            return signal if signal_id == signal["signal_id"] else None

    monkeypatch.setattr("app.main.STORE", FakeStore())
    from app.research.chief_decision_registry import ChiefDecisionRegistry
    import app.research.organizational_api as organization_api
    monkeypatch.setattr(
        organization_api, "CHIEF_DECISION_REGISTRY",
        ChiefDecisionRegistry(str(tmp_path / "chief_signal_decisions.sqlite3")),
    )
    body = ChiefDecisionInput(
        signal_id="CHIEF-SIGNAL-001", decision="APPROVE",
        rationale="Chief reviewed the immutable source snapshot and its provenance.",
        evidence_refs=["CHIEF-SNAPSHOT-001", stored["checksum_sha256"], "licence-a", "dataset-a"],
    )
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as missing_manager:
        record_chief_signal_decision(body, authorization=None)
    assert missing_manager.value.status_code == 409
    _approve_family_manager(tmp_path, "CHIEF-SIGNAL-001", "SCALP", stored)
    result = record_chief_signal_decision(body, authorization=None)
    assert result["decision"] == "APPROVE"
    assert result["authority"] == "CHIEF_DECISION_ENGINEER"
    assert result["signal_output"] == "DISABLED_RESEARCH_ONLY"
    assert result["broker_execution"] == "DISABLED"
    # The organization and Paper Trading APIs must observe the exact same Chief decision.
    assert organization_api.CHIEF_DECISION_REGISTRY.latest("CHIEF-SIGNAL-001")["decision_id"] == result["decision_id"]


def test_paper_replay_rejects_signal_without_chief_approval(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from fastapi import HTTPException
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.paper_trading_api import (
        SignalPortfolioReplayInput, replay_registered_signals,
    )

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "provider-a")
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", tmp_path / "paper.sqlite3")
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    provenance = {
        "symbol": "EURUSD", "timeframe": "M5", "source": "provider-a",
        "source_license_ref": "licence-a", "provider_dataset_id": "dataset-a",
    }
    initial_saved = registry.save({
        **provenance, "snapshot_id": "UNAPPROVED-SIGNAL-SNAPSHOT",
        "source_timestamp": (base + timedelta(minutes=119)).isoformat(),
        "candles": [{
            "timestamp": (base + timedelta(minutes=i)).isoformat(),
            "open": 1.1, "high": 1.101, "low": 1.099, "close": 1.1,
        } for i in range(120)],
    })
    _approve_family_manager(tmp_path, "UNAPPROVED-SIGNAL", "SCALP", initial_saved)
    registry.save({
        **provenance, "snapshot_id": "UNAPPROVED-OUTCOME-SNAPSHOT",
        "source_timestamp": (base + timedelta(minutes=239)).isoformat(),
        "candles": [{
            "timestamp": (base + timedelta(minutes=120+i)).isoformat(),
            "open": 1.1, "high": 1.101, "low": 1.099, "close": 1.1,
        } for i in range(120)],
    })
    signal = {
        "id": "UNAPPROVED-SIGNAL", "created_at": (base + timedelta(minutes=119)).isoformat(),
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY",
        "reference_price": 1.1, "stop_loss": 1.099, "targets": [1.102],
        "data_status": "VALID", "status": "ACTIVE",
        "snapshot_id": "UNAPPROVED-SIGNAL-SNAPSHOT", "source": "provider-a",
    }

    class FakeStore:
        def get(self, signal_id):
            return signal if signal_id == "UNAPPROVED-SIGNAL" else None

    monkeypatch.setattr("app.main.STORE", FakeStore())
    request = SignalPortfolioReplayInput(trades=[{
        "signal_id": "UNAPPROVED-SIGNAL",
        "outcome_snapshot_id": "UNAPPROVED-OUTCOME-SNAPSHOT",
        "quote_to_usd_rate_at_exit": 1.0,
        "costs": {"spread_price": 0.0001, "slippage_price_per_side": 0.00001,
                  "commission_usd_round_turn": 0.07, "swap_usd": 0.0},
    }])
    with pytest.raises(HTTPException) as exc:
        replay_registered_signals(request, authorization=None)
    assert exc.value.status_code == 422
    assert "Chief approval" in exc.value.detail
