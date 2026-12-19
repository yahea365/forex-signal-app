from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app


def rows_for(timeframe_minutes: int, count: int = 80):
    start = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    rows = []
    price = 1.08
    for i in range(count):
        close = price * (1 + 0.0001 * i)
        open_ = price * (1 + 0.0001 * max(0, i - 1))
        rows.append({
            "timestamp": (start + timedelta(minutes=timeframe_minutes * i)).isoformat(),
            "open": open_,
            "high": max(open_, close) * 1.0002,
            "low": min(open_, close) * 0.9998,
            "close": close,
        })
    return rows


def meta(rows, timeframe, snapshot_id):
    return {
        "data_source": "isolated-test-fixture",
        "data_version": "v1",
        "timeframe": timeframe,
        "source_timestamp": rows[-1]["timestamp"],
        "snapshot_id": snapshot_id,
    }


def test_family_timeframe_endpoint_keeps_family_snapshots_separate():
    client = TestClient(app)
    scalp = rows_for(5)
    multi_day = rows_for(60)
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {
            "SCALP": {"EURUSD": scalp},
            "MULTI_DAY": {"EURUSD": multi_day},
        },
        "snapshot_metadata": {
            "SCALP": {"EURUSD": meta(scalp, "M5", "scalp-m5-snapshot")},
            "MULTI_DAY": {"EURUSD": meta(multi_day, "H1", "multi-day-h1-snapshot")},
        },
        "specialist_inputs": {
            "SCALP": {"EURUSD": {"news": {
                "source": "test-calendar",
                "source_timestamp": (datetime.fromisoformat(scalp[-1]["timestamp"]) +
                                     timedelta(minutes=5)).isoformat(),
                "events": [],
            }}},
            "MULTI_DAY": {},
        },
        "dxy_snapshots": {
            "SCALP": {
                "candles": rows_for(5, 80),
                "metadata": {
                    "symbol": "DXY",
                    "data_source": "test-dxy-source",
                    "data_version": "v1",
                    "timeframe": "M5",
                    "source_timestamp": scalp[-1]["timestamp"],
                    "snapshot_id": "dxy-scalp-m5",
                },
            },
        },
    })
    assert response.status_code == 200, response.json()
    payload = response.json()
    assert payload["mode"] == "SHADOW_RESEARCH"
    assert payload["families_analyzed"] == ["SCALP", "MULTI_DAY"]
    scalp_meta = payload["family_results"]["SCALP"]["snapshots"]["EURUSD"]
    multi_meta = payload["family_results"]["MULTI_DAY"]["snapshots"]["EURUSD"]
    assert scalp_meta["timeframe"] == "M5"
    assert multi_meta["timeframe"] == "H1"
    assert scalp_meta["snapshot_id"] != multi_meta["snapshot_id"]
    assert scalp_meta["horizon"]["horizon_bars"] == 3
    assert multi_meta["horizon"]["horizon_bars"] == 48
    scalp_news = payload["family_results"]["SCALP"]["specialist_reports"]["EURUSD"][2]
    assert scalp_news["status"] == "EVIDENCE_PENDING"
    assert "newer than the market snapshot" in scalp_news["reason"]
    dxy = payload["family_results"]["SCALP"]["dxy_context"]
    assert dxy["status"] == "AVAILABLE_UNVERIFIED_SOURCE"
    assert dxy["timestamp_alignment"] == "EXACT_CANDLE_TIMESTAMP_MATCH"
    assert dxy["policy"] == "CONTEXT_ONLY_NO_HARD_VETO"
    assert payload["family_results"]["SCALP"]["final_decisions"][0]["dxy_context"]["hard_veto"] is False
    assert payload["family_results"]["MULTI_DAY"]["dxy_context"]["status"] == "EVIDENCE_PENDING"
    assert payload["cross_family_data_policy"] == "NO_CROSS_FAMILY_CANDLE_SUBSTITUTION"
    assert payload["signal_delivery"] == "DISABLED"
    assert payload["trade_execution"] == "DISABLED"
    assert payload["promotion"] == "DISABLED"


def test_family_timeframe_endpoint_rejects_timestamp_provenance_mismatch():
    client = TestClient(app)
    scalp = rows_for(5)
    bad_meta = meta(scalp, "M5", "bad-provenance")
    bad_meta["source_timestamp"] = (datetime.fromisoformat(scalp[-1]["timestamp"]) +
                                    timedelta(minutes=5)).isoformat()
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {"SCALP": {"EURUSD": scalp}},
        "snapshot_metadata": {"SCALP": {"EURUSD": bad_meta}},
    })
    assert response.status_code == 422
    assert "must match its latest candle" in response.json()["detail"]


def test_family_timeframe_endpoint_rejects_missing_family_metadata():
    client = TestClient(app)
    scalp = rows_for(5)
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {"SCALP": {"EURUSD": scalp}},
        "snapshot_metadata": {},
    })
    assert response.status_code == 422


def test_family_timeframe_endpoint_rejects_non_aligned_dxy_timestamps():
    client = TestClient(app)
    scalp = rows_for(5)
    dxy = rows_for(5)
    dxy[-1]["timestamp"] = (datetime.fromisoformat(dxy[-1]["timestamp"]) +
                            timedelta(minutes=5)).isoformat()
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {"SCALP": {"EURUSD": scalp}},
        "snapshot_metadata": {"SCALP": {"EURUSD": meta(scalp, "M5", "pair-m5")}},
        "dxy_snapshots": {"SCALP": {
            "candles": dxy,
            "metadata": {
                "symbol": "DXY", "data_source": "test-dxy", "data_version": "v1",
                "timeframe": "M5", "source_timestamp": dxy[-1]["timestamp"],
                "snapshot_id": "misaligned-dxy",
            },
        }},
    })
    assert response.status_code == 422
    assert "DXY timestamps must exactly match pair candles" in response.json()["detail"]


