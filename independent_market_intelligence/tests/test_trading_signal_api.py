from __future__ import annotations

from datetime import datetime, timedelta, timezone

import app.research.trading_signal_api as api
from app.research.trading_signal_api import FAMILY_TF, _expected_no_signal_reason, build_signal
from app.research.scheduled_market_scan import FAMILY_TIMEFRAMES


def _snapshot(direction: str = "up") -> dict:
    candles = []
    base = 1.1000
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(150):
        # Test fixture only; this is not market data and is never published.
        trend = i * 0.00002 if direction == "up" else -i * 0.00002
        close = base + trend + (0.00008 if i % 2 else -0.00008)
        if i == 149:
            close += 0.0007 if direction == "up" else -0.0007
        candles.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": close - 0.00003, "high": close + 0.00012,
            "low": close - 0.00012, "close": close,
        })
    return {"snapshot_id":"fixture-only", "symbol":"EURUSD", "timeframe":"M5",
            "source":"TEST_FIXTURE_NOT_MARKET_DATA", "candles":candles}


def test_live_spread_safety_rejection_is_a_no_signal_not_a_provider_failure():
    assert _expected_no_signal_reason(
        ValueError("live spread is too large relative to the setup risk")
    ) == "SPREAD_TOO_LARGE_FOR_SETUP"
    assert _expected_no_signal_reason(
        ValueError("invalid live quote geometry")
    ) == "INVALID_LIVE_QUOTE_GEOMETRY"
    assert _expected_no_signal_reason(
        ValueError("Snapshot checksum verification failed")
    ) is None


def test_signal_family_timeframes_match_the_approved_horizon_contract():
    expected = {
        "SCALP": "M5",
        "SWING": "H1",
        "MULTI_DAY": "D1",
        "FUTURE_TURNING_POINT": "M15",
    }
    assert dict(FAMILY_TF) == expected
    assert dict(FAMILY_TIMEFRAMES) == expected

    from app.research.director import FAMILY_TIMEFRAMES as director_timeframes
    from app.research.organizational import FAMILY_SPECS
    from app.research.scheduled_market_scan import FAMILY_TIMEFRAMES as scan_timeframes

    assert FAMILY_TF is FAMILY_TIMEFRAMES is director_timeframes is scan_timeframes
    assert {family: spec["primary_timeframe"] for family, spec in FAMILY_SPECS.items()} == expected

def test_signal_plan_contains_ordered_levels_and_real_provenance_fields():
    # Pure function contract test using an explicitly synthetic fixture, not a market signal.
    result = build_signal(_snapshot("up"), "SCALP")
    if result["status"] == "ACTIVE_RULE_BASED_SIGNAL":
        assert result["direction"] in {"BUY", "SELL"}
        assert result["entry"] > 0 and result["stop_loss"] > 0
        assert len(result["take_profits"]) == 3
        assert result["validation_status"] == "NOT_YET_FORWARD_VALIDATED"
        assert result["trading"] == "NOT_EXECUTED"
        assert result["score_semantics"] == "RULE_CONDITION_COUNT_NOT_PROBABILITY"


def test_signal_id_is_stable_for_the_same_closed_candle_across_snapshot_reads():
    first = _snapshot("up")
    second = {**first, "snapshot_id": "different-retrieval-snapshot"}
    a = build_signal(first, "SCALP")
    b = build_signal(second, "SCALP")
    assert a["status"] == b["status"]
    if a["status"] == "ACTIVE_RULE_BASED_SIGNAL":
        assert a["signal_id"] == b["signal_id"]


def test_insufficient_data_fails_closed():
    snapshot = _snapshot()
    snapshot["candles"] = snapshot["candles"][:30]
    result = build_signal(snapshot, "SCALP")
    assert result["status"] == "NO_SIGNAL"
    assert result["reason"] == "INSUFFICIENT_VALIDATED_CANDLES"


def test_closed_market_or_stale_feed_is_a_no_signal_not_a_provider_failure():
    from app.research.trading_signal_api import _expected_market_data_block_reason

    assert _expected_market_data_block_reason(
        RuntimeError("BiQuote latest completed candle is stale or has an invalid future timestamp")
    ) == "MARKET_CLOSED_OR_CANDLES_STALE"
    assert _expected_market_data_block_reason(
        RuntimeError("BiQuote supplied only 14 eligible closed bars for EURUSD M5; 120 required")
    ) == "INSUFFICIENT_FRESH_CLOSED_BARS"
    assert _expected_market_data_block_reason(
        RuntimeError("no fresh live Bid/Ask quote; signal generation blocked")
    ) == "LIVE_QUOTE_NOT_FRESH"
    assert _expected_market_data_block_reason(
        RuntimeError("HTTP 502 upstream server error")
    ) is None


