import json
import httpx
import pytest

from app.research.specialist_provider_client import (
    SpecialistGatewayConfig, SpecialistGatewayNotConfigured, SpecialistModelRoute,
    SpecialistGatewayContractError, request_specialist_review,
)


GATEWAY_TOKEN = "specialist-gateway-test-token-0123456789abcdef0123456789"

ENV = {
    "IMI_SPECIALIST_GATEWAY_URL": "https://research-gateway.example.com",
    "IMI_SPECIALIST_GATEWAY_TOKEN": GATEWAY_TOKEN,
    "IMI_SPECIALIST_GATEWAY_PROVIDER_ID": "approved-gateway",
    "IMI_SPECIALIST_GATEWAY_MODEL_ID": "multi-agent-router",
    "IMI_SPECIALIST_GATEWAY_MODEL_VERSION": "v1",
    "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "research-gateway.example.com",
    "IMI_APPROVED_SPECIALIST_PROVIDERS": "approved-gateway",
    "IMI_EXTERNAL_AI_COST_APPROVED": "true",
    "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.01",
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
    assert GATEWAY_TOKEN not in captured["payload"]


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


def test_gateway_supports_distinct_approved_provider_routes_per_role():
    configured = dict(ENV)
    configured["IMI_SPECIALIST_ROLE_ROUTES_JSON"] = json.dumps({
        "NEWS": {
            "provider_id": "approved-news",
            "model_id": "news-expert",
            "model_version": "2026-12",
        },
        "MACRO": {
            "provider_id": "approved-macro",
            "model_id": "macro-expert",
            "model_version": "v3",
        },
    })
    configured["IMI_APPROVED_SPECIALIST_PROVIDERS"] = "approved-news,approved-macro"
    configured["IMI_SPECIALIST_GATEWAY_PROVIDER_ID"] = ""
    configured["IMI_SPECIALIST_GATEWAY_MODEL_ID"] = ""
    configured["IMI_SPECIALIST_GATEWAY_MODEL_VERSION"] = ""
    config = SpecialistGatewayConfig.from_env(configured)
    assert config.route_for("NEWS").model_id == "news-expert"
    assert config.route_for("MACRO").provider_id == "approved-macro"
    with pytest.raises(SpecialistGatewayNotConfigured, match="no approved provider/model route"):
        config.route_for("REVERSAL")

    manifest = {"request_sha256": "b" * 64}
    captured = {}

    def handler(request):
        payload = json.loads(request.content)
        captured.update(payload)
        return httpx.Response(200, json={"output": {
            **_output("NEWS", manifest),
            "provider_id": "approved-news",
            "model_id": "news-expert",
            "model_version": "2026-12",
        }})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = request_specialist_review("NEWS", manifest, config=config, client=client)
    assert result["provider_id"] == "approved-news"
    assert captured["provider_id"] == "approved-news"
    assert captured["model_id"] == "news-expert"


@pytest.mark.parametrize("route_json", [
    "not-json",
    "[]",
    '{"UNKNOWN":{"provider_id":"p","model_id":"m","model_version":"v"}}',
    '{"NEWS":{"provider_id":"not-approved","model_id":"m","model_version":"v"}}',
    '{"NEWS":{"provider_id":"p","model_id":"m"}}',
])
def test_gateway_rejects_invalid_or_unapproved_role_routes(route_json):
    configured = dict(ENV, IMI_SPECIALIST_ROLE_ROUTES_JSON=route_json)
    configured["IMI_APPROVED_SPECIALIST_PROVIDERS"] = "approved-gateway"
    with pytest.raises(SpecialistGatewayNotConfigured):
        SpecialistGatewayConfig.from_env(configured)


def test_gateway_timeout_must_be_bounded():
    with pytest.raises(SpecialistGatewayNotConfigured, match="between 1 and 120"):
        SpecialistGatewayConfig.from_env(dict(ENV, IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS="0"))


def test_gateway_prefers_family_specific_route_over_global_role_route():
    configured = dict(ENV)
    configured["IMI_APPROVED_SPECIALIST_PROVIDERS"] = "approved-global,approved-scalp"
    configured["IMI_SPECIALIST_ROLE_ROUTES_JSON"] = json.dumps({
        "NEWS": {
            "provider_id": "approved-global",
            "model_id": "shared-news",
            "model_version": "v1",
        },
        "SCALP:NEWS": {
            "provider_id": "approved-scalp",
            "model_id": "scalp-news",
            "model_version": "v2",
        },
    })
    config = SpecialistGatewayConfig.from_env(configured)
    assert config.route_for("NEWS", "SCALP").model_id == "scalp-news"
    assert config.route_for("NEWS", "SWING").model_id == "shared-news"
    assert "SCALP:NEWS" in config.configured_routes


@pytest.mark.parametrize("route_key", [
    "UNKNOWN:NEWS",
    "SCALP:UNKNOWN",
    "UNKNOWN",
])
def test_gateway_rejects_unknown_family_or_role_route(route_key):
    configured = dict(ENV, IMI_SPECIALIST_ROLE_ROUTES_JSON=json.dumps({
        route_key: {
            "provider_id": "approved-gateway",
            "model_id": "model",
            "model_version": "v1",
        },
    }))
    with pytest.raises(SpecialistGatewayNotConfigured):
        SpecialistGatewayConfig.from_env(configured)


def test_gateway_rejects_route_override_not_in_operator_registry():
    config = SpecialistGatewayConfig.from_env(ENV)
    manifest = {"request_sha256": "c" * 64}
    override = SpecialistModelRoute(
        provider_id="approved-gateway",
        model_id="unregistered-model",
        model_version="v9",
        families=tuple(sorted({"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"})),
    )
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"output": _output("NEWS", manifest)})))
    with pytest.raises(SpecialistGatewayNotConfigured, match="does not match"):
        request_specialist_review("NEWS", manifest, config=config, route=override, client=client)


