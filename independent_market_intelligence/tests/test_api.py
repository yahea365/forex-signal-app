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
    assert body["promotion"]=="DISABLED" if "promotion" in body else True

