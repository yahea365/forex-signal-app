from collections import Counter

from fastapi.routing import APIRoute

import app.main as main


def test_application_routes_have_no_duplicate_method_path_pairs():
    registrations = Counter(
        (method, route.path)
        for route in main.app.routes
        if isinstance(route, APIRoute)
        for method in (route.methods or set())
    )
    duplicates = {
        f"{method} {path}": count
        for (method, path), count in registrations.items()
        if count > 1
    }
    assert not duplicates, f"duplicate FastAPI route registrations: {duplicates}"


def test_core_research_routes_are_registered_exactly_once():
    expected = {
        ("GET", "/api/operations/readiness"),
        ("POST", "/api/research/specialists/panel/{snapshot_id}"),
        ("POST", "/api/research/final-chain/evaluate"),
        ("GET", "/api/research/audit/history"),
    }
    registrations = Counter(
        (method, route.path)
        for route in main.app.routes
        if isinstance(route, APIRoute)
        for method in (route.methods or set())
    )
    for route in expected:
        assert registrations[route] == 1, f"expected exactly one registration for {route}"
