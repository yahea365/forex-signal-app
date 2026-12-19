from fastapi.testclient import TestClient
from app.main import app

def test_dashboard_and_health():
    client=TestClient(app)
    assert client.get("/health").json()["trading"]=="DISABLED"
    assert "Independent Market Intelligence" in client.get("/").text

def test_wait_signal_api():
    client=TestClient(app)
    r=client.post("/api/signals",json={"family":"SCALP","symbol":"EURUSD",
        "direction":"WAIT","data_status":"NO_DATA"})
    assert r.status_code==200
    assert r.json()["status"]=="WAIT"


def test_performance_memory_api_groups_without_promoting():
    client=TestClient(app)
    response=client.post("/api/research/performance-memory",json={
        "min_sample":30,
        "observations":[
            {"family":"SCALP","symbol":"EURUSD","session":"LONDON",
             "accepted":True,"outcome":"WIN","net_return_bps":8.0},
            {"family":"SWING","symbol":"EURUSD","session":"LONDON",
             "accepted":True,"outcome":"LOSS","net_return_bps":-6.0},
        ],
    })
    assert response.status_code==200
    body=response.json()
    assert body["storage"]["inserted"] == 2
    assert body["batch_summary"]["group_count"] == 2
    assert all(group["promotion"]=="DISABLED" for group in body["batch_summary"]["groups"])
    assert all(group["threshold_change"]==0.0 for group in body["batch_summary"]["groups"])


def test_performance_memory_api_rejects_invalid_records():
    client=TestClient(app)
    response=client.post("/api/research/performance-memory",json={
        "observations":[{"family":"SCALP","symbol":"AUDUSD","session":"LONDON",
                         "accepted":True,"outcome":"WIN","net_return_bps":5.0}],
    })
    assert response.status_code==422


def test_performance_memory_get_reads_persistent_ledger():
    client=TestClient(app)
    response=client.get("/api/research/performance-memory?min_sample=30")
    assert response.status_code==200
    assert response.json()["mode"]=="SHADOW_DESCRIPTIVE_PERFORMANCE_MEMORY"

def test_adaptive_memory_api_reads_only_closed_directional_forecasts():
    client=TestClient(app)
    response=client.get("/api/research/adaptive-memory?min_sample=30")
    assert response.status_code==200
    body=response.json()
    assert body["mode"]=="ADAPTIVE_DIRECTIONAL_MEMORY_SHADOW_ONLY"
    assert body["policy"].startswith("No cross-context borrowing")
    assert body["promotion"]=="DISABLED"



def test_independent_specialist_forecast_intake_preserves_attribution_and_abstention():
    client=TestClient(app)
    base={
        "issued_at":"2026-12-19T10:00:00+00:00","symbol":"EURUSD",
        "family":"SWING","session":"LONDON","anchor_price":1.1,
        "horizon_bars":3,"timeframe":"M5","data_source":"fixture",
        "data_version":"v1","market_regime_at_issue":"TRENDING",
        "market_behavior_at_issue":"DIRECTIONAL_IMPULSE",
        "input_provenance":{"source":"unit-test","snapshot_id":"snap-001"},
    }
    response=client.post("/api/research/specialist-forecasts",json={"records":[
        {**base,"forecast_id":"spec-price-001","specialist_id":"PRICE_STRUCTURE","directional_view":"BUY"},
        {**base,"forecast_id":"spec-news-001","specialist_id":"NEWS_AND_EVENTS","directional_view":"UNKNOWN"},
    ]})
    assert response.status_code==200
    payload=response.json()
    assert payload["inserted"]==2
    assert payload["attribution_policy"].startswith("ONE_RECORD_ONE_ORIGINATING_SPECIALIST")
    forecasts=client.get("/api/research/forecast-ledger").json()["forecasts"]
    by_id={row["forecast_id"]:row for row in forecasts}
    assert by_id["spec-price-001"]["expected_path_direction"]=="UP"
    assert by_id["spec-price-001"]["specialist_id"]=="PRICE_STRUCTURE"
    assert by_id["spec-news-001"]["expected_path_direction"] is None
    assert by_id["spec-news-001"]["specialist_abstained"] is True


