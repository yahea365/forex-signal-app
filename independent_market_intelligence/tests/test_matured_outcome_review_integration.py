from app.research.nightly_signal_review import (
    build_matured_outcomes_from_ledger,
    build_nightly_signal_review,
)


class FakeOutcomeLedger:
    def __init__(self, valid=True):
        self.valid = valid

    def verify(self):
        return {"valid": self.valid, "checked": 2}

    def candidate_outcome_events(self):
        candidate = {
            "family": "SCALP",
            "engine_version": "imi-scalp-candle-microstructure-proxy-v1",
            "snapshot_sha256": "a" * 64,
            "prediction": {"direction": "BUY"},
            "cost_model_bps": {
                "spread_bps": 0.4, "commission_bps": 0.1,
                "slippage_bps": 0.2, "swap_bps": 0.0,
            },
            "data_provenance": {
                "status": "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET",
            },
        }
        outcome = {
            "status": "RESOLVED",
            "net_return_bps": 4.25,
            "outcome_snapshot_sha256": "b" * 64,
            "outcome_data_provenance": {
                "status": "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET",
            },
        }
        return [
            {"event_type": "CANDIDATE_REGISTERED", "candidate_id": "c-1", "payload": candidate},
            {"event_type": "OUTCOME_RESOLVED", "candidate_id": "c-1", "payload": outcome},
        ]


def test_matured_outcome_join_uses_net_bps_without_fabricating_r():
    joined = build_matured_outcomes_from_ledger(FakeOutcomeLedger())
    assert joined["status"] == "COMPLETED"
    assert joined["matured_outcome_count"] == 1
    item = joined["items"][0]
    assert item["outcome"] == "WIN"
    assert item["net_return_bps"] == 4.25
    assert item["net_r"] is None
    assert item["data_validated"] is True
    assert item["costs_validated"] is True


def test_nightly_report_labels_basis_points_when_risk_unit_is_missing():
    joined = build_matured_outcomes_from_ledger(FakeOutcomeLedger())
    report = build_nightly_signal_review(
        matured_outcomes=joined["items"], issued_counts={}, target_counts={},
        data_costs_validated=True,
    )
    assert report["families"]["SCALP"]["expectancy_metric"] == "BPS"
    assert report["families"]["SCALP"]["net_return_bps_total"] == 4.25
    assert report["families"]["SCALP"]["net_r_total"] is None
    assert report["quality_status"] == "MEASURED"


def test_invalid_ledger_is_not_used_for_nightly_review():
    joined = build_matured_outcomes_from_ledger(FakeOutcomeLedger(valid=False))
    assert joined["status"] == "FAILED_LEDGER_INTEGRITY"
    assert joined["items"] == []
