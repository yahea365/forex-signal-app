from datetime import datetime, timezone, timedelta

import pytest

from app.data.snapshot_registry import SnapshotRegistry
from app.signals import SignalStore
from app.core import scheduler
from app.research.scheduled_market_scan import (
    FAMILY_TIMEFRAMES, MarketScanConfigurationError, market_scan_config,
    run_scheduled_market_scan,
)


def snapshot_payload(symbol, timeframe):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    price = 1.1
    for i in range(120):
        close = price + 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=i)).isoformat(),
            "open": price, "high": close + 0.00002,
            "low": price - 0.00002, "close": close,
        })
        price = close
    return {
        "snapshot_id": f"{symbol}-{timeframe}-001",
        "symbol": symbol, "timeframe": timeframe,
        "source": "licensed-test-provider",
        "source_timestamp": "2026-01-01T03:00:00Z",
        "source_license_ref": "test-license",
        "provider_dataset_id": "test-dataset",
        "candles": candles,
    }


def test_market_scan_is_disabled_by_default_and_requires_explicit_universe():
    assert market_scan_config({}) is None
    with pytest.raises(MarketScanConfigurationError):
        market_scan_config({"IMI_MARKET_SCAN_ENABLED": "true"})
    with pytest.raises(MarketScanConfigurationError):
        market_scan_config({
            "IMI_MARKET_SCAN_ENABLED": "true",
            "IMI_MARKET_SCAN_SYMBOLS": "EURUSD,EURUSD",
        })


def test_market_scan_config_validates_interval_and_currency_pair_symbols():
    cfg = market_scan_config({
        "IMI_MARKET_SCAN_ENABLED": "true",
        "IMI_MARKET_SCAN_SYMBOLS": "eurusd,gbpusd",
        "IMI_MARKET_SCAN_INTERVAL_MINUTES": "15",
    })
    assert cfg == {"symbols": ["EURUSD", "GBPUSD"], "interval_minutes": 15}
    with pytest.raises(MarketScanConfigurationError):
        market_scan_config({
            "IMI_MARKET_SCAN_ENABLED": "true",
            "IMI_MARKET_SCAN_SYMBOLS": "EURUSD",
            "IMI_MARKET_SCAN_INTERVAL_MINUTES": "2",
        })


def test_market_scan_polls_four_family_timeframes_and_persists_snapshots_and_candidates(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    calls = []
    registrations = []

    def fetch(symbol, timeframe):
        calls.append((symbol, timeframe))
        return snapshot_payload(symbol, timeframe)

    def scanner(snapshot):
        return {"suite_status": "COMPLETED", "snapshot_id": snapshot.snapshot_id}

    def discover(snapshot):
        return {"opportunities": [
            {"family": family, "candidate_direction": "WAIT",
             "diagnostic_priority_score": 0.1, "score_semantics": "HEURISTIC_PRIORITY_NOT_PROBABILITY"}
            for family in FAMILY_TIMEFRAMES
        ]}

    def register(snapshot, opportunities):
        registrations.append((snapshot["snapshot_id"], opportunities[0]["family"]))
        return {"status": "SKIPPED_COST_MODEL_NOT_CONFIGURED"}

    report = run_scheduled_market_scan(
        registry, symbols=["EURUSD"], provider_fetcher=fetch,
        scanner=scanner, discoverer=discover, candidate_registrar=register,
        output_dir=tmp_path / "audits",
        now=datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc),
    )
    assert report["status"] == "COMPLETED"
    assert report["completed_scans"] == 4
    assert report["candidate_capture_status"] == "BLOCKED_PREREQUISITES"
    assert report["candidate_capture_skipped"] == 4
    assert set(calls) == {("EURUSD", tf) for tf in FAMILY_TIMEFRAMES.values()}
    assert len(registrations) == 4
    assert (tmp_path / "audits" / "market_scan_latest.json").exists()
    assert registry.get("EURUSD-M5-001") is not None


def test_market_scan_isolates_provider_failures_without_fake_fallback(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))

    def fetch(symbol, timeframe):
        if timeframe == "H1":
            raise RuntimeError("provider unavailable")
        return snapshot_payload(symbol, timeframe)

    report = run_scheduled_market_scan(
        registry, symbols=["EURUSD"], provider_fetcher=fetch,
        scanner=lambda snapshot: {"status": "OK"},
        discoverer=lambda snapshot: {"opportunities": [
            {"family": family, "candidate_direction": "WAIT"}
            for family in FAMILY_TIMEFRAMES
        ]},
        candidate_registrar=lambda snapshot, items: {"status": "SKIPPED"},
        output_dir=tmp_path / "audits",
        now=datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc),
    )
    assert report["status"] == "PARTIAL"
    assert report["completed_scans"] == 3
    failed = [item for item in report["items"] if item["status"] == "FAILED_CLOSED"]
    assert len(failed) == 1
    assert failed[0]["timeframe"] == "H1"
    assert "provider unavailable" in failed[0]["reason"]


