from app.data.providers.disabled import DisabledMarketDataProvider
from app.research.engines import ENGINES
from app.research.decision_council import ChiefDecisionEngineer


class ResearchDirector:
    """Market-cycle coordinator; all directional decisions go through one chief arbiter."""

    def __init__(self, provider=None, chief_engineer=None):
        self.provider = provider or DisabledMarketDataProvider()
        self.chief_engineer = chief_engineer or ChiefDecisionEngineer()

    def run(self, symbols=("EURUSD", "GBPUSD", "USDJPY"), timeframe="M5"):
        results = []
        decisions = []
        for symbol in symbols:
            snapshot = self.provider.latest(symbol, timeframe)
            if snapshot is None:
                for family in ENGINES:
                    results.append({
                        "family": family, "symbol": symbol, "direction": "WAIT",
                        "candidate_direction": "WAIT", "data_status": "NO_DATA",
                        "horizon": "unspecified",
                        "rationale": "No independent validated market-data provider is configured; no price or signal was fabricated.",
                        "reviews": [], "decision": "BLOCKED_NO_MARKET_DATA",
                    })
                continue
            try:
                snapshot.validate()
                decision = self.chief_engineer.decide(snapshot)
                decisions.append(decision)
                for family, lane in decision["family_lanes"].items():
                    results.append({
                        "family": family, "symbol": symbol,
                        "direction": lane["final_direction"],
                        "candidate_direction": lane["candidate_direction"],
                        "data_status": "VALID", "source": snapshot.source,
                        "source_timestamp": snapshot.source_timestamp,
                        "snapshot_id": snapshot.snapshot_id,
                        "horizon": lane["horizon"],
                        "rationale": "Final arbitration by the chief decision engineer. " + lane["decision"],
                        "reviews": lane["specialists"],
                        "decision": lane["decision"],
                        "gate_result": lane["gate_result"],
                    })
            except (ValueError, KeyError, TypeError) as exc:
                for family in ENGINES:
                    results.append({
                        "family": family, "symbol": symbol, "direction": "WAIT",
                        "candidate_direction": "WAIT", "data_status": "INVALID",
                        "horizon": "unspecified",
                        "rationale": "Snapshot rejected: " + str(exc),
                        "reviews": [], "decision": "BLOCKED_INVALID_SNAPSHOT",
                    })
        return {
            "mode": "CHIEF_ENGINEER_SHADOW_RESEARCH",
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "trading": "DISABLED",
            "items": results,
            "decisions": decisions,
        }
