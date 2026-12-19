from app.data.providers.disabled import DisabledMarketDataProvider
from app.research.engines import ENGINES
from app.research.gates import acceptance_gates

class ResearchDirector:
    def __init__(self, provider=None):
        self.provider=provider or DisabledMarketDataProvider()

    def run(self, symbols=("EURUSD","GBPUSD","USDJPY"), timeframe="M5"):
        results=[]
        for symbol in symbols:
            snapshot=self.provider.latest(symbol,timeframe)
            if snapshot is None:
                for family in ENGINES:
                    results.append({"family":family,"symbol":symbol,"direction":"WAIT",
                        "data_status":"NO_DATA","horizon":"unspecified",
                        "rationale":"No independent validated market-data provider is configured; no price or signal was fabricated."})
                continue
            try:
                snapshot.validate()
                for family,engine in ENGINES.items():
                    candidate=engine(snapshot)
                    # No candidate is promoted until the five independent evidence gates pass.
                    gate=acceptance_gates(None)
                    results.append({"family":family,"symbol":symbol,
                        "direction":candidate.direction if gate.approved else "WAIT",
                        "reference_price":candidate.reference_price if gate.approved else None,
                        "data_status":"VALID","source":candidate.source,
                        "source_timestamp":candidate.source_timestamp,"snapshot_id":candidate.snapshot_id,
                        "horizon":candidate.horizon,
                        "rationale":candidate.rationale if gate.approved else
                          candidate.rationale+" Promotion blocked: "+ "; ".join(gate.reasons)})
            except (ValueError, KeyError, TypeError) as exc:
                for family in ENGINES:
                    results.append({"family":family,"symbol":symbol,"direction":"WAIT",
                        "data_status":"INVALID","horizon":"unspecified",
                        "rationale":"Snapshot rejected: "+str(exc)})
        return {"mode":"shadow_research","trading":"DISABLED","items":results}
