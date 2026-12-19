from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import json
from app.research.engines import ENGINES
from app.research.experiment_lab import propose_experiment

FAMILIES=tuple(ENGINES)

def run_autonomous_review(signal_store, experiment_store, output_dir, now=None):
    """Turn measured outcomes into isolated research plans; never mutate production methods."""
    now=now or datetime.now(timezone.utc)
    local=now.astimezone(ZoneInfo("Europe/Berlin"))
    rows=signal_store.list(limit=500)
    experiments=experiment_store.list(limit=500) if experiment_store else []
    target=Path(output_dir); target.mkdir(parents=True,exist_ok=True)
    daily_path=target/f'autonomous-review-{local.date().isoformat()}.json'
    if daily_path.exists():
        return json.loads(daily_path.read_text(encoding="utf-8"))
    proposals=[]; family_reviews={}
    for family in FAMILIES:
        items=[r for r in rows if r.get("family")==family]
        tp=sum(1 for r in items if r.get("status")=="HIT_TP")
        sl=sum(1 for r in items if r.get("status")=="HIT_SL")
        resolved=tp+sl
        prior=[e for e in experiments if e.get("family")==family]
        if resolved<5:
            weakness=f"Only {resolved} resolved outcomes are available; collect more independently verified TP/SL observations before tuning."
            action="COLLECT_EVIDENCE"
        elif sl/resolved>=0.35:
            weakness=f"Observed stop-loss share is {sl/resolved:.3f} across {resolved} resolved outcomes; investigate regime, entry timing, and cost sensitivity."
            action="INVESTIGATE_WEAKNESS"
        elif tp/resolved>=0.70:
            weakness=f"Observed take-profit share is {tp/resolved:.3f} across {resolved} resolved outcomes; test repeatability on fresh temporal holdouts and net costs."
            action="REPLICATE_STRENGTH"
        else:
            weakness=f"Outcome distribution is mixed ({tp} TP, {sl} SL); test robustness and segment performance before modifying the method."
            action="ROBUSTNESS_RESEARCH"
        proposal=propose_experiment(family,weakness,str(target/"proposals"))
        proposal["autonomous_action"]=action
        proposal["prior_experiments_for_family"]=len(prior)
        proposals.append(proposal)
        family_reviews[family]={"signals":len(items),"resolved":resolved,"take_profit":tp,
            "stop_loss":sl,"descriptive_tp_share":(tp/resolved if resolved else None),
            "action":action,"proposal_id":proposal["experiment_id"]}
    report={"created_at":now.isoformat(),"timezone":"Europe/Berlin","local_date":local.date().isoformat(),"mode":"AUTONOMOUS_RESEARCH_PLANNING_ONLY",
        "families":family_reviews,"proposals_created":len(proposals),
        "guardrails":["No production strategy or source code was modified.",
          "No method was promoted or deployed.",
          "Outcome shares are descriptive and not predictive without larger independent samples.",
          "New plans require valid data, reproducible tests and all acceptance gates."]}
    daily_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report