def test_market_scan_rejects_bad_snapshot_identity(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    with pytest.raises(MarketScanConfigurationError):
        run_scheduled_market_scan(
            registry, symbols=["EURUSD", "EURUSD"],
            output_dir=tmp_path / "audits",
        )



def test_scheduler_registers_market_polling_only_after_explicit_enable(monkeypatch, tmp_path):
    class FakeScheduler:
        def __init__(self, timezone):
            self.jobs = []
            self.running = False
        def add_job(self, func, trigger, **kwargs):
            self.jobs.append(kwargs["id"])
        def start(self):
            self.running = True
        def shutdown(self, wait=False):
            self.running = False

    monkeypatch.setattr(scheduler, "_scheduler", None)
    monkeypatch.setattr(scheduler, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "_scheduler_config", lambda: {
        "hour": 22, "minute": 30, "timezone": "Europe/Berlin",
        "weekly_hour": 20, "weekly_minute": 0,
    })
    monkeypatch.setenv("IMI_MARKET_SCAN_ENABLED", "false")
    scheduler.start_daily_audit(object(), snapshot_store=object())
    assert "imi-scheduled-market-scan" not in scheduler._scheduler.jobs
    scheduler.stop_scheduler()

    monkeypatch.setenv("IMI_MARKET_DATA_PROVIDER", "generic")
    monkeypatch.setattr(scheduler.ProviderConfig, "from_env", classmethod(lambda cls: type("Cfg", (), {"provider_id": "approved-test"})()))
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "approved-test")
    monkeypatch.setenv("IMI_MARKET_SCAN_ENABLED", "true")
    monkeypatch.setenv("IMI_MARKET_SCAN_SYMBOLS", "EURUSD,GBPUSD")
    monkeypatch.setenv("IMI_MARKET_SCAN_INTERVAL_MINUTES", "15")
    scheduler.start_daily_audit(object(), snapshot_store=object())
    assert "imi-scheduled-market-scan" in scheduler._scheduler.jobs
    scheduler.stop_scheduler()


def test_invalid_market_scan_config_does_not_disable_nightly_scheduler(monkeypatch, tmp_path):
    class FakeScheduler:
        def __init__(self, timezone):
            self.jobs = []
            self.running = False
        def add_job(self, func, trigger, **kwargs):
            self.jobs.append(kwargs["id"])
        def start(self):
            self.running = True
        def shutdown(self, wait=False):
            self.running = False

    monkeypatch.setattr(scheduler, "_scheduler", None)
    monkeypatch.setattr(scheduler, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "_scheduler_config", lambda: {
        "hour": 22, "minute": 30, "timezone": "Europe/Berlin",
        "weekly_hour": 20, "weekly_minute": 0,
    })
    errors = []
    monkeypatch.setattr(scheduler, "_atomic_json_write", lambda path, payload: errors.append((path.name, payload)))
    monkeypatch.setenv("IMI_MARKET_SCAN_ENABLED", "true")
    monkeypatch.setenv("IMI_MARKET_SCAN_SYMBOLS", "INVALID")
    scheduler.start_daily_audit(object(), snapshot_store=object())
    assert scheduler._scheduler.running
    assert "imi-nightly-research-audit" in scheduler._scheduler.jobs
    assert "imi-scheduled-market-scan" not in scheduler._scheduler.jobs
    assert errors and errors[0][0] == "market_scan_configuration_error.json"
    scheduler.stop_scheduler()



