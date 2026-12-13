import unittest

from engine_contracts import (
    ENGINE_IDS, HORIZONS, SYMBOLS, build_decisions, build_engine_outputs,
    engine_registry, validate_candidate,
)


class EngineContractTests(unittest.TestCase):
    def test_registry_preserves_eight_independent_unresolved_slots(self):
        registry = engine_registry()
        self.assertEqual(len(registry), 8)
        self.assertEqual({item["engine_id"] for item in registry}, set(ENGINE_IDS))
        self.assertTrue(all(item["independent"] for item in registry))
        self.assertTrue(all(not item["enabled"] for item in registry))
        self.assertTrue(all(item["method_mapping_status"] == "UNRESOLVED" for item in registry))
        self.assertTrue(all(item["method_ids"] == [] for item in registry))

    def test_all_pair_horizon_engine_slots_remain_wait_without_fabricated_levels(self):
        outputs = build_engine_outputs(data_valid=False, snapshot_id=None, created_at_ms=1_800_000_000_000)
        self.assertEqual(len(outputs), len(SYMBOLS) * len(HORIZONS) * len(ENGINE_IDS))
        self.assertEqual(len({item["run_id"] for item in outputs}), 1)
        self.assertTrue(all(item["side"] == "WAIT" for item in outputs))
        self.assertTrue(all(item["entry"] is None and item["stop_loss"] is None for item in outputs))
        self.assertTrue(all(item["take_profits"] == [] for item in outputs))
        self.assertTrue(all(item["confidence"] is None for item in outputs))
        self.assertTrue(all(item["method_ids"] == [] for item in outputs))

    def test_decision_layer_waits_until_engine_and_aggregation_evidence_is_resolved(self):
        outputs = build_engine_outputs(data_valid=True, snapshot_id="snapshot-1", created_at_ms=1_800_000_000_000)
        decisions = build_decisions(engine_outputs=outputs, data_valid=True)
        self.assertEqual(len(decisions), 6)
        self.assertTrue(all(item["side"] == "WAIT" for item in decisions))
        self.assertTrue(all(item["engine_count"] == 8 for item in decisions))
        self.assertTrue(all(item["aggregation_policy_status"] == "UNRESOLVED" for item in decisions))

    def test_wait_candidate_is_valid_without_entry_or_targets(self):
        candidate = {"engine_id": "ENGINE-01", "symbol": "EURUSD",
                     "horizon": "SCALP", "side": "WAIT",
                     "entry": None, "stop_loss": None, "take_profits": []}
        self.assertEqual(validate_candidate(candidate), (True, "WAIT"))

    def test_buy_candidate_is_rejected_until_method_provenance_is_verified(self):
        candidate = {
            "engine_id": "ENGINE-01", "symbol": "EURUSD", "horizon": "SCALP",
            "side": "BUY", "implementation_status": "IMPLEMENTED",
            "identity_status": "VERIFIED", "method_mapping_status": "UNRESOLVED",
            "method_ids": ["METHOD-001"], "snapshot_id": "snapshot-1",
            "confidence": 0.8, "entry": 1.1, "stop_loss": 1.0,
            "take_profits": [1.2, 1.3, 1.4],
        }
        self.assertEqual(validate_candidate(candidate), (False, "METHOD_MAPPING_NOT_VERIFIED"))

    def test_buy_candidate_requires_ordered_risk_levels(self):
        candidate = {
            "engine_id": "ENGINE-01", "symbol": "EURUSD", "horizon": "SCALP",
            "side": "BUY", "implementation_status": "IMPLEMENTED",
            "identity_status": "VERIFIED", "method_mapping_status": "VERIFIED",
            "method_ids": ["METHOD-001"], "snapshot_id": "snapshot-1",
            "confidence": 0.8, "entry": 1.1, "stop_loss": 1.15,
            "take_profits": [1.2, 1.3, 1.4],
        }
        self.assertEqual(validate_candidate(candidate), (False, "BUY_PRICE_ORDER_INVALID"))


if __name__ == "__main__":
    unittest.main()