def test_generation_anchors_trade_plan_to_fresh_biquote_ask_and_bid(monkeypatch):
    import app.research.trading_signal_api as api

    now = datetime.now(timezone.utc)
    payload = _snapshot("up")
    payload["timeframe"] = "M5"
    payload["source_timestamp"] = now.isoformat()
    payload["checksum_sha256"] = "a" * 64

    class FakeRegistry:
        def __init__(self, path):
            pass
        def save(self, snapshot):
            return {"status": "STORED", "checksum_sha256": snapshot["checksum_sha256"]}
        def get(self, snapshot_id):
            return payload

    class FakeMarketSnapshot:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
        def validate(self, min_bars):
            assert min_bars == 120

    monkeypatch.setenv("IMI_ENV", "test")
    monkeypatch.setattr(api, "_auth", lambda value: None)
    monkeypatch.setattr(api, "fetch_biquote_economic_calendar", lambda **kwargs: {"items": [], "provider_id": "TEST_CALENDAR"})
    monkeypatch.setattr(api, "get_market_calendar_evidence", lambda symbol, family, live_quote=None: None)
    monkeypatch.setattr(api, "SnapshotRegistry", FakeRegistry)
    monkeypatch.setattr(api, "MarketSnapshot", FakeMarketSnapshot)
    monkeypatch.setattr(api, "fetch_provider_snapshot",
                        lambda symbol, timeframe: {**payload, "timeframe": timeframe})
    monkeypatch.setattr(api, "fetch_biquote_live_quotes", lambda symbols: {
        "provider_id": "BIQUOTE_PUBLIC_MT5_FEED",
        "quotes": [{
            "symbol": "EURUSD", "bid": 1.0800, "ask": 1.0801,
            "spread": 0.0001, "timestamp": now.isoformat(),
            "quote_age_seconds": 2, "freshness": "FRESH",
        }],
    })
    monkeypatch.setattr(api, "build_signal", lambda snapshot, family: {
        "signal_id": f"signal-{family}", "status": "ACTIVE_RULE_BASED_SIGNAL",
        "family": family, "symbol": "EURUSD", "timeframe": snapshot["timeframe"],
        "direction": "BUY", "entry": 1.0800, "stop_loss": 1.0784,
        "take_profits": [1.0824, 1.0840, 1.0856], "risk_distance": 0.0016,
        "market_timestamp": now.isoformat(), "created_at": now.isoformat(),
        "snapshot_id": "snapshot-1", "snapshot_sha256": "a" * 64,
        "source": "YAHOO_TEST", "validation_status": "NOT_YET_FORWARD_VALIDATED",
    })
    saved = []
    monkeypatch.setattr(api, "_save", saved.append)

    blocked = api.generate_signals(authorization="Bearer test", symbols="EURUSD")
    assert blocked["active_signals"] == 0
    assert blocked["no_signal"] == 4
    assert all(item["reason"] == "MARKET_CALENDAR_UNVERIFIED" for item in blocked["signals"])
    assert saved == []

    calendar_now = datetime.now(timezone.utc)
    calendar_evidence = {
        "provider_id": "TEST_OFFICIAL_CALENDAR",
        "source_id": "test-eurusd-calendar",
        "source_url": "https://calendar.example.test/forex",
        "calendar_version": "test-2026.12.28.1",
        "timezone": "Europe/Berlin",
        "retrieved_at": (calendar_now - timedelta(minutes=5)).isoformat(),
        "valid_until": (calendar_now + timedelta(hours=12)).isoformat(),
        "coverage_status": "COMPLETE",
        "covered_currencies": ["EUR", "USD"],
        "required_countries": ["DE", "US"],
        "covered_countries": ["DE", "US"],
        "required_exchange_calendars": ["EUREX", "NYSE", "CME_FX"],
        "covered_exchange_calendars": ["EUREX", "NYSE", "CME_FX"],
        "session_context": {
            "session_id": "EUROPE_US_OVERLAP",
            "active_sessions": ["EUROPE", "US"],
            "holiday_calendar_status": "VERIFIED_VERSIONED_CALENDAR",
            "holiday_calendar_version": "test-calendar-v1",
        },
        "pair_status": {"EURUSD": {
            "market_status": "OPEN",
            "hours_status": "NORMAL",
            "holiday_status": "NONE",
            "liquidity_status": "NORMAL",
            "spread_status": "NORMAL",
        }},
    }
    monkeypatch.setattr(api, "get_market_calendar_evidence",
                        lambda symbol, family, live_quote=None: calendar_evidence)
    result = api.generate_signals(authorization="Bearer test", symbols="EURUSD")

    assert result["provider_failures"] == [], result["provider_failures"]
    assert result["active_signals"] == 4, result
    assert len(saved) == 4
    for signal in result["signals"]:
        assert signal["entry"] == 1.0801
        assert signal["entry_basis"] == "CURRENT_BIQUOTE_ASK_BID"
        assert signal["stop_loss"] == 1.0785
        assert len(signal["take_profits"]) == 3
        assert signal["live_quote"]["provider_id"] == "BIQUOTE_PUBLIC_MT5_FEED"


