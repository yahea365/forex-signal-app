from datetime import datetime, timedelta, timezone

import pytest

from app.research.independent_ai_generator import (
    OUTPUT_KEYS, _build_candidate, _configuration, _feature_bundle, _flatten_feature_paths, _ollama_resource_guard, _response_schema, _system_prompt,
)


def _snapshot():
    now = datetime.now(timezone.utc)
    candles = []
    start = now - timedelta(minutes=5 * 250)
    price = 1.08
    for i in range(250):
        value = price + i * 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": value, "high": value + 0.0002,
            "low": value - 0.0002, "close": value + 0.00005,
        })
    return {
        "snapshot_id": "snap-test-001", "symbol": "EURUSD",
        "timeframe": "M5", "source": "BIQUOTE",
        "source_timestamp": now.isoformat(),
        "checksum_sha256": "a" * 64, "candles": candles,
    }


def _output(snapshot=None):
    snapshot = snapshot or _snapshot()
    features = _feature_bundle(snapshot)
    return {
        "direction": "BUY",
        "thesis": "The supplied short and medium momentum features are positive.",
        "evidence": [
            {"feature": "momentum_bps.20",
             "interpretation": "Positive 20-bar momentum", "limitation": "Lagging feature"},
            {"feature": "ema_context.ema20",
             "interpretation": "Directional movement dominates noise", "limitation": "Not predictive proof"},
        ],
        "counter_evidence": [
            {"feature": "range_position_20",
             "interpretation": "Price is near the recent range high", "limitation": "Breakout may fail"},
        ],
        "entry_hypothesis": {"method": "pullback", "rationale": "Wait for retracement"},
        "invalidation": {"condition": "close below support", "rationale": "Trend thesis invalidated"},
    }


def _config():
    return {
        "provider_id": "GROQ", "model_id": "test-model",
        "model_version": "test-revision",
        "costs": {"spread": 0.8, "commission": 0.0, "slippage": 0.2, "swap": 0.0, "status": "CONFIGURED"},
    }


def test_generator_configuration_keeps_unknown_costs_null(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "true")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0.01")
    monkeypatch.setenv("GROQ_API_KEY", "g" * 40)
    monkeypatch.delenv("IMI_INDEPENDENT_AI_API_KEY", raising=False)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "GROQ")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "GROQ")
    for name in (
        "IMI_INDEPENDENT_AI_SPREAD_BPS",
        "IMI_INDEPENDENT_AI_COMMISSION_BPS",
        "IMI_INDEPENDENT_AI_SLIPPAGE_BPS",
        "IMI_INDEPENDENT_AI_SWAP_BPS",
    ):
        monkeypatch.delenv(name, raising=False)
    config = _configuration()
    assert config["cost_model_status"] == "NOT_CONFIGURED"
    assert config["costs"] == {
        "spread": None, "commission": None, "slippage": None,
        "swap": None, "status": "NOT_CONFIGURED",
    }


def test_groq_strict_schema_limits_evidence_to_snapshot_feature_paths():
    paths = _flatten_feature_paths({
        "momentum_bps": {"20": 2.5},
        "ema_context": {"ema20": 1.1, "ema200": None},
        "symbol": "EURUSD",
        "is_valid": True,
    })
    assert paths == ["ema_context.ema20", "momentum_bps.20", "symbol"]
    response = _response_schema(paths)
    assert response["strict"] is True
    schema = response["schema"]
    assert set(schema["required"]) == OUTPUT_KEYS
    assert schema["additionalProperties"] is False
    assert schema["properties"]["evidence"]["items"]["properties"]["feature"]["enum"] == paths
    assert schema["properties"]["counter_evidence"]["items"]["properties"]["feature"]["enum"] == paths


def test_system_prompt_lists_only_exact_allowed_snapshot_feature_paths():
    paths = ["ema_context.ema20", "momentum_bps.20"]
    prompt = _system_prompt("SCALP", paths)
    assert '"ema_context.ema20"' in prompt
    assert '"momentum_bps.20"' in prompt
    assert "Never use a shorthand" in prompt


def test_feature_bundle_uses_derived_features_not_raw_candles():
    bundle = _feature_bundle(_snapshot())
    assert bundle["schema"] == "imi-independent-ai-features-v1"
    assert bundle["bar_count"] == 250
    assert bundle["raw_candles_in_prompt"] is False
    assert "momentum_bps" in bundle
    assert "candles" not in bundle


