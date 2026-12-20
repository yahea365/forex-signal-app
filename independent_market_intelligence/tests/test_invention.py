from app.research.invention import FAMILIES, generate_inventions
from app.research.invention_registry import InventionRegistry


def test_generator_creates_bounded_deterministic_hypotheses_for_four_families():
    first = generate_inventions()
    second = generate_inventions()
    assert first == second
    assert len(first) == 32
    assert {item["family"] for item in first} == set(FAMILIES)
    assert len({item["invention_id"] for item in first}) == 32
    assert all(
        item["execution_status"] == (
            "SANDBOX_COMPILABLE_RESEARCH_ONLY"
            if item["name"] == "bounded_momentum_baseline"
            else "SPECIFICATION_ONLY_NOT_EXECUTABLE"
        )
        for item in first
    )
    assert all(
        item.get("sandbox_binding") is None
        for item in first
        if item["name"] != "bounded_momentum_baseline"
    )


def test_family_scoped_generation_and_validation():
    items = generate_inventions("future_turning_point", limit=3)
    assert len(items) == 3
    assert all(item["family"] == "FUTURE_TURNING_POINT" for item in items)
    try:
        generate_inventions("UNKNOWN")
        assert False, "unknown family must fail closed"
    except ValueError:
        pass
    try:
        generate_inventions(limit=33)
        assert False, "unbounded generation must fail closed"
    except ValueError:
        pass


def test_invention_registry_is_idempotent_and_append_only(tmp_path):
    registry = InventionRegistry(str(tmp_path / "inventions.sqlite3"))
    specs = generate_inventions("SCALP", limit=2)
    first = registry.add_many(specs)
    second = registry.add_many(specs)
    assert [x["invention_id"] for x in first] == [x["invention_id"] for x in second]
    assert len(registry.list("SCALP")) == 2
    assert registry.list("SWING") == []
    assert first[0]["specification"]["acceptance_gates"] == [
        "mathematical_validity", "statistical_validity", "data_sufficiency",
        "temporal_oos", "net_economic_validity",
    ]


def test_invention_api_generates_and_lists_only_research_specs():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/research/inventions/generate", json={
        "family": "SWING", "limit": 2,
    })
    assert created.status_code == 200
    payload = created.json()
    assert payload["mode"] == "CONSTRAINED_HYPOTHESIS_INVENTION"
    assert payload["generated"] == 2
    assert all(item["specification"]["execution_status"] == "SPECIFICATION_ONLY_NOT_EXECUTABLE"
               for item in payload["items"])
    listed = client.get("/api/research/inventions?family=SWING&limit=10")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) >= 2
