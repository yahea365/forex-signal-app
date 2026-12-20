import httpx
import pytest

from app.data.context_provider_client import (
    ContextProviderNotConfigured, ContextProviderContractError, fetch_context_envelope, provider_config,
)


def config():
    return {"IMI_CONTEXT_PROVIDER_URL":"https://news.example.test",
            "IMI_CONTEXT_PROVIDER_TOKEN":"secret-token",
            "IMI_CONTEXT_PROVIDER_ID":"approved-vendor",
            "IMI_CONTEXT_PROVIDER_LICENSE_REF":"licence-ref",
            "IMI_CONTEXT_PROVIDER_DATASET_ID":"dataset-id",
            "IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS":"news.example.test"}


def test_provider_client_fetches_requested_kind_and_checks_identity():
    seen={}
    body={"kind":"NEWS","provider_id":"approved-vendor",
          "source_license_ref":"licence-ref","dataset_id":"dataset-id",
          "observed_at":"2026-12-20T12:00:00Z","payload":[],"payload_sha256":"x"}
    def handler(request):
        seen["url"]=str(request.url)
        seen["auth"]=request.headers["Authorization"]
        return httpx.Response(200,json=body)
    client=httpx.Client(transport=httpx.MockTransport(handler))
    result=fetch_context_envelope("NEWS",env=config(),client=client)
    assert result==body
    assert "kind=NEWS" in seen["url"]
    assert seen["auth"]=="Bearer secret-token"


def test_provider_client_requires_complete_config():
    with pytest.raises(ContextProviderNotConfigured):
        fetch_context_envelope("NEWS",env={})


def test_explicit_empty_environment_does_not_fall_back_to_process_environment(monkeypatch):
    monkeypatch.setenv("IMI_CONTEXT_PROVIDER_URL", "https://unexpected.example")
    monkeypatch.setenv("IMI_CONTEXT_PROVIDER_TOKEN", "unexpected")
    with pytest.raises(ContextProviderNotConfigured):
        fetch_context_envelope("NEWS", env={})


def test_provider_client_requires_https():
    env=config()
    env["IMI_CONTEXT_PROVIDER_URL"]="http://news.example.test"
    with pytest.raises(ContextProviderContractError,match="HTTPS"):
        fetch_context_envelope("NEWS",env=env)


@pytest.mark.parametrize("change",[
    {"kind":"MACRO"},{"provider_id":"wrong"},{"source_license_ref":"wrong"},
    {"dataset_id":"wrong"},
])
def test_provider_client_rejects_identity_mismatch(change):
    body={"kind":"NEWS","provider_id":"approved-vendor",
          "source_license_ref":"licence-ref","dataset_id":"dataset-id"}
    body.update(change)
    client=httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json=body)))
    with pytest.raises(ContextProviderContractError):
        fetch_context_envelope("NEWS",env=config(),client=client)


def test_provider_client_rejects_http_error_and_invalid_json():
    client=httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(503)))
    with pytest.raises(ContextProviderContractError):
        fetch_context_envelope("NEWS",env=config(),client=client)


def test_context_provider_rejects_credentials_query_and_fragment():
    for url in ("https://user:pass@feed.example.test",
                "https://feed.example.test?token=secret",
                "https://feed.example.test#fragment",
                "https:///missing-host",
                "https://feed.example.test:invalid"):
        env = {
            "IMI_CONTEXT_PROVIDER_URL": url,
            "IMI_CONTEXT_PROVIDER_TOKEN": "secret",
            "IMI_CONTEXT_PROVIDER_ID": "feed",
            "IMI_CONTEXT_PROVIDER_LICENSE_REF": "license",
            "IMI_CONTEXT_PROVIDER_DATASET_ID": "dataset",
            "IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS": "feed.example.test",
        }
        with pytest.raises(ContextProviderContractError):
            provider_config(env)



def test_context_provider_egress_requires_exact_host_and_public_destination():
    with pytest.raises(ContextProviderContractError, match="allowlist"):
        provider_config({**config(), "IMI_CONTEXT_PROVIDER_URL":"https://other.example.test"})
    with pytest.raises(ContextProviderContractError, match="non-public"):
        provider_config({**config(), "IMI_CONTEXT_PROVIDER_URL":"https://127.0.0.1",
                         "IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS":"127.0.0.1"})
