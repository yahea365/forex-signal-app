import sqlite3

import pytest

from app.research.tool_specialization import (
    ToolSpecializationRegistry,
    normalize_context,
    normalize_profile,
    profile_matches,
    select_specialized_tools,
)


CONTEXT = {
    "symbol": "EURUSD", "pair_families": ["G10_MAJOR", "USD_QUOTE"],
    "family": "SCALP", "horizon": "SCALP", "session": "LONDON",
    "regime": "TRENDING", "event_context": "NO_EVENT", "event_type": "UNKNOWN",
}


def profile(**overrides):
    value = {
        "tool_id": "TOOL-MOMENTUM-001", "symbol": "EURUSD",
        "pair_families": ["G10_MAJOR"], "family": "SCALP", "horizon": "SCALP",
        "session": "LONDON", "regime": "TRENDING",
        "event_context": "NO_EVENT", "event_type": "UNKNOWN",
        "profile_label": "EURUSD London scalp momentum",
    }
    value.update(overrides)
    return value


def evidence(p, context=None, **overrides):
    value = {
        "profile_id": p["profile_id"], "tool_id": p["tool_id"],
        "context": context or CONTEXT,
        "effective_oos_n": 80, "independent_date_clusters": 24,
        "net_expectancy_lcb_bps": 0.35,
        "all_costs_included": True, "temporal_holdout_passed": True,
        "multiple_testing_adjusted": True, "independent_review_passed": True,
        "provenance_verified": True,
        "evidence_refs": [{"reference": "oos-report-001", "sha256": "a" * 64}],
    }
    value.update(overrides)
    return value


def test_profile_identity_is_stable_and_tool_can_have_multiple_profiles():
    a = normalize_profile(profile())
    b = normalize_profile(profile())
    c = normalize_profile(profile(session="NEW_YORK", profile_label="New York profile"))
    assert a["profile_id"] == b["profile_id"]
    assert a["profile_id"] != c["profile_id"]
    assert a["tool_id"] == c["tool_id"]


def test_profile_matches_all_required_specialization_dimensions():
    p = normalize_profile(profile())
    assert profile_matches(p, CONTEXT)
    assert not profile_matches(p, {**CONTEXT, "symbol": "GBPUSD"})
    assert not profile_matches(p, {**CONTEXT, "session": "ASIA"})
    assert not profile_matches(p, {**CONTEXT, "event_context": "PRE_RELEASE"})


def test_pair_family_profile_can_cover_explicitly_named_family_members():
    p = normalize_profile(profile(symbol="ANY", pair_families=["G10_MAJOR"]))
    assert profile_matches(p, CONTEXT)
    assert not profile_matches(p, {**CONTEXT, "pair_families": ["EM_FX"]})


def test_broad_profile_does_not_borrow_evidence_between_exact_contexts():
    p = normalize_profile(profile(
        symbol="ANY", pair_families=["ANY"], session="ANY",
        regime="ANY", event_context="ANY", event_type="ANY",
    ))
    london = evidence(p)
    asia_context = {**CONTEXT, "session": "ASIA"}
    asia = evidence(p, context=asia_context)
    result = select_specialized_tools(CONTEXT, [p], [london, asia])
    assert result["eligible_tool_ids"] == [p["tool_id"]]
    assert len(result["selected_tools"]) == 1
    assert result["selected_tools"][0]["profile_id"] == p["profile_id"]


def test_registry_persists_profiles_and_append_only_evidence(tmp_path):
    registry = ToolSpecializationRegistry(str(tmp_path / "specialists.sqlite3"))
    registered = registry.register_profile(profile())
    assert registered["created"] is True
    assert registry.register_profile(profile())["created"] is False
    p = registry.list_profiles()[0]
    saved = registry.append_evidence(evidence(p))
    assert saved["promotion"] == "FORBIDDEN"
    replay = registry.append_evidence(evidence(p))
    assert replay["idempotent_replay"] is True
    assert replay["evidence_id"] == saved["evidence_id"]
    assert len(registry.list_evidence()) == 1
    assert registry.list_evidence()[0]["evidence_sha256"] == saved["evidence_sha256"]
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE tool_profiles SET tool_id='TOOL-OTHER-001'")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM tool_specialization_evidence")


