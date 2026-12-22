from __future__ import annotations

import json

import httpx
import pytest

from app.research.local_model_client import (
    LocalModelConfig,
    LocalModelContractError,
    LocalModelNotConfigured,
    request_local_specialist_review,
)


def test_config_accepts_private_ollama_service() -> None:
    config = LocalModelConfig.from_env({
        "IMI_LOCAL_MODEL_BASE_URL": "http://ollama:11434",
        "IMI_LOCAL_MODEL_NAME": "qwen2.5:1.5b",
    })
    assert config.model == "qwen2.5:1.5b"


@pytest.mark.parametrize("url", [
    "https://example.com",
    "http://example.com",
    "http://127.0.0.1.evil.test:11434",
])
def test_config_rejects_nonlocal_model_url(url: str) -> None:
    with pytest.raises(LocalModelNotConfigured):
        LocalModelConfig.from_env({
            "IMI_LOCAL_MODEL_BASE_URL": url,
            "IMI_LOCAL_MODEL_NAME": "model",
        })


def test_config_requires_model_and_url() -> None:
    with pytest.raises(LocalModelNotConfigured):
        LocalModelConfig.from_env({})


def test_review_returns_research_only_contract() -> None:
    review = {
        "role": "QUANT_STATISTICIAN",
        "assessment": "INSUFFICIENT_EVIDENCE",
        "findings": ["sample is too small"],
        "limitations": ["no out-of-sample evidence"],
        "evidence_needed": ["walk-forward evaluation"],
    }
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert body["stream"] is False
        assert body["format"] == "json"
        return httpx.Response(200, json={
            "model": "qwen2.5:1.5b",
            "message": {"content": json.dumps(review)},
        })
    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = request_local_specialist_review(
        "QUANT_STATISTICIAN",
        {"request_sha256": "a" * 64, "features": {"return": 0.001}},
        config=LocalModelConfig("http://ollama:11434", "qwen2.5:1.5b"),
        client=client,
    )
    assert result["provider_id"] == "ollama-local"
    assert result["research_only"] is True
    assert result["signal_emission_enabled"] is False
    assert result["review"] == review
    client.close()


def test_review_rejects_bad_model_contract() -> None:
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={
            "model": "test", "message": {"content": '{"role":"NEWS","assessment":"BUY"}'}
        })
    ))
    with pytest.raises(LocalModelContractError):
        request_local_specialist_review(
            "QUANT_STATISTICIAN", {"request_sha256": "b" * 64},
            config=LocalModelConfig("http://ollama:11434", "test"),
            client=client,
        )
    client.close()
