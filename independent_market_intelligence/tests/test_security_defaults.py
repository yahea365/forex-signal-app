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


def test_all_api_routes_require_authorization_except_health_and_dashboard():
    import ast
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "app" / "main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    route_count = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        route_paths = []
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if isinstance(decorator.func.value, ast.Name) and decorator.func.value.id == "app":
                if decorator.args and isinstance(decorator.args[0], ast.Constant):
                    route_paths.append(decorator.args[0].value)
        if not route_paths:
            continue
        route_count += len(route_paths)
        if any(path not in {"/health", "/", "/legacy"} for path in route_paths):
            has_authorize = any(
                isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
                and item.func.id == "authorize"
                for item in ast.walk(node)
            )
            assert has_authorize, f"protected route missing authorize(): {node.name}"
    assert route_count >= 50


def test_authorize_rejects_weak_production_api_token_even_when_supplied(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setattr(main, "API_TOKEN", "too-short")
    with pytest.raises(HTTPException) as exc:
        main.authorize("Bearer too-short")
    assert exc.value.status_code == 401
    assert exc.value.detail == "Unauthorized"
