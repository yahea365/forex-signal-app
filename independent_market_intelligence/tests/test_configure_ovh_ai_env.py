from pathlib import Path

from scripts.configure_ovh_ai_env import configure_runtime_env


def test_configure_external_ai_env_preserves_existing_values_and_private_mode(tmp_path):
    path = tmp_path / "runtime.env"
    path.write_text(
        "IMI_ENV=production\n"
        "IMI_API_TOKEN=" + ("a" * 64) + "\n"
        "IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS=60\n"
        "CUSTOM_SETTING=keep-me\n",
        encoding="utf-8",
    )

    configured = configure_runtime_env(path)
    text = path.read_text(encoding="utf-8")

    assert configured["IMI_SPECIALIST_GATEWAY_TIMEOUT_SECONDS"] == "60"
    assert "IMI_ENV=production" in text
    assert "CUSTOM_SETTING=keep-me" in text
    assert "IMI_SPECIALIST_GATEWAY_MODEL_ID=gpt-oss-20b" in text
    assert "IMI_API_TOKEN=" + ("a" * 64) in text
    assert path.stat().st_mode & 0o777 == 0o600


def test_configure_external_ai_env_fills_missing_defaults(tmp_path):
    path = tmp_path / "runtime.env"
    path.write_text("IMI_ENV=production\n", encoding="utf-8")

    configured = configure_runtime_env(path)

    assert configured["IMI_SPECIALIST_GATEWAY_URL"].startswith("https://")
    assert configured["IMI_SPECIALIST_GATEWAY_TOKEN"] == "anonymous"
    assert configured["IMI_APPROVED_SPECIALIST_PROVIDERS"] == "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS"