def test_candidate_builder_creates_valid_uncalibrated_research_candidate():
    candidate = _build_candidate(
        _snapshot(), "AI-SCOPE-SCALP-001", _config(), _output(),
        _system_prompt("SCALP"),
    )
    assert candidate["direction"] == "BUY"
    assert candidate["entry_hypothesis"]["reference_level"] == _feature_bundle(_snapshot())["reference_price"]
    assert candidate["invalidation"]["reference_level"] < candidate["entry_hypothesis"]["reference_level"]
    assert candidate["target_hypotheses"][0]["reference_level"] < candidate["target_hypotheses"][1]["reference_level"] < candidate["target_hypotheses"][2]["reference_level"]
    assert candidate["uncertainty"] == {
        "status": "UNCALIBRATED", "estimate": None, "calibration_receipt": None,
    }
    assert candidate["dependency_assessment"]["shared_snapshot_status"] == "SHARED_WITH_EXISTING_FAMILIES"
    assert candidate["dependency_assessment"]["independence_assessment"] == "LINEAGE_DECLARED_NOT_INDEPENDENTLY_AUDITED"


def test_candidate_builder_preserves_unknown_costs_without_inventing_zeroes():
    config = _config()
    config["costs"] = {
        "spread": None, "commission": None, "slippage": None,
        "swap": None, "status": "NOT_CONFIGURED",
    }
    candidate = _build_candidate(
        _snapshot(), "AI-SCOPE-SCALP-001", config, _output(),
        _system_prompt("SCALP"),
    )
    assert candidate["costs"] == {
        "spread": None, "commission": None, "slippage": None,
        "swap": None, "status": "NOT_CONFIGURED", "currency": "BPS",
    }


def test_candidate_builder_resolves_evidence_values_from_snapshot_not_model():
    snapshot = _snapshot()
    output = _output()
    output["evidence"][0]["observed_value"] = 999999
    candidate = _build_candidate(snapshot, "AI-SCOPE-SCALP-001", _config(), output, _system_prompt("SCALP"))
    expected = _feature_bundle(snapshot)["momentum_bps"]["20"]
    assert candidate["evidence"][0]["observed_value"] == expected


def test_candidate_builder_rejects_unknown_evidence_feature_path():
    output = _output()
    output["evidence"][0]["feature"] = "invented_model_feature"
    with pytest.raises(Exception, match="unknown feature path"):
        _build_candidate(_snapshot(), "AI-SCOPE-SCALP-001", _config(), output, _system_prompt("SCALP"))

def test_candidate_builder_rejects_missing_counter_evidence():
    output = _output()
    output["counter_evidence"] = []
    with pytest.raises(Exception, match="counter-evidence"):
        _build_candidate(_snapshot(), "AI-SCOPE-SCALP-001", _config(), output, _system_prompt("SCALP"))


def test_candidate_builder_derives_exactly_three_targets_server_side():
    candidate = _build_candidate(
        _snapshot(), "AI-SCOPE-SCALP-001", _config(), _output(),
        _system_prompt("SCALP"),
    )
    assert len(candidate["target_hypotheses"]) == 3
    assert [item["method"] for item in candidate["target_hypotheses"]] == [
        "1.0x ATR14 from verified close",
        "2.0x ATR14 from verified close",
        "3.0x ATR14 from verified close",
    ]


def test_model_response_contract_is_exact():
    assert set(_output()) == OUTPUT_KEYS


def test_candidate_builder_rejects_wrong_family_timeframe():
    snapshot = _snapshot()
    snapshot["timeframe"] = "H1"
    with pytest.raises(Exception, match="requires a M5"):
        _build_candidate(snapshot, "AI-SCOPE-SCALP-001", _config(), _output(), _system_prompt("SCALP"))


def test_generator_supports_operator_approved_openai_compatible_provider(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "true")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0.01")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_API_KEY", "provider-key-" + "x" * 48)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "APPROVED_PROVIDER")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "GROQ,APPROVED_PROVIDER")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_MODEL_ID", "quant-model-v2")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_MODEL_VERSION", "2026-12-25")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_BASE_URL", "https://ai.example.org/v1")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "ai.example.org")
    for name in (
        "IMI_INDEPENDENT_AI_SPREAD_BPS",
        "IMI_INDEPENDENT_AI_COMMISSION_BPS",
        "IMI_INDEPENDENT_AI_SLIPPAGE_BPS",
        "IMI_INDEPENDENT_AI_SWAP_BPS",
    ):
        monkeypatch.delenv(name, raising=False)

    config = _configuration()
    assert config["provider_id"] == "APPROVED_PROVIDER"
    assert config["model_id"] == "quant-model-v2"
    assert config["model_version"] == "2026-12-25"
    assert config["base_url"] == "https://ai.example.org/v1"
    assert config["hosts"] == ("ai.example.org",)
    assert config["key"] == "provider-key-" + "x" * 48