def test_independent_specialist_forecast_intake_rejects_unregistered_and_fabricated_views():
    client=TestClient(app)
    base={"forecast_id":"bad-spec-001","issued_at":"2026-12-19T10:00:00+00:00",
          "symbol":"EURUSD","family":"SWING","session":"LONDON","anchor_price":1.1,
          "horizon_bars":3,"data_source":"fixture","data_version":"v1"}
    bad=client.post("/api/research/specialist-forecasts",json={"records":[
        {**base,"specialist_id":"CENTRAL_BRAIN","directional_view":"BUY"}]})
    assert bad.status_code==422
    invalid=client.post("/api/research/specialist-forecasts",json={"records":[
        {**base,"forecast_id":"bad-spec-002","specialist_id":"PRICE_STRUCTURE",
         "directional_view":"MAYBE"}]})
    assert invalid.status_code==422


def test_specialist_forecast_batch_validation_prevents_partial_writes():
    client=TestClient(app)
    base={"issued_at":"2026-12-19T10:00:00+00:00","symbol":"EURUSD",
          "family":"SWING","session":"LONDON","anchor_price":1.1,
          "horizon_bars":3,"data_source":"fixture","data_version":"v1"}
    response=client.post("/api/research/specialist-forecasts",json={"records":[
        {**base,"forecast_id":"atomic-valid-001","specialist_id":"PRICE_STRUCTURE","directional_view":"BUY"},
        {**base,"forecast_id":"atomic-invalid-002","specialist_id":"UNKNOWN_SPECIALIST","directional_view":"SELL"},
    ]})
    assert response.status_code==422
    ids={row["forecast_id"] for row in client.get("/api/research/forecast-ledger").json()["forecasts"]}
    assert "atomic-valid-001" not in ids
    assert "atomic-invalid-002" not in ids


def test_session_tool_audit_endpoint_is_read_only():
    client=TestClient(app)
    response=client.get("/api/research/session-tool-audit?min_sample=30")
    assert response.status_code==200, response.json()
    body=response.json()
    assert body["mode"]=="SESSION_CONDITIONED_TOOL_SELF_AUDIT"
    assert body["switch_authorized"] is False
    assert body["promotion"]=="DISABLED"


def test_final_decision_audit_isolated_from_specialist_outcomes():
    client=TestClient(app)
    response=client.get("/api/research/final-decision-audit?min_sample=30")
    assert response.status_code==200, response.json()
    body=response.json()
    assert body["scope"]=="IMI_FINAL_EVIDENCE_ARBITER_ONLY"
    assert body["promotion"]=="DISABLED"
    assert body["automatic_policy_update"]=="DISABLED"


def test_tool_invention_api_returns_research_only_session_aware_candidates():
    client=TestClient(app)
    response=client.post("/api/research/tool-invention",json={
        "family":"SCALP","session":"LONDON","market_regime":"TRENDING",
        "available_features":["MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS"],
    })
    assert response.status_code==200, response.json()
    body=response.json()
    assert body["count"]>=1
    assert body["mode"]=="BOUNDED_DECLARATIVE_TOOL_INVENTION"
    assert body["operational_promotion"]=="DISABLED"
    assert all(item["operational_eligibility"]=="NOT_ELIGIBLE" for item in body["hypotheses"])


def test_tool_invention_api_rejects_unknown_feature():
    client=TestClient(app)
    response=client.post("/api/research/tool-invention",json={
        "family":"SCALP","session":"LONDON","available_features":["UNKNOWN_FEATURE"],
    })
    assert response.status_code==422


def test_tool_invention_evaluation_api_never_creates_operational_signal():
    client=TestClient(app)
    spec=client.post("/api/research/tool-invention",json={
        "family":"SCALP","session":"LONDON",
        "available_features":["MOMENTUM_Z","SESSION_VOLATILITY_PERCENTILE","SPREAD_BPS"],
    }).json()["hypotheses"][0]
    response=client.post("/api/research/tool-invention/evaluate",json={
        "spec":spec,"features":{"MOMENTUM_Z":1.1,
        "SESSION_VOLATILITY_PERCENTILE":0.5,"SPREAD_BPS":1.0},
    })
    assert response.status_code==200, response.json()
    assert response.json()["direction"]=="BUY"
    assert response.json()["operational_signal"] is False
    assert response.json()["execution"]=="DISABLED"


