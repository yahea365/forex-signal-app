import json
import httpx
import pytest

from app.research.specialist_provider_client import (
    SpecialistGatewayConfig, SpecialistGatewayNotConfigured,
    SpecialistGatewayContractError, request_specialist_review,
)


ENV = {
    "IMI_SPECIALIST_GATEWAY_URL": "https://research-gateway.example.com",
    "IMI_SPECIALIST_GATEWAY_TOKEN": "secret",
    "IMI_SPECIALIST_GATEWAY_PROVIDER_ID": "approved-gateway",
    "IMI_SPECIALIST_GATEWAY_MODEL_ID": "multi-agent-router",
    "IMI_SPECIALIST_GATEWAY_MODEL_VERSION": "v1",
    "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "research-gateway.example.com",
    "IMI_APPROVED_SPECIALIST_PROVIDERS": "approved-gateway",
}


def _output(role, manifest):
    return {
        "provider_id": "approved-gateway",
        "model_id": "multi-agent-router",
        "model_version": "v1",
        "role": role,
        "request_sha256": manifest["request_sha256"],
    }


def test_gateway_requires_operator_configuration_and_approval():
    with pytest.raises(SpecialistGatewayNotConfigured):
        SpecialistGatewayConfig.from_env({})
    bad = dict(ENV, IMI_APPROVED_SPECIALIST_PROVIDERS="other")
    with pytest.raises(SpecialistGatewayNotConfigured, match="not in"):
        SpecialistGatewayConfig.from_env(bad)


def test_gateway_uses_allowlisted_https_and_sends_only_manifest():
    config = SpecialistGatewayConfig.from_env(ENV)
    manifest = {"request_sha256": "a" * 64, "snapshot_id": "snap"}
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"output": _output("NEWS", manifest)})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = request_specialist_review("NEWS", manifest, config=config, client=client)
    assert result["role"] == "NEWS"
    assert captured["url"] == "https://research-gateway.example.com/v1/specialist/review"
    assert captured["payload"]["input_manifest"] == manifest
    assert "secret" not in captured["payload"]


def test_gateway_rejects_wrong_role_and_model_identity():
    config = SpecialistGatewayConfig.from_env(ENV)
    manifest = {"request_sha256": "a" * 64}

    def handler(request):
        return httpx.Response(200, json={"output": {
            **_output("MACRO", manifest), "model_id": "unexpected-model"
        }})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(SpecialistGatewayContractError, match="model identity"):
        request_specialist_review("NEWS", manifest, config=config, client=client)
    with pytest.raises(ValueError, match="unknown specialist role"):
        request_specialist_review("TRADER", manifest, config=config, client=client)


def test_gateway_rejects_non_allowlisted_host():
    bad = dict(ENV, IMI_SPECIALIST_GATEWAY_URL="https://attacker.example.net")
    with pytest.raises(SpecialistGatewayNotConfigured, match="allowlist"):
        SpecialistGatewayConfig.from_env(bad)