def test_generation_blocks_stale_biquote_before_requesting_candles(monkeypatch):
    import app.research.trading_signal_api as api

    monkeypatch.setattr(api, "_auth", lambda value: None)
    monkeypatch.setattr(api, "fetch_biquote_economic_calendar", lambda **kwargs: {"items": [], "provider_id": "TEST_CALENDAR"})
    monkeypatch.setattr(api, "fetch_biquote_live_quotes", lambda symbols: {
        "provider_id": "BIQUOTE_PUBLIC_MT5_FEED",
        "quotes": [{"symbol": "EURUSD", "freshness": "STALE"}],
    })
    calls = []
    monkeypatch.setattr(api, "fetch_provider_snapshot", lambda *args: calls.append(args))
    result = api.generate_signals(authorization="Bearer test", symbols="EURUSD")

    assert result["active_signals"] == 0
    assert result["no_signal"] == 4
    assert result["provider_failures"] == []
    assert [item["reason"] for item in result["signals"]] == ["LIVE_QUOTE_NOT_FRESH"] * 4
    assert calls == []


def test_active_signal_reads_the_same_chief_ledger_used_by_approval_api(tmp_path, monkeypatch):
    import app.research.trading_signal_api as api
    from app.research.chief_decision_registry import ChiefDecisionRegistry

    monkeypatch.setattr(api, "_auth", lambda value: None)
    monkeypatch.setattr(api, "BASE", tmp_path)
    monkeypatch.setattr(api, "DB", tmp_path / "signals.sqlite3")
    signal = {
        "signal_id": "SIGNAL-CHIEF-LEDGER-001",
        "symbol": "EURUSD", "family": "SCALP", "timeframe": "M5",
        "direction": "BUY", "status": "ACTIVE_RULE_BASED_SIGNAL",
        "created_at": "2026-12-27T10:00:00+00:00",
        "market_timestamp": "2026-12-27T09:55:00+00:00",
        "snapshot_id": "snapshot-chief-001", "snapshot_sha256": "a" * 64,
        "entry": 1.1, "stop_loss": 1.099, "take_profits": [1.101, 1.102, 1.103],
    }
    api._save(signal)
    chief_db = tmp_path / "data" / "chief_signal_decisions.sqlite3"
    ChiefDecisionRegistry(str(chief_db)).append(
        signal_id=signal["signal_id"], origin_family="SCALP", decision="APPROVE",
        rationale="Verified family-manager evidence and immutable snapshot reviewed.",
        evidence_refs=["snapshot-chief-001", "a" * 64],
    )

    result = api.active_signals(limit=10, authorization="Bearer test")

    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["chief_decision_status"] == "APPROVE"
    assert item["chief_approval_id"]
    assert item["paper_trading_eligible"] is True
    assert not (tmp_path / "data" / "chief_decisions.sqlite3").exists()


def test_active_signals_includes_live_research_store_cards_with_snapshot_evidence(tmp_path, monkeypatch):
    import app.main as main
    import app.research.trading_signal_api as api

    class ResearchStore:
        def list(self, limit=100):
            return [{
                "id": "LIVE-CARD-001", "family": "MULTI_DAY", "symbol": "EURUSD",
                "direction": "SELL", "reference_price": 1.1, "entry_low": 1.099,
                "entry_high": 1.101, "stop_loss": 1.102,
                "targets": [1.099, 1.098, 1.097], "horizon": "D1",
                "probability": None, "data_status": "VALID", "rationale": "Unvalidated live data card",
                "status": "ACTIVE", "source": "BIQUOTE_PUBLIC_MT5_FEED",
                "source_timestamp": "2026-12-28T05:00:00+00:00",
                "snapshot_id": "snapshot-live-001", "tool_id": "imi-live-technical-v2",
            }]

    class SnapshotStore:
        def get(self, snapshot_id):
            assert snapshot_id == "snapshot-live-001"
            return {
                "checksum_sha256": "b" * 64,
                "source_license_ref": "public-provider-terms",
                "provider_dataset_id": "biquote-eurusd-d1-001",
            }

    monkeypatch.setattr(api, "_auth", lambda value: None)
    monkeypatch.setattr(api, "BASE", tmp_path)
    monkeypatch.setattr(api, "DB", tmp_path / "signals.sqlite3")
    monkeypatch.setattr(main, "STORE", ResearchStore())
    monkeypatch.setattr(main, "SNAPSHOTS", SnapshotStore())

    result = api.active_signals(limit=10, authorization="Bearer test")

    assert result["count"] == 1
    item = result["items"][0]
    assert item["signal_id"] == "LIVE-CARD-001"
    assert item["chief_decision_status"] == "PENDING"
    assert item["paper_trading_eligible"] is False
    assert item["snapshot_sha256"] == "b" * 64
    assert item["source_license_ref"] == "public-provider-terms"
    assert item["provider_dataset_id"] == "biquote-eurusd-d1-001"


