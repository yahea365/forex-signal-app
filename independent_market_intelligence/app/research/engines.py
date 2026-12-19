from __future__ import annotations
from dataclasses import dataclass
from app.data.contracts import MarketSnapshot

@dataclass(frozen=True)
class Candidate:
    family: str
    symbol: str
    direction: str
    rationale: str
    horizon: str
    data_status: str
    source: str | None = None
    source_timestamp: str | None = None
    snapshot_id: str | None = None
    reference_price: float | None = None

def _candidate(family, snap, direction, rationale, horizon):
    return Candidate(family, snap.symbol, direction, rationale, horizon, "VALID",
                     snap.source, snap.source_timestamp, snap.snapshot_id,
                     float(snap.candles[-1]["close"]))

def _closes(snap):
    snap.validate()
    return [float(c["close"]) for c in snap.candles]

def scalp(snap):
    c = _closes(snap); fast=sum(c[-5:])/5; slow=sum(c[-20:])/20
    delta=(c[-1]/c[-6])-1
    direction="BUY" if fast>slow and delta>0 else "SELL" if fast<slow and delta<0 else "WAIT"
    return _candidate("SCALP",snap,direction,"Short momentum/mean alignment; research candidate only.","intraday")

def swing(snap):
    c=_closes(snap); fast=sum(c[-10:])/10; slow=sum(c[-30:])/30
    direction="BUY" if c[-1]>fast>slow else "SELL" if c[-1]<fast<slow else "WAIT"
    return _candidate("SWING",snap,direction,"Medium-window trend structure; research candidate only.","multi-session")

def multi_day(snap):
    c=_closes(snap); baseline=sum(c[-30:])/30
    slope=(c[-1]-c[-11])/c[-11]
    direction="BUY" if c[-1]>baseline and slope>0 else "SELL" if c[-1]<baseline and slope<0 else "WAIT"
    return _candidate("MULTI_DAY",snap,direction,"Longer-horizon drift relative to rolling baseline; research candidate only.","multi-day")

def future_turning_point(snap):
    c=_closes(snap); recent=c[-6:]; prior=c[-12:-6]
    prior_move=(prior[-1]-prior[0])/prior[0]; recent_move=(recent[-1]-recent[0])/recent[0]
    direction="BUY" if prior_move<0 and recent_move>0 else "SELL" if prior_move>0 and recent_move<0 else "WAIT"
    return _candidate("FUTURE_TURNING_POINT",snap,direction,"Local momentum inflection heuristic; not a validated turning-point forecast.","turning-point research")

ENGINES={"SCALP":scalp,"SWING":swing,"MULTI_DAY":multi_day,"FUTURE_TURNING_POINT":future_turning_point}
