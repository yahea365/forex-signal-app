from app.core.readiness import operational_readiness


def test_readiness_is_fail_closed_and_never_enables_trading():
    result = operational_readiness({})
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert result["mode"] == "SHADOW_RESEARCH_ONLY"
    assert result["trading"] == "DISABLED"
    assert result["configured"]["generic_market_data_adapter_configured"] is False
    assert result["configured"]["generic_context_adapter_configured"] is False
    assert result["configured"]["scheduled_market_scan_status"] == "DISABLED_BY_DEFAULT"
    assert result["live_market_data"] == "GENERIC_HTTPS_ADAPTER_AVAILABLE_NOT_CONFIGURED"
    assert result["blockers"]
    assert result["readiness_is_diagnostic_only"] is True


def test_configured_secrets_costs_and_allowlist_are_reported_without_claiming_live_ready():
    env = {
        "IMI_ENV": "production",
        "IMI_API_TOKEN": "x" * 40,
        "IMI_APPROVED_DATA_SOURCES": "provider-a, provider-b",
        "IMI_SPREAD_BPS": "1.2",
        "IMI_COMMISSION_BPS": "0.5",
        "IMI_SLIPPAGE_BPS": "0.8",
        "IMI_SWAP_BPS": "0.2",
    }
    result = operational_readiness(env)
    assert result["security"]["api_token_strength_check"] == "PASS"
    assert result["configured"]["allowlisted_market_sources"] == ["provider-a", "provider-b"]
    assert result["configured"]["all_transaction_costs_present"] is True
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert any("market-data adapter" in item for item in result["blockers"])
    assert result["trading"] == "DISABLED"


def test_partial_cost_configuration_does_not_pass():
    env = {"IMI_SPREAD_BPS": "1", "IMI_COMMISSION_BPS": "0.5"}
    assert operational_readiness(env)["configured"]["all_transaction_costs_present"] is False


def test_configured_generic_https_adapters_are_reported_but_not_treated_as_verified_feeds():
    env = {
        "IMI_ENV": "production",
        "IMI_API_TOKEN": "x" * 40,
        "IMI_APPROVED_DATA_SOURCES": "provider-a",
        "IMI_SPREAD_BPS": "1",
        "IMI_COMMISSION_BPS": "0.5",
        "IMI_SLIPPAGE_BPS": "0.8",
        "IMI_SWAP_BPS": "0.2",
        "IMI_MARKET_DATA_URL": "https://market.example",
        "IMI_MARKET_DATA_TOKEN": "market-secret",
        "IMI_PROVIDER_ID": "provider-a",
        "IMI_PROVIDER_LICENSE_REF": "licence-a",
        "IMI_PROVIDER_DATASET_ID": "dataset-a",
        "IMI_ALLOWED_PROVIDER_HOSTS": "market.example",
        "IMI_CONTEXT_PROVIDER_URL": "https://context.example",
        "IMI_CONTEXT_PROVIDER_TOKEN": "context-secret",
        "IMI_CONTEXT_PROVIDER_ID": "provider-a",
        "IMI_CONTEXT_PROVIDER_LICENSE_REF": "licence-a",
        "IMI_CONTEXT_PROVIDER_DATASET_ID": "context-a",
        "IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS": "context.example",
    }
    result = operational_readiness(env)
    assert result["configured"]["generic_market_data_adapter_configured"] is True
    assert result["configured"]["generic_context_adapter_configured"] is True
    assert result["live_market_data"] == "GENERIC_HTTPS_ADAPTER_CONFIGURED"
    assert result["economic_news"] == "GENERIC_HTTPS_ADAPTER_CONFIGURED"
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert any("vendor licence" in item for item in result["blockers"])
    assert "market-secret" not in str(result)
    assert "context-secret" not in str(result)



def test_readiness_requires_exact_host_allowlists_for_provider_configuration():
    env = {
        "IMI_MARKET_DATA_URL": "https://market.example",
        "IMI_MARKET_DATA_TOKEN": "token",
        "IMI_PROVIDER_ID": "provider-a",
        "IMI_PROVIDER_LICENSE_REF": "license-a",
        "IMI_PROVIDER_DATASET_ID": "dataset-a",
        "IMI_CONTEXT_PROVIDER_URL": "https://context.example",
        "IMI_CONTEXT_PROVIDER_TOKEN": "token",
        "IMI_CONTEXT_PROVIDER_ID": "provider-a",
        "IMI_CONTEXT_PROVIDER_LICENSE_REF": "license-a",
        "IMI_CONTEXT_PROVIDER_DATASET_ID": "context-a",
    }
    result = operational_readiness(env)
    assert result["configured"]["generic_market_data_adapter_configured"] is False
    assert result["configured"]["generic_context_adapter_configured"] is False
    env["IMI_ALLOWED_PROVIDER_HOSTS"] = "other.example"
    env["IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS"] = "context.example"
    result = operational_readiness(env)
    assert result["configured"]["generic_market_data_adapter_configured"] is False
    assert result["configured"]["generic_context_adapter_configured"] is True


