from app.data.providers.disabled import DisabledMarketDataProvider
from app.research.engines import ENGINES
from app.research.gates import acceptance_gates
from app.research.specialists import review_candidate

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
                        "rationale":"No independent validated market-data provider is configured; no price or signal was fabricated.",
                        "reviews":[]})
                continue
            try:
                snapshot.validate()
                for family,engine in ENGINES.items():
                    candidate=engine(snapshot)
                    raw={"family":candidate.family,"symbol":candidate.symbol,
                         "direction":candidate.direction,"data_status":candidate.data_status,
                         "source":candidate.source,"source_timestamp":candidate.source_timestamp,
                         "snapshot_id":candidate.snapshot_id,"rationale":candidate.rationale}
                    reviews=review_candidate(raw)
                    gate=acceptance_gates(None)
                    results.append({"family":family,"symbol":symbol,
                        "direction":candidate.direction if gate.approved else "WAIT",
                        "reference_price":candidate.reference_price if gate.approved else None,
                        "data_status":"VALID","source":candidate.source,
                        "source_timestamp":candidate.source_timestamp,"snapshot_id":candidate.snapshot_id,
                        "horizon":candidate.horizon,
                        "rationale":candidate.rationale if gate.approved else
                          candidate.rationale+" Promotion blocked: "+ "; ".join(gate.reasons),
                        "reviews":[{"specialist":x.specialist,"verdict":x.verdict,
                                    "findings":list(x.findings)} for x in reviews]})
            except (ValueError, KeyError, TypeError) as exc:
                for family in ENGINES:
                    results.append({"family":family,"symbol":symbol,"direction":"WAIT",
                        "data_status":"INVALID","horizon":"unspecified",
                        "rationale":"Snapshot rejected: "+str(exc),"reviews":[]})
        return {"mode":"shadow_research","trading":"DISABLED","items":results}
