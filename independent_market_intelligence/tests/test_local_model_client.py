from __future__ import annotations

import hashlib
import json

import httpx
import pytest

from app.research.local_model_client import (
    LocalModelConfig,
    LocalModelContractError,
    LocalModelNotConfigured,
    request_local_specialist_review,
)


def manifest():
    payload = {
        "contract_version": "imi-specialist-input-v1",
        "snapshot_id": "snapshot-1",
        "feature_bundle": {"raw_prices_included": False, "status": "DERIVED_FEATURES_AVAILABLE"},
        "constraints": {"evidence_only": True, "no_signal_or_order_output": True},
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    payload["request_sha256"] = hashlib.sha256(encoded.encode()).hexdigest()
    return payload


def test_config_accepts_existing_runner_host_gateway_and_model():
    config = LocalModelConfig.from_env({
        "IMI_LOCAL_MODEL_BASE_URL": "http://172.18.0.1:11434",
        "IMI_LOCAL_MODEL_NAME": "qwen2.5-coder:3b",
    })
    assert config.model == "qwen2.5-coder:3b"


@pytest.mark.parametrize("url", [
    "https://example.com", "http://example.com", "http://127.0.0.1.evil.test:11434",
    "http://172.18.0.1:9999", "http://localhost:11434/proxy",
])
def test_config_rejects_nonlocal_or_unexpected_url(url):
    with pytest.raises(LocalModelNotConfigured):
        LocalModelConfig.from_env({"IMI_LOCAL_MODEL_BASE_URL": url, "IMI_LOCAL_MODEL_NAME": "model"})


def test_config_requires_model_and_url():
    with pytest.raises(LocalModelNotConfigured):
        LocalModelConfig.from_env({})


def test_manifest_checksum_and_research_only_response():
    review = {
        "role": "QUANT_STATISTICIAN",
        "assessment": "INSUFFICIENT_EVIDENCE",
        "findings": ["sample is too small"],
        "limitations": ["no out-of-sample evidence"],
        "evidence_needed": ["walk-forward evaluation"],
    }

    def handler(request):
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert body["stream"] is False
        assert body["format"] == "json"
        assert "raw_prices_included" in body["messages"][0]["content"]
        return httpx.Response(200, json={"model": "qwen2.5-coder:3b", "message": {"content": json.dumps(review)}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = request_local_specialist_review(
            "QUANT_STATISTICIAN", manifest(),
            config=LocalModelConfig("http://172.18.0.1:11434", "qwen2.5-coder:3b"),
            client=client,
        )
    assert result["provider_id"] == "ollama-local"
    assert result["research_only"] is True
    assert result["signal_emission_enabled"] is False
    assert result["broker_execution_enabled"] is False
    assert result["review"] == review


def test_rejects_tampered_manifest_before_network_call():
    payload = manifest()
    payload["snapshot_id"] = "tampered"
    with pytest.raises(ValueError, match="checksum"):
        request_local_specialist_review(
            "QUANT_STATISTICIAN", payload,
            config=LocalModelConfig("http://172.18.0.1:11434", "qwen2.5-coder:3b"),
            client=httpx.Client(transport=httpx.MockTransport(lambda request: pytest.fail("network must not run"))),
        )


def test_review_rejects_invalid_model_contract():
    with httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={
            "model": "test", "message": {"content": '{"role":"QUANT_STATISTICIAN","assessment":"BUY"}'}
        })
    )) as client:
        with pytest.raises(LocalModelContractError):
            request_local_specialist_review(
                "QUANT_STATISTICIAN", manifest(),
                config=LocalModelConfig("http://172.18.0.1:11434", "test"),
                client=client,
            )