def test_readiness_reports_specialist_allowlist_without_claiming_connection():
    result = operational_readiness({"IMI_APPROVED_SPECIALIST_PROVIDERS": "vendor-a"})
    assert result["configured"]["allowlisted_specialist_providers"] == ["vendor-a"]
    assert result["configured"]["external_specialist_contract_configured"] is True
    assert result["external_ai_specialists"] == "NOT_CONNECTED"


def test_readiness_reports_configured_specialist_gateway_without_claiming_connection():
    values = {
        "IMI_ENV": "production",
        "IMI_API_TOKEN": "x" * 40,
        "IMI_APPROVED_DATA_SOURCES": "licensed-feed",
        "IMI_SPREAD_BPS": "1", "IMI_COMMISSION_BPS": "0.5",
        "IMI_SLIPPAGE_BPS": "1", "IMI_SWAP_BPS": "0.5",
        "IMI_MARKET_DATA_URL": "https://market.example.com",
        "IMI_MARKET_DATA_TOKEN": "market-secret",
        "IMI_PROVIDER_ID": "market-provider",
        "IMI_PROVIDER_LICENSE_REF": "license",
        "IMI_PROVIDER_DATASET_ID": "dataset",
        "IMI_ALLOWED_PROVIDER_HOSTS": "market.example.com",
        "IMI_CONTEXT_PROVIDER_URL": "https://context.example.com",
        "IMI_CONTEXT_PROVIDER_TOKEN": "context-secret",
        "IMI_CONTEXT_PROVIDER_ID": "context-provider",
        "IMI_CONTEXT_PROVIDER_LICENSE_REF": "context-license",
        "IMI_CONTEXT_PROVIDER_DATASET_ID": "context-dataset",
        "IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS": "context.example.com",
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "approved-gateway",
        "IMI_EXTERNAL_AI_COST_APPROVED": "true",
        "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.01",
        "IMI_SPECIALIST_GATEWAY_URL": "https://specialist.example.com",
        "IMI_SPECIALIST_GATEWAY_TOKEN": "specialist-gateway-test-token-0123456789abcdef0123456789",
        "IMI_SPECIALIST_GATEWAY_PROVIDER_ID": "approved-gateway",
        "IMI_SPECIALIST_GATEWAY_MODEL_ID": "multi-agent-router",
        "IMI_SPECIALIST_GATEWAY_MODEL_VERSION": "v1",
        "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "specialist.example.com",
    }
    result = operational_readiness(values)
    assert result["configured"]["specialist_gateway_configured"] is True
    assert result["configured"]["specialist_gateway_routing_mode"] == "LEGACY_SINGLE_MODEL_SHARED"
    assert result["configured"]["specialist_gateway_distinct_model_count"] == 1
    assert result["external_ai_specialists"] == "GATEWAY_CONFIGURED_CONNECTION_NOT_VERIFIED"


def test_readiness_reports_role_specific_specialist_routes_without_claiming_connection():
    import json

    values = {
        "IMI_ENV": "production",
        "IMI_API_TOKEN": "x" * 40,
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "provider-news,provider-macro",
        "IMI_EXTERNAL_AI_COST_APPROVED": "true",
        "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.01",
        "IMI_SPECIALIST_GATEWAY_URL": "https://gateway.example.com",
        "IMI_SPECIALIST_GATEWAY_TOKEN": "specialist-gateway-test-token-0123456789abcdef0123456789",
        "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "gateway.example.com",
        "IMI_SPECIALIST_ROLE_ROUTES_JSON": json.dumps({
            "NEWS": {
                "provider_id": "provider-news",
                "model_id": "news-model",
                "model_version": "v1",
            },
            "MACRO": {
                "provider_id": "provider-macro",
                "model_id": "macro-model",
                "model_version": "v2",
            },
        }),
    }
    result = operational_readiness(values)
    assert result["configured"]["specialist_gateway_configured"] is True
    assert result["configured"]["specialist_gateway_configured_roles"] == ["MACRO", "NEWS"]
    assert result["configured"]["specialist_gateway_configured_routes"] == ["MACRO", "NEWS"]
    assert result["configured"]["specialist_gateway_routing_mode"] == "ROLE_SPECIFIC_MODEL_ROUTES"
    assert result["configured"]["specialist_gateway_distinct_model_count"] == 2
    assert result["configured"]["specialist_gateway_distinct_provider_count"] == 2
    assert result["external_ai_specialists"] == "GATEWAY_CONFIGURED_CONNECTION_NOT_VERIFIED"
    assert "gateway-secret" not in str(result)


