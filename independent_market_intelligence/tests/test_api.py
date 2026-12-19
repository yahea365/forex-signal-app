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
