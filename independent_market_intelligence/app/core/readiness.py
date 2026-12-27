"""Deployment readiness inventory; reports blockers without enabling live trading."""
from __future__ import annotations

from collections.abc import Mapping
import os
from app.data.egress_policy import validate_https_provider_target
from app.research.scheduled_market_scan import market_scan_config, MarketScanConfigurationError

COST_ENV_KEYS = (
    "IMI_SPREAD_BPS",
    "IMI_COMMISSION_BPS",
    "IMI_SLIPPAGE_BPS",
    "IMI_SWAP_BPS",
)

MARKET_PROVIDER_KEYS = (
    "IMI_MARKET_DATA_URL",
    "IMI_MARKET_DATA_TOKEN",
    "IMI_PROVIDER_ID",
    "IMI_PROVIDER_LICENSE_REF",
    "IMI_PROVIDER_DATASET_ID",
    "IMI_ALLOWED_PROVIDER_HOSTS",
)
CONTEXT_PROVIDER_KEYS = (
    "IMI_CONTEXT_PROVIDER_URL",
    "IMI_CONTEXT_PROVIDER_TOKEN",
    "IMI_CONTEXT_PROVIDER_ID",
    "IMI_CONTEXT_PROVIDER_LICENSE_REF",
    "IMI_CONTEXT_PROVIDER_DATASET_ID",
    "IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS",
)
SPECIALIST_GATEWAY_BASE_KEYS = (
    "IMI_SPECIALIST_GATEWAY_URL",
    "IMI_SPECIALIST_GATEWAY_TOKEN",
    "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS",
)


def _provider_configured(values: Mapping[str, str], keys: tuple[str, ...], label: str) -> bool:
    if not all(values.get(key, "").strip() for key in keys):
        return False
    allowed_hosts = tuple(
        item.strip() for item in values.get(keys[-1], "").split(",") if item.strip()
    )
    try:
        validate_https_provider_target(values.get(keys[0], ""), allowed_hosts, label=label)
        return True
    except (TypeError, ValueError):
        return False


