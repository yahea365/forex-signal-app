from datetime import datetime, timezone, timedelta

import pytest

from app.research.context_evidence import canonical_sha256, validate_context_evidence


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def news_payload():
    return [{
        "id": "evt-001",
        "title": "CPI release",
        "impact": "HIGH",
        "currencies": ["USD"],
        "event_at": (NOW + timedelta(hours=2)).isoformat(),
        "released": False,
    }]


def macro_payload():
    return [{
        "id": "macro-001",
        "metric": "CPI",
        "currency": "USD",
        "released_at": (NOW - timedelta(hours=1)).isoformat(),
        "actual": 3.1,
        "consensus": 3.0,
        "previous": 2.9,
    }]


def envelope(kind, payload):
    return {
        "kind": kind,
        "provider_id": "verified-news-vendor",
        "source_license_ref": "licence:contract-2026",
        "dataset_id": "dataset-001",
        "observed_at": (NOW - timedelta(minutes=5)).isoformat(),
        "payload": payload,
        "payload_sha256": canonical_sha256(payload),
    }


def test_valid_news_context_returns_digest_and_never_promotes():
    result = validate_context_evidence(envelope("NEWS", news_payload()),
                                       {"verified-news-vendor"}, now=NOW)
    assert result["validated"] is True
    assert result["kind"] == "NEWS"
    assert result["item_count"] == 1
    assert len(result["evidence_sha256"]) == 64
    assert result["interpretation"] == "PROVIDER_DATA_ONLY_NOT_A_FORECAST_OR_SIGNAL"
    assert result["promotion"] == "FORBIDDEN"


def test_valid_macro_context_returns_digest():
    result = validate_context_evidence(envelope("MACRO", macro_payload()),
                                       {"verified-news-vendor"}, now=NOW)
    assert result["validated"] is True
    assert result["kind"] == "MACRO"


@pytest.mark.parametrize("mutate", [
    lambda e: e.update(payload_sha256="0" * 64),
    lambda e: e.update(provider_id="unapproved"),
    lambda e: e.update(source_license_ref=""),
    lambda e: e.update(observed_at="2026-12-20T12:00:00"),
    lambda e: e.update(observed_at=(NOW - timedelta(days=10)).isoformat()),
])
def test_bad_provenance_hash_or_staleness_fails_closed(mutate):
    item = envelope("NEWS", news_payload())
    mutate(item)
    with pytest.raises(ValueError):
        validate_context_evidence(item, {"verified-news-vendor"}, now=NOW)


def test_invalid_news_currency_impact_and_duplicate_ids_rejected():
    item = envelope("NEWS", news_payload())
    item["payload"][0]["impact"] = "EXTREME"
    item["payload_sha256"] = canonical_sha256(item["payload"])
    with pytest.raises(ValueError, match="impact"):
        validate_context_evidence(item, {"verified-news-vendor"}, now=NOW)

    payload = news_payload() * 2
    item = envelope("NEWS", payload)
    with pytest.raises(ValueError, match="unique"):
        validate_context_evidence(item, {"verified-news-vendor"}, now=NOW)


@pytest.mark.parametrize("released", [0, 1, "false", None])
def test_news_released_requires_an_actual_boolean(released):
    item = envelope("NEWS", news_payload())
    item["payload"][0]["released"] = released
    item["payload_sha256"] = canonical_sha256(item["payload"])
    with pytest.raises(ValueError, match="released boolean"):
        validate_context_evidence(item, {"verified-news-vendor"}, now=NOW)


def test_macro_nonfinite_actual_rejected():
    payload = macro_payload()
    payload[0]["actual"] = float("nan")
    item = {
        "kind": "MACRO",
        "provider_id": "verified-news-vendor",
        "source_license_ref": "licence:contract-2026",
        "dataset_id": "dataset-001",
        "observed_at": (NOW - timedelta(minutes=5)).isoformat(),
        "payload": payload,
        "payload_sha256": "0" * 64,
    }
    with pytest.raises(ValueError, match="finite"):
        validate_context_evidence(item, {"verified-news-vendor"}, now=NOW)
