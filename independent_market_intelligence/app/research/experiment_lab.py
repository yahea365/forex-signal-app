from datetime import datetime, timezone
from uuid import uuid4
import json
from pathlib import Path

def propose_experiment(family: str, weakness: str, output_dir: str):
    """Create a reproducible research proposal, never alter a live strategy."""
    if family not in {"SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}:
        raise ValueError("unknown signal family")
    if not weakness.strip():
        raise ValueError("a measured weakness is required")
    experiment={
        "experiment_id":str(uuid4()),
        "created_at":datetime.now(timezone.utc).isoformat(),
        "family":family,
        "observed_weakness":weakness,
        "status":"WAITING_FOR_DATA",
        "execution_mode":"ISOLATED_SHADOW_ONLY",
        "required_evidence":["versioned dataset","pre-registered hypothesis",
          "walk-forward split","transaction-cost model","baseline comparison",
          "adversarial review"],
        "promotion":"FORBIDDEN_UNTIL_ALL_FIVE_ACCEPTANCE_GATES_PASS"
    }
    target=Path(output_dir); target.mkdir(parents=True,exist_ok=True)
    (target/(experiment["experiment_id"]+".json")).write_text(
        json.dumps(experiment,ensure_ascii=False,indent=2),encoding="utf-8")
    return experiment
