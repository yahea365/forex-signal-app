# IMI Organization Operating Model — 2026-12-24

## Purpose
Implement the Independent Market Intelligence (IMI) lab as a single research organization with one chief decision authority, four specialized signal families, a fifth independent AI candidate family, an invention laboratory, and auditable nightly/weekly quality cycles. This document is a product/engineering acceptance contract, not evidence that every workflow or provider is live.

## Organization and authority
- Chief executive research director is the only final approver for organization-level candidate publication and tool/method promotion.
- Four family managers own their family analysis, evidence pack, candidate review, and risk/exit proposal:
  - SCALP — green identity; short-horizon market microstructure, price action, momentum, multi-timeframe context, event risk and execution-cost-aware exits.
  - SWING — blue identity; multi-session structure, trend/wave context, support/resistance, macro/news context and wider invalidation.
  - MULTI_DAY — violet identity; daily/weekly structure, regime, fundamentals, scheduled events, holding-cost and structural targets.
  - FUTURE_TURNING_POINT — amber identity; reversal/transition hypotheses, wave/cycle structure, divergence, regime shift, macro/index context and explicit invalidation.
- Family manager may recommend but may not publish organization-approved output without the chief's recorded decision.
- Independent AI is a fifth candidate-generating/advisory family, not a fifth horizon with chief authority. It produces four horizon-specific candidate variants and advises every manager, the chief, needs detector, inventor and evaluator. AI candidates retain an AI INDEX badge and route directly to the chief inbox. The AI model itself cannot approve or promote its own candidate.

## Candidate and chief decision contract
Every candidate must carry stable candidate/session IDs, origin/family, symbol, timeframe, direction, created/as-of/expiry timestamps, source/provider and freshness, source snapshot ID plus checksum, news/event IDs where relevant, evidence and counter-evidence, thesis, limitations, and risk/exit hypothesis. A publishable signal card must show Entry, SL/invalidation, TP1, TP2, TP3, source lineage, family or AI index, manager recommendation, chief decision ID, and the decision timestamp. Missing or inconsistent evidence results in HOLD/REQUEST_EVIDENCE, never invented prices or silent acceptance.

Chief decisions are append-only and include candidate ID, origin, APPROVE/REJECT/REQUEST_EVIDENCE, evidence references, rationale, actor, and timestamp. Only APPROVE may create a chief-approved research output. Chief approval is not broker authorization; trading and broker routing remain disabled unless a separately governed, tested and explicitly approved milestone changes that policy.

## Invention and tool promotion
1. Needs detector records the originating manager/chief, failure mode, family/pair/timeframe/session/event segment, supporting outcome records, desired measurable improvement and constraints.
2. Inventor creates a versioned, uniquely identified tool/indicator/model/science proposal with falsifiable hypotheses, data requirements, source code or specification, risk/limitations and test plan.
3. Independent evaluator runs reproducible tests with immutable snapshot lineage, chronological train/test separation, purging where applicable, no look-ahead, costs, sample-size adequacy, multiple-testing correction and out-of-sample results.
4. Evaluation receipt is immutable and records PASS/FAIL/INSUFFICIENT_EVIDENCE, metrics, uncertainty, limitations, evaluator version and evidence hashes.
5. Chief alone approves or rejects promotion. Approved tools receive a versioned registry ID; manager routing rules may specialize by family + pair + timeframe + session ID + news/event ID + market regime only where sample and out-of-sample evidence supports it. Segment performance remains descriptive until scientifically validated.

## Market intelligence and signal-card UI
- Premium mobile-first Android/PWA terminal, dark quant theme, clear navigation, role/family color coding, keyboard/accessibility focus, responsive cards, loading/error/empty states, and no fabricated data.
- Market pages show multi-timeframe candles (at least M5, M15, H1, H4, D1 when source supports them), DXY level/chart, market quotes, macro/news items and calendar events. Each record displays provider/source, source ID, published timestamp, received timestamp, freshness/license status and any failure state.
- Signal cards distinguish BUY, SELL, WAIT, AI INDEX, family, chief-approved vs pending, and display time, pair, timeframe, entry, stop, all three targets, evidence/source lineage, candidate ID and chief decision ID.
- Chief room includes inbox, candidate evidence view, approve/reject/request evidence controls, rationale input, append-only decision ledger, and approved research-output ledger.
- Family pages expose manager role, specialist tools, scan/analysis status, candidate queue, independent report, and family-specific risk/exit plan.
- Invention lab exposes need intake, invention registry, evaluation receipts, chief promotion decision and versioned tool registry.
- Reports room exposes nightly and weekly reports, family/tool/segment outcomes, weaknesses, recommended corrective action, chief's action and action status.

## Quality cycles and reporting
- Nightly audit: 22:30 Europe/Berlin by default, configurable via IMI_AUDIT_HOUR, IMI_AUDIT_MINUTE and IMI_TIMEZONE. Review matured outcomes, pending/unknown outcomes, costs, family and tool performance, pair/session/regime/news segments, data provenance, candidate evidence and invention/evaluation activity. Persist append-only report and notify/show the chief in the report room. Failed/skipped scheduler stages must be visible, not presented as completed.
- Weekly quality office: independent whole-organization review, persisted report and chief notification; identify recurring failures, data/AI availability, evidence quality, outcome calibration, tool promotion/deprecation, process compliance and corrective actions.
- Corrective actions are recorded with owner, scope, rationale, due time, affected tool/family version, evidence, status and subsequent effectiveness check.

## Truthfulness, safety and release gates
- Do not display a live connected AI/provider state unless a real provider request and response are evidenced in runtime diagnostics. Configured credentials alone are not a successful connection.
- No fake quotes, candles, news, IDs, signal prices, win rates, confidence scores, or completed audits.
- Separate descriptive observed win rate from calibrated, cost-adjusted, out-of-sample expectancy and statistical validity.
- Free public feeds may be used for development only when their actual terms, coverage, freshness and reliability are documented. Do not imply licensed institutional-grade coverage from free sources.
- Research approval and Android UI output do not enable real trading. No broker order path, live execution or auto-trading in this milestone.
- Release gates: backend tests; API contract/integration tests; real feed and external-AI connectivity diagnostics; scheduler/report persistence test; Android build; APK signature/package/version audit; install and cold-start on a real device; authenticated end-to-end chief review; and clear remaining blockers.

## Existing implementation map (verify at runtime)
- Professional terminal: `app/professional_terminal.html`
- Chief decision, organization manifest and family/team APIs: `app/research/organizational_api.py`
- Independent AI candidate family and generation: `app/research/independent_ai_family.py`, `app/research/independent_ai_generator.py`
- Invention/evaluation registries: `app/research/invention_registry.py`, `app/research/invention_evaluation_registry.py`
- Nightly and weekly orchestration: `app/core/scheduler.py`, `app/audit/daily.py`
- Market data clients: `app/data/free_public_api.py`, `app/data/provider_client.py`
- Android online wrapper: `android-offline-shell/`

This acceptance contract must be checked against runtime routes, tests, provider diagnostics, and APK behavior before declaring any item complete.
