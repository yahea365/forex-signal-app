import os
import tempfile
import unittest
from pathlib import Path

TEMP_DB = tempfile.NamedTemporaryFile(delete=False)
TEMP_DB.close()
os.environ["FX_DATABASE_PATH"] = TEMP_DB.name
os.environ["FX_ADMIN_USERNAME"] = "test-admin"
os.environ["FX_ADMIN_PASSWORD"] = "test-password"
os.environ["FX_TOKEN_SECRET"] = "test-secret-with-sufficient-length"
os.environ["FX_ALLOWED_ORIGINS"] = "capacitor://localhost"
os.environ["ELIA_QUANT_READONLY_TOKEN"] = "test-readonly-secret"

from fastapi.testclient import TestClient
from unittest import mock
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
                     "/api/providers/status", "/api/release/readiness", "/api/market/snapshot",
                     "/api/market-candles?symbol=EURUSD&timeframe=M5",
                     "/api/market-structure?symbol=EURUSD&timeframe=M5", "/api/market-context",
                     "/api/engines/status", "/api/engine-runs"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_readiness_does_not_claim_ready_before_a_validated_snapshot(self):
        response = self.client.get("/api/readiness", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["ready"])
        self.assertFalse(payload["analysis_ready"])
        self.assertFalse(payload["execution_enabled"])
        self.assertEqual(set(payload["symbols"]), {"EURUSD", "GBPUSD", "USDJPY"})

    def _chart_bars(self):
        base = 1.0800
        return [{"ts": 1_800_000_000_000 - (60-i) * 300_000,
                 "open": base + i * 0.00001,
                 "high": base + i * 0.00001 + 0.00020,
                 "low": base + i * 0.00001 - 0.00020,
                 "close": base + i * 0.00001 + 0.00005,
                 "complete": True} for i in range(60)]

    def test_scan_status_does_not_claim_analysis_worker_active(self):
        response = self.client.get("/api/scan/status", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["active"])
        self.assertFalse(response.json()["worker_alive"])
        self.assertIn("has_market_snapshot", response.json())

    def test_market_candles_route_returns_biquote_chart_contract(self):
        with mock.patch.object(main.MARKET_DATA, "fetch_candles", return_value=self._chart_bars()):
            response = self.client.get("/api/market-candles?symbol=EURUSD&timeframe=M5",
                                       headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["source"], "BiQuote OHLC")
        self.assertEqual(len(payload["candles"]), 60)

    def test_market_candles_route_accepts_usdjpy(self):
        rows = [{"ts": 1_800_000_000_000 - (60-i) * 300_000,
                 "open": 155.300, "high": 155.400, "low": 155.200,
                 "close": 155.350, "complete": True} for i in range(60)]
        with mock.patch.object(main.MARKET_DATA, "fetch_candles", return_value=rows):
            response = self.client.get("/api/market-candles?symbol=USDJPY&timeframe=M5",
                                       headers={"X-Elia-Quant-Readonly": "test-readonly-secret"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["symbol"], "USDJPY")
        self.assertEqual(payload["candles"][-1]["close"], 155.350)

    def test_market_structure_route_returns_atr_and_zones_contract(self):
        with mock.patch.object(main.MARKET_DATA, "fetch_candles", return_value=self._chart_bars()):
            response = self.client.get("/api/market-structure?symbol=GBPUSD&timeframe=H1",
                                       headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["valid"])
        self.assertGreater(payload["atr"], 0)
        self.assertIn("support_zones", payload)
        self.assertIn("resistance_zones", payload)

    def test_market_context_route_exposes_dxy_and_news_for_dashboard(self):
        context = {"dxy": {"status": "valid", "value": 104.5, "candles": []},
                   "forex_calendar": {"events": [], "coverage_complete": True},
                   "news": {"events": [], "coverage_complete": True}}
        with mock.patch.object(main.MARKET_DATA, "fetch_market_context", return_value=context):
            response = self.client.get("/api/market-context", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["dxy"]["status"], "valid")
        self.assertIn("forex_calendar", response.json())

    def test_dedicated_readonly_token_is_limited_to_market_get_routes(self):
        readonly_headers = {"X-Elia-Quant-Readonly": "test-readonly-secret"}
        with mock.patch.object(main.MARKET_DATA, "fetch_candles", return_value=self._chart_bars()):
            candles = self.client.get(
                "/api/market-candles?symbol=EURUSD&timeframe=M5",
                headers=readonly_headers)
        self.assertEqual(candles.status_code, 200)
        self.assertTrue(candles.json()["valid"])
        context_data = {"dxy": {"status": "valid"}, "news": {"events": []},
                        "forex_calendar": {"events": []}}
        with mock.patch.object(main.MARKET_DATA, "fetch_market_context", return_value=context_data):
            context = self.client.get("/api/market-context", headers=readonly_headers)
        self.assertEqual(context.status_code, 200)
        self.assertEqual(context.json()["dxy"]["status"], "valid")
        self.assertEqual(self.client.get("/api/readiness", headers=readonly_headers).status_code, 401)
        self.assertEqual(self.client.get(
            "/api/market-structure?symbol=EURUSD&timeframe=M5",
            headers=readonly_headers).status_code, 401)
        self.assertEqual(self.client.post("/api/scan/now", headers=readonly_headers).status_code, 401)

    def test_wrong_readonly_token_does_not_grant_market_data_access(self):
        response = self.client.get(
            "/api/market-candles?symbol=EURUSD&timeframe=M5",
            headers={"X-Elia-Quant-Readonly": "wrong-token"})
        self.assertEqual(response.status_code, 401)

    def test_engine_status_exposes_eight_independent_unresolved_slots(self):
        response = self.client.get("/api/engines/status", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["engine_count"], 8)
        self.assertFalse(payload["analysis_ready"])
        self.assertFalse(payload["execution_enabled"])
        self.assertEqual(len(payload["engines"]), 8)
        self.assertTrue(all(not item["enabled"] for item in payload["engines"]))
        self.assertTrue(all(item["method_mapping_status"] == "UNRESOLVED"
                            for item in payload["engines"]))

    def test_scan_now_persists_48_wait_only_engine_outputs(self):
        response = self.client.post("/api/scan/now", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["engine_outputs"]), 48)
        self.assertEqual(len(payload["decisions"]), 6)
        self.assertEqual(payload["signals"], [])
        self.assertTrue(all(item["side"] == "WAIT" for item in payload["engine_outputs"]))
        self.assertTrue(all(item["method_ids"] == [] for item in payload["engine_outputs"]))
        stored = self.client.get("/api/engine-runs?run_id="+payload["run_id"],
                                 headers=self.headers)
        self.assertEqual(stored.status_code, 200)
        self.assertEqual(stored.json()["count"], 48)

    def test_scan_never_fabricates_signals_without_market_data(self):
        response = self.client.post("/api/scan/now", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["data_valid"])
        self.assertEqual(payload["signals"], [])
        self.assertEqual(set(payload["symbols"]), {"EURUSD", "GBPUSD", "USDJPY"})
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
