import json
import sqlite3

import pytest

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
    with pytest.raises(ValueError):
        generate_inventions("UNKNOWN")
    with pytest.raises(ValueError):
        generate_inventions(limit=33)


def test_invention_registry_is_idempotent_and_append_only(tmp_path):
    db_path = tmp_path / "inventions.sqlite3"
    registry = InventionRegistry(str(db_path))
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

    with sqlite3.connect(db_path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE inventions SET family='SWING' WHERE invention_id=?",
                       (specs[0]["invention_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM inventions WHERE invention_id=?",
                       (specs[0]["invention_id"],))


def test_invention_registry_rejects_modified_specification_under_existing_identity(tmp_path):
    registry = InventionRegistry(str(tmp_path / "inventions.sqlite3"))
    forged = dict(generate_inventions("SCALP", limit=1)[0])
    forged["falsifiable_hypothesis"] = "caller altered this without changing the identity"
    with pytest.raises(ValueError, match="does not match"):
        registry.add_many([forged])
    assert registry.list() == []


def test_invention_registry_detects_out_of_band_content_tampering(tmp_path):
    db_path = tmp_path / "inventions.sqlite3"
    registry = InventionRegistry(str(db_path))
    spec = generate_inventions("SWING", limit=1)[0]
    registry.add_many([spec])

    tampered = dict(spec)
    tampered["falsifiable_hypothesis"] = "tampered after insertion"
    with sqlite3.connect(db_path) as db:
        db.execute("DROP TRIGGER inventions_no_update")
        db.execute("UPDATE inventions SET specification_json=? WHERE invention_id=?",
                   (json.dumps(tampered), spec["invention_id"]))

    with pytest.raises(RuntimeError, match="integrity check failed"):
        registry.list("SWING")


def test_invention_api_generates_and_lists_only_research_specs(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main
    from app.main import app
    monkeypatch.setattr(main, "inventor_status", lambda: {"inventor_enabled": True, "reason": "TEST_NON_HOLIDAY", "local_date": "2026-12-23", "timezone": "Europe/Berlin"})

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


def test_invention_registry_resolves_by_content_addressed_identity(tmp_path):
    registry = InventionRegistry(str(tmp_path / "lookup.sqlite3"))
    spec = generate_inventions("SWING", limit=1)[0]
    stored = registry.add_many([spec])[0]
    loaded = registry.get(spec["invention_id"])
    assert loaded["invention_id"] == stored["invention_id"]
    assert loaded["specification"] == spec
    assert registry.get("f" * 64) is None
    with pytest.raises(ValueError, match="SHA-256"):
        registry.get("not-an-id")

def test_default_invention_limit_is_fairly_distributed_across_all_families():
    items = generate_inventions(limit=32)
    counts = {family: sum(item["family"] == family for item in items) for family in FAMILIES}
    assert counts == {family: 8 for family in FAMILIES}
