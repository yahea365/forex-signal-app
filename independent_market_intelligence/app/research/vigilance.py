"""Opt-in bounded background market-vigilance worker for research-only invention."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
from uuid import uuid4

from app.research.snapshot_research_cycle import run_snapshot_research_cycle


class VigilanceStateStore:
    """Durable polling cursor and compact run history; no market data is rewritten."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS vigilance_cursor(
                symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
                snapshot_id TEXT NOT NULL, processed_at TEXT NOT NULL,
                cycle_id TEXT, status TEXT NOT NULL, last_error TEXT,
                PRIMARY KEY(symbol,timeframe)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS vigilance_runs(
                run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL,
                completed_at TEXT NOT NULL, status TEXT NOT NULL,
                result_json TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS vigilance_request_budget(
                utc_day TEXT PRIMARY KEY, request_count INTEGER NOT NULL
            )""")

    def get_snapshot_id(self, symbol: str, timeframe: str) -> str | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT snapshot_id FROM vigilance_cursor WHERE symbol=? AND timeframe=?",
                (symbol, timeframe),
            ).fetchone()
        return row[0] if row else None

    def mark_processed(self, symbol: str, timeframe: str, snapshot_id: str,
                       cycle_id: str | None, status: str, error: str | None = None) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute("""INSERT INTO vigilance_cursor
                (symbol,timeframe,snapshot_id,processed_at,cycle_id,status,last_error)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(symbol,timeframe) DO UPDATE SET
                snapshot_id=excluded.snapshot_id, processed_at=excluded.processed_at,
                cycle_id=excluded.cycle_id,status=excluded.status,last_error=excluded.last_error
            """, (symbol, timeframe, snapshot_id, datetime.now(timezone.utc).isoformat(),
                  cycle_id, status, error))

    def reserve_provider_request(self, daily_budget: int) -> bool:
        day = datetime.now(timezone.utc).date().isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR IGNORE INTO vigilance_request_budget VALUES(?,0)", (day,))
            row = db.execute(
                "SELECT request_count FROM vigilance_request_budget WHERE utc_day=?", (day,)
            ).fetchone()
            if row[0] >= daily_budget:
                return False
            db.execute(
                "UPDATE vigilance_request_budget SET request_count=request_count+1 WHERE utc_day=?",
                (day,),
            )
            return True

    def provider_requests_today(self) -> int:
        day = datetime.now(timezone.utc).date().isoformat()
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT request_count FROM vigilance_request_budget WHERE utc_day=?", (day,)
            ).fetchone()
        return int(row[0]) if row else 0

    def record_run(self, run_id: str, started_at: str, result: dict) -> None:
        completed = datetime.now(timezone.utc).isoformat()
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO vigilance_runs VALUES(?,?,?,?,?)",
                       (run_id, started_at, completed, result["status"], encoded))

    def status(self, limit: int = 20) -> dict:
        bounded = min(max(int(limit), 1), 100)
        with sqlite3.connect(self.path) as db:
            cursors = db.execute(
                "SELECT symbol,timeframe,snapshot_id,processed_at,cycle_id,status,last_error "
                "FROM vigilance_cursor ORDER BY processed_at DESC"
            ).fetchall()
            runs = db.execute(
                "SELECT result_json FROM vigilance_runs ORDER BY completed_at DESC LIMIT ?",
                (bounded,),
            ).fetchall()
        return {
            "processed_snapshots": [
                {"symbol": r[0], "timeframe": r[1], "snapshot_id": r[2],
                 "processed_at": r[3], "cycle_id": r[4], "status": r[5], "last_error": r[6]}
                for r in cursors
            ],
            "recent_runs": [json.loads(r[0]) for r in runs],
        }


class ResearchVigilanceWorker:
    """Finite per-tick market polling with deduplication and strict research-only outputs."""

    def __init__(self, provider, snapshot_store, performance_memory, need_store,
                 hypothesis_store, feedback_store, state_store: VigilanceStateStore,
                 *, symbols: list[str], timeframe: str, outputsize: int,
                 timestamp_semantics: str, source_license_review_status: str,
                 source_license_reference: str, max_needs: int = 20,
                 max_candidates_per_need: int = 2, max_provider_requests_per_day: int = 1000):
        if not isinstance(symbols, list) or not symbols or len(symbols) > 3:
            raise ValueError("symbols must contain 1 to 3 supported instruments")
        normalized = [str(x).strip().upper() for x in symbols]
        if len(set(normalized)) != len(normalized) or set(normalized) - {"EURUSD", "GBPUSD", "USDJPY"}:
            raise ValueError("symbols must be unique supported FX instruments")
        timeframe = str(timeframe).strip().upper()
        if timeframe not in {"M1", "M5", "M15", "M30", "H1", "H4", "D1"}:
            raise ValueError("unsupported vigilance timeframe")
        if type(outputsize) is not int or not 120 <= outputsize <= 5000:
            raise ValueError("outputsize must be between 120 and 5000")
        if timestamp_semantics not in {"BAR_OPEN", "BAR_CLOSE"}:
            raise ValueError("explicit BAR_OPEN or BAR_CLOSE semantics are required")
        if source_license_review_status != "APPROVED_BY_OPERATOR":
            raise ValueError("operator source-license review approval is required before scheduled research")
        if not isinstance(source_license_reference, str) or len(source_license_reference.strip()) < 8:
            raise ValueError("source_license_reference is required")
        if type(max_needs) is not int or not 1 <= max_needs <= 20:
            raise ValueError("max_needs must be between 1 and 20")
        if type(max_candidates_per_need) is not int or not 1 <= max_candidates_per_need <= 2:
            raise ValueError("max_candidates_per_need must be between 1 and 2")
        if type(max_provider_requests_per_day) is not int or not 1 <= max_provider_requests_per_day <= 10000:
            raise ValueError("max_provider_requests_per_day must be between 1 and 10000")
        if not getattr(provider, "configured", False):
            raise ValueError("market data provider is not configured")
        self.provider = provider
        self.snapshot_store = snapshot_store
        self.performance_memory = performance_memory
        self.need_store = need_store
        self.hypothesis_store = hypothesis_store
        self.feedback_store = feedback_store
        self.state_store = state_store
        self.symbols = normalized
        self.timeframe = timeframe
        self.outputsize = outputsize
        self.timestamp_semantics = timestamp_semantics
        self.source_license_review_status = source_license_review_status
        self.source_license_reference = source_license_reference.strip()
        self.max_needs = max_needs
        self.max_candidates_per_need = max_candidates_per_need
        self.max_provider_requests_per_day = max_provider_requests_per_day
        self._lock = Lock()

    def run_once(self) -> dict:
        if not self._lock.acquire(blocking=False):
            return {"status": "SKIPPED_ALREADY_RUNNING", "reason": "A vigilance tick is already active",
                    "automatic_evaluation": "DISABLED", "operational_promotion": "DISABLED"}
        run_id = "VIG-" + uuid4().hex[:20].upper()
        started = datetime.now(timezone.utc).isoformat()
        items = []
        try:
            for symbol in self.symbols:
                try:
                    if not self.state_store.reserve_provider_request(self.max_provider_requests_per_day):
                        items.append({"symbol": symbol, "status": "SKIPPED_DAILY_REQUEST_BUDGET",
                                      "daily_budget": self.max_provider_requests_per_day})
                        continue
                    market = self.provider.latest(symbol, self.timeframe, self.outputsize)
                    if market is None:
                        raise ValueError("provider returned no market snapshot")
                    payload = {
                        "snapshot_id": market.snapshot_id, "symbol": market.symbol,
                        "timeframe": market.timeframe, "source": market.source,
                        "source_timestamp": market.source_timestamp,
                        "candles": [dict(row) for row in market.candles],
                    }
                    self.snapshot_store.save(payload)
                    stored = self.snapshot_store.get(market.snapshot_id)
                    if stored is None:
                        raise ValueError("stored snapshot could not be checksum-verified")
                    previous = self.state_store.get_snapshot_id(symbol, self.timeframe)
                    if previous == market.snapshot_id:
                        items.append({"symbol": symbol, "status": "SKIPPED_NO_NEW_SNAPSHOT",
                                      "snapshot_id": market.snapshot_id})
                        continue
                    cycle = run_snapshot_research_cycle(
                        snapshot=stored,
                        observations=self.performance_memory.list(50000),
                        timestamp_semantics=self.timestamp_semantics,
                        prior_needs=self.need_store.list(10000),
                        min_sample=100,
                        max_needs=self.max_needs,
                        max_candidates_per_need=self.max_candidates_per_need,
                        blocked_tool_ids=self.feedback_store.rejected_tool_ids(),
                    )
                    need_storage = self.need_store.add_report(cycle["need_report"])
                    hypothesis_storage = self.hypothesis_store.add_many(cycle["invention"]["proposals"])
                    self.state_store.mark_processed(
                        symbol, self.timeframe, market.snapshot_id, cycle["cycle_id"],
                        "PROCESSED_RESEARCH_ONLY",
                    )
                    items.append({
                        "symbol": symbol, "status": "PROCESSED_RESEARCH_ONLY",
                        "snapshot_id": market.snapshot_id, "cycle_id": cycle["cycle_id"],
                        "need_count": cycle["need_report"]["need_count"],
                        "proposal_count": cycle["invention"]["proposal_count"],
                        "need_event_storage": need_storage,
                        "hypothesis_event_storage": hypothesis_storage,
                        "source_license_review_status": self.source_license_review_status,
                        "source_license_reference": self.source_license_reference,
                        "source_authentication": "NOT_PERFORMED",
                        "evaluation": "NOT_RUN",
                        "operational_promotion": "DISABLED",
                        "signal_delivery": "DISABLED",
                        "trade_execution": "DISABLED",
                    })
                except Exception as exc:
                    items.append({"symbol": symbol, "status": "ERROR",
                                  "error": str(exc)[:300],
                                  "retry_policy": "NEXT_SCHEDULED_TICK_ONLY"})
            errors = sum(item["status"] == "ERROR" for item in items)
            status = "COMPLETED_WITH_ERRORS" if errors else "COMPLETED"
            result = {
                "run_id": run_id, "started_at": started,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "status": status, "items": items,
                "poll_budget": {"max_symbols_per_tick": len(self.symbols),
                                "outputsize_per_symbol": self.outputsize,
                                "max_provider_requests_per_utc_day": self.max_provider_requests_per_day,
                                "provider_requests_used_today": self.state_store.provider_requests_today()},
                "timestamp_semantics": self.timestamp_semantics,
                "source_license_review_status": self.source_license_review_status,
                "source_license_review": "OPERATOR_ATTESTED_NOT_INDEPENDENTLY_VERIFIED",
                "dxy_context": "NOT_POLLED_NO_CONFIGURED_DXY_PROVIDER",
                "automatic_evaluation": "DISABLED",
                "automatic_tool_selection": "DISABLED",
                "operational_promotion": "DISABLED",
                "signal_delivery": "DISABLED",
                "trade_execution": "DISABLED",
            }
            self.state_store.record_run(run_id, started, result)
            return result
        finally:
            self._lock.release()


def start_research_vigilance(provider, snapshot_store, performance_memory,
                             need_store, hypothesis_store, feedback_store,
                             data_dir: str | Path, environ=None):
    """Start an opt-in interval scheduler only after explicit operator configuration."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.interval import IntervalTrigger

    env = os.environ if environ is None else environ
    if str(env.get("IMI_ENABLE_RESEARCH_VIGILANCE", "false")).lower() not in {"1", "true", "yes"}:
        return None
    if str(env.get("IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_STATUS", "")) != "APPROVED_BY_OPERATOR":
        return None
    if not getattr(provider, "configured", False):
        return None
    interval = int(env.get("IMI_RESEARCH_VIGILANCE_INTERVAL_SECONDS", "300"))
    if not 60 <= interval <= 3600:
        raise ValueError("IMI_RESEARCH_VIGILANCE_INTERVAL_SECONDS must be between 60 and 3600")
    symbols = [x.strip().upper() for x in env.get(
        "IMI_RESEARCH_VIGILANCE_SYMBOLS", "EURUSD,GBPUSD,USDJPY").split(",") if x.strip()]
    outputsize = int(env.get("IMI_RESEARCH_VIGILANCE_OUTPUTSIZE", "500"))
    worker = ResearchVigilanceWorker(
        provider, snapshot_store, performance_memory, need_store,
        hypothesis_store, feedback_store,
        VigilanceStateStore(str(Path(data_dir) / "research_vigilance.sqlite3")),
        symbols=symbols,
        timeframe=env.get("IMI_RESEARCH_VIGILANCE_TIMEFRAME", "M5"),
        outputsize=outputsize,
        timestamp_semantics=env.get("IMI_RESEARCH_VIGILANCE_TIMESTAMP_SEMANTICS", ""),
        source_license_review_status=env.get("IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_STATUS", ""),
        source_license_reference=env.get("IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_REFERENCE", ""),
        max_provider_requests_per_day=int(env.get("IMI_RESEARCH_VIGILANCE_MAX_REQUESTS_PER_DAY", "1000")),
    )
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(worker.run_once, IntervalTrigger(seconds=interval),
                      id="imi-bounded-research-vigilance", replace_existing=True,
                      coalesce=True, max_instances=1, misfire_grace_time=interval)
    scheduler.start()
    return scheduler, worker


def stop_research_vigilance(handle) -> None:
    if handle:
        scheduler = handle[0] if isinstance(handle, tuple) else handle
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=False)
