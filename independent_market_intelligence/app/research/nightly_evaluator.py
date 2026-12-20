from __future__ import annotations
import os
from app.research.evaluation import evaluate_walk_forward
from app.research.optimizer import next_parameter_generation

FAMILIES=("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")
COST_KEYS=("spread_bps","commission_bps","slippage_bps","swap_bps")

def run_nightly_snapshot_evaluations(snapshot_store, experiment_store, max_snapshots=20):
    raw={key:os.getenv("IMI_"+key.upper()) for key in COST_KEYS}
    if any(value is None or value.strip()=="" for value in raw.values()):
        return {"status":"SKIPPED_COST_MODEL_NOT_CONFIGURED","evaluated":0,
                "required_environment_variables":["IMI_"+key.upper() for key in COST_KEYS]}
    try:
        costs={key:float(value) for key,value in raw.items()}
    except (TypeError,ValueError):
        return {"status":"SKIPPED_INVALID_COST_MODEL","evaluated":0}
    if any(value<0 or value>100 for value in costs.values()):
        return {"status":"SKIPPED_INVALID_COST_MODEL","evaluated":0}
    history=experiment_store.list(limit=500)
    def cost_signature(item):
        components=item.get("cost_components_bps") or {}
        try:
            return tuple((key, float(components[key])) for key in COST_KEYS)
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
    current_cost_signature=tuple((key, costs[key]) for key in COST_KEYS)
    known={(item.get("snapshot_id"),item.get("family"),cost_signature(item))
           for item in history if cost_signature(item) is not None}
    evaluated=[]; skipped=0; errors=[]
    for meta in snapshot_store.list(limit=max_snapshots):
        snapshot_id=meta["snapshot_id"]
        snapshot=snapshot_store.get(snapshot_id)
        for family in FAMILIES:
            if (snapshot_id,family,current_cost_signature) in known:
                skipped+=1
                continue
            try:
                candidates=next_parameter_generation(family,history)
                result=evaluate_walk_forward(snapshot,family,cost_bps=sum(costs.values()),
                    min_oos_trades=30,folds=3,cost_components=costs,
                    parameter_candidates=candidates)
                saved=experiment_store.save(result)
                history.append(saved)
                known.add((snapshot_id,family,current_cost_signature))
                evaluated.append({"snapshot_id":snapshot_id,"family":family,
                    "experiment_id":saved["experiment_id"],"status":saved["status"]})
            except Exception as exc:
                errors.append({"snapshot_id":snapshot_id,"family":family,"error":str(exc)[:300]})
    status="COMPLETED" if not errors else ("PARTIAL" if evaluated else "FAILED")
    return {"status":status,"evaluated":len(evaluated),"already_evaluated":skipped,
        "results":evaluated,"errors":errors,"cost_components_bps":costs,
        "promotion":"DISABLED"}
