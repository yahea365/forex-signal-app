from fastapi.testclient import TestClient


def test_event_calendar_and_pre_release_analogs_endpoints_are_research_only():
    from app.main import app
    client = TestClient(app)
    calendar = client.post("/api/research/news/calendar/validate", json={
        "events": [{
            "event_id": "cpi-api", "event_type": "CPI",
            "scheduled_at": "2026-01-05T13:30:00Z",
            "published_at": "2026-01-01T10:00:00Z",
            "currency": "USD", "impact": "HIGH", "title": "CPI",
        }],
        "as_of": "2026-01-05T13:00:00Z",
        "feed_complete": True, "provider_id": "test-provider",
        "dataset_id": "test-dataset", "licence_reference": "test-licence",
    })
    assert calendar.status_code == 200
    assert calendar.json()["status"] == "VALID_POINT_IN_TIME_EVENT_CALENDAR"

    analog = client.post("/api/research/news/pre-release-analogs", json={
        "current_event": {
            "event_type": "CPI", "currency": "USD",
            "published_at": "2026-01-05T10:00:00Z",
            "scheduled_at": "2026-01-05T13:30:00Z",
            "feature_vector": {"prior_surprise": 0.2},
        },
        "historical_events": [],
        "as_of": "2026-01-05T13:00:00Z",
    })
    assert analog.status_code == 200
    assert analog.json()["estimated_probability"] is None
    assert analog.json()["signal_emission"] == "DISABLED"
