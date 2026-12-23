"""Coordinated specialist scanner suite; additive, diagnostic and research-only."""
from __future__ import annotations

from typing import Any

from app.research.market_imaging import scan_market_snapshot
from app.research.wave_formation import analyze_wave_formation
from app.research.spectral import signal_processing_diagnostics
from app.research.changepoint import bayesian_online_changepoint
from app.research.volatility import fit_garch11, fit_local_level_kalman

CHANGEPOINT_MAX_OBSERVATIONS = 1000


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


def run_specialist_scanners(snapshot: Any) -> dict[str, Any]:
    """Run each specialist independently so one unavailable science never hides others."""
    snapshot.validate()
    candles = list(snapshot.candles)
    closes = [float(item["close"]) for item in candles]
    returns = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
    snapshot_dict = {
        "snapshot_id": snapshot.snapshot_id,
        "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe,
        "source_timestamp": snapshot.source_timestamp,
        "candles": candles,
    }
    # Online change-point detection has a bounded run-length state. Limit its
    # input to a documented recent window so long H1 histories cannot monopolize
    # the single VPS worker; the parent immutable snapshot remains unchanged.
    change_point_returns = returns[-CHANGEPOINT_MAX_OBSERVATIONS:]
    scans = [
        _result("IMI-CANDLE-IMAGING-001", lambda: scan_market_snapshot(snapshot)),
        _result("IMI-WAVE-ANATOMY-001", lambda: analyze_wave_formation(snapshot_dict)),
        _result("IMI-SPECTRAL-001", lambda: signal_processing_diagnostics(returns)),
        _result("IMI-CHANGEPOINT-001", lambda: bayesian_online_changepoint(change_point_returns)),
        _result("IMI-GARCH-VOLATILITY-001", lambda: fit_garch11(returns)),
        _result("IMI-STATE-SPACE-001", lambda: fit_local_level_kalman(closes)),
    ]
    completed = [item["scanner_id"] for item in scans if item["status"] == "COMPLETED"]
    unavailable = [item["scanner_id"] for item in scans if item["status"] != "COMPLETED"]
    return {
        "suite_id": "IMI-SPECIALIST-SCANNER-SUITE-001",
        "suite_status": "COMPLETED" if not unavailable else "PARTIAL",
        "snapshot_id": snapshot.snapshot_id,
        "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe,
        "source_timestamp": snapshot.source_timestamp,
        "scanner_count": len(scans),
        "analysis_windows": {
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