def test_tool_qualification_index_api_returns_one_score_and_gates():
    client=TestClient(app)
    response=client.post("/api/research/tool-qualification-index",json={
        "oos_sample_size":180,"candidate_oos_trade_count":150,"incumbent_oos_trade_count":150,"baseline_brier":0.24,"candidate_brier":0.19,
        "baseline_net_expectancy_bps":1.0,"candidate_net_expectancy_bps":4.0,
        "calibration_error":0.06,"max_drawdown_pct":8.0,
        "fold_net_improvements_bps":[1.2,2.1,0.8],
        "all_trading_costs_included":True,"leakage_and_overlap_checked":True,
        "preregistration_id":"PR-1","data_snapshot_id":"SNAP-1",
    })
    assert response.status_code==200,response.json()
    body=response.json()
    assert 0<=body["score_0_to_100"]<=100
    assert body["all_gates_passed"] is True
    assert body["policy"]["automatic_tool_switch"]=="DISABLED"


def test_tool_qualification_index_api_blocks_missing_economic_evidence():
    client=TestClient(app)
    response=client.post("/api/research/tool-qualification-index",json={
        "oos_sample_size":180,"candidate_oos_trade_count":150,"incumbent_oos_trade_count":150,"baseline_brier":0.24,"candidate_brier":0.19,
        "baseline_net_expectancy_bps":1.0,"candidate_net_expectancy_bps":4.0,
        "calibration_error":0.06,"max_drawdown_pct":8.0,
        "fold_net_improvements_bps":[1.2,2.1,0.8],
        "all_trading_costs_included":False,"leakage_and_overlap_checked":True,
        "preregistration_id":"PR-1","data_snapshot_id":"SNAP-1",
    })
    assert response.status_code==200
    assert response.json()["status"]=="BLOCKED_MISSING_EVIDENCE"


def test_economic_calendar_observation_api_is_point_in_time_and_read_only():
    from app.main import EVENT_OBSERVATIONS
    EVENT_OBSERVATIONS.record_batch("TEST_PROVIDER", [{
        "provider_id": "TEST_PROVIDER", "evidence_id": "API-EVENT-001",
        "revision_id": "API-REV-001", "event_name": "Test event",
        "currency": "USD", "impact": "HIGH",
        "scheduled_at": "2026-12-19T10:00:00Z",
    }], "2026-12-19T09:00:00Z")
    client = TestClient(app)
    before = client.get(
        "/api/data/economic-calendar/observations",
        params={"as_of": "2026-12-19T08:59:00Z", "provider_id": "TEST_PROVIDER"},
    )
    after = client.get(
        "/api/data/economic-calendar/observations",
        params={"as_of": "2026-12-19T09:01:00Z", "provider_id": "TEST_PROVIDER"},
    )
    assert before.status_code == 200
    assert before.json()["observations"] == []
    assert after.status_code == 200
    assert len(after.json()["observations"]) == 1
    assert after.json()["observations"][0]["actual_published_at"] is None
    assert after.json()["specialist_injection"] == "DISABLED"
    assert after.json()["operational_promotion"] == "DISABLED"


def test_economic_calendar_observation_api_rejects_naive_asof():
    client = TestClient(app)
    response = client.get(
        "/api/data/economic-calendar/observations",
        params={"as_of": "2026-12-19T09:00:00"},
    )
    assert response.status_code == 422



