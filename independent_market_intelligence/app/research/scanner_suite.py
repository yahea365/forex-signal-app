"""Coordinated specialist scanner suite; additive, diagnostic and research-only."""
from __future__ import annotations

from typing import Any

from app.data.contracts import MarketSnapshot
from app.research.market_imaging import scan_market_snapshot
from app.research.wave_formation import analyze_wave_formation
from app.research.spectral import signal_processing_diagnostics
from app.research.changepoint import bayesian_online_changepoint
from app.research.volatility import fit_garch11, fit_local_level_kalman
from app.research.family_market_engines import run_family_engine

CHANGEPOINT_MAX_OBSERVATIONS = 1000
# Keep CPU and memory bounded on the VPS when a provider returns multi-year
# intraday history. The immutable source snapshot is never modified; every
# specialist receives a recent, explicitly described analysis window.
MAX_SCANNER_BARS = 1500


def _result(scanner_id: str, operation):
    try:
        payload = operation()
        return {"scanner_id": scanner_id, "status": "COMPLETED",
                "research_only": True, "signal_voting": "FORBIDDEN",
                "production_promotion": "FORBIDDEN", "result": payload}
    except Exception as exc:
        # A failed specialist must never abort the remaining independent scans.
        # Keep the exception class for diagnostics without exposing a traceback.
        return {"scanner_id": scanner_id, "status": "SCANNER_ERROR",
                "research_only": True, "signal_voting": "FORBIDDEN",
                "production_promotion": "FORBIDDEN",
                "error_type": type(exc).__name__, "reason": str(exc)[:400]}


def run_specialist_scanners(snapshot: Any, family: str | None = None) -> dict[str, Any]:
    """Run each specialist independently on a bounded recent window."""
    snapshot.validate()
    source_candles = list(snapshot.candles)
    analysis_candles = source_candles[-MAX_SCANNER_BARS:]
    analysis_snapshot = MarketSnapshot(
        symbol=snapshot.symbol,
        timeframe=snapshot.timeframe,
        candles=tuple(analysis_candles),
        source=snapshot.source,
        source_timestamp=snapshot.source_timestamp,
        snapshot_id=snapshot.snapshot_id,
        status=getattr(snapshot, "status", "VALID"),
    )
    analysis_snapshot.validate()
    closes = [float(item["close"]) for item in analysis_candles]
    returns = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
    snapshot_dict = {
        "snapshot_id": snapshot.snapshot_id,
        "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe,
        "source_timestamp": snapshot.source_timestamp,
        "candles": analysis_candles,
    }
    # Online change-point detection has a bounded run-length state and a
    # separately bounded recent observation window.
    change_point_returns = returns[-CHANGEPOINT_MAX_OBSERVATIONS:]
    scans = [
        _result("IMI-CANDLE-IMAGING-001", lambda: scan_market_snapshot(analysis_snapshot)),
        _result("IMI-WAVE-ANATOMY-001", lambda: analyze_wave_formation(snapshot_dict)),
        _result("IMI-SPECTRAL-001", lambda: signal_processing_diagnostics(returns)),
        _result("IMI-CHANGEPOINT-001", lambda: bayesian_online_changepoint(change_point_returns)),
        _result("IMI-GARCH-VOLATILITY-001", lambda: fit_garch11(returns)),
        _result("IMI-STATE-SPACE-001", lambda: fit_local_level_kalman(closes)),
    ]
    if family is not None:
        family_key = str(family).strip().upper()
        family_scanner_id = f"IMI-FAMILY-ENGINE-{family_key}-001"
        scans.append(_result(family_scanner_id, lambda: run_family_engine(analysis_snapshot, family_key)))
    completed = [item["scanner_id"] for item in scans if item["status"] == "COMPLETED"]
    unavailable = [item["scanner_id"] for item in scans if item["status"] != "COMPLETED"]
    return {
        "suite_id": "IMI-SPECIALIST-SCANNER-SUITE-001",
        "family_scope": str(family).strip().upper() if family is not None else "CROSS_FAMILY_GENERAL",
        "suite_status": "COMPLETED" if not unavailable else "PARTIAL",
        "snapshot_id": snapshot.snapshot_id,
        "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe,
        "scanner_count": len(scans),
        "analysis_windows": {
            "source_snapshot_bars": len(source_candles),
            "scanner_analysis_bars": len(analysis_candles),
            "scanner_window_policy": "MOST_RECENT_ORDERED_CANDLES",
            "maximum_scanner_bars": MAX_SCANNER_BARS,
            "change_point": {
                "policy": "MOST_RECENT_ORDERED_RETURNS",
                "maximum_observations": CHANGEPOINT_MAX_OBSERVATIONS,
                "observations": len(change_point_returns),
            },
        },
        "completed_scanners": completed,
        "unavailable_scanners": unavailable,
        "scanners": scans,
        "interpretation": "Independent descriptive evidence streams; outputs are not probabilities, votes, or trade signals.",
        "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
        "signal_emission": "DISABLED",
        "production_promotion": "FORBIDDEN",
    }
