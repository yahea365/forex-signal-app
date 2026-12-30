"""Read-only local Ollama reviewer for verified IMI specialist feature manifests.

This adapter is deliberately not wired to signal publication or broker execution.
It sends only a server-built, checksum-verifiable derived-feature manifest to the
pre-existing host Ollama service. It never falls back to an external provider.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.research.specialist_contract import ROLES


class LocalModelNotConfigured(RuntimeError):
    pass


class LocalModelContractError(RuntimeError):
    pass


_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1", "172.18.0.1"}
_ALLOWED_ASSESSMENTS = {"SUPPORTS", "CHALLENGES", "INSUFFICIENT_EVIDENCE"}


def _canonical_sha256(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class LocalModelConfig:
    base_url: str
    model: str
    timeout_seconds: float = 90.0
    keep_alive: str = "5m"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "LocalModelConfig":
        source = os.environ if env is None else env
        base_url = source.get("IMI_LOCAL_MODEL_BASE_URL", "").strip().rstrip("/")
        model = source.get("IMI_LOCAL_MODEL_NAME", "").strip()
        if not base_url or not model:
            raise LocalModelNotConfigured("set IMI_LOCAL_MODEL_BASE_URL and IMI_LOCAL_MODEL_NAME")
        parsed = urlsplit(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "http" or host not in _ALLOWED_HOSTS:
            raise LocalModelNotConfigured("local model URL must target an approved loopback/host-gateway address")
        if parsed.port not in (None, 11434) or parsed.path not in ("", "/"):
            raise LocalModelNotConfigured("local model URL must use the Ollama service port and root path")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise LocalModelNotConfigured("local model URL contains unsupported components")
        try:
            timeout = float(source.get("IMI_LOCAL_MODEL_TIMEOUT_SECONDS", "90"))
        except (TypeError, ValueError) as exc:
            raise LocalModelNotConfigured("local model timeout must be between 1 and 300 seconds") from exc
        if not 1 <= timeout <= 300:
            raise LocalModelNotConfigured("local model timeout must be between 1 and 300 seconds")
        keep_alive = source.get("IMI_LOCAL_MODEL_KEEP_ALIVE", "5m").strip() or "5m"
        if len(keep_alive) > 32:
            raise LocalModelNotConfigured("keep-alive value is too long")
        return cls(base_url=base_url, model=model, timeout_seconds=timeout, keep_alive=keep_alive)


def _validate_manifest(manifest: dict[str, Any]) -> None:
    if not isinstance(manifest, dict) or not isinstance(manifest.get("request_sha256"), str):
        raise ValueError("a server-built specialist input manifest is required")
    digest = manifest["request_sha256"]
    payload = {key: value for key, value in manifest.items() if key != "request_sha256"}
    if len(digest) != 64 or _canonical_sha256(payload) != digest:
        raise ValueError("specialist input manifest checksum mismatch")
    constraints = manifest.get("constraints")
    if not isinstance(constraints, dict) or constraints.get("evidence_only") is not True:
        raise ValueError("manifest must explicitly enforce evidence-only review")
    if constraints.get("no_signal_or_order_output") is not True:
        raise ValueError("manifest must prohibit signal and order output")
    if manifest.get("feature_bundle", {}).get("raw_prices_included") is not False:
        raise ValueError("raw market prices are not accepted by the local reviewer")


def request_local_specialist_review(
    role: str,
    manifest: dict[str, Any],
    *,
    config: LocalModelConfig | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Request a constrained advisory review; never emits or approves a trade signal."""
    normalized_role = str(role).upper()
    if normalized_role not in ROLES:
        raise ValueError("unknown specialist role")
    _validate_manifest(manifest)
    config = config or LocalModelConfig.from_env()
    prompt = (
        "You are an independent research reviewer in a shadow-only quantitative lab. "
        "Review only the supplied derived-feature manifest. Do not issue BUY/SELL instructions, "
        "do not claim validation, do not infer missing data, and state uncertainty. Return one "
        "JSON object with keys role, assessment, findings, limitations, evidence_needed. "
        "assessment must be SUPPORTS, CHALLENGES, or INSUFFICIENT_EVIDENCE. "
        "The three list fields must contain strings.\n"
        f"ROLE: {normalized_role}\nMANIFEST:\n"
        f"{json.dumps(manifest, sort_keys=True, separators=(',', ':'), ensure_ascii=False)}"
    )
    owned = client is None
    http = client or httpx.Client(timeout=config.timeout_seconds, follow_redirects=False)
    try:
        response = http.post(
            f"{config.base_url}/api/chat",
            json={
                "model": config.model,
                "stream": False,
                "format": "json",
                "keep_alive": config.keep_alive,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0.1, "num_predict": 512},
            },
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()
        try:
            payload = response.json()
            content = payload["message"]["content"]
            result = json.loads(content)
        except (ValueError, KeyError, TypeError) as exc:
            raise LocalModelContractError("local model returned an invalid JSON chat response") from exc
        if not isinstance(result, dict) or result.get("role") != normalized_role:
            raise LocalModelContractError("local model review role does not match request")
        if result.get("assessment") not in _ALLOWED_ASSESSMENTS:
            raise LocalModelContractError("local model returned an unsupported assessment")
        for key in ("findings", "limitations", "evidence_needed"):
            if not isinstance(result.get(key), list) or any(not isinstance(item, str) for item in result[key]):
                raise LocalModelContractError(f"local model field {key} must be an array of strings")
        return {
            "provider_id": "ollama-local",
            "model_id": config.model,
            "model_version": str(payload.get("model", config.model)),
            "role": normalized_role,
            "request_sha256": manifest["request_sha256"],
            "review": result,
            "research_only": True,
            "signal_emission_enabled": False,
            "broker_execution_enabled": False,
        }
    except httpx.HTTPStatusError as exc:
        raise LocalModelContractError(f"local model returned HTTP {exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise LocalModelContractError("local model request failed; no external fallback was attempted") from exc
    finally:
        if owned:
            http.close()
