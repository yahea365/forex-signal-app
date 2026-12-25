from __future__ import annotations

import pytest
from fastapi import HTTPException

from app import main
from app.research.specialist_contract import canonical_sha256


class FakeInventions:
    def __init__(self, value):
        self.value = value

    def get(self, invention_id):
        return self.value if self.value and self.value["invention_id"] == invention_id else None


class FakeAssessments:
    def __init__(self, rows):
        self.rows = rows
        self.requested = []

    def list(self, invention_id, limit=100):
        self.requested.append((invention_id, limit))
        return self.rows[:limit]


def test_invention_adviser_context_uses_registered_spec_and_latest_evaluation(monkeypatch):
    invention_id = "a" * 64
    spec = {
        "invention_id": invention_id,
        "family": "SCALP",
        "name": "Session-aware failed-breakout filter",
        "grammar_version": "imi-invention-dsl-v1",
        "expression_dsl": "WHEN wick_fraction > 0.6 THEN REVIEW",
        "falsifiable_hypothesis": "The filter reduces false breakout candidates in London session.",
        "parameter_space": {"wick_fraction": [0.55, 0.60, 0.65]},
        "required_controls": ["spread", "session_id", "news_event_id"],
        "acceptance_gates": ["walk_forward", "cost_adjusted_expectancy"],
        "sandbox_binding": {"mode": "research_only"},
        "execution_status": "DISABLED",
        "untrusted_extra": "must not be copied",
    }
    registry_record = {
        "invention_id": invention_id,
        "family": "SCALP",
        "specification": spec,
    }
    rows = [{
        "assessment_id": "b" * 64,
        "assessed_at": "2026-12-24T20:00:00+00:00",
        "evidence_sha256": "c" * 64,
        "evidence_integrity_status": "VERIFIED",
        "assessment": {
            "status": "NOT_APPROVED",
            "score": 0.61,
            "passed_gates": ["syntax"],
            "failed_gates": ["walk_forward"],
            "blocking_reasons": ["Insufficient out-of-sample sample"],
            "recommendation": "REVISE_AND_RETEST",
        },
    }]
    fake_assessments = FakeAssessments(rows)
    monkeypatch.setattr(main, "INVENTIONS", FakeInventions(registry_record))
    monkeypatch.setattr(main, "INVENTION_ASSESSMENTS", fake_assessments)

    context = main._build_verified_invention_review_context(invention_id, "SCALP")

    assert context["context_type"] == "SERVER_VERIFIED_INVENTION_REVIEW"
    assert context["invention_id"] == invention_id
    assert context["family"] == "SCALP"
    assert context["specification"]["falsifiable_hypothesis"] == spec["falsifiable_hypothesis"]
    assert "untrusted_extra" not in context["specification"]
    assert context["evaluation_status"] == "EVALUATED"
    assert context["recent_independent_evaluations"][0]["assessment_summary"]["failed_gates"] == ["walk_forward"]
    assert context["recent_independent_evaluations"][0]["evidence_integrity_status"] == "VERIFIED"
    assert context["context_sha256"] == canonical_sha256({k: v for k, v in context.items() if k != "context_sha256"})
    assert fake_assessments.requested == [(invention_id, 5)]


def test_invention_adviser_rejects_cross_family_context(monkeypatch):
    invention_id = "d" * 64
    record = {
        "invention_id": invention_id,
        "family": "SWING",
        "specification": {
            "invention_id": invention_id,
            "family": "SWING",
            "name": "Swing filter",
            "grammar_version": "imi-invention-dsl-v1",
            "expression_dsl": "WHEN x > 1 THEN REVIEW",
        },
    }
    monkeypatch.setattr(main, "INVENTIONS", FakeInventions(record))
    with pytest.raises(HTTPException) as exc:
        main._build_verified_invention_review_context(invention_id, "SCALP")
    assert exc.value.status_code == 422


def test_invention_adviser_requires_registered_content_addressed_invention(monkeypatch):
    monkeypatch.setattr(main, "INVENTIONS", FakeInventions(None))
    with pytest.raises(HTTPException) as exc:
        main._build_verified_invention_review_context("e" * 64, "SCALP")
    assert exc.value.status_code == 404

    with pytest.raises(HTTPException) as invalid:
        main._build_verified_invention_review_context("not-a-digest", "SCALP")
    assert invalid.value.status_code == 422