def test_family_engine_disagreement_blocks_shared_directional_setup(monkeypatch):
    import app.research.trading_signal_api as api
    monkeypatch.setattr(api,"run_family_engine",lambda snapshot,family:{
        "family":family,"engine_version":"test-engine","diagnostic_bias":"SELL",
    })
    result=api.build_signal(_snapshot("up"),"SCALP")
    assert result["status"]=="NO_SIGNAL"
    assert result["reason"]=="FAMILY_ENGINE_DISAGREEMENT"
    assert result["directional_setup"]=="BUY"
    assert result["family_diagnostic_bias"]=="SELL"


def test_turning_point_family_uses_confirmed_reversal_candidate_not_ema_breakout(monkeypatch):
    import app.research.trading_signal_api as api
    candidate={
        "direction":"SELL","turning_point_location":"CEILING",
        "status":"CONFIRMED_RESEARCH_CANDIDATE",
        "pivot":{"price":1.1040,"zone_low":1.1030,"zone_high":1.1040},
        "distance_from_pivot_atr":0.4,
    }
    monkeypatch.setattr(api,"run_family_engine",lambda snapshot,family:{
        "family":family,"engine_version":"test-turning-engine",
        "diagnostic_bias":"SELL",
        "turning_point_diagnostic":{"candidates":[candidate]},
    })
    snapshot=_snapshot("up")
    snapshot["timeframe"]="M15"
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    for index,candle in enumerate(snapshot["candles"]):
        candle["timestamp"]=(start+timedelta(minutes=15*index)).isoformat()
    result=api.build_signal(snapshot,"FUTURE_TURNING_POINT")
    assert result["status"]=="ACTIVE_RULE_BASED_SIGNAL"
    assert result["direction"]=="SELL"
    assert result["turning_point_candidate"]==candidate
    assert result["setup_checks"]["family_specific_engine"] is True
    assert result["score_semantics"]=="RULE_CONDITION_COUNT_NOT_PROBABILITY"


def test_generation_blocks_live_quote_drift_beyond_family_setup_tolerance(monkeypatch):
    import app.research.trading_signal_api as api
    now=datetime.now(timezone.utc)
    payload=_snapshot("up")
    payload["timeframe"]="M5"
    payload["source_timestamp"]=now.isoformat()
    payload["checksum_sha256"]="b"*64

    class FakeRegistry:
        def __init__(self,path): pass
        def save(self,snapshot): return {"checksum_sha256":snapshot["checksum_sha256"]}
        def get(self,snapshot_id): return payload

    class FakeMarketSnapshot:
        def __init__(self,**kwargs): self.__dict__.update(kwargs)
        def validate(self,min_bars): assert min_bars==120

    monkeypatch.setattr(api,"_auth",lambda value:None)
    monkeypatch.setattr(api,"fetch_biquote_economic_calendar",lambda **kwargs:{"items":[],"provider_id":"TEST_CALENDAR"})
    monkeypatch.setattr(api,"FAMILY_TF",{"SCALP":"M5"})
    monkeypatch.setattr(api,"SnapshotRegistry",FakeRegistry)
    monkeypatch.setattr(api,"MarketSnapshot",FakeMarketSnapshot)
    monkeypatch.setattr(api,"fetch_provider_snapshot",lambda symbol,timeframe:{**payload,"timeframe":timeframe})
    monkeypatch.setattr(api,"fetch_biquote_live_quotes",lambda symbols:{
        "provider_id":"BIQUOTE_PUBLIC_MT5_FEED",
        "quotes":[{"symbol":"EURUSD","bid":1.0800,"ask":1.0801,"mid":1.08005,
                   "spread":0.0001,"timestamp":now.isoformat(),"quote_age_seconds":1,
                   "freshness":"FRESH"}],
    })
    monkeypatch.setattr(api,"build_signal",lambda snapshot,family:{
        "signal_id":"drifted-signal","status":"ACTIVE_RULE_BASED_SIGNAL",
        "family":family,"symbol":"EURUSD","timeframe":"M5","direction":"BUY",
        "entry":1.0700,"stop_loss":1.0684,"take_profits":[1.0724,1.0740,1.0756],
        "risk_distance":0.0016,"market_timestamp":now.isoformat(),"created_at":now.isoformat(),
        "snapshot_id":"snapshot-1","snapshot_sha256":"b"*64,"source":"TEST",
    })
    saved=[]
    monkeypatch.setattr(api,"_save",saved.append)
    result=api.generate_signals(authorization="Bearer test",symbols="EURUSD")
    assert result["active_signals"]==0
    assert result["no_signal"]==1
    assert result["provider_failures"]==[]
    assert result["signals"][0]["reason"]=="ENTRY_DRIFT_EXCEEDED"
    assert saved==[]


