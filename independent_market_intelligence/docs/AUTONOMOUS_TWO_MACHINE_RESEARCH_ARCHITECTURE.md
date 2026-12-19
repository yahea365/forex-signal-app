# Autonomous Two-Machine Research Architecture

Status: ARCHITECTURE REQUIREMENT / NOT YET IMPLEMENTED AS A COMPLETE AUTONOMOUS LOOP

This design applies only to the Independent Market Intelligence research lab. It must not be copied into or connected to ELIA QUANT, ELIA98, YK65, their repositories, data, services, or deployment paths.

## Objective

The lab must continuously determine whether its current analytical tools are adequate for each market family and, when evidence identifies a material gap, autonomously formulate and test a better research tool. The system is a closed research loop with three cooperating roles:

1. Need Detector (diagnostic machine)
2. Inventor (synthesis and revision machine)
3. Independent Evaluator (evidence and qualification machine)

The first two are the user's required two always-present machines. The evaluator is an independent gatekeeper and feedback partner; it must not be merged into the inventor.

## Machine A — Need Detector

The detector runs on new eligible market snapshots, completed forecast outcomes, evaluation results, and scheduled health checks. It is not a signal generator and does not invent tools itself.

It maintains a per-family/per-symbol/per-timeframe/per-session/per-regime diagnostic view for:
- SCALP
- SWING
- MULTI_DAY
- FUTURE_TURNING_POINT

It checks, at minimum:
- missed or late turning points and reversal timing error;
- false breakouts, failed continuation and trend-pullback misses;
- forecast calibration, Brier skill and directional error patterns;
- net expectancy after spread, commission, slippage and swap;
- drawdown, adverse excursion and execution-proxy sensitivity;
- coverage and useful-opportunity retention, to detect over-filtering;
- feature availability, stale or missing inputs, and source/provenance quality;
- session, regime, pair and timeframe concentration;
- repeated evaluator rejections, failed gates and evidence gaps;
- whether existing tools are redundant, contradictory, unstable or underperforming.

Every finding must include a stable need_id, affected scope, evidence references, measured gap, severity/priority, confidence, minimum evidence threshold, and an explicit falsification test. The detector must distinguish observed failure from missing evidence and from a speculative research opportunity. No need may be raised solely because a target win rate was not reached on a tiny sample.

## Machine B — Inventor

The inventor wakes only for a registered need_id or an evaluator feedback item. It receives the exact family/scope, available feature inventory, current tool specifications, model/indicator inventory, scientific constraints, and evidence references.

It may create a new hypothesis or a revision by composing approved building blocks, including:
- existing point-in-time indicators and features;
- mathematical transforms and normalized measures;
- statistical estimators and probability/calibration methods;
- signal-processing and time-series methods;
- cross-asset/context features when licensed, timestamp-aligned data exists;
- microstructure/liquidity measures only when genuine quote/order-flow data exists;
- explicitly bounded combinations of the above.

Composition must be typed, allow-listed, versioned and deterministic. Every component must record its definition, assumptions, units, lookback, timestamp semantics, missing-data behavior, computational cost, applicable families and regimes, and known failure modes. No arbitrary Python, shell, SQL, network code, model downloads, or self-modifying production code may be generated or executed.

The inventor must optimize for the smallest scientifically justified experiment and fastest safe evaluation, not for the largest number of candidates. It must propose a bounded shortlist, deduplicate equivalent hypotheses, estimate compute/data needs, and state why the proposed combination addresses the detector's measured gap. It must not assume that combining more indicators improves accuracy.

Each invention is immutable and gets a new content-derived version ID. Revisions retain parent_tool_id, need_id, evaluator_feedback_id, changed components, changed assumptions and a concise change rationale. Existing versions and results are never overwritten.

## Independent Evaluator

The evaluator receives a frozen candidate, incumbent, preregistration, data snapshot, costs and evaluation protocol. It independently checks:
1. mathematical and implementation validity;
2. feature correctness, point-in-time alignment and no look-ahead;
3. data provenance, licensing status and snapshot integrity;
4. statistical adequacy and family-wide multiple-testing correction;
5. chronological untouched out-of-sample and temporal stability;
6. net economic performance after all applicable costs;
7. calibration, drawdown and adverse excursion;
8. useful coverage retention and signal count versus incumbent;
9. robustness across the intended family, pair, session and regime;
10. compute latency and resource budget.

It returns a structured verdict: ACCEPT_FOR_SHADOW_REVIEW, REVISE, REJECT, or INSUFFICIENT_EVIDENCE. It must include failed/passed gates, effect sizes, uncertainty, sample counts, fold results, correction-family ID, failure diagnosis, missing evidence, and a machine-readable feedback contract.

