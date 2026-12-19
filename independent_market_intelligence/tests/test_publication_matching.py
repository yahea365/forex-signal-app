from app.research.publication_matching import attach_official_release_evidence
from app.research.publication_evidence import publication_attestation_error


def calendar_event(name="CPI", scheduled="2026-12-19T10:00:00Z"):
    return {
        "provider_id": "FINNHUB", "source": "FINNHUB", "evidence_id": "cal-1",
        "event_name": name, "currency": "USD", "impact": "HIGH",
        "scheduled_at": scheduled, "retrieved_at": "2026-12-19T10:05:00Z",
    }


def official_release(evidence_id="official-1", published="2026-12-19T10:00:30Z", family="CPI"):
    provider = "OFFICIAL_RELEASE_FEED:BLS_CPI"
    return {
        "provider_id": provider, "evidence_id": evidence_id,
        "event_family": family, "currency": "USD",
        "actual_published_at": published,
        "retrieved_at": "2026-12-19T10:06:00Z",
        "publication_time_provenance": {
            "provider_id": provider, "evidence_id": evidence_id,
            "source_url": "https://www.bls.gov/feed/cpi.rss",
            "source_field": "pubdate",
            "captured_at": "2026-12-19T10:06:00Z",
        },
    }


def test_unique_matching_official_release_is_attached_with_independent_provenance():
    result = attach_official_release_evidence([calendar_event("Consumer Price Index")],
                                               [official_release()])
    row = result[0]
    assert row["actual_published_at"] == "2026-12-19T10:00:30+00:00"
    assert row["publication_source_id"] == "OFFICIAL_RELEASE_FEED:BLS_CPI"
    assert row["publication_evidence_id"] == "official-1"
    assert row["retrieved_at"] == "2026-12-19T10:06:00+00:00"
    assert publication_attestation_error(row) is None


def test_ambiguous_official_release_candidates_are_not_attached():
    releases = [official_release("one"), official_release("two")]
    result = attach_official_release_evidence([calendar_event()], releases)
    assert result[0].get("actual_published_at") is None


def test_wrong_family_currency_or_distant_release_is_not_attached():
    releases = [
        official_release(family="PPI"),
        {**official_release("eur"), "currency": "EUR"},
        official_release("distant", "2026-12-20T10:00:00Z"),
    ]
    result = attach_official_release_evidence([calendar_event()], releases)
    assert result[0].get("actual_published_at") is None


def test_unknown_event_name_is_not_fuzzy_matched():
    result = attach_official_release_evidence([calendar_event("Price data update")],
                                               [official_release()])
    assert result[0].get("actual_published_at") is None


def test_ecb_calendar_event_matches_eur_official_feed():
    event = {
        "provider_id": "FINNHUB", "evidence_id": "ecb-cal-1",
        "event_name": "ECB Interest Rate Decision", "currency": "EUR",
        "scheduled_at": "2026-12-19T10:00:00Z",
        "retrieved_at": "2026-12-19T10:05:00Z",
    }
    release = {
        "provider_id": "OFFICIAL_RELEASE_FEED:ECB_PRESS",
        "evidence_id": "ecb-release-1", "event_family": "ECB_MONETARY",
        "currency": "EUR", "actual_published_at": "2026-12-19T10:00:10Z",
        "retrieved_at": "2026-12-19T10:06:00Z",
        "publication_time_provenance": {
            "provider_id": "OFFICIAL_RELEASE_FEED:ECB_PRESS",
            "evidence_id": "ecb-release-1",
            "source_url": "https://www.ecb.europa.eu/rss/press.html",
            "source_field": "pubdate", "captured_at": "2026-12-19T10:06:00Z",
        },
    }
    matched = attach_official_release_evidence([event], [release])[0]
    assert matched["publication_source_id"] == "OFFICIAL_RELEASE_FEED:ECB_PRESS"
    assert matched["actual_published_at"] == "2026-12-19T10:00:10+00:00"
    assert publication_attestation_error(matched) is None


