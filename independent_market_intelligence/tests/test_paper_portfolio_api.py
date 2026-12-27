from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.data.snapshot_registry import SnapshotRegistry
from app.research.chief_decision_registry import ChiefDecisionRegistry
from app.research.family_manager_decision_registry import FamilyManagerDecisionRegistry
from app.research.organizational import FAMILY_SPECS
from app.research.paper_portfolio_api import (
    OpenPositionInput, PositionSnapshotInput, open_paper_position,
    mark_paper_position, close_paper_position, paper_account,
)


def _snapshot(registry, snapshot_id, source_time, close):
    start = source_time - timedelta(minutes=119)
    candles = []
    for i in range(120):
        price = close
        candles.append({
            "timestamp": (start + timedelta(minutes=i)).isoformat(),
            "open": price, "high": price + 0.0002,
            "low": price - 0.0002, "close": price,
        })
    return registry.save({
        "snapshot_id": snapshot_id, "symbol": "EURUSD", "timeframe": "M5",
        "source": "provider-a", "source_timestamp": source_time.isoformat(),
        "source_license_ref": "licence-a", "provider_dataset_id": "dataset-a",
        "candles": candles,
    })


def _approved_signal(tmp_path, monkeypatch):
    import app.main
    import app.research.paper_trading_api as replay_api
    import app.research.paper_portfolio_api as portfolio_api

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "provider-a")
    monkeypatch.setattr(portfolio_api, "DATA_DIR", tmp_path)
    monkeypatch.setattr(portfolio_api, "DB_PATH", tmp_path / "paper_portfolio.sqlite3")
    monkeypatch.setattr(portfolio_api, "fetch_biquote_economic_calendar", lambda **kwargs: {"items": [], "provider_id": "TEST_CALENDAR"})
    monkeypatch.setattr(replay_api, "DATA_DIR", tmp_path)
    monkeypatch.setattr(portfolio_api, "fetch_biquote_live_quotes", lambda symbols: {
        "quotes": [{
            "symbol": "EURUSD", "freshness": "FRESH", "bid": 1.09995,
            "ask": 1.10005, "mid": 1.1, "spread": 0.0001,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "upstream_source": "ScoreCM.com", "quote_age_seconds": 0.5,
        }]
    })

    now = datetime.now(timezone.utc)
    source_time = now - timedelta(seconds=3)
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    saved = _snapshot(registry, "SIGNAL-SNAPSHOT", source_time, 1.1000)
    signal = {
        "signal_id": "PAPER-SIGNAL-001", "status": "ACTIVE_RULE_BASED_SIGNAL",
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY",
        "created_at": (source_time + timedelta(seconds=1)).isoformat(),
        "entry": 1.1000, "stop_loss": 1.0990, "take_profits": [1.1020, 1.1030, 1.1040],
        "snapshot_id": "SIGNAL-SNAPSHOT", "snapshot_sha256": saved["checksum_sha256"],
        "source": "provider-a", "data_status": "VALID",
    }

    class FakeStore:
        def get(self, signal_id):
            return signal if signal_id == signal["signal_id"] else None

    monkeypatch.setattr(app.main, "STORE", FakeStore())
    manager = FAMILY_SPECS["SCALP"]["manager_id"]
    FamilyManagerDecisionRegistry(str(tmp_path / "family_manager_signal_decisions.sqlite3")).append(
        signal_id=signal["signal_id"], family="SCALP", manager_role_id=manager,
        decision="APPROVE", rationale="Verified family evidence and immutable source snapshot.",
        evidence_refs=["SIGNAL-SNAPSHOT", saved["checksum_sha256"]],
        snapshot_id="SIGNAL-SNAPSHOT", snapshot_sha256=saved["checksum_sha256"],
    )
    ChiefDecisionRegistry(str(tmp_path / "chief_signal_decisions.sqlite3")).append(
        signal_id=signal["signal_id"], origin_family="SCALP", decision="APPROVE",
        rationale="Chief approved the manager-reviewed candidate.",
        evidence_refs=["SIGNAL-SNAPSHOT", saved["checksum_sha256"], "licence-a", "dataset-a"],
    )
    return registry, signal


