from datetime import datetime, timezone

from app.research.director import FAMILY_TIMEFRAMES, ResearchDirector
from app.research.organizational import FAMILIES, FamilyExitPlanRegistry, OrganizationReportRegistry


def _candles():
    rows = []
    price = 1.1000
    for index in range(90):
        price += 0.0001 if index % 5 else -0.00002
        rows.append({
            "timestamp": 1_800_000_000 + index * 300,
            "open": price - 0.00004,
            "high": price + 0.0007,
            "low": price - 0.0007,
            "close": price,
        })
    return rows


class Snapshot:
    def __init__(self, symbol, timeframe):
        self.symbol = symbol
        self.timeframe = timeframe
        self.source = "test-fixture"
        self.source_timestamp = datetime(2026, 12, 20, tzinfo=timezone.utc).isoformat()
        self.snapshot_id = f"{symbol}-{timeframe}"
        self.candles = _candles()

    def validate(self):
        return None


class Provider:
    def latest(self, symbol, timeframe):
        return Snapshot(symbol, timeframe)


class Chief:
    def __init__(self):
        self.scanner_scopes = []

    def decide(self, snapshot, **kwargs):
        self.scanner_scopes.append(kwargs.get("specialist_scans", {}).get("dispatch_scope"))
        return {
            "family_lanes": {
                family: {
                    "family": family,
                    "final_direction": "WAIT",
                    "candidate_direction": "BUY",
                    "reference_price": snapshot.candles[-1]["close"],
                    "horizon": snapshot.timeframe,
                    "decision": "RESEARCH_CANDIDATE_RETAINED",
                    "opportunity_status": "RESEARCH_CANDIDATE_GATE_INCOMPLETE",
                    "rationale": "test-only candidate",
                    "specialists": [],
                    "gate_result": {"approved": False, "failed": ["test evidence absent"]},
                    "failed_critical_specialists": ["Quant Statistician"],
                    "risk_exit_plan": {"status": "UNAVAILABLE"},
                } for family in FAMILIES
            },
            "specialist_scans": {
                "suite_id": "director-test-suite",
                "suite_status": "COMPLETED",
                "scanner_count": 0,
                "completed_scanners": 0,
                "unavailable_scanners": 0,
                "scanners": [],
            },
        }


def test_director_routes_each_lane_through_its_own_manager_and_persists(tmp_path):
    registry = OrganizationReportRegistry(str(tmp_path / "organization.sqlite3"))
    exit_registries = {
        family: FamilyExitPlanRegistry(str(tmp_path / f"exit_{family.lower()}.sqlite3"), family)
        for family in FAMILIES
    }
    chief = Chief()
    director = ResearchDirector(
        provider=Provider(),
        chief_engineer=chief,
        organization_registry=registry,
        family_exit_registries=exit_registries,
    )
    result = director.run(
        symbols=("EURUSD",),
        family_context_timeframes={family: [] for family in FAMILIES},
    )

    assert result["organization_id"] == "IMI-FOUR-FAMILY-ORGANIZATION-001"
    assert chief.scanner_scopes == list(FAMILIES)
    assert result["trading"] == "DISABLED"
    assert len(result["items"]) == 4
    assert len(result["super_trader_syntheses"]) == 1
    assert result["super_trader_syntheses"][0]["alignment_state"] == "DIRECTIONAL_ALIGNMENT_OBSERVED"
    assert result["super_trader_syntheses"][0]["signal_emission"] == "DISABLED"
    assert {item["family"] for item in result["items"]} == set(FAMILIES)
    for item in result["items"]:
        report = item["family_manager_report"]
        assert report["family"] == item["family"]
        assert report["risk_exit_review"]["family"] == item["family"]
        assert report["manager_authority"] == "FAMILY_REVIEW_AND_REPORT_ONLY"
        assert report["signal_emission"] == "DISABLED"
        assert report["risk_exit_review"]["plan_id"].startswith("FEP-" + item["family"] + "-")
        assert item["manager_report_id"] == report["report_id"]

    stored = registry.list(limit=20)
    assert len(stored) == 4
    assert {item["family"] for item in stored} == set(FAMILIES)
    for family in FAMILIES:
        assert len(exit_registries[family].list()) == 1
        assert exit_registries[family].list()[0]["family"] == family


def test_director_preregisters_each_family_report_when_snapshot_and_costs_are_available(
    monkeypatch, tmp_path
):
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research import outcome_api
    from app.research.outcome_ledger import OutcomeLedger

    class CapturableSnapshot(Snapshot):
        def __init__(self, symbol, timeframe):
            super().__init__(symbol, timeframe)
            start = 1_797_600_000
            rows = []
            price = 1.1000
            for index in range(150):
                close = price + 0.00001
                rows.append({
                    "timestamp": start + index * 300,
                    "open": price, "high": close + 0.0001,
                    "low": price - 0.0001, "close": close,
                })
                price = close
            self.candles = rows
            self.source_timestamp = "2026-12-19T02:00:00Z"

    class CapturableProvider:
        def latest(self, symbol, timeframe):
            return CapturableSnapshot(symbol, timeframe)

    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    snapshots = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    reports = OrganizationReportRegistry(str(tmp_path / "reports.sqlite3"))
    exits = {
        family: FamilyExitPlanRegistry(str(tmp_path / f"exit_{family.lower()}.sqlite3"), family)
        for family in FAMILIES
    }
    monkeypatch.setattr(outcome_api, "LEDGER", ledger)
    for key, value in {
        "IMI_SPREAD_BPS": "1", "IMI_COMMISSION_BPS": "0.5",
        "IMI_SLIPPAGE_BPS": "0.5", "IMI_SWAP_BPS": "0",
    }.items():
        monkeypatch.setenv(key, value)

    director = ResearchDirector(
        provider=CapturableProvider(),
        chief_engineer=Chief(),
        organization_registry=reports,
        family_exit_registries=exits,
        snapshot_registry=snapshots,
        outcome_candidate_capture=outcome_api.register_family_manager_candidate,
    )
    result = director.run(
        symbols=("EURUSD",),
        family_context_timeframes={family: [] for family in FAMILIES},
    )

    assert len(result["items"]) == 4
    assert all(item["outcome_capture"]["status"] == "RECORDED"
               for item in result["items"])
    candidates = ledger.list(limit=10, event_type="CANDIDATE_REGISTERED")
    assert len(candidates) == 4
    assert {item["payload"]["family"] for item in candidates} == set(FAMILIES)
    assert all(item["payload"]["origin"] == "FAMILY_MANAGER_REPORT"
               for item in candidates)
    assert all(item["payload"]["gate_status"]["statistical_validity"] == "NOT_EVALUATED"
               for item in candidates)
    assert all(item["payload"]["feature_provenance"]["status"] == "TEMPORAL_ORDER_VALIDATED"
               for item in candidates)