def test_readiness_does_not_accept_unapproved_specialist_role_route():
    import json

    values = {
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "provider-news",
        "IMI_SPECIALIST_GATEWAY_URL": "https://gateway.example.com",
        "IMI_SPECIALIST_GATEWAY_TOKEN": "gateway-secret",
        "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "gateway.example.com",
        "IMI_SPECIALIST_ROLE_ROUTES_JSON": json.dumps({
            "NEWS": {
                "provider_id": "not-approved",
                "model_id": "news-model",
                "model_version": "v1",
            },
        }),
    }
    result = operational_readiness(values)
    assert result["configured"]["specialist_gateway_configured"] is False
    assert result["external_ai_specialists"] == "NOT_CONNECTED"



def test_readiness_reports_opt_in_market_scan_configuration_without_claiming_live_data():
    env = {
        "IMI_APPROVED_DATA_SOURCES": "provider-a",
        "IMI_PROVIDER_ID": "provider-a",
        "IMI_MARKET_DATA_URL": "https://market.example",
        "IMI_MARKET_DATA_TOKEN": "secret-market-token",
        "IMI_PROVIDER_LICENSE_REF": "license-a",
        "IMI_PROVIDER_DATASET_ID": "dataset-a",
        "IMI_ALLOWED_PROVIDER_HOSTS": "market.example",
        "IMI_MARKET_SCAN_ENABLED": "true",
        "IMI_MARKET_SCAN_SYMBOLS": "EURUSD,GBPUSD",
        "IMI_MARKET_SCAN_INTERVAL_MINUTES": "15",
    }
    result = operational_readiness(env)
    configured = result["configured"]
    assert configured["scheduled_market_scan_status"] == "CONFIGURED_REQUIRES_RUNNING_HOST"
    assert configured["scheduled_market_scan_symbols"] == ["EURUSD", "GBPUSD"]
    assert configured["scheduled_market_scan_interval_minutes"] == 15
    assert configured["scheduled_market_scan_provider_approved"] is True
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert "secret-market-token" not in str(result)


def test_readiness_blocks_market_scan_when_provider_is_not_allowlisted():
    result = operational_readiness({
        "IMI_PROVIDER_ID": "not-approved",
        "IMI_APPROVED_DATA_SOURCES": "provider-a",
        "IMI_MARKET_SCAN_ENABLED": "true",
        "IMI_MARKET_SCAN_SYMBOLS": "EURUSD",
    })
    assert result["configured"]["scheduled_market_scan_status"] == "BLOCKED_PROVIDER_CONFIGURATION_OR_SOURCE_ALLOWLIST"


def test_readiness_reports_invalid_market_scan_universe():
    result = operational_readiness({
        "IMI_MARKET_SCAN_ENABLED": "true",
        "IMI_MARKET_SCAN_SYMBOLS": "EURUSD,INVALID",
    })
    assert result["configured"]["scheduled_market_scan_status"] == "BLOCKED_INVALID_CONFIGURATION"
    assert "six-letter" in result["configured"]["scheduled_market_scan_configuration_error"]