def test_gateway_role_route_enforces_declared_family_scope():
    configured = dict(ENV)
    configured["IMI_SPECIALIST_ROLE_ROUTES_JSON"] = json.dumps({
        "NEWS": {
            "provider_id": "approved-gateway",
            "model_id": "news-expert",
            "model_version": "v1",
            "families": ["SCALP"],
        },
    })
    config = SpecialistGatewayConfig.from_env(configured)
    assert config.route_for("NEWS", "SCALP").model_id == "news-expert"
    with pytest.raises(SpecialistGatewayNotConfigured, match="not approved for family"):
        config.route_for("NEWS", "SWING")


def test_gateway_rejects_weak_gateway_token():
    with pytest.raises(SpecialistGatewayNotConfigured, match="at least 32 characters"):
        SpecialistGatewayConfig.from_env(dict(ENV, IMI_SPECIALIST_GATEWAY_TOKEN="short"))



def test_ovhcloud_anonymous_openai_compatible_gateway_omits_auth_header():
    configured = {
        "IMI_SPECIALIST_GATEWAY_URL": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        "IMI_SPECIALIST_GATEWAY_TOKEN": "anonymous",
        "IMI_SPECIALIST_GATEWAY_PROTOCOL": "openai-compatible",
        "IMI_SPECIALIST_GATEWAY_PROVIDER_ID": "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS",
        "IMI_SPECIALIST_GATEWAY_MODEL_ID": "gpt-oss-20b",
        "IMI_SPECIALIST_GATEWAY_MODEL_VERSION": "anonymous-tier-2026-12",
        "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "oai.endpoints.kepler.ai.cloud.ovh.net",
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS",
        "IMI_EXTERNAL_AI_COST_APPROVED": "true",
        "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.001",
    }
    config = SpecialistGatewayConfig.from_env(configured)
    manifest = {
        "request_sha256": "d" * 64, "snapshot_id": "snap",
        "snapshot_sha256": "e" * 64, "family": "SCALP", "horizon": "SCALP",
        "snapshot_timestamp": "2026-12-23T00:00:00+00:00", "evidence_refs": [],
    }
    captured = {}

    def handler(request):
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{
            "message": {"content": json.dumps({
                "assessment": "ABSTAIN", "findings": ["test"], "dissent": [],
                "assumptions": [], "abstain_reason": "smoke test only"
            })}
        }]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = request_specialist_review("NEWS", manifest, config=config, client=client)
    assert result["provider_id"] == "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS"
    assert "authorization" not in {key.lower() for key in captured["headers"]}
    assert captured["payload"]["model"] == "gpt-oss-20b"