def _costs():
    return {
        "spread_price": 0.0001,
        "slippage_price_per_side": 0.00001,
        "commission_usd_round_turn": 0.07,
        "swap_usd": 0.0,
    }


def test_persistent_paper_position_open_mark_close_and_account(tmp_path, monkeypatch):
    registry, signal = _approved_signal(tmp_path, monkeypatch)
    opened = open_paper_position(
        OpenPositionInput(signal_id=signal["signal_id"], quote_to_usd_rate=1.0,
                          conversion_source="USD quote currency; conversion=1",
                          costs=_costs()),
        authorization=None,
    )
    position_id = opened["position_id"]
    assert opened["event_type"] == "OPEN"
    assert opened["lot_size"] == 0.01
    assert opened["chief_decision_id"]

    with pytest.raises(HTTPException) as duplicate:
        open_paper_position(
            OpenPositionInput(signal_id=signal["signal_id"], quote_to_usd_rate=1.0,
                              conversion_source="USD quote currency; conversion=1",
                              costs=_costs()),
            authorization=None,
        )
    assert duplicate.value.status_code == 409

    mark_time = datetime.now(timezone.utc) + timedelta(seconds=1)
    _snapshot(registry, "MARK-SNAPSHOT", mark_time, 1.1005)
    marked = mark_paper_position(
        position_id,
        PositionSnapshotInput(snapshot_id="MARK-SNAPSHOT", quote_to_usd_rate=1.0,
                              conversion_source="USD quote currency; conversion=1", costs=_costs()),
        authorization=None,
    )
    assert marked["event_type"] == "MARK"
    assert marked["mark"]["estimated_net_liquidation_pnl_usd"] > 0

    close_time = datetime.now(timezone.utc) + timedelta(seconds=2)
    _snapshot(registry, "CLOSE-SNAPSHOT", close_time, 1.1010)
    closed = close_paper_position(
        position_id,
        PositionSnapshotInput(snapshot_id="CLOSE-SNAPSHOT", quote_to_usd_rate=1.0,
                              conversion_source="USD quote currency; conversion=1", costs=_costs()),
        authorization=None,
    )
    assert closed["event_type"] == "CLOSE"
    assert closed["net_pnl_usd"] > 0

    account = paper_account(authorization=None)
    assert account["starting_balance_usd"] == 100.0
    assert account["balance_usd"] == pytest.approx(100.81)
    assert account["equity_usd"] == pytest.approx(100.81)
    assert account["open_positions"] == []
    assert account["closed_positions"][0]["status"] == "CLOSED"
    assert account["ledger"] == "APPEND_ONLY_SHA256"


def test_paper_open_requires_manager_and_chief_approval(tmp_path, monkeypatch):
    import app.main
    import app.research.paper_trading_api as replay_api
    import app.research.paper_portfolio_api as portfolio_api

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "provider-a")
    monkeypatch.setattr(portfolio_api, "DATA_DIR", tmp_path)
    monkeypatch.setattr(portfolio_api, "DB_PATH", tmp_path / "paper_portfolio.sqlite3")
    monkeypatch.setattr(replay_api, "DATA_DIR", tmp_path)
    now = datetime.now(timezone.utc)
    saved = _snapshot(SnapshotRegistry(str(tmp_path / "snapshots.sqlite3")),
                      "NO-APPROVAL-SNAPSHOT", now - timedelta(seconds=3), 1.1)
    signal = {
        "signal_id": "NO-APPROVAL-SIGNAL", "status": "ACTIVE_RULE_BASED_SIGNAL",
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY",
        "created_at": (now - timedelta(seconds=2)).isoformat(), "entry": 1.1,
        "stop_loss": 1.099, "take_profits": [1.102], "snapshot_id": "NO-APPROVAL-SNAPSHOT",
        "snapshot_sha256": saved["checksum_sha256"], "source": "provider-a", "data_status": "VALID",
    }
    class FakeStore:
        def get(self, signal_id):
            return signal if signal_id == signal["signal_id"] else None
    monkeypatch.setattr(app.main, "STORE", FakeStore())

    with pytest.raises(HTTPException) as exc:
        open_paper_position(
            OpenPositionInput(signal_id=signal["signal_id"], quote_to_usd_rate=1.0,
                              conversion_source="test", costs=_costs()),
            authorization=None,
        )
    assert exc.value.status_code == 409
    assert "family manager" in exc.value.detail.lower()


