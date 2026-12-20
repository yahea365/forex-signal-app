import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException


def test_authorize_fails_closed_in_production_without_token(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setattr(main, "API_TOKEN", "")
    with pytest.raises(HTTPException) as exc:
        main.authorize(None)
    assert exc.value.status_code == 401


def test_insecure_local_bypass_requires_explicit_development_mode(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    assert main.authorize(None) is None


def test_readiness_defaults_to_production_when_environment_is_unspecified():
    from app.core.readiness import operational_readiness
    result = operational_readiness({})
    assert result["environment"] == "production"
    assert result["status"] == "NOT_READY_FOR_LIVE_OPERATION"
    assert result["trading"] == "DISABLED"


def test_main_defaults_to_production_when_environment_variable_is_absent():
    environment = os.environ.copy()
    environment.pop("IMI_ENV", None)
    environment.pop("IMI_API_TOKEN", None)
    project_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", "import app.main; print(app.main.ENV)"],
        cwd=project_root,
        env=environment,
        text=True,
        capture_output=True,
        check=True,
    )
    assert result.stdout.strip().endswith("production")
