# IMI Integrated Troubleshooting & Repair Baseline
**Date:** 2026-12-27
**Charter:** IMI-CHARTER-2026-001
**Branch:** independent-market-intelligence/bootstrap
**Audit mode:** Independent assistant review; NOT the Qwen audit
**Purpose:** Freeze a factual baseline before sequential, non-overlapping repair work. This file records verified failures and prior CI evidence; it does not claim the entire repository or VPS has been line-by-line audited.

## User instruction
Perform troubleshooting and repair as one coordinated, sequential process; avoid overlapping changes, partial deployments, fabricated signals, and premature completion claims. Preserve the approved charter and all existing approved components. No ELIA QUANT changes. QWEN + Ollama remain the fifth advisory family, but Qwen is not the auditor for this work. Live trading and signal publication remain disabled unless separately authorized and validated.

## Evidence available at baseline
- Repository branch: `independent-market-intelligence/bootstrap`.
- Reviewed code includes `app/research/signal_capacity.py` and `tests/test_signal_capacity.py`; capacity targets are SCALP 15–20/day, SWING 1–3/day, MULTI_DAY 1/day, and FUTURE TURNING POINT is event-driven with no quota. These are goals, not guaranteed outputs.
- Latest reported GitHub Python test result for commit `7b7a37cd716f97a1af2fdfca8b73341b426bcdab`: 1102 passed, 1 warning, 61.32 seconds. Compile/syntax and packaging checks reportedly passed. This is not a proof of runtime readiness or full scientific validation.
- External AI smoke in the same reported workflow failed: `UNAVAILABLE`, `HTTPError`, exit code 2.
- VPS runtime validation reported BiQuote completed-candle timestamp stale or invalid/future. Four family scans (EURUSD SCALP M5, SWING M15, MULTI_DAY H1, FUTURE_TURNING_POINT D1) failed closed with `ProviderNotConfigured` / stale timestamp evidence; zero scans completed.
- Signal plan reported zero active and four `no_signal`; execution disabled pending separately validated demo bridge. This fail-closed behavior is safer than fabricated output and must remain.
- An independent AI generator reported successful model call using Groq `openai/gpt-oss-120b`, but cost model was `NOT_CONFIGURED`; cost/usage governance needs resolution before relying on it operationally.
- Prior infrastructure context reports 35 SQLite databases despite PostgreSQL and Redis being installed; actual application migration/usage and consistency remain unverified. Backup context reported local backups but offsite backup not configured.
- The user’s VPS is a self-hosted GitHub Runner environment. The assistant does not have a direct interactive VPS shell in this session; GitHub repository operations and available runner workflows are distinct from direct server administration.

## Required sequential repair gates
1. Freeze exact branch/HEAD, workflow runs, working-tree/deployment state; avoid starting overlapping audit or deployment jobs.
2. Inventory all source, configuration, workflows, runtime services, data stores, secrets handling, and charter obligations; map actual call paths and dependencies.
3. Fix data-provider configuration, timestamp/timezone validation, freshness policy, and deterministic provider tests. Keep scans fail-closed until trustworthy candles pass.
4. Fix and verify external AI connectivity, timeout/error handling, retry/circuit-breaker policy, privacy controls, and cost model. AI remains advisory.
5. Verify Chief approval is enforced end-to-end for candidate signals and tools; ensure append-only decision/evidence records and no bypass paths.
6. Verify all four families have independent, evidence-based research paths and report output; no synthetic quota fillers.
7. Validate scientific/OOS/calibration/cost methodology and paper-trade fills, spread, slippage, commissions, and ledger reconciliation. Do not claim >70% win rate without independent evidence.
8. Verify PostgreSQL/Redis usage, SQLite migration/retention, schema compatibility, backups/restore, and offsite strategy before any migration or deletion.
9. Verify security/protective office, secrets, network exposure, audit logs, least privilege, service health, schedules, report delivery, and IMI/ELIA separation.
10. Run tests in a non-overlapping sequence: unit → integration → workflow/package → isolated runtime smoke → read-only VPS verification; then publish one consolidated evidence report and stop short of live trading unless separately approved.

## Exit criteria
- All identified blockers are either fixed and proven by reproducible checks, or explicitly marked blocked with exact evidence and a safe next action.
- No silent data fallback, fabricated signal, unapproved tool, live-trading activation, ELIA change, or Qwen audit substitution.
- Report exact commit, tests, runtime evidence, unresolved risks, and deployment status. Do not label the system “100% ready” merely because unit tests pass.
