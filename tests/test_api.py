import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path

TEMP_DB = tempfile.NamedTemporaryFile(delete=False)
TEMP_DB.close()
os.environ["FX_DATABASE_PATH"] = TEMP_DB.name
os.environ["FX_ADMIN_USERNAME"] = "test-admin"
os.environ["FX_ADMIN_PASSWORD"] = "test-password"
os.environ["FX_TOKEN_SECRET"] = "test-secret-with-sufficient-length"
os.environ["FX_ALLOWED_ORIGINS"] = "capacitor://localhost"

from fastapi.testclient import TestClient
import main
from main import app

class ApiContractTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.token = self.client.post("/api/auth/login", json={
            "username": "test-admin", "password": "test-password"
        }).json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self):
        self.client.close()

    def test_health_is_public(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])

    def test_healthz_alias_is_public_and_identifies_elia98(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["service"], "elia-98-api")
        self.assertIn("elia98", response.json()["version"])

    def test_private_routes_require_auth(self):
        for path in ("/api/scan/status", "/api/readiness", "/api/results/latest",
                     "/api/providers/status", "/api/release/readiness", "/api/market/snapshot"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_provider_status_uses_shared_biquote_and_dukascopy_sources(self):
        response = self.client.get("/api/providers/status", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["providers"]["prices"]["provider"], "BiQuote")
        self.assertEqual(payload["providers"]["prices"]["history_provider"], "Dukascopy public ticks")
        self.assertNotIn("dukascopy-jforex", str(payload).lower())

    def test_market_snapshot_uses_shared_feed_adapter(self):
        snapshot = {"provider": "elia-quant-shared-feed", "state": "READY",
                    "data_valid": True, "quotes": {"EURUSD": {}, "GBPUSD": {}},
                    "bars": {}, "dxy": {"state": "FRESH"}, "news": {"state": "AVAILABLE"},
                    "report": {"quotes": {}, "history": {}}}
        with mock.patch.object(main.SHARED_FEED, "fetch_snapshot", return_value=snapshot):
            response = self.client.get("/api/market/snapshot", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "elia-quant-shared-feed")
        self.assertTrue(response.json()["data_valid"])

    def test_scan_never_fabricates_signals_without_market_data(self):
        response = self.client.post("/api/scan/now", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["data_valid"])
        self.assertEqual(payload["signals"], [])
        self.assertEqual(set(payload["symbols"]), {"EURUSD", "GBPUSD"})
        for symbol in payload["symbols"].values():
            self.assertEqual(set(symbol), {"SCALP", "SWING", "MULTI_DAY"})
            for mode in symbol.values():
                self.assertEqual(mode["status"], "NO_TRADE")
                self.assertIsNone(mode["entry"])


    def test_scan_history_records_six_waiting_pair_horizon_slots(self):
        self.client.post("/api/scan/now", headers=self.headers)
        response = self.client.get("/api/scans?limit=1", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["waiting"], 6)
        self.assertEqual(response.json()["items"][0]["signals"], 0)

    def test_start_does_not_claim_worker_is_running(self):
        response = self.client.post("/api/scan/start", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["active"])
        status = self.client.get("/api/scan/status", headers=self.headers)
        self.assertFalse(status.json()["active"])
        self.assertFalse(status.json()["worker_alive"])

    def test_scan_history_is_persisted(self):
        self.client.post("/api/scan/now", headers=self.headers)
        response = self.client.get("/api/scans?limit=5", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.json()["items"]), 1)

    def test_logout_revokes_token(self):
        response = self.client.post("/api/auth/logout", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/scan/status", headers=self.headers).status_code, 401)

if __name__ == "__main__":
    unittest.main()
