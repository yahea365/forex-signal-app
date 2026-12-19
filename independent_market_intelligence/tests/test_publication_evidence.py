import pytest

from app.research.publication_evidence import (
    has_source_attested_publication,
    publication_attestation_error,
)


def valid_row():
    return {
        "provider_id": "CALENDAR_A",
        "evidence_id": "EVENT-1",
        "actual_published_at": "2026-12-19T10:00:00Z",
        "retrieved_at": "2026-12-19T10:05:00Z",
        "publication_time_provenance": {
            "provider_id": "CALENDAR_A",
            "evidence_id": "EVENT-1",
            "source_url": "https://provider.example/events/1",
            "source_field": "published_at",
            "captured_at": "2026-12-19T10:03:00Z",
        },
    }


def test_valid_source_attestation_passes_provenance_and_chronology_checks():
    assert publication_attestation_error(valid_row()) is None
    assert has_source_attested_publication(valid_row())


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"publication_time_provenance": None}, "PUBLICATION_PROVENANCE_MISSING"),
        ({"publication_time_provenance": {"provider_id": "OTHER"}}, "PUBLICATION_PROVENANCE_PROVIDER_MISMATCH"),
        ({"publication_time_provenance": {
            "provider_id": "CALENDAR_A", "evidence_id": "OTHER",
            "source_url": "https://provider.example/1", "source_field": "published_at",
            "captured_at": "2026-12-19T10:03:00Z",
        }}, "PUBLICATION_PROVENANCE_EVENT_MISMATCH"),
    ],
)
def test_missing_or_mismatched_attestation_fails_closed(change, expected):
    row = valid_row()
    row.update(change)
    assert publication_attestation_error(row) == expected
    assert not has_source_attested_publication(row)


def test_insecure_source_url_is_rejected():
    row = valid_row()
    row["publication_time_provenance"]["source_url"] = "http://provider.example/event/1"
    assert publication_attestation_error(row) == "PUBLICATION_PROVENANCE_SOURCE_URL_INVALID"


def test_provenance_capture_cannot_postdate_observation():
    row = valid_row()
    row["publication_time_provenance"]["captured_at"] = "2026-12-19T10:06:00Z"
    assert publication_attestation_error(row) == "PUBLICATION_PROVENANCE_CAPTURE_AFTER_OBSERVATION"


def test_publication_cannot_postdate_source_capture():
    row = valid_row()
    row["actual_published_at"] = "2026-12-19T10:04:00Z"
    assert publication_attestation_error(row) == "PUBLICATION_TIMESTAMP_AFTER_PROVENANCE_CAPTURE"