def test_loopback_qwen_adviser_satisfies_local_ai_presence_without_external_cost_approval():
    env = {
        "IMI_ENABLE_EXTERNAL_AI": "false",
        "IMI_EXTERNAL_AI_COST_APPROVED": "false",
        "IMI_INDEPENDENT_AI_GENERATOR_ENABLED": "true",
        "IMI_APPROVED_INDEPENDENT_AI_PROVIDERS": "OLLAMA",
        "IMI_INDEPENDENT_AI_PROVIDER_ID": "OLLAMA",
        "IMI_INDEPENDENT_AI_MODEL_ID": "qwen2.5-coder:3b",
        "IMI_INDEPENDENT_AI_BASE_URL": "http://127.0.0.1:11434/v1",
        "IMI_INDEPENDENT_AI_ALLOWED_HOSTS": "127.0.0.1",
    }
    result = operational_readiness(env)
    assert result["configured"]["local_ai_advisory_provider_configured"] is True
    assert result["configured"]["local_ai_advisory_provider_id"] == "OLLAMA"
    assert result["configured"]["local_ai_advisory_model_id"] == "qwen2.5-coder:3b"
    assert result["configured"]["local_ai_inference_status"] == "NOT_VERIFIED_BY_READINESS_CHECK"
    assert result["external_ai_specialists"] == "LOCAL_QWEN_ADVISORY_CONFIGURED_EXTERNAL_GATEWAY_DISABLED"
    assert not any("No operator-approved local AI advisory provider" in item for item in result["blockers"])
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert result["trading"] == "DISABLED"


def test_readiness_rejects_non_loopback_or_unapproved_local_ai_adviser():
    env = {
        "IMI_INDEPENDENT_AI_GENERATOR_ENABLED": "true",
        "IMI_APPROVED_INDEPENDENT_AI_PROVIDERS": "OLLAMA",
        "IMI_INDEPENDENT_AI_PROVIDER_ID": "OLLAMA",
        "IMI_INDEPENDENT_AI_MODEL_ID": "qwen2.5-coder:3b",
        "IMI_INDEPENDENT_AI_BASE_URL": "http://192.168.1.10:11434/v1",
        "IMI_INDEPENDENT_AI_ALLOWED_HOSTS": "192.168.1.10",
    }
    result = operational_readiness(env)
    assert result["configured"]["local_ai_advisory_provider_configured"] is False
    assert any("No operator-approved local AI advisory provider" in item for item in result["blockers"])



def test_readiness_recognizes_allowlisted_biquote_and_free_public_context_for_shadow_research():
    env = {
        "IMI_ENV": "production",
        "IMI_API_TOKEN": "x" * 40,
        "IMI_APPROVED_DATA_SOURCES": "BIQUOTE_PUBLIC_MT5_FEED",
        "IMI_MARKET_DATA_PROVIDER": "biquote",
        "IMI_MARKET_SCAN_ENABLED": "true",
        "IMI_MARKET_SCAN_SYMBOLS": "EURUSD,GBPUSD,USDJPY",
        "IMI_MARKET_SCAN_INTERVAL_MINUTES": "15",
        "IMI_FREE_CONTEXT_ENABLED": "true",
        "IMI_ENABLE_EXTERNAL_AI": "false",
        "IMI_EXTERNAL_AI_COST_APPROVED": "false",
    }
    result = operational_readiness(env)
    configured = result["configured"]
    assert configured["generic_market_data_adapter_configured"] is False
    assert configured["public_market_data_adapter_configured"] is True
    assert configured["public_market_data_provider"] == "BIQUOTE"
    assert configured["scheduled_market_scan_provider_approved"] is True
    assert configured["scheduled_market_scan_status"] == "PUBLIC_BIQUOTE_CONFIGURED_REQUIRES_RUNTIME_VALIDATION"
    assert configured["free_public_context_enabled"] is True
    assert result["live_market_data"] == "PUBLIC_BIQUOTE_ADAPTER_CONFIGURED_REQUIRES_RUNTIME_VALIDATION"
    assert result["economic_news"] == "FREE_PUBLIC_CONTEXT_ENABLED_REQUIRES_FETCH_VERIFICATION"
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert result["trading"] == "DISABLED"
    assert any("licensed market-data source" in item for item in result["blockers"])
    assert not any("Generic HTTPS market-data adapter" in item for item in result["blockers"])
    assert not any("Generic HTTPS news/macro adapter" in item for item in result["blockers"])


def test_readiness_does_not_accept_biquote_without_explicit_source_allowlist():
    env = {
        "IMI_MARKET_DATA_PROVIDER": "biquote",
        "IMI_MARKET_SCAN_ENABLED": "true",
        "IMI_MARKET_SCAN_SYMBOLS": "EURUSD",
        "IMI_APPROVED_DATA_SOURCES": "",
    }
    result = operational_readiness(env)
    assert result["configured"]["public_market_data_adapter_configured"] is False
    assert result["configured"]["scheduled_market_scan_status"] == "BLOCKED_PROVIDER_CONFIGURATION_OR_SOURCE_ALLOWLIST"