def test_generator_rejects_unapproved_generic_provider(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "true")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0.01")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_API_KEY", "provider-key-" + "x" * 48)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "UNAPPROVED")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "GROQ")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_MODEL_ID", "quant-model-v2")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_MODEL_VERSION", "2026-12-25")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_BASE_URL", "https://ai.example.org/v1")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "ai.example.org")
    with pytest.raises(Exception, match="not explicitly allowlisted"):
        _configuration()


def test_generator_does_not_accept_http_provider_endpoint(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "true")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0.01")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_API_KEY", "provider-key-" + "x" * 48)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "APPROVED_PROVIDER")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "APPROVED_PROVIDER")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_MODEL_ID", "quant-model-v2")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_MODEL_VERSION", "2026-12-25")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_BASE_URL", "http://ai.example.org/v1")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "ai.example.org")
    with pytest.raises(Exception, match="HTTPS"):
        _configuration()


def test_ollama_provider_is_loopback_only_and_needs_no_external_api_secret(monkeypatch):
    from app.research.independent_ai_generator import _configuration
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "false")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "OLLAMA")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "OLLAMA")
    for name in (
        "IMI_INDEPENDENT_AI_API_KEY", "GROQ_API_KEY",
        "IMI_INDEPENDENT_AI_MODEL_ID", "IMI_INDEPENDENT_AI_MODEL_VERSION",
        "IMI_INDEPENDENT_AI_BASE_URL", "IMI_INDEPENDENT_AI_ALLOWED_HOSTS",
        "IMI_INDEPENDENT_AI_SPREAD_BPS", "IMI_INDEPENDENT_AI_COMMISSION_BPS",
        "IMI_INDEPENDENT_AI_SLIPPAGE_BPS", "IMI_INDEPENDENT_AI_SWAP_BPS",
    ):
        monkeypatch.delenv(name, raising=False)
    config = _configuration()
    assert config["provider_id"] == "OLLAMA"
    assert config["model_id"] == "qwen2.5-coder:3b"
    assert config["model_version"] == "qwen2.5-coder:3b"
    assert config["base_url"] == "http://127.0.0.1:11434/v1"
    assert config["hosts"] == ("127.0.0.1",)
    assert config["key"] == "ollama-local-no-auth-token"
    assert config["local_provider"] is True
    assert config["provider_compute_cost_status"] == "LOCAL_RESOURCE_COST_UNMONETIZED"


def test_ollama_rejects_non_loopback_or_noncanonical_endpoint(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "OLLAMA")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "OLLAMA")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_BASE_URL", "http://example.org:11434/v1")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ALLOWED_HOSTS", "example.org")
    with pytest.raises(HTTPException, match="egress policy rejected endpoint"):
        _configuration()


def test_ollama_resource_guard_defers_when_swap_is_low_or_load_is_high():
    from fastapi import HTTPException
    with pytest.raises(HTTPException, match="inference deferred"):
        _ollama_resource_guard(mem_available_kb=2 * 1024 * 1024,
                               swap_free_kb=128 * 1024, load_1m=0.2)
    with pytest.raises(HTTPException, match="inference deferred"):
        _ollama_resource_guard(mem_available_kb=2 * 1024 * 1024,
                               swap_free_kb=768 * 1024, load_1m=1.6)
    assert _ollama_resource_guard(mem_available_kb=2 * 1024 * 1024,
                                  swap_free_kb=768 * 1024, load_1m=1.0) is None


def test_ollama_resource_guard_allows_low_swap_when_ram_headroom_is_large():
    assert _ollama_resource_guard(
        mem_available_kb=4 * 1024 * 1024,
        swap_free_kb=128 * 1024,
        load_1m=0.8,
    ) is None

def test_external_generator_requires_explicit_cost_approval(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "g" * 40)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "GROQ")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "GROQ")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0.01")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "false")
    with pytest.raises(Exception, match="cost approval"):
        _configuration()


def test_external_generator_requires_positive_cost_estimate(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "g" * 40)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "GROQ")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "GROQ")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0")
    with pytest.raises(Exception, match="positive operator-supplied estimate"):
        _configuration()

def test_external_generator_requires_explicit_provider_allowlist(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_GENERATOR_ENABLED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "true")
    monkeypatch.setenv("IMI_INDEPENDENT_AI_ESTIMATED_COST_USD_PER_CALL", "0.01")
    monkeypatch.setenv("GROQ_API_KEY", "g" * 40)
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "GROQ")
    monkeypatch.delenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", raising=False)
    with pytest.raises(Exception, match="not explicitly allowlisted"):
        _configuration()