def test_evidence_requires_registered_profile_exact_scope_and_digest(tmp_path):
    registry = ToolSpecializationRegistry(str(tmp_path / "evidence.sqlite3"))
    p = registry.register_profile(profile())
    wrong_profile = evidence(p, profile_id="TSP-" + "0" * 20)
    with pytest.raises(ValueError):
        registry.append_evidence(wrong_profile)
    bad_digest = evidence(p, evidence_refs=[{"reference": "report", "sha256": "bad"}])
    with pytest.raises(ValueError):
        registry.append_evidence(bad_digest)
    bad_scope = evidence(p, context={**CONTEXT, "session": "ASIA"})
    with pytest.raises(ValueError):
        registry.append_evidence(bad_scope)


def test_selector_keeps_baseline_and_rejects_failed_evidence():
    p = normalize_profile(profile())
    bad = evidence(p, all_costs_included=False)
    result = select_specialized_tools(CONTEXT, [p], [bad])
    assert result["selected_tools"] == []
    assert result["baseline_retained"] is True
    assert "all_transaction_costs_not_verified" in result["rejected_evidence"][0]["reasons"]


def test_selector_requires_sample_clusters_positive_net_expectancy_and_review():
    p = normalize_profile(profile())
    records = [
        evidence(p, effective_oos_n=5),
        evidence(p, independent_date_clusters=2),
        evidence(p, net_expectancy_lcb_bps=-0.1),
        evidence(p, independent_review_passed=False),
    ]
    result = select_specialized_tools(CONTEXT, [p], records)
    assert result["selected_tools"] == []
    assert len(result["rejected_evidence"]) == 4


def test_selector_rejects_boolean_counts_and_operational_promotion(tmp_path):
    registry = ToolSpecializationRegistry(str(tmp_path / "invalid.sqlite3"))
    p = registry.register_profile(profile())
    with pytest.raises(ValueError):
        registry.append_evidence(evidence(p, effective_oos_n=True))
    with pytest.raises(ValueError):
        registry.append_evidence(evidence(p, operationally_approved=True))


def test_invalid_context_and_scope_are_rejected():
    with pytest.raises(ValueError):
        normalize_context({**CONTEXT, "session": "ASIAN"})
    with pytest.raises(ValueError):
        normalize_profile(profile(pair_families=["ANY", "G10_MAJOR"]))


def test_duplicate_profile_evidence_is_not_double_counted():
    p = normalize_profile(profile())
    result = select_specialized_tools(CONTEXT, [p], [evidence(p), evidence(p)])
    assert len(result["selected_tools"]) == 0
    assert "duplicate_evidence_source_references" in result["rejected_evidence"][0]["reasons"]