def test_market_scan_rejects_stale_or_future_dated_snapshots(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    report = run_scheduled_market_scan(
        registry, symbols=["EURUSD"],
        provider_fetcher=lambda symbol, timeframe: snapshot_payload(symbol, timeframe),
        scanner=lambda snapshot: {"status": "OK"},
        discoverer=lambda snapshot: {"opportunities": [
            {"family": family, "candidate_direction": "WAIT"}
            for family in FAMILY_TIMEFRAMES
        ]},
        candidate_registrar=lambda snapshot, items: {"status": "SKIPPED"},
        output_dir=tmp_path / "audits",
        now=datetime(2026, 1, 10, tzinfo=timezone.utc),
    )
    assert report["completed_scans"] == 0
    assert report["failed_scans"] == 4
    assert all("stale" in item["reason"] for item in report["items"])


def test_scan_checks_each_provider_response_against_current_clock_not_scan_start(monkeypatch, tmp_path):
    import app.research.scheduled_market_scan as scan_module

    base = datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc)

    class AdvancingDatetime(datetime):
        calls = 0

        @classmethod
        def now(cls, tz=None):
            cls.calls += 1
            value = base if cls.calls == 1 else base + timedelta(seconds=120)
            return value if tz is None else value.astimezone(tz)

    monkeypatch.setattr(scan_module, "datetime", AdvancingDatetime)
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))

    def fetch(symbol, timeframe):
        payload = snapshot_payload(symbol, timeframe)
        payload["source_timestamp"] = (base + timedelta(seconds=120)).isoformat()
        return payload

    report = run_scheduled_market_scan(
        registry,
        symbols=["EURUSD"],
        provider_fetcher=fetch,
        scanner=lambda snapshot: {"status": "OK"},
        discoverer=lambda snapshot: {"opportunities": [
            {"family": family, "candidate_direction": "WAIT"}
            for family in FAMILY_TIMEFRAMES
        ]},
        candidate_registrar=lambda snapshot, items: {"status": "SKIPPED"},
        output_dir=tmp_path / "audits",
    )

    assert report["status"] == "COMPLETED"
    assert report["completed_scans"] == 4
    assert AdvancingDatetime.calls >= 5


def test_market_scan_reports_durable_progress_after_each_family(tmp_path):
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    progress = []

    report = run_scheduled_market_scan(
        registry,
        symbols=["EURUSD"],
        provider_fetcher=lambda symbol, timeframe: snapshot_payload(symbol, timeframe),
        scanner=lambda snapshot: {"status": "OK"},
        discoverer=lambda snapshot: {"opportunities": [
            {"family": family, "candidate_direction": "WAIT"}
            for family in FAMILY_TIMEFRAMES
        ]},
        candidate_registrar=lambda snapshot, items: {"status": "SKIPPED"},
        output_dir=tmp_path / "audits",
        now=datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc),
        progress_callback=progress.append,
    )

    assert report["completed_scans"] == 4
    assert len(progress) == 4
    assert [item["completed_scans"] for item in progress] == [1, 2, 3, 4]
    assert all(item["requested_scans"] == 4 for item in progress)
    assert progress[-1]["last_item"]["status"] == "COMPLETED"



def test_market_scan_attaches_real_ohlc_technical_plan_only_for_directional_setup(monkeypatch, tmp_path):
    import app.research.scheduled_market_scan as scan_module

    monkeypatch.setattr(scan_module, "fetch_biquote_live_quotes", lambda symbols: {
        "provider_id": "BIQUOTE_PUBLIC_MT5_FEED",
        "quotes": [{
            "symbol": "EURUSD", "bid": 1.1012, "ask": 1.10120001,
            "spread": 0.00000001, "timestamp": "2026-01-01T04:00:00+00:00",
            "quote_age_seconds": 1, "freshness": "FRESH",
        }],
    })
    registry = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    signal_store = SignalStore(str(tmp_path / "signals.sqlite3"))

    def discover(snapshot):
        return {"opportunities": [
            {"family": family, "candidate_direction": "BUY" if family == "SCALP" else "WAIT",
             "diagnostic_priority_score": 0.7,
             "score_semantics": "HEURISTIC_PRIORITY_NOT_PROBABILITY"}
            for family in FAMILY_TIMEFRAMES
        ]}

    report = run_scheduled_market_scan(
        registry, symbols=["EURUSD"],
        provider_fetcher=lambda symbol, timeframe: snapshot_payload(symbol, timeframe),
        scanner=lambda snapshot: {"status": "COMPLETED"},
        discoverer=discover,
        candidate_registrar=lambda snapshot, items: {"status": "SKIPPED_COST_MODEL_NOT_CONFIGURED"},
        output_dir=tmp_path / "audits",
        now=datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc),
        signal_store=signal_store,
        calendar_provider=lambda symbol, family, live_quote: {
            "provider_id": "TEST_OFFICIAL_CALENDAR",
            "source_id": f"test-{symbol}-{family}-2026-01-01",
            "source_url": "https://calendar.example.test/forex",
            "calendar_version": "2026.01.01.1",
            "timezone": "Europe/Berlin",
            "retrieved_at": "2026-01-01T03:55:00+00:00",
            "valid_until": "2026-01-01T15:55:00+00:00",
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
            "pair_status": {symbol: {
                "market_status": "OPEN",
                "hours_status": "NORMAL",
                "holiday_status": "NONE",
                "liquidity_status": "NORMAL",
                "spread_status": "NORMAL",
            }},
        },
    )

    assert report["status"] == "COMPLETED"
    assert report["live_data_signal_count"] == 1
    scalp = next(item for item in report["items"] if item["family"] == "SCALP")
    swing = next(item for item in report["items"] if item["family"] == "SWING")
    signal = scalp["technical_signal"]
    assert signal["status"] == "TECHNICAL_SIGNAL_CANDIDATE"
    assert signal["direction"] == "BUY"
    assert signal["source"] == "licensed-test-provider"
    assert signal["snapshot_id"] == scalp["snapshot_id"]
    assert signal["entry"] > signal["stop_loss"]
    assert signal["entry"] == 1.10120001
    assert signal["entry_basis"] == "CURRENT_BIQUOTE_ASK_BID"
    assert signal["live_quote"]["provider_id"] == "BIQUOTE_PUBLIC_MT5_FEED"
    assert len(signal["take_profits"]) == 3
    assert scalp["signal_record"]["status"] == "LIVE_DATA_SIGNAL_CARD_CREATED"
    assert signal_store.list()[0]["tool_id"] == "imi-live-technical-v1"
    assert swing["technical_signal"] is None


