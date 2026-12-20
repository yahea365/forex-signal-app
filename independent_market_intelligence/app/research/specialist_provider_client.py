"""Optional HTTPS gateway for external specialist models.

The gateway is an operator-managed service. This project does not assume a
vendor API, does not send raw candles, and treats all model output as advisory.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

from app.data.egress_policy import validate_https_provider_target
from app.research.specialist_contract import ROLES


class SpecialistGatewayNotConfigured(RuntimeError):
    pass


class SpecialistGatewayContractError(RuntimeError):
    pass


@dataclass(frozen=True)
class SpecialistGatewayConfig:
    base_url: str
    token: str
    provider_id: str
    model_id: str
    model_version: str
    allowed_hosts: tuple[str, ...]
    timeout_seconds: float = 45.0

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "SpecialistGatewayConfig":
        source = os.environ if env is None else env
        values = {
            "url": source.get("IMI_SPECIALIST_GATEWAY_URL", "").strip(),
            "token": source.get("IMI_SPECIALIST_GATEWAY_TOKEN", "").strip(),
            "provider_id": source.get("IMI_SPECIALIST_GATEWAY_PROVIDER_ID", "").strip(),
            "model_id": source.get("IMI_SPECIALIST_GATEWAY_MODEL_ID", "").strip(),
            "model_version": source.get("IMI_SPECIALIST_GATEWAY_MODEL_VERSION", "").strip(),
            "allowed_hosts": source.get("IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS", "").strip(),
        }
        missing = [key for key, value in values.items() if not value]
        if missing:
            raise SpecialistGatewayNotConfigured(
                "specialist gateway configuration is incomplete: " + ", ".join(missing)
            )
        approved = {
            item.strip() for item in source.get("IMI_APPROVED_SPECIALIST_PROVIDERS", "").split(",")
            if item.strip()
        }
        if values["provider_id"] not in approved:
            raise SpecialistGatewayNotConfigured(
                "specialist gateway provider is not in IMI_APPROVED_SPECIALIST_PROVIDERS"
            )
        hosts = tuple(item.strip() for item in values["allowed_hosts"].split(",") if item.strip())
        try:
            validate_https_provider_target(values["url"], hosts, label="Specialist gateway")
        except ValueError as exc:
            raise SpecialistGatewayNotConfigured(str(exc)) from exc
        return cls(
            base_url=values["url"].rstrip("/"),
            token=values["token"],
            provider_id=values["provider_id"],
            model_id=values["model_id"],
            model_version=values["model_version"],
            allowed_hosts=hosts,
        )


def request_specialist_review(role: str, manifest: dict[str, Any], *,
                              config: SpecialistGatewayConfig | None = None,
                              client: httpx.Client | None = None) -> dict[str, Any]:
    role = str(role).upper()
    if role not in ROLES:
        raise ValueError("unknown specialist role")
    if not isinstance(manifest, dict) or not manifest.get("request_sha256"):
        raise ValueError("a server-built specialist input manifest is required")
    config = config or SpecialistGatewayConfig.from_env()
    try:
        validate_https_provider_target(
            config.base_url, config.allowed_hosts, label="Specialist gateway"
        )
    except ValueError as exc:
        raise SpecialistGatewayNotConfigured(str(exc)) from exc
    owned = client is None
    http = client or httpx.Client(timeout=config.timeout_seconds, follow_redirects=False)
    try:
        response = http.post(
            config.base_url + "/v1/specialist/review",
            headers={
                "Authorization": "Bearer " + config.token,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            json={
                "gateway_contract": "imi-specialist-gateway-v1",
                "role": role,
                "provider_id": config.provider_id,
                "model_id": config.model_id,
                "model_version": config.model_version,
                "input_manifest": manifest,
            },
        )
        response.raise_for_status()
        body = response.json()
    except httpx.HTTPStatusError as exc:
        raise SpecialistGatewayContractError(
            f"specialist gateway returned HTTP {exc.response.status_code}"
        ) from exc
    except (httpx.RequestError, ValueError) as exc:
        raise SpecialistGatewayContractError(
            "specialist gateway request failed or returned invalid JSON"
        ) from exc
    finally:
        if owned:
            http.close()
    if not isinstance(body, dict):
        raise SpecialistGatewayContractError("specialist gateway response must be an object")
    output = body.get("output", body)
    if not isinstance(output, dict):
        raise SpecialistGatewayContractError("specialist gateway output must be an object")
    if output.get("provider_id") != config.provider_id:
        raise SpecialistGatewayContractError("specialist response provider identity mismatch")
    if output.get("model_id") != config.model_id or output.get("model_version") != config.model_version:
        raise SpecialistGatewayContractError("specialist response model identity mismatch")
    if output.get("role") != role:
        raise SpecialistGatewayContractError("specialist response role mismatch")
    return output
