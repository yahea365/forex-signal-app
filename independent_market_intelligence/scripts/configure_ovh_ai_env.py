"""Configure the anonymous OVH AI reviewer after its live contract probe succeeds."""
from __future__ import annotations

import os
from pathlib import Path


DEFAULTS = {
    "IMI_SPECIALIST_GATEWAY_URL": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
    "IMI_SPECIALIST_GATEWAY_TOKEN": "anonymous",
    "IMI_SPECIALIST_GATEWAY_PROTOCOL": "openai-compatible",
    "IMI_SPECIALIST_GATEWAY_PROVIDER_ID": "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS",
    "IMI_SPECIALIST_GATEWAY_MODEL_ID": "gpt-oss-20b",
    "IMI_SPECIALIST_GATEWAY_MODEL_VERSION": "anonymous-free-tier-2026-12",
    "IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS": "oai.endpoints.kepler.ai.cloud.ovh.net",
    "IMI_APPROVED_SPECIALIST_PROVIDERS": "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS",
    "IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS": "45",
}


def configure_runtime_env(path: Path) -> dict[str, str]:
    if not path.exists():
        raise FileNotFoundError("IMI runtime environment file is missing")
    existing = path.read_text(encoding="utf-8").splitlines()
    values: dict[str, str] = {}
    for line in existing:
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value
    for key, value in DEFAULTS.items():
        if not values.get(key):
            values[key] = value
    output = [
        line for line in existing
        if not any(line.startswith(key + "=") for key in DEFAULTS)
    ]
    output.extend(f"{key}={values[key]}" for key in DEFAULTS)
    path.write_text("\n".join(output) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return {key: values[key] for key in DEFAULTS}


def main() -> None:
    configured = configure_runtime_env(
        Path(os.environ.get("IMI_RUNTIME_ENV_PATH", str(Path.home() / ".config/imi/runtime.env")))
    )
    print(
        "IMI_EXTERNAL_AI_CONFIGURED",
        configured["IMI_SPECIALIST_GATEWAY_PROVIDER_ID"],
        configured["IMI_SPECIALIST_GATEWAY_MODEL_ID"],
        "token=stored_privately",
    )


if __name__ == "__main__":
    main()