def test_scheduler_registers_yahoo_research_scan_without_generic_vendor_token(monkeypatch):
    class FakeScheduler:
        def __init__(self, timezone):
            self.jobs = []
            self.running = False
        def add_job(self, func, trigger, **kwargs):
            self.jobs.append(kwargs["id"])
        def start(self):
            self.running = True
        def shutdown(self, wait=False):
            self.running = False

    monkeypatch.setattr(scheduler, "_scheduler", None)
    monkeypatch.setattr(scheduler, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "_scheduler_config", lambda: {
        "hour": 22, "minute": 30, "timezone": "Europe/Berlin",
        "weekly_hour": 20, "weekly_minute": 0,
    })
    monkeypatch.setenv("IMI_MARKET_SCAN_ENABLED", "true")
    monkeypatch.setenv("IMI_MARKET_SCAN_SYMBOLS", "EURUSD,GBPUSD,USDJPY")
    monkeypatch.setenv("IMI_MARKET_SCAN_INTERVAL_MINUTES", "60")
    monkeypatch.setenv("IMI_MARKET_DATA_PROVIDER", "yahoo")
    monkeypatch.setenv("IMI_YAHOO_RESEARCH_ACK", "true")
    monkeypatch.setattr(
        scheduler.ProviderConfig, "from_env",
        classmethod(lambda cls: (_ for _ in ()).throw(AssertionError("generic vendor token must not be required"))),
    )

    scheduler.start_daily_audit(object(), snapshot_store=object())
    assert "imi-scheduled-market-scan" in scheduler._scheduler.jobs
    scheduler.stop_scheduler()


def test_scheduler_defaults_to_approved_biquote_without_generic_vendor_credentials(monkeypatch):
    class FakeScheduler:
        def __init__(self, timezone):
            self.jobs = []
            self.running = False
        def add_job(self, func, trigger, **kwargs):
            self.jobs.append(kwargs["id"])
        def start(self):
            self.running = True
        def shutdown(self, wait=False):
            self.running = False

    monkeypatch.setattr(scheduler, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "_scheduler", None)
    monkeypatch.setenv("IMI_ENABLE_SCHEDULER", "true")
    monkeypatch.setenv("IMI_MARKET_SCAN_ENABLED", "true")
    monkeypatch.setenv("IMI_MARKET_SCAN_SYMBOLS", "EURUSD,GBPUSD,USDJPY")
    monkeypatch.setenv("IMI_MARKET_SCAN_INTERVAL_MINUTES", "15")
    monkeypatch.delenv("IMI_MARKET_DATA_PROVIDER", raising=False)
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "BIQUOTE_PUBLIC_MT5_FEED")
    monkeypatch.setattr(
        scheduler.ProviderConfig, "from_env",
        classmethod(lambda cls: (_ for _ in ()).throw(AssertionError("BiQuote must not require generic vendor credentials"))),
    )

    result = scheduler.start_daily_audit(object(), snapshot_store=object())

    assert result.running is True
    assert "imi-scheduled-market-scan" in result.jobs
