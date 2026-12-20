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