def test_uk_retail_sales_calendar_matches_only_uk_retail_sales_release():
    calendar=[{"event_name":"Retail Sales", "currency":"GBP", "scheduled_at":"2026-12-18T07:00:00+00:00", "retrieved_at":"2026-12-18T08:00:00+00:00"}]
    releases=[{"event_family":"RETAIL_SALES", "currency":"GBP", "actual_published_at":"2026-12-18T07:00:00+00:00", "provider_id":"OFFICIAL_RELEASE_FEED:ONS_RELEASES", "evidence_id":"ons-retail-1", "retrieved_at":"2026-12-18T08:01:00+00:00", "publication_time_provenance":{"provider_id":"OFFICIAL_RELEASE_FEED:ONS_RELEASES"}}]
    result=attach_official_release_evidence(calendar,releases)
    assert result[0]["actual_published_at"]=="2026-12-18T07:00:00+00:00"
    assert result[0]["publication_source_id"]=="OFFICIAL_RELEASE_FEED:ONS_RELEASES"


def test_uk_ons_event_titles_match_only_their_corresponding_gbp_release_families():
    cases = [
        ("Consumer price inflation, UK: November 2026", "CPI"),
        ("Labour market overview, UK: November 2026", "EMPLOYMENT"),
        ("Producer price inflation, UK: November 2026", "PPI"),
        ("Retail sales, Great Britain: November 2026", "RETAIL_SALES"),
        ("GDP quarterly national accounts, UK", "BEA_RELEASE"),
    ]
    for index, (title, family) in enumerate(cases):
        calendar = {
            "provider_id": "FINNHUB", "evidence_id": f"gb-calendar-{index}",
            "event_name": title, "currency": "GBP",
            "scheduled_at": "2026-12-19T10:00:00Z",
            "retrieved_at": "2026-12-19T10:01:00Z",
        }
        provider = "OFFICIAL_RELEASE_FEED:ONS_RELEASES"
        release = {
            "provider_id": provider, "evidence_id": f"ons-release-{index}",
            "event_family": family, "currency": "GBP",
            "actual_published_at": "2026-12-19T10:00:30Z",
            "retrieved_at": "2026-12-19T10:02:00Z",
            "publication_time_provenance": {
                "provider_id": provider, "evidence_id": f"ons-release-{index}",
                "source_url": "https://www.ons.gov.uk/releasecalendar?rss",
                "source_field": "pubdate", "captured_at": "2026-12-19T10:02:00Z",
            },
        }
        result = attach_official_release_evidence([calendar], [release])[0]
        assert result["publication_source_id"] == provider
        assert result["publication_evidence_id"] == f"ons-release-{index}"
        assert result["actual_published_at"] == "2026-12-19T10:00:30+00:00"


def test_uk_release_does_not_match_wrong_family_or_currency():
    calendar = {
        "provider_id": "FINNHUB", "evidence_id": "gb-calendar-wrong",
        "event_name": "Consumer price inflation, UK", "currency": "GBP",
        "scheduled_at": "2026-12-19T10:00:00Z",
    }
    wrong = {
        "provider_id": "OFFICIAL_RELEASE_FEED:ONS_RELEASES",
        "evidence_id": "ons-wrong", "event_family": "PPI",
        "currency": "GBP", "actual_published_at": "2026-12-19T10:00:30Z",
        "publication_time_provenance": {"source_field": "pubdate"},
    }
    result = attach_official_release_evidence([calendar], [wrong])[0]
    assert result.get("actual_published_at") is None


def test_ons_cpi_and_labour_market_titles_map_to_calendar_families():
    calendar=[
        {"event_name":"Consumer price inflation, UK", "currency":"GBP", "scheduled_at":"2026-12-16T07:00:00+00:00"},
        {"event_name":"Labour market overview, UK", "currency":"GBP", "scheduled_at":"2026-12-15T07:00:00+00:00"},
    ]
    releases=[
        {"event_family":"CPI", "currency":"GBP", "actual_published_at":"2026-12-16T07:00:00+00:00", "provider_id":"OFFICIAL_RELEASE_FEED:ONS_RELEASES", "evidence_id":"ons-cpi-1", "retrieved_at":"2026-12-16T08:00:00+00:00", "publication_time_provenance":{"provider_id":"OFFICIAL_RELEASE_FEED:ONS_RELEASES"}},
        {"event_family":"EMPLOYMENT", "currency":"GBP", "actual_published_at":"2026-12-15T07:00:00+00:00", "provider_id":"OFFICIAL_RELEASE_FEED:ONS_RELEASES", "evidence_id":"ons-labour-1", "retrieved_at":"2026-12-15T08:00:00+00:00", "publication_time_provenance":{"provider_id":"OFFICIAL_RELEASE_FEED:ONS_RELEASES"}},
    ]
    result=attach_official_release_evidence(calendar,releases)
    assert [row.get("publication_evidence_id") for row in result]==["ons-cpi-1","ons-labour-1"]