def test_event_state_is_derived_and_attached_to_the_exact_family_snapshot():
    client = TestClient(app)
    scalp = rows_for(5)
    as_of = datetime.fromisoformat(scalp[-1]["timestamp"])
    calendar_retrieved = (as_of - timedelta(minutes=1)).isoformat()
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {"SCALP": {"EURUSD": scalp}},
        "snapshot_metadata": {"SCALP": {"EURUSD": meta(scalp, "M5", "event-aware-scalp")}},
        "specialist_inputs": {"SCALP": {"EURUSD": {"news": {
            "calendar_source": "FINNHUB",
            "calendar_retrieved_at": calendar_retrieved,
            "calendar_records": [{
                "evidence_id": "CAL-1", "provider_id": "FINNHUB",
                "currency": "USD", "impact": "HIGH",
                "event_name": "Employment report",
                "scheduled_at": as_of.isoformat(),
                "actual": 100, "estimate": 95,
            }],
        }}}},
    })
    assert response.status_code == 200, response.json()
    result = response.json()["family_results"]["SCALP"]
    state = result["event_state_by_symbol"]["EURUSD"]
    assert state["state"] == "RELEASE_WINDOW"
    report = result["specialist_reports"]["EURUSD"][2]
    assert report["event_state"]["state"] == "RELEASE_WINDOW"
    assert report["news_tool_policy"] == "CALENDAR_CONTEXT_ONLY"
    assert report["normal_market_tool_policy"] == "CONTEXT_ONLY"
    assert report["weighted_surprise_proxy"] == 0.0


def test_news_specialist_receives_only_confirmed_post_release_events():
    client = TestClient(app)
    scalp = rows_for(5)
    as_of = datetime.fromisoformat(scalp[-1]["timestamp"])
    retrieved = (as_of - timedelta(minutes=1)).isoformat()
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {"SCALP": {"EURUSD": scalp}},
        "snapshot_metadata": {"SCALP": {"EURUSD": meta(scalp, "M5", "post-release-scalp")}},
        "specialist_inputs": {"SCALP": {"EURUSD": {"news": {
            "calendar_source": "FINNHUB",
            "calendar_retrieved_at": retrieved,
            "calendar_records": [{
                "evidence_id": "CAL-POST", "provider_id": "FINNHUB",
                "currency": "USD", "impact": "HIGH",
                "event_name": "Employment report",
                "scheduled_at": (as_of - timedelta(minutes=5)).isoformat(),
                "actual_published_at": (as_of - timedelta(minutes=3)).isoformat(),
                "publication_time_provenance": {
                    "provider_id": "FINNHUB", "evidence_id": "CAL-POST",
                    "source_url": "https://example.com/releases/employment",
                    "source_field": "published_at", "captured_at": retrieved,
                },
                "actual": 100, "estimate": 95,
            }],
        }}}},
    })
    assert response.status_code == 200, response.json()
    result = response.json()["family_results"]["SCALP"]
    state = result["event_state_by_symbol"]["EURUSD"]
    report = result["specialist_reports"]["EURUSD"][2]
    assert state["state"] == "POST_RELEASE"
    assert report["news_tool_policy"] == "RELEASE_RESEARCH_ONLY"
    assert report["directional_view"] == "SELL"
    assert report["weighted_surprise_proxy"] == -2.0


def test_normal_market_state_does_not_inject_old_news_into_news_specialist():
    client = TestClient(app)
    scalp = rows_for(5)
    as_of = datetime.fromisoformat(scalp[-1]["timestamp"])
    retrieved = (as_of - timedelta(minutes=1)).isoformat()
    response = client.post("/api/research/central-brain/family-timeframes", json={
        "family_snapshots": {"SCALP": {"EURUSD": scalp}},
        "snapshot_metadata": {"SCALP": {"EURUSD": meta(scalp, "M5", "normal-market-scalp")}},
        "specialist_inputs": {"SCALP": {"EURUSD": {"news": {
            "calendar_source": "FINNHUB",
            "calendar_retrieved_at": retrieved,
            "calendar_records": [{
                "evidence_id": "CAL-OLD", "provider_id": "FINNHUB",
                "currency": "USD", "impact": "HIGH",
                "event_name": "Old employment report",
                "scheduled_at": (as_of - timedelta(hours=2)).isoformat(),
                "actual_published_at": (as_of - timedelta(hours=2)).isoformat(),
                "publication_time_provenance": {
                    "provider_id": "FINNHUB", "evidence_id": "CAL-OLD",
                    "source_url": "https://example.com/releases/old-employment",
                    "source_field": "published_at", "captured_at": retrieved,
                },
                "actual": 100, "estimate": 95,
            }],
        }}}},
    })
    assert response.status_code == 200, response.json()
    result = response.json()["family_results"]["SCALP"]
    state = result["event_state_by_symbol"]["EURUSD"]
    report = result["specialist_reports"]["EURUSD"][2]
    assert state["state"] == "NORMAL"
    assert report["news_tool_policy"] == "BLOCKED"
    assert report["normal_market_tool_policy"] == "ALLOWED"
    assert report["directional_view"] == "UNKNOWN"