def test_authenticated_specialization_api_registers_and_selects_without_execution(monkeypatch, tmp_path):
    import app.main as main
    import app.research.specialization_api as api
    from fastapi.testclient import TestClient
    from app.research.tool_specialization import ToolSpecializationRegistry

    monkeypatch.setattr(
        api, "REGISTRY",
        ToolSpecializationRegistry(str(tmp_path / "api-specialization.sqlite3")),
    )
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    client = TestClient(main.app)
    created = client.post("/api/research/tools/specializations/profiles",
                          json={"profile": profile()})
    assert created.status_code == 200
    registered = created.json()
    record = evidence(registered)
    saved = client.post("/api/research/tools/specializations/evidence",
                        json={"evidence": record})
    assert saved.status_code == 200
    selected = client.post("/api/research/tools/specializations/select",
                           json={"context": CONTEXT})
    assert selected.status_code == 200
    result = selected.json()
    assert result["eligible_tool_ids"] == [registered["tool_id"]]
    assert result["baseline_retained"] is True
    assert result["operational_promotion"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"


def test_specialization_api_rejects_unauthenticated_production_requests(monkeypatch):
    import app.main as main
    from fastapi.testclient import TestClient

    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.setenv("IMI_API_TOKEN", "test-token")
    client = TestClient(main.app)
    denied = client.get("/api/research/tools/specializations/profiles")
    assert denied.status_code == 401
    allowed = client.get("/api/research/tools/specializations/profiles",
                         headers={"Authorization": "Bearer test-token"})
    assert allowed.status_code == 200



def test_distinct_oos_reports_for_one_profile_are_not_combined_or_double_counted():
    p = normalize_profile(profile())
    first = evidence(p)
    second = evidence(
        p,
        net_expectancy_lcb_bps=0.25,
        evidence_refs=[{"reference": "oos-report-002", "sha256": "c" * 64}],
    )
    result = select_specialized_tools(CONTEXT, [p], [first, second])
    assert len(result["selected_tools"]) == 1
    assert result["selected_tools"][0]["profile_id"] == p["profile_id"]
    assert result["selected_tools"][0]["effective_oos_n"] == 80
    assert result["selected_tools"][0]["net_expectancy_lcb_bps"] == 0.35


def test_reused_evidence_references_cannot_be_relabelled_with_better_metrics(tmp_path):
    registry = ToolSpecializationRegistry(str(tmp_path / "source-binding.sqlite3"))
    p = registry.register_profile(profile())
    registry.append_evidence(evidence(p))
    altered = evidence(p, net_expectancy_lcb_bps=9.9)
    with pytest.raises(ValueError):
        registry.append_evidence(altered)


def test_selector_rejects_same_source_refs_even_if_metrics_are_changed():
    p = normalize_profile(profile())
    first = evidence(p)
    altered = evidence(p, net_expectancy_lcb_bps=9.9)
    result = select_specialized_tools(CONTEXT, [p], [first, altered])
    assert result["selected_tools"] == []
    assert all(
        "duplicate_evidence_source_references" in item["reasons"]
        for item in result["rejected_evidence"]
    )


def test_chief_decision_api_uses_pair_family_specialization_as_non_veto_diagnostics(monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone
    import uuid
    import app.main as main
    from fastapi.testclient import TestClient

    registry = ToolSpecializationRegistry(str(tmp_path / "decision-specialization.sqlite3"))
    monkeypatch.setattr(main, "TOOL_SPECIALIZATION_REGISTRY", registry)
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")

    snapshot_id = "specialization-" + uuid.uuid4().hex
    start = datetime(2026, 1, 1, 2, 0, tzinfo=timezone.utc)
    candles = []
    price = 1.1
    for index in range(120):
        close = price * 1.0001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": price, "high": close * 1.0001,
            "low": price * 0.9999, "close": close,
        })
        price = close
    snapshot = {
        "snapshot_id": snapshot_id, "symbol": "EURUSD", "timeframe": "M5",
        "source": "test-provider", "source_timestamp": "2026-01-01T12:00:00Z",
        "source_license_ref": "test-license", "provider_dataset_id": "test-dataset",
        "candles": candles,
    }

    client = TestClient(main.app)
    stored = client.post("/api/research/snapshots", json=snapshot)
    assert stored.status_code == 200
    first_response = client.post(f"/api/research/decision/{snapshot_id}", json={})
    assert first_response.status_code == 200
    market_context = first_response.json()["market_context"]

    from app.research.currency_pair_taxonomy import classify_currency_pair
    pair_families = classify_currency_pair("EURUSD")
    context = {
        "symbol": "EURUSD", "pair_families": pair_families,
        "family": "SCALP", "horizon": "SCALP",
        "session": market_context["session_utc_approximation"],
        "regime": market_context["regime_diagnostic"],
        "event_context": market_context["event_context"],
        "event_type": market_context["event_type"],
    }
    profile_record = {
        "tool_id": "TOOL-EURUSD-SESSION-001", "symbol": "EURUSD",
        "pair_families": ["G10_MAJOR"], "family": "SCALP", "horizon": "SCALP",
        "session": context["session"], "regime": context["regime"],
        "event_context": context["event_context"], "event_type": context["event_type"],
    }
    registered = registry.register_profile(profile_record)
    registry.append_evidence(evidence(registered, context=context))

    response = client.post(f"/api/research/decision/{snapshot_id}", json={})
    assert response.status_code == 200
    decision = response.json()
    lane = decision["family_lanes"]["SCALP"]
    assert lane["specialized_tool_selection"]["eligible_tool_ids"] == [
        "TOOL-EURUSD-SESSION-001"
    ]
    assert "G10_MAJOR" in lane["specialized_tool_selection"]["context"]["pair_families"]
    assert lane["specialized_tool_selection"]["selection_use"] == "RESEARCH_ROUTING_ONLY"
    assert lane["final_direction"] == "WAIT"
    assert decision["production_execution"] == "DISABLED"