def test_paper_position_ledger_rejects_mutation(tmp_path, monkeypatch):
    import app.research.paper_portfolio_api as portfolio_api
    monkeypatch.setattr(portfolio_api, "DATA_DIR", tmp_path)
    monkeypatch.setattr(portfolio_api, "DB_PATH", tmp_path / "paper_portfolio.sqlite3")
    from app.research.paper_portfolio_api import _append, _init
    _init()
    _append("P1", "S1", "OPEN", "SNAP1", {"position_id":"P1","signal_id":"S1"})
    import sqlite3
    with sqlite3.connect(tmp_path / "paper_portfolio.sqlite3") as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE paper_position_events SET event_type='CLOSE' WHERE position_id='P1'")


def test_paper_mark_automatically_closes_on_take_profit_touch(tmp_path, monkeypatch):
    registry, signal = _approved_signal(tmp_path, monkeypatch)
    opened = open_paper_position(
        OpenPositionInput(signal_id=signal["signal_id"], quote_to_usd_rate=1.0,
                          conversion_source="USD quote currency; conversion=1",
                          costs=_costs()),
        authorization=None,
    )
    target_time = datetime.now(timezone.utc) + timedelta(seconds=1)
    _snapshot(registry, "TARGET-SNAPSHOT", target_time, 1.1020)
    result = mark_paper_position(
        opened["position_id"],
        PositionSnapshotInput(snapshot_id="TARGET-SNAPSHOT", quote_to_usd_rate=1.0,
                              conversion_source="USD quote currency; conversion=1", costs=_costs()),
        authorization=None,
    )
    assert result["automatic_close"]["event_type"] == "CLOSE"
    assert result["automatic_close"]["exit_reason"] == "TAKE_PROFIT_1"
    assert result["automatic_close"]["net_pnl_usd"] > 0
    account = paper_account(authorization=None)
    assert account["open_positions"] == []
    assert account["closed_positions"][0]["status"] == "CLOSED"


def test_server_paper_monitor_does_not_call_provider_without_open_positions(tmp_path, monkeypatch):
    import app.research.paper_portfolio_api as api
    monkeypatch.setenv("IMI_ENV","development")
    monkeypatch.delenv("IMI_API_TOKEN",raising=False)
    monkeypatch.setattr(api,"DATA_DIR",tmp_path)
    monkeypatch.setattr(api,"DB_PATH",tmp_path/"paper_portfolio.sqlite3")
    monkeypatch.setattr(api,"fetch_biquote_live_quotes",lambda **kwargs: (_ for _ in ()).throw(AssertionError("no open positions; no quote call expected")))
    result=api.monitor_open_paper_positions()
    assert result["status"]=="NO_OPEN_POSITIONS"
    assert result["checked"]==0
    assert result["broker_execution"]=="DISABLED"


def test_paper_entry_is_blocked_near_exact_high_impact_calendar_event(tmp_path, monkeypatch):
    import app.research.paper_portfolio_api as api
    _, signal = _approved_signal(tmp_path, monkeypatch)
    now=datetime.now(timezone.utc)
    monkeypatch.setattr(api,"fetch_biquote_economic_calendar",lambda **kwargs:{
        "provider_id":"BIQUOTE_PUBLIC_ECONOMIC_CALENDAR",
        "retrieved_at":now.isoformat(),
        "items":[{
            "event_id":"FOMC-TEST","name":"Federal Reserve Rate Decision",
            "currency":"USD","importance":"high",
            "timestamp":(now+timedelta(minutes=10)).isoformat(),
            "time_mode":"exact","actual":None,"forecast":None,"previous":None,
        }],
    })
    with pytest.raises(HTTPException) as exc:
        open_paper_position(
            OpenPositionInput(signal_id=signal["signal_id"],quote_to_usd_rate=1.0,
                conversion_source="USD quote currency; conversion=1",costs=_costs()),
            authorization=None,
        )
    assert exc.value.status_code==409
    assert "economic event" in exc.value.detail.lower()
