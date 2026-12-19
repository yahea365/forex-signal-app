import unittest
from app.research.supervised_orchestrator import run_supervised_research


class SupervisedOrchestratorTests(unittest.TestCase):
    def fake_brain(self, snapshots, max_candidates, specialist_inputs):
        return {"final_decision_engine":{"decisions":[
            {"family":"SCALP","research_verdict":"WATCHLIST"},
            {"family":"SWING","research_verdict":"WATCHLIST"},
            {"family":"MULTI_DAY","research_verdict":"WAIT"},
            {"family":"FUTURE_TURNING_POINT","research_verdict":"WATCHLIST"}]},
            "specialist_reports":[]}

    def test_runs_central_arbiter_then_self_audit_and_keeps_shadow_only(self):
        candles={"EURUSD":[{"timestamp":"2026-12-19T10:00:00Z"}],
                 "GBPUSD":[{"timestamp":"2026-12-19T09:55:00Z"}]}
        result=run_supervised_research(candles,brain_runner=self.fake_brain)
        self.assertEqual(result["central_supervisor"]["decision_owner"],"CENTRAL_ARBITER")
        self.assertEqual(len(result["central_supervisor"]["family_decisions"]),4)
        self.assertEqual(result["research_run_status"],"SHADOW_ONLY")
        self.assertEqual(result["signal_delivery"],"DISABLED")
        self.assertFalse(result["adaptive_research"]["automatic_tool_switch"])

    def test_missing_latest_timestamp_rejected(self):
        with self.assertRaisesRegex(ValueError,"latest candle timestamp"):
            run_supervised_research({"EURUSD":[{}]},brain_runner=self.fake_brain)

    def test_missing_arbiter_result_rejected(self):
        with self.assertRaisesRegex(ValueError,"final arbiter output missing"):
            run_supervised_research({"EURUSD":[{"timestamp":"2026-12-19T10:00:00Z"}]},
                                    brain_runner=lambda *a,**k: {})


if __name__=="__main__":
    unittest.main()
