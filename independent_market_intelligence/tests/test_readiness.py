from app.core.readiness import operational_readiness


def test_readiness_is_fail_closed_and_never_enables_trading():
    result = operational_readiness({})
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert result["mode"] == "SHADOW_RESEARCH_ONLY"
    assert result["trading"] == "DISABLED"
    assert result["configured"]["generic_market_data_adapter_configured"] is False
    assert result["configured"]["generic_context_adapter_configured"] is False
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
        "IMI_CONTEXT_PROVIDER_URL": "https://context.example",
        "IMI_CONTEXT_PROVIDER_TOKEN": "context-secret",
        "IMI_CONTEXT_PROVIDER_ID": "provider-a",
        "IMI_CONTEXT_PROVIDER_LICENSE_REF": "licence-a",
        "IMI_CONTEXT_PROVIDER_DATASET_ID": "context-a",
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
