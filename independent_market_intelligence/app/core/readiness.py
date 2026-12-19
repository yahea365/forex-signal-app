"""Deployment readiness inventory; reports blockers without enabling live trading."""
from __future__ import annotations

from collections.abc import Mapping
import os

COST_ENV_KEYS = (
    "IMI_SPREAD_BPS",
    "IMI_COMMISSION_BPS",
    "IMI_SLIPPAGE_BPS",
    "IMI_SWAP_BPS",
)


def operational_readiness(env: Mapping[str, str] | None = None) -> dict:
    """Return a truthful fail-closed readiness report.

    This endpoint is deliberately diagnostic only: setting environment variables
    cannot magically install or verify a live market/news provider or external AI.
    """
    values = os.environ if env is None else env
    blockers: list[str] = []
    warnings: list[str] = []

    environment = values.get("IMI_ENV", "development").strip().lower()
    token = values.get("IMI_API_TOKEN", "")
    approved_sources = [
        item.strip()
        for item in values.get("IMI_APPROVED_DATA_SOURCES", "").split(",")
        if item.strip()
    ]
    costs_configured = all(values.get(key, "").strip() for key in COST_ENV_KEYS)

    if environment != "production":
        blockers.append("IMI_ENV must be production before network deployment")
    if len(token) < 32:
        blockers.append("IMI_API_TOKEN must be set to a strong secret of at least 32 characters")
    if not approved_sources:
        blockers.append("No licensed market-data source identifier is allowlisted")
    if not costs_configured:
        blockers.append("All four transaction-cost settings must be configured")
    blockers.append("No live market-data adapter is implemented or configured")
    blockers.append("No verified economic-news provider is connected")
    blockers.append("No verified macro/rates/cross-asset feeds are connected")
    blockers.append("Specialists are deterministic checks, not connected independent AI agents")
    blockers.append("Repository is still shared with ELIA QUANT; separate repository isolation is incomplete")
    blockers.append("No external independent scientific review or real licensed-data validation is recorded")

    warnings.extend([
        "Source licence and dataset fields are operator attestations, not vendor-authenticated proof",
        "No broker, order routing, real-money execution, or automatic strategy promotion is implemented",
        "The app is currently a shadow-research system; a successful health check does not imply live readiness",
    ])

    return {
        "status": "NOT_READY_FOR_LIVE_OPERATION",
        "mode": "SHADOW_RESEARCH_ONLY",
        "trading": "DISABLED",
        "environment": environment,
        "security": {
            "api_token_configured": bool(token),
            "api_token_strength_check": "PASS" if len(token) >= 32 else "FAIL",
        },
        "configured": {
            "allowlisted_market_sources": approved_sources,
            "all_transaction_costs_present": costs_configured,
        },
        "research_core": "AVAILABLE",
        "live_market_data": "NOT_IMPLEMENTED",
        "economic_news": "NOT_CONNECTED",
        "macro_cross_asset": "NOT_CONNECTED",
        "external_ai_specialists": "NOT_CONNECTED",
        "broker_execution": "DISABLED",
        "blockers": blockers,
        "warnings": warnings,
        "readiness_is_diagnostic_only": True,
    }