A statistical screen or TQI score is not proof of profitability and never authorizes production use. Only independent human authorization can permit any later operational change.

## Two-way feedback and revision cycle

The mandatory cycle is:

1. Detector emits NeedReport.
2. Inventor acknowledges the need and creates a bounded candidate set.
3. Preregistration freezes the complete hypothesis family, including planned candidates that may not be run.
4. Evaluator tests candidates against a frozen incumbent on matched, chronological OOS data.
5. Evaluator returns a verdict and detailed feedback to both Detector and Inventor.
6. On REVISE, Inventor creates a new immutable child version addressing the diagnosed weakness; the old version remains in the audit trail. The revised hypothesis receives a new preregistration and a fresh untouched OOS segment.
7. On REJECT, the detector records the failed approach to prevent near-duplicate reinvention and may open a distinct need only if new evidence supports it.
8. On INSUFFICIENT_EVIDENCE, the detector requests the specific missing data; the inventor must not compensate by relaxing scientific gates.
9. On ACCEPT_FOR_SHADOW_REVIEW, the candidate enters shadow observation only. It is not silently made an incumbent or operational tool.

This is genuinely bidirectional: the detector can request invention; the evaluator can request targeted revision; the inventor can report that a need is not addressable with available data or valid science; and the detector can reprioritize based on new outcome evidence.

## Prioritization and speed

Prioritize needs using a transparent score built from impact, recurrence, confidence, opportunity coverage, family importance, and feasibility. Penalize weak evidence, missing licensed data, high compute cost, duplicate hypotheses and high overfitting risk. The score ranks research work; it does not rank or issue market signals.

Use staged evaluation to reduce time without weakening evidence:
- Stage 0: static schema, dimensional, mathematical and point-in-time checks;
- Stage 1: cheap historical screening on development data only;
- Stage 2: preregistered chronological walk-forward OOS;
- Stage 3: family-wide multiplicity correction, robustness and cost stress;
- Stage 4: independent shadow review.

Early rejection is allowed only for a predeclared hard failure. A candidate may not repeatedly inspect the final holdout. Every new revision needs a fresh untouched segment or a valid sequential-testing protocol.

## Safety, integrity and stopping

- The detector and inventor may run continuously in research mode, subject to explicit CPU, memory, wall-time and candidate-count budgets.
- All source data must have provenance and licensing review; unavailable DXY, spread, tick or order-flow data stays unavailable, never fabricated.
- No arbitrary self-modifying code, auto-promotion, auto-switching, live signal delivery, broker connection or trade execution.
- No threshold relaxation merely to increase the number of signals.
- Coverage retention is measured against an incumbent so quality improvements do not hide destructive signal starvation.
- Stop a revision loop after configured compute/time/candidate budgets, repeated equivalent failures, insufficient evidence, or no material improvement. Record the stop reason and preserve all artifacts.
- The six existing specialist roles remain distinct reviewers/experts; they are not replaced by the two machines.
- Existing family boundaries and the four family names remain intact. A new combination may serve multiple families only after separate family-specific evidence.

## Required interfaces and records

The implementation should introduce immutable records and APIs equivalent to:
- NeedReport and GET/POST /api/research/needs
- InventionJob and POST /api/research/inventor/jobs
- InventionVersion and GET /api/research/inventions/{tool_id}
- EvaluatorFeedback and POST /api/research/evaluator/feedback
- Revision lineage and GET /api/research/inventions/{tool_id}/lineage
- Orchestrated cycle and POST /api/research/autonomy/cycle (research-only, bounded, no deployment)

Every record carries created_at, scope, source snapshot IDs, provenance, schema version, actor/role, parent IDs, and immutable content hash. The orchestration endpoint must be idempotent and must never bypass preregistration or evaluator gates.

## Implementation status and acceptance criteria

The repository already contains partial building blocks: invention_lab.py, tool_invention.py, tool_evidence_evaluator.py, tool_qualification_index.py, tool_comparison_registry.py, preregistration.py, adaptive_tool_selection.py, and six specialist reviewers. These are not yet a complete always-on, bidirectional two-machine system.

This architecture is considered implemented only when:
- the detector consumes actual stored outcomes and evaluation feedback and emits evidence-backed needs;
- the inventor consumes NeedReports and evaluator feedback, composes versioned allow-listed tools and revisions, and records lineage;
- evaluator feedback is persisted and routed back to both machines;
- the full loop has bounded scheduling, idempotency, concurrency protection and immutable audit records;
- tests cover all four families, all feedback verdicts, missing data, repeated rejection, lineage, budgets, no-lookahead, no promotion and no execution;
- CI passes on the isolated branch;
- documentation and API contracts match the implemented behavior.

Until all criteria pass, describe the system as PARTIAL/RESEARCH-ONLY, not autonomous or complete.
