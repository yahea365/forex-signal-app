from datetime import datetime, timezone, timedelta

from app.research.evidence_provenance import verify_evidence_batch


def record(**overrides):
    value = {
        "evidence_id": "evt-001",
        "evidence_type": "ECONOMIC_EVENT",
        "provider_id": "calendar-vendor",
        "provider_version": "v2",
        "revision_id": "revision-4",
        "observed_at": "2026-12-19T10:00:00Z",
        "retrieved_at": "2026-12-19T10:00:05Z",
        "license_status": "LICENSED",
        "license_reference": "contract-ref-1",
        "event_state": "RELEASED",
        "payload": {"actual": 2.1, "forecast": 1.8, "unit": "%"},
    }
    value.update(overrides)
    return value


def test_metadata_complete_is_not_misrepresented_as_authenticated_or_eligible():
    now = datetime(2026, 12, 19, 10, 1, tzinfo=timezone.utc)
    result = verify_evidence_batch([record()], now=now,
                                   allowed_provider_ids={"calendar-vendor"})
    item = result["records"][0]
    assert item["status"] == "METADATA_COMPLETE_PENDING_SOURCE_AUTHENTICATION"
    assert item["provider_allowlist_match"] is True
    assert item["provider_authentication"] == "NOT_PERFORMED"
    assert item["license_verification"] == "NOT_PERFORMED"
    assert item["research_eligible"] is False
    assert result["policy"]["specialist_injection"] == "DISABLED"


def test_rejects_stale_and_future_evidence():
    now = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    stale = record(observed_at="2026-12-19T09:00:00Z",
                   retrieved_at="2026-12-19T09:00:05Z")
    future = record(evidence_id="evt-002", observed_at="2026-12-19T10:05:00Z",
                    retrieved_at="2026-12-19T10:05:05Z")
    result = verify_evidence_batch([stale, future], now=now, max_age_seconds=300)
    assert all(item["status"] == "REJECTED" for item in result["records"])
    assert "stale" in " ".join(result["records"][0]["reasons"])
    assert "future-dated" in " ".join(result["records"][1]["reasons"])


def test_rejects_naive_timestamps_and_unreleased_events():
    now = datetime(2026, 12, 19, 10, 1, tzinfo=timezone.utc)
    naive = record(observed_at="2026-12-19T10:00:00")
    scheduled = record(evidence_id="evt-002", event_state="SCHEDULED")
    result = verify_evidence_batch([naive, scheduled], now=now)
    assert result["records"][0]["status"] == "REJECTED"
    assert result["records"][1]["status"] == "REJECTED"


def test_unknown_license_stays_pending_review():
    now = datetime(2026, 12, 19, 10, 1, tzinfo=timezone.utc)
    result = verify_evidence_batch(
        [record(license_status="UNKNOWN", license_reference="")], now=now)
    assert result["records"][0]["status"] == "METADATA_COMPLETE_LICENSE_REVIEW_REQUIRED"
    assert result["records"][0]["research_eligible"] is False


def test_duplicate_ids_and_non_json_values_are_rejected():
    now = datetime(2026, 12, 19, 10, 1, tzinfo=timezone.utc)
    result = verify_evidence_batch([record(), record(payload={"value": float("nan")})], now=now)
    assert result["records"][0]["status"] == "METADATA_COMPLETE_PENDING_SOURCE_AUTHENTICATION"
    assert result["records"][1]["status"] == "REJECTED"
    assert "duplicate evidence_id" in " ".join(result["records"][1]["reasons"])


def test_macro_rate_records_are_supported_but_never_research_eligible_without_review():
    now=datetime(2026,12,19,10,1,tzinfo=timezone.utc)
    macro={
        "evidence_id":"fred-DFF-2026-12-19",
        "evidence_type":"MACRO_RATES",
        "provider_id":"FRED_MACRO_RATES",
        "provider_version":"v1",
        "revision_id":"2026-12-19",
        "observed_at":"2026-12-19T00:00:00Z",
        "retrieved_at":"2026-12-19T10:00:00Z",
        "license_status":"UNKNOWN",
        "license_reference":"",
        "event_state":"RELEASED",
        "currency":"USD","series_id":"DFF","metric":"effective_policy_rate",
        "value":3.5,"unit":"percent",
    }
    result=verify_evidence_batch([macro],now=now,max_age_seconds=86400)
    item=result["records"][0]
    assert item["evidence_type"]=="MACRO_RATES"
    assert item["status"]=="METADATA_COMPLETE_LICENSE_REVIEW_REQUIRED"
    assert item["research_eligible"] is False
    assert result["policy"]["specialist_injection"]=="DISABLED"