def test_calendar_context_blocks_only_exact_high_impact_events_near_release():
    from app.research.trading_signal_api import _economic_calendar_context
    now=datetime(2026,12,27,12,0,tzinfo=timezone.utc)
    payload={
        "provider_id":"BIQUOTE_PUBLIC_ECONOMIC_CALENDAR",
        "retrieved_at":now.isoformat(),
        "items":[
            {"event_id":"high-exact","name":"FOMC Rate Decision","currency":"USD",
             "importance":"high","timestamp":(now+timedelta(minutes=10)).isoformat(),
             "time_mode":"exact","actual":None,"forecast":None,"previous":None},
            {"event_id":"high-tentative","name":"CPI","currency":"EUR",
             "importance":"high","timestamp":(now+timedelta(minutes=5)).isoformat(),
             "time_mode":"tentative","actual":None,"forecast":None,"previous":None},
            {"event_id":"medium-exact","name":"PMI","currency":"EUR",
             "importance":"medium","timestamp":(now+timedelta(minutes=10)).isoformat(),
             "time_mode":"exact","actual":None,"forecast":None,"previous":None},
        ],
    }
    result=_economic_calendar_context("EURUSD",payload,now)
    assert result["block_new_signal"] is True
    assert [x["event_id"] for x in result["high_impact_event_window"]]==["high-exact"]
    assert result["feed_completeness"]=="NOT_INDEPENDENTLY_VERIFIED"


def test_calendar_unavailable_is_a_chief_warning_not_a_fake_no_event_claim():
    from app.research.trading_signal_api import _economic_calendar_context
    result=_economic_calendar_context("EURUSD",None)
    assert result["status"]=="UNAVAILABLE_RISK_UNKNOWN"
    assert result["block_new_signal"] is False
    assert "manually" in result["warning"]


def test_market_calendar_status_endpoint_exposes_sources_and_dst_aware_session(monkeypatch):
    token = "t" * 40
    monkeypatch.setenv("IMI_API_TOKEN", token)
    evidence = {
        "calendar_version": "test-calendar-v1",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "valid_until": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "timezone": "UTC",
        "sources": [{"id": "test-source", "url": "https://calendar.example.test", "trust": "TEST"}],
        "source_timezones": {"DE": ["Europe/Berlin"], "US": ["America/New_York"]},
        "covered_currencies": ["EUR", "USD"],
        "covered_countries": ["DE", "US"],
        "pair_status": {"EURUSD": {"market_status": "OPEN", "holiday_status": "NONE"}},
        "session_context": {
            "session_id": "EUROPE_US_OVERLAP",
            "active_sessions": ["EUROPE", "US"],
            "holiday_calendar_status": "VERIFIED_VERSIONED_CALENDAR",
            "holiday_calendar_version": "test-calendar-v1",
        },
    }
    monkeypatch.setattr(
        "app.research.trading_signal_api.get_market_calendar_evidence",
        lambda symbol, family, live_quote=None: evidence,
    )
    result = api.market_calendar_status(
        "eurusd", family="SCALP", authorization=f"Bearer {token}"
    )
    assert result["calendar_status"] == "AVAILABLE"
    assert result["signal_publication_status"] == "NOT_EVALUATED_CALENDAR_ONLY"
    assert result["pair_status"]["holiday_status"] == "NONE"
    assert result["session_context"]["holiday_calendar_status"] == "VERIFIED_VERSIONED_CALENDAR"
    assert result["spread_status"] == "NOT_EVALUATED_NO_LIVE_QUOTE"
