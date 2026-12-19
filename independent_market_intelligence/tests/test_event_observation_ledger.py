from datetime import datetime, timezone

import pytest

from app.research.event_observation_ledger import EventObservationLedger


def row(**overrides):
    value = {
        "provider_id": "FINNHUB", "evidence_id": "EV-1",
        "revision_id": "REV-1", "event_name": "Employment report",
        "currency": "USD", "impact": "HIGH",
        "scheduled_at": "2026-12-19T10:00:00Z",
        "actual": 100, "forecast": 95,
    }
    value.update(overrides)
    return value


def test_observation_is_append_only_and_duplicate_fetch_is_idempotent(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    first = ledger.record_batch("FINNHUB", [row()], "2026-12-19T09:00:00Z")
    second = ledger.record_batch("FINNHUB", [row()], "2026-12-19T09:00:00Z")
    assert first["inserted"] == 1
    assert second["duplicates"] == 1
    assert ledger.audit()["observation_count"] == 1


def test_revision_history_is_preserved_and_asof_returns_latest_known_revision(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    ledger.record_batch("FINNHUB", [row()], "2026-12-19T09:00:00Z")
    ledger.record_batch("FINNHUB", [row(revision_id="REV-2", forecast=97)],
                        "2026-12-19T09:30:00Z")
    early = ledger.list_as_of("2026-12-19T09:15:00Z")
    late = ledger.list_as_of("2026-12-19T09:45:00Z")
    assert len(early) == len(late) == 1
    assert early[0]["revision_id"] == "REV-1"
    assert late[0]["revision_id"] == "REV-2"
    assert ledger.audit()["observation_count"] == 2


def test_future_observation_is_invisible_to_historical_asof(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    ledger.record_batch("FINNHUB", [row()], "2026-12-19T09:30:00Z")
    assert ledger.list_as_of("2026-12-19T09:15:00Z") == []


def test_scheduled_time_and_actual_publication_time_are_never_conflated(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    ledger.record_batch("FINNHUB", [row()], "2026-12-19T10:01:00Z")
    observed = ledger.list_as_of("2026-12-19T10:02:00Z")[0]
    assert observed["scheduled_at"] == "2026-12-19T10:00:00Z"
    assert observed["actual_published_at"] is None
    assert observed["timestamp_semantics"] == "SCHEDULED_TIME_ONLY"


def test_explicit_publication_timestamp_must_not_postdate_observation(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    with pytest.raises(ValueError, match="after observation"):
        ledger.record_batch("FINNHUB", [
            row(actual_published_at="2026-12-19T10:02:00Z")
        ], "2026-12-19T10:01:00Z")


def test_actual_publication_requires_source_attestation(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    with pytest.raises(ValueError, match="PUBLICATION_PROVENANCE_MISSING"):
        ledger.record_batch("FINNHUB", [
            row(actual_published_at="2026-12-19T10:00:00Z")
        ], "2026-12-19T10:01:00Z")
    assert ledger.audit()["observation_count"] == 0


def test_mixed_provider_batch_is_rejected_without_partial_write(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    with pytest.raises(ValueError, match="provider"):
        ledger.record_batch("FINNHUB", [row(), row(provider_id="OTHER", evidence_id="EV-2")],
                            "2026-12-19T09:00:00Z")
    assert ledger.audit()["observation_count"] == 0


def test_naive_observation_timestamp_is_rejected(tmp_path):
    ledger = EventObservationLedger(tmp_path / "events.sqlite3")
    with pytest.raises(ValueError, match="timezone-aware"):
        ledger.record_batch("FINNHUB", [row()], "2026-12-19T09:00:00")
