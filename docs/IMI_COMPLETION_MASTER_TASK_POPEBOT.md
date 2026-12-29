# IMI — POPEBOT IMPLEMENTATION ORDER

Repository: yahea365/forex-signal-app
ONLY integration branch: imi/popebot-qwen-workbench
Runtime baseline: independent-market-intelligence/bootstrap
Owner: Chief / project owner. Implementer: Popebot. Independent reviewer: Qwen/Ollama.

## Mission — execute, do not write another roadmap
Consolidate all useful, non-duplicative IMI improvements from the source branches and open PRs below into this branch. Reconcile against the latest baseline. Then run the full relevant test suite and prepare a verified result for Qwen. Do not merge PR heads wholesale: several are stale/divergent and GitHub reports them non-mergeable. Cherry-pick useful commits or port file-level changes, resolving overlaps against the newest source.

## Source queue
- PR #89 merged: pair-specific fail-closed market calendar/session gate. Verify present in baseline; do not duplicate.
- PR #90 merged: deterministic Chief/Qwen inbox test. Verify present; do not duplicate.
- PR #88 merged: user-scoped GitHub CLI + ThePopebot CLI bootstrap. Verify actual runtime capability; CLI install is not proof Docker-backed Popebot service works.
- PR #86 merged: current Android WebView regression suite. Verify and preserve.
- PR #74 / imi/security-office-external-ai-governance-2026-12-26: integrate security office, classification, fail-closed egress and sanitized external-review governance. No external provider activation.
- PR #65 / feat/imi-live-data-signal-cards-20261224: selectively integrate real-data signal emitter, append-only persistence, provenance, idempotency, scan wiring, quality objectives and roadmap. Preserve no-fabrication, no-performance-claim, Chief gate and no-broker rules.
- PR #63 / feat/imi-chief-led-organization-command-center: integrate Chief authority, four independent family reporting, advisory AI and append-only decision ledger. Reconcile with more complete existing organization implementation; no duplicate parallel systems.
- PR #62 / fix/imi-android-launch-smoke-required: enforce emulator install/launch success before APK publication. Keep it blocking.
- PR #51 / imi/1.2.4-network-resilience: integrate per-route feed isolation, bounded network recovery and correct provenance only if newer/better than baseline.
- PR #43 / fix/imi-vps-scan-progress-and-timeout: integrate durable scan progress and stale-job recovery only after reviewing all 35 commits and workflow changes. Do not copy unrelated Android secret injection or broaden workflow triggers.
- PR #41 native Android shell: review security allowlist, UX, API wiring and build; port only useful compatible pieces after comparing current Android 1.4.4 implementation.
- PR #19 / imi/ollama-local-runtime: integrate loopback-only Ollama adapter and tests; no public endpoint or external fallback.
- PR #15 four-family research dashboard: inspect all latest commits; large draft may contain already-present baseline improvements. Select only missing, useful, non-duplicative code.
- PR #18 Windows bootstrap: defer unless a concrete IMI requirement justifies it; active deployment target is Ubuntu/VPS.
- PR #64: selectively review tool-routing improvements. Reject its non-blocking emulator-smoke relaxation; PR #62's successful launch gate remains mandatory.
- Also inspect all other IMI-scoped branches and open PRs, including fail-closed calendar, Android terminal, paper-signal lifecycle, live-data adapters, VPS fixes and WebView repairs. Detect duplicates and superseded branches.

## Required procedure
1. Inspect runner identity, Popebot CLI help/version/package metadata, Docker/Compose availability, Qwen/Ollama endpoint/model, repository state and available permissions. Preserve all pre-existing work; never run reset/clean.
2. Establish current baseline SHA and this branch SHA. Create a safe worktree for this branch; do not overwrite the VPS runtime checkout or its dirty files.
3. Build a branch/PR/commit inventory. Record source SHA, target/base SHA, changed files, checks and open PR state.
4. Port only useful changes into this branch. Keep each logical integration in a separate commit and record source PR/commit provenance.
5. Keep strict emulator launch as a blocking APK publication gate. Keep all secrets out of build artifacts and APK source.
6. Run backend unit/integration/security/contract tests, Python compile, Android build, WebView/Playwright tests and emulator install/launch where supported. Record exact commands and pass/fail.
7. Request Qwen's independent read-only review of the final diff and logs. Fix material findings and rerun affected tests.
8. Only after integration and validation, close or retarget obsolete PRs as appropriate, then delete redundant IMI source branches. Preserve this integration branch, baseline, default branch, all ELIA references and any uncertain/active branch. Verify remote inventory after cleanup.
9. Update POPEBOT_QWEN_HANDOFF.md and both master task files with exact accepted/rejected/deferred list, SHAs, tests and deleted/preserved branches.

## Strict exclusions
- IMI paths only. Never touch ELIA QUANT, ELIA98, ELIA65/YK65 branches, APKs, packages, runtime or data.
- No live trading, broker orders, external provider activation, paid service, production deploy, service restart, credential change, destructive migration/reset, database wipe or secret disclosure.
- Preserve all existing data and user changes.
- Chief alone approves signals, new tools and production changes. Qwen is advisory only.
- Four families: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT. Qwen/Ollama is advisory fifth family, not a signal publisher or code editor.
- $100 paper balance and 0.01 lot preference only; paper mode remains gated by Chief approval.
- Never fabricate prices, signals, results, tests or win rates.

## Completion receipt
Commit SHAs; exact source PRs/commits integrated; rejected/deferred sources and reasons; changed files; test commands and actual counts; APK/emulator evidence; Qwen review result; deleted and preserved branches; blockers. No claim of completion without evidence.