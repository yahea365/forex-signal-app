"""Optional local Ollama inference adapter for IMI research-only specialist reviews.

The adapter is deliberately separate from the external specialist gateway. It accepts
only server-built derived-feature manifests and never enables signal emission or trading.
"""
from __future__ import annotations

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
            raise LocalModelNotConfigured(
                "set IMI_LOCAL_MODEL_BASE_URL and IMI_LOCAL_MODEL_NAME"
            )
        parsed = urlsplit(base_url)
        host = (parsed.hostname or "").lower()
        # Ollama is intentionally reachable only on loopback or the private
        # Docker Compose service name. Public HTTP endpoints are never accepted.
        if parsed.scheme != "http" or host not in {"127.0.0.1", "localhost", "::1", "ollama"}:
            raise LocalModelNotConfigured(
                "local model URL must use HTTP loopback or the private 'ollama' service"
            )
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise LocalModelNotConfigured("local model URL contains unsupported components")
        try:
            timeout = float(source.get("IMI_LOCAL_MODEL_TIMEOUT_SECONDS", "90"))
        except (TypeError, ValueError) as exc:
            raise LocalModelNotConfigured("local model timeout must be between 1 and 300 seconds") from exc
        if not 1 <= timeout <= 300:
            raise LocalModelNotConfigured("local model timeout must be between 1 and 300 seconds")
        keep_alive = source.get("IMI_LOCAL_MODEL_KEEP_ALIVE", "5m").strip() or "5m"
        return cls(base_url=base_url, model=model, timeout_seconds=timeout, keep_alive=keep_alive)


def request_local_specialist_review(
    role: str,
    manifest: dict[str, Any],
    *,
    config: LocalModelConfig | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Ask a local model for a JSON-only research review; never emits a trade signal."""
    normalized_role = str(role).upper()
    if normalized_role not in ROLES:
        raise ValueError("unknown specialist role")
    if not isinstance(manifest, dict) or not manifest.get("request_sha256"):
        raise ValueError("a server-built specialist input manifest is required")
    config = config or LocalModelConfig.from_env()
    prompt = (
        "You are an independent research reviewer in a shadow-only quantitative lab. "
        "Review the supplied derived-feature manifest. Do not issue BUY/SELL instructions, "
        "do not claim validation, and explicitly state uncertainty. Return one JSON object "
        "with keys: role, assessment, findings, limitations, evidence_needed. "
        "assessment must be one of SUPPORTS, CHALLENGES, INSUFFICIENT_EVIDENCE. "
        "findings, limitations and evidence_needed must be arrays of strings.\n"
        f"ROLE: {normalized_role}\nMANIFEST:\n{json.dumps(manifest, sort_keys=True, separators=(',', ':'))}"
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
        if not isinstance(result, dict):
            raise LocalModelContractError("local model review must be a JSON object")
        if result.get("role") != normalized_role:
            raise LocalModelContractError("local model review role does not match request")
        if result.get("assessment") not in {"SUPPORTS", "CHALLENGES", "INSUFFICIENT_EVIDENCE"}:
            raise LocalModelContractError("local model returned an unsupported assessment")
        for key in ("findings", "limitations", "evidence_needed"):
            if not isinstance(result.get(key), list) or any(not isinstance(item, str) for item in result[key]):
                raise LocalModelContractError(f"local model field {key} must be an array of strings")
        return {
            "provider_id": "ollama-local",
            "model_id": config.model,
            "model_version": str(payload.get("model", config.model)),
            "role": normalized_role,
            "request_sha256": str(manifest["request_sha256"]),
            "review": result,
            "research_only": True,
            "signal_emission_enabled": False,
        }
    except httpx.HTTPStatusError as exc:
        raise LocalModelContractError(
            f"local model returned HTTP {exc.response.status_code}"
        ) from exc
    except httpx.RequestError as exc:
        raise LocalModelContractError("local model request failed; no external fallback was attempted") from exc
    finally:
        if owned:
            http.close()