def _local_ai_advisory_configured(values: Mapping[str, str]) -> bool:
    """Accept only the explicitly allowlisted, loopback-only Ollama adviser."""
    enabled = values.get("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "").strip().lower() == "true"
    provider = values.get("IMI_INDEPENDENT_AI_PROVIDER_ID", "").strip().upper()
    approved = {
        item.strip().upper()
        for item in values.get("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "").split(",")
        if item.strip()
    }
    model = values.get("IMI_INDEPENDENT_AI_MODEL_ID", "").strip()
    endpoint = values.get("IMI_INDEPENDENT_AI_BASE_URL", "").strip().rstrip("/")
    hosts = tuple(
        item.strip().lower()
        for item in values.get("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "").split(",")
        if item.strip()
    )
    return bool(
        enabled
        and provider == "OLLAMA"
        and provider in approved
        and model
        and endpoint == "http://127.0.0.1:11434/v1"
        and hosts == ("127.0.0.1",)
    )


def operational_readiness(env: Mapping[str, str] | None = None) -> dict:
    """Return a truthful fail-closed report; configuration is not vendor verification."""
    values = os.environ if env is None else env
    blockers: list[str] = []
    warnings: list[str] = []

    environment = values.get("IMI_ENV", "production").strip().lower()
    token = values.get("IMI_API_TOKEN", "")
    approved_sources = [
        item.strip()
        for item in values.get("IMI_APPROVED_DATA_SOURCES", "").split(",")
        if item.strip()
    ]
    costs_configured = all(values.get(key, "").strip() for key in COST_ENV_KEYS)
    market_configured = _provider_configured(values, MARKET_PROVIDER_KEYS, "Market-data provider")
    approved_source_ids = {item.casefold() for item in approved_sources}
    market_provider_kind = values.get("IMI_MARKET_DATA_PROVIDER", "generic").strip().lower()
    # BiQuote is an explicitly selected, keyless public MT5-feed adapter. It is
    # valid for shadow research only when its exact source ID is allowlisted.
    public_biquote_configured = (
        market_provider_kind == "biquote"
        and "biquote_public_mt5_feed" in approved_source_ids
    )
    free_public_context_enabled = (
        values.get("IMI_FREE_CONTEXT_ENABLED", "false").strip().lower()
        in {"1", "true", "yes"}
    )
    try:
        market_scan_settings = market_scan_config(dict(values))
        market_scan_config_error = None
    except (MarketScanConfigurationError, TypeError, ValueError) as exc:
        market_scan_settings = None
        market_scan_config_error = str(exc)
    market_scan_provider_approved = public_biquote_configured or (
        values.get("IMI_PROVIDER_ID", "").strip().casefold() in approved_source_ids
    )
    market_scan_provider_configured = market_configured or public_biquote_configured
    if market_scan_config_error:
        market_scan_status = "BLOCKED_INVALID_CONFIGURATION"
    elif market_scan_settings is None:
        market_scan_status = "DISABLED_BY_DEFAULT"
    elif not market_scan_provider_configured or not market_scan_provider_approved:
        market_scan_status = "BLOCKED_PROVIDER_CONFIGURATION_OR_SOURCE_ALLOWLIST"
    elif public_biquote_configured:
        market_scan_status = "PUBLIC_BIQUOTE_CONFIGURED_REQUIRES_RUNTIME_VALIDATION"
    else:
        market_scan_status = "CONFIGURED_REQUIRES_RUNNING_HOST"
    context_configured = _provider_configured(values, CONTEXT_PROVIDER_KEYS, "Context provider")
    specialist_providers = [
        item.strip() for item in values.get("IMI_APPROVED_SPECIALIST_PROVIDERS", "").split(",")
        if item.strip()
    ]
    specialist_gateway = None
    specialist_gateway_error = None
    try:
        from app.research.specialist_provider_client import SpecialistGatewayConfig
        specialist_gateway = SpecialistGatewayConfig.from_env(dict(values))
    except (RuntimeError, TypeError, ValueError) as exc:
        specialist_gateway_error = str(exc)
    specialist_gateway_configured = specialist_gateway is not None
    local_ai_advisory_configured = _local_ai_advisory_configured(values)
    specialist_routes = specialist_gateway.routes if specialist_gateway_configured else {}
    specialist_distinct_models = {
        (route.provider_id, route.model_id, route.model_version)
        for route in specialist_routes.values()
    }
    specialist_distinct_providers = {route.provider_id for route in specialist_routes.values()}

    if environment != "production":
        blockers.append("IMI_ENV must be production before network deployment")
    if len(token) < 32:
        blockers.append("IMI_API_TOKEN must be set to a strong secret of at least 32 characters")
    licensed_source_ids = [
        item for item in approved_sources
        if item.casefold() not in {"biquote_public_mt5_feed", "stooq_fx_history"}
    ]
    if not licensed_source_ids:
        blockers.append("No licensed market-data source identifier is allowlisted")
    if not costs_configured:
        blockers.append("All four transaction-cost settings must be configured")
    if not market_configured and not public_biquote_configured:
        blockers.append("Generic HTTPS market-data adapter is available but its provider configuration is incomplete")
    if not context_configured and not free_public_context_enabled:
        blockers.append("Generic HTTPS news/macro adapter is available but its provider configuration is incomplete")

    blockers.extend([
        "No vendor-specific market-data integration or independently verified vendor licence is recorded",
        *([] if (specialist_gateway_configured or local_ai_advisory_configured) else [
            "No operator-approved local AI advisory provider or external specialist gateway is configured"
        ]),
        "Repository is still shared with ELIA QUANT; separate repository isolation is incomplete",
        "No external independent scientific review or real licensed-data validation is recorded",
    ])

    warnings.extend([
        "Provider configuration and licence references are operator attestations, not vendor-authenticated proof",
        "Exact-host allowlists do not pin DNS resolution; network-level outbound DNS/IP egress rules are still required",
        "A configured endpoint is not evidence that the feed is complete, timely, accurate or suitable for a given instrument",
        "No broker, order routing, real-money execution, or automatic strategy promotion is implemented",
        "A configured specialist gateway is not proof of a successful model call, model quality or calibration",
        *([] if not local_ai_advisory_configured else [
            "Local Qwen is configured as an adviser, but this readiness check does not prove inference, model quality or delivery to every manager"
        ]),
        "The app remains a shadow-research system; a successful health check does not imply live readiness",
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
            "generic_market_data_adapter_configured": market_configured,
            "public_market_data_adapter_configured": public_biquote_configured,
            "public_market_data_provider": "BIQUOTE" if public_biquote_configured else None,
            "generic_context_adapter_configured": context_configured,
            "free_public_context_enabled": free_public_context_enabled,
            "scheduled_market_scan_status": market_scan_status,
            "scheduled_market_scan_symbols": market_scan_settings["symbols"] if market_scan_settings else [],
            "scheduled_market_scan_interval_minutes": market_scan_settings["interval_minutes"] if market_scan_settings else None,
            "scheduled_market_scan_provider_approved": market_scan_provider_approved,
            "scheduled_market_scan_configuration_error": market_scan_config_error,
            "allowlisted_specialist_providers": specialist_providers,
            "external_specialist_contract_configured": bool(specialist_providers),
            "specialist_gateway_configured": specialist_gateway_configured,
            "specialist_gateway_provider_id": values.get("IMI_SPECIALIST_GATEWAY_PROVIDER_ID", "") or None,
            "specialist_gateway_model_id": values.get("IMI_SPECIALIST_GATEWAY_MODEL_ID", "") or None,
            "specialist_gateway_configured_roles": list(specialist_gateway.configured_roles) if specialist_gateway_configured else [],
            "specialist_gateway_configured_routes": list(specialist_gateway.configured_routes) if specialist_gateway_configured else [],
            "specialist_gateway_routing_mode": specialist_gateway.routing_mode if specialist_gateway_configured else "NOT_CONFIGURED",
            "specialist_gateway_distinct_model_count": len(specialist_distinct_models),
            "specialist_gateway_distinct_provider_count": len(specialist_distinct_providers),
            "specialist_gateway_configuration_error": specialist_gateway_error,
            "local_ai_advisory_provider_configured": local_ai_advisory_configured,
            "local_ai_advisory_provider_id": values.get("IMI_INDEPENDENT_AI_PROVIDER_ID", "").strip().upper() or None,
            "local_ai_advisory_model_id": values.get("IMI_INDEPENDENT_AI_MODEL_ID", "").strip() or None,
            "local_ai_inference_status": "NOT_VERIFIED_BY_READINESS_CHECK" if local_ai_advisory_configured else "NOT_CONFIGURED",
        },
        "research_core": "AVAILABLE",
        "live_market_data": (
            "GENERIC_HTTPS_ADAPTER_CONFIGURED" if market_configured
            else "PUBLIC_BIQUOTE_ADAPTER_CONFIGURED_REQUIRES_RUNTIME_VALIDATION"
            if public_biquote_configured
            else "GENERIC_HTTPS_ADAPTER_AVAILABLE_NOT_CONFIGURED"
        ),
        "economic_news": (
            "GENERIC_HTTPS_ADAPTER_CONFIGURED" if context_configured
            else "FREE_PUBLIC_CONTEXT_ENABLED_REQUIRES_FETCH_VERIFICATION"
            if free_public_context_enabled
            else "GENERIC_HTTPS_ADAPTER_AVAILABLE_NOT_CONFIGURED"
        ),
        "macro_cross_asset": (
            "GENERIC_HTTPS_ADAPTER_CONFIGURED" if context_configured
            else "FREE_PUBLIC_CONTEXT_ENABLED_REQUIRES_FETCH_VERIFICATION"
            if free_public_context_enabled
            else "GENERIC_HTTPS_ADAPTER_AVAILABLE_NOT_CONFIGURED"
        ),
        "external_ai_specialists": (
            "GATEWAY_CONFIGURED_CONNECTION_NOT_VERIFIED"
            if specialist_gateway_configured
            else "LOCAL_QWEN_ADVISORY_CONFIGURED_EXTERNAL_GATEWAY_DISABLED"
            if local_ai_advisory_configured
            else "NOT_CONNECTED"
        ),
        "broker_execution": "DISABLED",
        "blockers": blockers,
        "warnings": warnings,
        "readiness_is_diagnostic_only": True,
    }
