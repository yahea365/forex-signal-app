from __future__ import annotations

import sqlite3
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.research.independent_ai_family import (
    IndependentAIFamilyRegistry, validate_candidate,
)


def valid_candidate():
    payload = {
        "contract_version": "imi-independent-ai-candidate-v2",
        "scope_id": "AI-SCOPE-SCALP-001", "symbol": "EURUSD",
        "direction": "BUY", "horizon": "SCALP",
        "as_of": "2026-12-21T10:00:00+00:00",
        "expires_at": "2026-12-21T11:00:00+00:00",
        "snapshot_id": "snap-1", "snapshot_sha256": "a" * 64,
        "data_lineage": [{"source": "shared_verified_snapshot", "snapshot_id": "snap-1"}],
        "model": {"provider_id": "approved-ai-vendor", "model_id": "model-x",
                  "model_version": "v1", "prompt_sha256": "b" * 64},
        "thesis": "A testable short-horizon hypothesis.",
        "evidence": [{"ref": "snapshot:snap-1", "finding": "test"}],
        "counter_evidence": [{"finding": "spread expansion risk"}],
        "entry_hypothesis": {"condition": "test-only"},
        "invalidation": {"condition": "test-only"},
        "target_hypotheses": [{"target": "test-only"}],
        "costs": {"spread": 0.1, "commission": 0.0, "slippage": 0.1, "swap": 0.0, "currency": "USD", "status": "CONFIGURED"},
        "uncertainty": {"status": "UNCALIBRATED", "estimate": None, "calibration_receipt": None},
        "dependency_disclosure": {"shared_snapshot_status": "SHARED_WITH_EXISTING_FAMILIES",
                                  "independence_claim": "Independent model reasoning; shared input snapshot."},
        "dependency_graph": {
            "contract_version": "imi-independent-ai-dependency-graph-v1",
            "root_node_id": "model",
            "nodes": [
                {"node_id": "model", "node_type": "MODEL", "identity": "approved-ai-vendor/model-x/v1",
                 "content_sha256": hashlib.sha256(json.dumps(
                     {"provider_id": "approved-ai-vendor", "model_id": "model-x",
                      "model_version": "v1", "prompt_sha256": "b" * 64},
                     sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
                 ).encode()).hexdigest(), "dependency_domain": "MODEL_PROVIDER"},
                {"node_id": "prompt", "node_type": "PROMPT", "identity": "b" * 64,
                 "content_sha256": "b" * 64, "dependency_domain": "PROMPT"},
                {"node_id": "pipeline", "node_type": "FEATURE_PIPELINE", "identity": "feature-pipeline-v1",
                 "content_sha256": "d" * 64, "dependency_domain": "FEATURE_ENGINE"},
                {"node_id": "snapshot", "node_type": "DATA_SNAPSHOT", "identity": "snap-1",
                 "content_sha256": "a" * 64, "dependency_domain": "MARKET_DATA"},
                {"node_id": "provider", "node_type": "DATA_PROVIDER", "identity": "shared_verified_snapshot",
                 "content_sha256": "c" * 64, "dependency_domain": "MARKET_DATA"},
            ],
            "edges": [
                {"from_node": "model", "to_node": "prompt", "relation": "USES_PROMPT"},
                {"from_node": "model", "to_node": "pipeline", "relation": "USES_FEATURE_PIPELINE"},
                {"from_node": "pipeline", "to_node": "snapshot", "relation": "USES_SNAPSHOT"},
                {"from_node": "snapshot", "to_node": "provider", "relation": "SOURCED_FROM"},
            ],
        },
    }
    graph = payload["dependency_graph"]
    graph_payload = {key: value for key, value in graph.items() if key != "graph_sha256"}
    graph["graph_sha256"] = hashlib.sha256(json.dumps(
        graph_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()).hexdigest()
    return payload


def test_candidate_contract_and_uncalibrated_confidence_are_fail_closed():
    approved = {"approved-ai-vendor"}
    candidate = validate_candidate(valid_candidate(), approved)
    assert candidate["scope_id"] == "AI-SCOPE-SCALP-001"
    assert candidate["dependency_assessment"]["independence_assessment"] == "LINEAGE_DECLARED_NOT_INDEPENDENTLY_AUDITED"
    assert candidate["dependency_assessment"]["shared_snapshot_status"] == "SHARED_WITH_EXISTING_FAMILIES"
    bad_graph = valid_candidate()
    bad_graph["dependency_graph"]["edges"].append(
        {"from_node": "provider", "to_node": "model", "relation": "SOURCED_FROM"}
    )
    graph_payload = {key: value for key, value in bad_graph["dependency_graph"].items() if key != "graph_sha256"}
    bad_graph["dependency_graph"]["graph_sha256"] = hashlib.sha256(json.dumps(
        graph_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()).hexdigest()
    with pytest.raises(ValueError, match="acyclic"):
        validate_candidate(bad_graph, approved)
    unverified_calibration = valid_candidate()
    unverified_calibration["uncertainty"] = {
        "status": "CALIBRATED", "estimate": 0.8, "calibration_receipt": "fake-receipt"
    }
    with pytest.raises(ValueError, match="independently certified"):
        validate_candidate(unverified_calibration, approved)
    bad = valid_candidate()
    bad["uncertainty"] = {"status": "UNCALIBRATED", "estimate": 0.9, "calibration_receipt": None}
    with pytest.raises(ValueError, match="cannot claim"):
        validate_candidate(bad, approved)


def test_candidate_contract_keeps_unknown_costs_null_not_zero():
    payload = valid_candidate()
    payload["costs"] = {
        "spread": None, "commission": None, "slippage": None,
        "swap": None, "currency": "BPS", "status": "NOT_CONFIGURED",
    }
    candidate = validate_candidate(payload, {"approved-ai-vendor"})
    assert candidate["costs"]["status"] == "NOT_CONFIGURED"
    assert all(candidate["costs"][key] is None for key in ("spread", "commission", "slippage", "swap"))


def test_candidate_contract_rejects_incomplete_cost_status_mismatch():
    payload = valid_candidate()
    payload["costs"] = {
        "spread": 0.2, "commission": None, "slippage": None,
        "swap": None, "currency": "BPS", "status": "CONFIGURED",
    }
    with pytest.raises(ValueError, match="all four numeric values"):
        validate_candidate(payload, {"approved-ai-vendor"})


def test_candidate_rejects_unapproved_provider_and_horizon_mismatch():
    with pytest.raises(PermissionError):
        validate_candidate(valid_candidate(), set())
    bad = valid_candidate()
    bad["horizon"] = "SWING"
    with pytest.raises(ValueError, match="does not match"):
        validate_candidate(bad, {"approved-ai-vendor"})


def test_candidate_and_chief_review_ledgers_are_append_only_and_auditable(tmp_path):
    registry = IndependentAIFamilyRegistry(str(tmp_path / "ai.sqlite3"))
    first = registry.append_candidate(valid_candidate())
    replay = registry.append_candidate(valid_candidate())
    assert first["candidate_id"] == replay["candidate_id"]
    assert first["family"] == "INDEPENDENT_AI"
    assert first["signal_emission"] == "DISABLED"
    review = registry.append_review(first["candidate_id"], "ACCEPT_SHADOW",
                                    "CHIEF-DECISION-ENGINEER-001", "Accepted for shadow observation only.")
    assert review["scientific_gate_status"] == "NOT_GRANTED_BY_THIS_REVIEW"
    assert review["live_promotion"] == "FORBIDDEN"
    assert registry.list_reviews(first["candidate_id"])[0]["verdict"] == "ACCEPT_SHADOW"
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM ai_candidates")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM ai_chief_reviews")


def test_independent_ai_api_manifest_auth_and_chief_identity(monkeypatch, tmp_path):
    import app.research.independent_ai_family as api

    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.setattr(api, "REGISTRY", IndependentAIFamilyRegistry(str(tmp_path / "api.sqlite3")))
    class VerifiedSnapshot:
        @staticmethod
        def get(snapshot_id):
            return {"snapshot_id": "snap-1", "checksum_sha256": "a" * 64, "symbol": "EURUSD", "source": "shared_verified_snapshot"}
    monkeypatch.setattr(api, "SNAPSHOTS", VerifiedSnapshot())
    client = TestClient(app)
    manifest = client.get("/api/research/independent-ai/manifest")
    assert manifest.status_code == 200
    assert {item["scope_id"] for item in manifest.json()["scopes"]} == {
        "AI-SCOPE-SCALP-001", "AI-SCOPE-SWING-001",
        "AI-SCOPE-MULTI-DAY-001", "AI-SCOPE-TURNING-POINT-001",
    }
    monkeypatch.setenv("IMI_APPROVED_SPECIALIST_PROVIDERS", "approved-ai-vendor")
    submitted = client.post("/api/research/independent-ai/candidates",
                            json={"candidate": valid_candidate()})
    assert submitted.status_code == 200, submitted.text
    candidate_id = submitted.json()["candidate_id"]
    inbox = client.get("/api/research/independent-ai/chief/inbox")
    assert inbox.status_code == 200
    assert inbox.json()["recipient"] == "CHIEF-DECISION-ENGINEER-001"
    assert inbox.json()["items"][0]["candidate"]["candidate_id"] == candidate_id
    assert inbox.json()["items"][0]["inbox_status"] == "PENDING_CHIEF_REVIEW"
    denied = client.post(f"/api/research/independent-ai/candidates/{candidate_id}/chief-review",
                         json={"verdict": "ACCEPT_SHADOW", "reviewer_id": "random",
                               "rationale": "Not the designated chief identity."})
    assert denied.status_code == 403
    accepted = client.post(f"/api/research/independent-ai/candidates/{candidate_id}/chief-review",
                           json={"verdict": "ACCEPT_SHADOW",
                                 "reviewer_id": "CHIEF-DECISION-ENGINEER-001",
                                 "rationale": "Accepted for shadow observation only."})
    assert accepted.status_code == 200
    assert accepted.json()["signal_emission"] == "DISABLED"
    assert accepted.json()["scientific_gate_status"] == "NOT_GRANTED_BY_THIS_REVIEW"


def test_independent_ai_api_fails_closed_without_provider(monkeypatch):
    monkeypatch.setenv("IMI_ENV", "development")
    monkeypatch.delenv("IMI_API_TOKEN", raising=False)
    monkeypatch.delenv("IMI_APPROVED_SPECIALIST_PROVIDERS", raising=False)
    response = TestClient(app).post("/api/research/independent-ai/candidates",
                                    json={"candidate": valid_candidate()})
    assert response.status_code == 503



def test_chief_inbox_requires_separate_production_credential(monkeypatch, tmp_path):
    import app.main as main_api
    import app.research.independent_ai_family as api

    # This security test must not start the production background scheduler.
    monkeypatch.setattr(main_api, "start_daily_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr(main_api, "stop_scheduler", lambda: None)
    monkeypatch.setenv("IMI_ENV", "production")
    monkeypatch.setenv("IMI_API_TOKEN", "a" * 32)
    monkeypatch.delenv("IMI_CHIEF_REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(api, "REGISTRY", IndependentAIFamilyRegistry(str(tmp_path / "chief-auth.sqlite3")))
    client = TestClient(app)
    headers = {"Authorization": "Bearer " + "a" * 32}
    unconfigured = client.get("/api/research/independent-ai/chief/inbox", headers=headers)
    assert unconfigured.status_code == 503
    monkeypatch.setenv("IMI_CHIEF_REVIEW_TOKEN", "b" * 32)
    missing_header = client.get("/api/research/independent-ai/chief/inbox", headers=headers)
    assert missing_header.status_code == 401
    monkeypatch.setenv("IMI_CHIEF_REVIEW_TOKEN", "a" * 32)
    headers["X-IMI-Chief-Token"] = "a" * 32
    same_secret = client.get("/api/research/independent-ai/chief/inbox", headers=headers)
    assert same_secret.status_code == 503
    monkeypatch.setenv("IMI_CHIEF_REVIEW_TOKEN", "b" * 32)
    headers["X-IMI-Chief-Token"] = "b" * 32
    accepted = client.get("/api/research/independent-ai/chief/inbox", headers=headers)
    assert accepted.status_code == 200
    assert accepted.json()["recipient"] == "CHIEF-DECISION-ENGINEER-001"
