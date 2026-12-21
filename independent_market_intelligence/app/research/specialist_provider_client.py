"""Optional HTTPS gateway for external specialist models.

The gateway is an operator-managed service. Provider credentials remain at the
gateway; IMI sends only a server-built, derived-feature manifest.
"""
from __future__ import annotations

import json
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
class SpecialistModelRoute:
    provider_id: str
    model_id: str
    model_version: str


@dataclass(frozen=True)
class SpecialistGatewayConfig:
    base_url: str
    token: str
    allowed_hosts: tuple[str, ...]
    role_routes: dict[str, SpecialistModelRoute]
    default_route: SpecialistModelRoute | None = None
    timeout_seconds: float = 45.0

    @property
    def configured_roles(self) -> tuple[str, ...]:
        if self.default_route is not None:
            return tuple(sorted(ROLES))
        return tuple(sorted(self.role_routes))

    def route_for(self, role: str) -> SpecialistModelRoute:
        key = str(role).upper()
        if key not in ROLES:
            raise ValueError("unknown specialist role")
        route = self.role_routes.get(key) or self.default_route
        if route is None:
            raise SpecialistGatewayNotConfigured(
                f"no approved provider/model route is configured for role {key}"
            )
        return route

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "SpecialistGatewayConfig":
        source = os.environ if env is None else env
        values = {
            "url": source.get("IMI_SPECIALIST_GATEWAY_URL", "").strip(),
            "token": source.get("IMI_SPECIALIST_GATEWAY_TOKEN", "").strip(),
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
        if not approved:
            raise SpecialistGatewayNotConfigured(
                "IMI_APPROVED_SPECIALIST_PROVIDERS must contain at least one approved provider ID"
            )
        hosts = tuple(item.strip() for item in values["allowed_hosts"].split(",") if item.strip())
        try:
            validate_https_provider_target(values["url"], hosts, label="Specialist gateway")
        except ValueError as exc:
            raise SpecialistGatewayNotConfigured(str(exc)) from exc

        routes: dict[str, SpecialistModelRoute] = {}
        raw_routes = source.get("IMI_SPECIALIST_ROLE_ROUTES_JSON", "").strip()
        if raw_routes:
            try:
                parsed = json.loads(raw_routes)
            except (TypeError, ValueError) as exc:
                raise SpecialistGatewayNotConfigured(
                    "IMI_SPECIALIST_ROLE_ROUTES_JSON must be valid JSON"
                ) from exc
            if not isinstance(parsed, dict) or not parsed:
                raise SpecialistGatewayNotConfigured(
                    "IMI_SPECIALIST_ROLE_ROUTES_JSON must be a non-empty role-to-route object"
                )
            for raw_role, raw_route in parsed.items():
                role = str(raw_role).upper()
                if role not in ROLES or role in routes:
                    raise SpecialistGatewayNotConfigured(
                        f"unknown or duplicate specialist role route: {raw_role}"
                    )
                if not isinstance(raw_route, dict) or set(raw_route) != {
                    "provider_id", "model_id", "model_version"
                }:
                    raise SpecialistGatewayNotConfigured(
                        f"route for {role} must contain exactly provider_id, model_id and model_version"
                    )
                provider_id = raw_route["provider_id"]
                model_id = raw_route["model_id"]
                model_version = raw_route["model_version"]
                if any(not isinstance(item, str) or not item.strip()
                       for item in (provider_id, model_id, model_version)):
                    raise SpecialistGatewayNotConfigured(
                        f"route identity fields for {role} must be non-empty strings"
                    )
                if provider_id not in approved:
                    raise SpecialistGatewayNotConfigured(
                        f"provider for role {role} is not in IMI_APPROVED_SPECIALIST_PROVIDERS"
                    )
                routes[role] = SpecialistModelRoute(
                    provider_id=provider_id, model_id=model_id, model_version=model_version
                )

        default_values = (
            source.get("IMI_SPECIALIST_GATEWAY_PROVIDER_ID", "").strip(),
            source.get("IMI_SPECIALIST_GATEWAY_MODEL_ID", "").strip(),
            source.get("IMI_SPECIALIST_GATEWAY_MODEL_VERSION", "").strip(),
        )
        default_route = None
        if any(default_values):
            if not all(default_values):
                raise SpecialistGatewayNotConfigured(
                    "default specialist gateway provider/model/version must be configured together"
                )
            if default_values[0] not in approved:
                raise SpecialistGatewayNotConfigured(
                    "specialist gateway provider is not in IMI_APPROVED_SPECIALIST_PROVIDERS"
                )
            default_route = SpecialistModelRoute(*default_values)
        if not routes and default_route is None:
            raise SpecialistGatewayNotConfigured(
                "configure IMI_SPECIALIST_ROLE_ROUTES_JSON or the default gateway provider/model/version"
            )

        try:
            timeout = float(source.get("IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS", "45"))
        except (TypeError, ValueError) as exc:
            raise SpecialistGatewayNotConfigured(
                "IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS must be between 1 and 120"
            ) from exc
        if not 1 <= timeout <= 120:
            raise SpecialistGatewayNotConfigured(
                "IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS must be between 1 and 120"
            )
        return cls(
            base_url=values["url"].rstrip("/"),
            token=values["token"],
            allowed_hosts=hosts,
            role_routes=routes,
            default_route=default_route,
            timeout_seconds=timeout,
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
    route = config.route_for(role)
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
                "provider_id": route.provider_id,
                "model_id": route.model_id,
                "model_version": route.model_version,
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
    if output.get("provider_id") != route.provider_id:
        raise SpecialistGatewayContractError("specialist response provider identity mismatch")
    if output.get("model_id") != route.model_id or output.get("model_version") != route.model_version:
        raise SpecialistGatewayContractError("specialist response model identity mismatch")
    if output.get("role") != role:
        raise SpecialistGatewayContractError("specialist response role mismatch")
    return output
