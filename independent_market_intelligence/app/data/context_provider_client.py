"""HTTPS adapter for operator-configured news/macro data providers.

No vendor-specific assumptions or fallback data are included. The remote
provider must implement the documented /v1/context/snapshot?kind=NEWS|MACRO
contract and return the evidence envelope unchanged.
"""
from __future__ import annotations

import os

import httpx
from app.data.egress_policy import validate_https_provider_target


class ContextProviderNotConfigured(RuntimeError):
    pass


class ContextProviderContractError(RuntimeError):
    pass


def provider_config(env: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    cfg = {
        "url": env.get("IMI_CONTEXT_PROVIDER_URL", "").strip(),
        "token": env.get("IMI_CONTEXT_PROVIDER_TOKEN", "").strip(),
        "provider_id": env.get("IMI_CONTEXT_PROVIDER_ID", "").strip(),
        "license_ref": env.get("IMI_CONTEXT_PROVIDER_LICENSE_REF", "").strip(),
        "dataset_id": env.get("IMI_CONTEXT_PROVIDER_DATASET_ID", "").strip(),
        "allowed_hosts": env.get("IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS", "").strip(),
    }
    if not all(cfg.values()):
        raise ContextProviderNotConfigured("news/macro provider configuration is incomplete")
    allowed_hosts = tuple(item.strip() for item in cfg["allowed_hosts"].split(",") if item.strip())
    try:
        validate_https_provider_target(cfg["url"], allowed_hosts, label="Context provider")
    except ValueError as exc:
        raise ContextProviderContractError(str(exc)) from exc
    cfg["allowed_hosts"] = allowed_hosts
    return cfg


def fetch_context_envelope(kind: str, *, env: dict[str, str] | None = None,
                           client: httpx.Client | None = None) -> dict:
    if kind not in {"NEWS", "MACRO"}:
        raise ContextProviderContractError("kind must be NEWS or MACRO")
    cfg = provider_config(env)
    owned_client = client is None
    http = client or httpx.Client(timeout=20.0, follow_redirects=False)
    try:
        response = http.get(
            cfg["url"].rstrip("/") + "/v1/context/snapshot",
            params={"kind": kind},
            headers={"Authorization": "Bearer " + cfg["token"],
                     "Accept": "application/json"},
        )
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ContextProviderContractError("context provider request or JSON response failed") from exc
    finally:
        if owned_client:
            http.close()
    if not isinstance(body, dict):
        raise ContextProviderContractError("context provider response must be an evidence envelope")
    if body.get("kind") != kind or body.get("provider_id") != cfg["provider_id"]:
        raise ContextProviderContractError("provider response identity or requested kind mismatch")
    if body.get("source_license_ref") != cfg["license_ref"] or body.get("dataset_id") != cfg["dataset_id"]:
        raise ContextProviderContractError("provider response licence or dataset identity mismatch")
    return body
