from fastapi.testclient import TestClient

import app.main as main


class FakeCandidateEvidenceRegistry:
    def __init__(self, record):
        self.record = record

    def get(self, evidence_id):
        if evidence_id != self.record["evidence_id"]:
            return None
        return self.record


def _registered_evidence():
    return {
        "evidence_id": "candidate-evidence-001",
        "evidence_sha256": "a" * 64,
        "record": {
            "grid_id": "frozen-grid-001",
            "hypothesis_id": "hypothesis-001",
        },
    }


def test_registered_candidate_assessment_resolves_evidence_from_server_registry(monkeypatch):
    evidence = _registered_evidence()
    monkeypatch.setattr(
        main, "PARAMETER_CANDIDATE_EVIDENCE",
        FakeCandidateEvidenceRegistry(evidence),
    )

    def assess(grid_id, hypothesis_id, body, authorization):
        assert grid_id == "frozen-grid-001"
        assert hypothesis_id == "hypothesis-001"
        assert body.multiplicity_assessment_id is None
        return {
            "parameter_candidate_evidence_id": evidence["evidence_id"],
            "parameter_candidate_evidence_sha256": evidence["evidence_sha256"],
            "parameter_grid_id": grid_id,
            "parameter_grid_sha256": "b" * 64,
            "source_snapshot_id": "snapshot-001",
            "source_snapshot_sha256": "c" * 64,
        }

    monkeypatch.setattr(main, "assess_stored_parameter_candidate_evidence", assess)
    response = TestClient(main.app).post(
        "/api/research/scientific-assessments/registered-candidate-evidence",
        json={"evidence_id": evidence["evidence_id"]},
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["evidence_chain"] == {
        "candidate_evidence_id": evidence["evidence_id"],
        "candidate_evidence_sha256": evidence["evidence_sha256"],
        "parameter_grid_id": "frozen-grid-001",
        "parameter_grid_sha256": "b" * 64,
        "snapshot_id": "snapshot-001",
        "source_snapshot_sha256": "c" * 64,
        "server_resolved": True,
    }


def test_registered_candidate_assessment_rejects_assessor_identity_mismatch(monkeypatch):
    evidence = _registered_evidence()
    monkeypatch.setattr(
        main, "PARAMETER_CANDIDATE_EVIDENCE",
        FakeCandidateEvidenceRegistry(evidence),
    )
    monkeypatch.setattr(
        main, "assess_stored_parameter_candidate_evidence",
        lambda *args: {
            "parameter_candidate_evidence_id": "different-evidence",
            "parameter_candidate_evidence_sha256": "d" * 64,
        },
    )

    response = TestClient(main.app).post(
        "/api/research/scientific-assessments/registered-candidate-evidence",
        json={"evidence_id": evidence["evidence_id"]},
    )

    assert response.status_code == 409
    assert "Resolved candidate evidence changed" in response.json()["detail"]


def test_registered_candidate_assessment_rejects_unknown_evidence_id(monkeypatch):
    evidence = _registered_evidence()
    monkeypatch.setattr(
        main, "PARAMETER_CANDIDATE_EVIDENCE",
        FakeCandidateEvidenceRegistry(evidence),
    )

    response = TestClient(main.app).post(
        "/api/research/scientific-assessments/registered-candidate-evidence",
        json={"evidence_id": "caller-invented-evidence"},
    )

    assert response.status_code == 404