def test_attested_calendar_endpoint_joins_official_feed_evidence_without_promotion(monkeypatch):
    from app import main

    calendar = [{
        "provider_id": "FINNHUB", "source": "FINNHUB", "evidence_id": "cal-cpi-1",
        "event_name": "Consumer Price Index", "currency": "USD", "impact": "HIGH",
        "scheduled_at": "2026-12-19T10:00:00+00:00",
        "retrieved_at": "2026-12-19T10:05:00+00:00",
    }]
    provider = "OFFICIAL_RELEASE_FEED:BLS_CPI"
    release = {
        "provider_id": provider, "evidence_id": "release-cpi-1",
        "event_family": "CPI", "currency": "USD",
        "actual_published_at": "2026-12-19T10:00:30+00:00",
        "retrieved_at": "2026-12-19T10:06:00+00:00",
        "publication_time_provenance": {
            "provider_id": provider, "evidence_id": "release-cpi-1",
            "source_url": "https://www.bls.gov/feed/cpi.rss",
            "source_field": "pubdate", "captured_at": "2026-12-19T10:06:00+00:00",
        },
    }

    class Calendar:
        PROVIDER_ID = "FINNHUB"
        def economic_calendar(self, start, end):
            return calendar

    class Releases:
        def fetch_releases(self, start, end):
            return [release]

    class Ledger:
        def record_batch(self, provider_id, records, observed_at):
            assert provider_id == "FINNHUB"
            assert records[0]["actual_published_at"] == "2026-12-19T10:00:30+00:00"
            return {"inserted": 1}

    monkeypatch.setattr(main, "FINNHUB", Calendar())
    monkeypatch.setattr(main, "OFFICIAL_RELEASES", Releases())
    monkeypatch.setattr(main, "EVENT_OBSERVATIONS", Ledger())
    response = TestClient(app).get(
        "/api/data/economic-calendar/attested",
        params={"start": "2026-12-19T09:00:00Z", "end": "2026-12-19T11:00:00Z"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["matched_event_count"] == 1
    assert body["records"][0]["publication_source_id"] == provider
    assert body["specialist_injection"] == "DISABLED"
    assert body["operational_promotion"] == "DISABLED"

def test_event_reaction_api_uses_only_ledgered_attested_events_and_stays_research_only(monkeypatch):
    from app import main
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 12, 19, 9, 55, tzinfo=timezone.utc)
    closes = [1.1000] * 2 + [1.1010, 1.1020, 1.1015]
    candles = [
        {"timestamp": (start + timedelta(minutes=5 * i)).isoformat(), "close": close}
        for i, close in enumerate(closes)
    ]
    event = {
        "provider_id": "OFFICIAL_RELEASE_FEED:BLS_CPI",
        "publication_source_id": "OFFICIAL_RELEASE_FEED:BLS_CPI",
        "evidence_id": "api-reaction-event-1",
        "publication_evidence_id": "api-reaction-event-1",
        "event_name": "Consumer Price Index",
        "event_family": "CPI",
        "currency": "USD",
        "actual_published_at": "2026-12-19T10:02:00+00:00",
        "retrieved_at": "2026-12-19T11:00:00+00:00",
        "publication_time_provenance": {
            "provider_id": "OFFICIAL_RELEASE_FEED:BLS_CPI",
            "evidence_id": "api-reaction-event-1",
            "source_url": "https://www.bls.gov/feed/cpi.rss",
            "source_field": "pubdate",
            "captured_at": "2026-12-19T11:00:00+00:00",
        },
    }

    class Snapshots:
        def get(self, snapshot_id):
            assert snapshot_id == "reaction-api-snapshot"
            return {
                "snapshot_id": snapshot_id, "symbol": "EURUSD", "timeframe": "M5",
                "source": "TEST_FIXTURE", "checksum_sha256": "fixture-checksum",
                "candles": candles,
            }

    class Ledger:
        def list_as_of(self, as_of, provider_id):
            assert provider_id == "OFFICIAL_RELEASE_FEED:BLS_CPI"
            return [event]

    class Feeds:
        PROVIDER_PREFIX = "OFFICIAL_RELEASE_FEED"
        feeds = {"BLS_CPI": {}}

    monkeypatch.setattr(main, "SNAPSHOTS", Snapshots())
    monkeypatch.setattr(main, "EVENT_OBSERVATIONS", Ledger())
    monkeypatch.setattr(main, "OFFICIAL_RELEASES", Feeds())

    response = TestClient(app).post("/api/research/event-reaction-study", json={
        "snapshot_id": "reaction-api-snapshot",
        "as_of": "2026-12-19T12:00:00Z",
        "horizons_bars": [1, 2],
        "cost_components_bps": {
            "spread": 0.8, "commission": 0.4, "slippage": 0.8, "swap": 0.5,
        },
        "cost_source": "documented test broker schedule",
    })
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["event_count_measured"] == 1
    assert body["events"][0]["baseline_close"] == 1.1
    assert body["operational_promotion"] == "DISABLED"
    assert body["specialist_injection"] == "DISABLED"


def test_event_reaction_api_rejects_non_official_provider_ids(monkeypatch):
    from app import main

    class Snapshots:
        def get(self, snapshot_id):
            return {
                "snapshot_id": snapshot_id, "symbol": "EURUSD", "timeframe": "M5",
                "source": "TEST", "candles": [],
            }

    monkeypatch.setattr(main, "SNAPSHOTS", Snapshots())
    response = TestClient(app).post("/api/research/event-reaction-study", json={
        "snapshot_id": "snapshot", "as_of": "2026-12-19T12:00:00Z",
        "provider_ids": ["FINNHUB"],
        "horizons_bars": [1],
        "cost_components_bps": {"spread": 1, "commission": 0, "slippage": 1, "swap": 0},
        "cost_source": "test",
    })
    assert response.status_code == 422