def test_anonymous_mode_is_not_available_for_arbitrary_hosts():
    configured = {
        "IMI_SPECIALIST_GATEWAY_URL": "https://attacker.example.net/v1",
        "IMI_SPECIALIST_GATEWAY_TOKEN": "anonymous",
        "IMI_SPECIALIST_GATEWAY_PROTOCOL": "openai-compatible",
        "IMI_SPECIALIST_GATEWAY_PROVIDER_ID": "untrusted",
        "IMI_SPECIALIST_GATEWAY_MODEL_ID": "model",
        "IMI_SPECIALIST_GATEWAY_MODEL_VERSION": "v1",
        "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "attacker.example.net",
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "untrusted",
        "IMI_EXTERNAL_AI_COST_APPROVED": "true",
        "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.001",
    }
    with pytest.raises(SpecialistGatewayNotConfigured, match="at least 32 characters"):
        SpecialistGatewayConfig.from_env(configured)

def test_groq_key_alone_never_authorizes_external_specialist_calls():
    configured = {
        "GROQ_API_KEY": "gsk_" + "a" * 52,
        "IMI_GROQ_MODEL_ID": "openai/gpt-oss-120b",
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "GROQ",
    }
    with pytest.raises(SpecialistGatewayNotConfigured, match="cost approval"):
        SpecialistGatewayConfig.from_env(configured)

    configured.update({
        "IMI_EXTERNAL_AI_COST_APPROVED": "true",
        "IMI_APPROVED_SPECIALIST_PROVIDERS": "GROQ",
        "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.02",
    })
    config = SpecialistGatewayConfig.from_env(configured)
    assert config.protocol == "openai-compatible"
    assert config.base_url == "https://api.groq.com/openai/v1"
    assert config.allowed_hosts == ("api.groq.com",)
    assert config.approved_providers == frozenset({"GROQ"})
    route = config.route_for("NEWS", "SCALP")
    assert route.provider_id == "GROQ"
    assert route.model_id == "openai/gpt-oss-120b"
    assert route.model_version == "UNPINNED_GROQ_MODEL_REVISION"

    manifest = {
        "request_sha256": "f" * 64,
        "snapshot_id": "snap-groq",
        "snapshot_sha256": "e" * 64,
        "family": "SCALP",
        "horizon": "SCALP",
        "snapshot_timestamp": "2026-12-23T00:00:00+00:00",
        "evidence_refs": [],
    }
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{
            "message": {"content": json.dumps({
                "assessment": "ABSTAIN",
                "findings": ["No news evidence was supplied."],
                "dissent": [],
                "assumptions": [],
                "abstain_reason": "No news evidence in manifest.",
            })}
        }]})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    result = request_specialist_review("NEWS", manifest, config=config, client=http)
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["headers"]["authorization"] == "Bearer " + configured["GROQ_API_KEY"]
    assert captured["payload"]["model"] == "openai/gpt-oss-120b"
    assert "role NEWS" in captured["payload"]["messages"][0]["content"]
    assert "SCALP" in captured["payload"]["messages"][0]["content"]
    assert result["provider_id"] == "GROQ"
    assert result["assessment"] == "ABSTAIN"

def test_specialist_gateway_requires_explicit_cost_approval():
    configured = dict(ENV)
    configured["IMI_EXTERNAL_AI_COST_APPROVED"] = "false"
    with pytest.raises(SpecialistGatewayNotConfigured, match="cost approval"):
        SpecialistGatewayConfig.from_env(configured)


def test_specialist_gateway_requires_positive_operator_cost_estimate():
    configured = dict(ENV, IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL="0")
    with pytest.raises(SpecialistGatewayNotConfigured, match="positive operator-supplied estimate"):
        SpecialistGatewayConfig.from_env(configured)

def test_groq_key_alone_does_not_auto_allowlist_provider():
    configured = {
        "GROQ_API_KEY": "gsk_" + "a" * 52,
        "IMI_EXTERNAL_AI_COST_APPROVED": "true",
        "IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL": "0.02",
    }
    with pytest.raises(SpecialistGatewayNotConfigured, match="approve at least one provider"):
        SpecialistGatewayConfig.from_env(configured)


def test_external_specialist_cost_gate_precedes_blank_optional_cost_estimate():
    configured = dict(
        ENV,
        IMI_EXTERNAL_AI_COST_APPROVED="false",
        IMI_SPECIALIST_ESTIMATED_COST_USD_PER_CALL="",
    )
    with pytest.raises(SpecialistGatewayNotConfigured, match="cost approval"):
        SpecialistGatewayConfig.from_env(configured)
