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

## Verified baseline comparison — 2026-12-29 (apply these dispositions)

The runtime baseline is much newer than most source PR bases. GitHub compare reports these branches as heavily diverged; do not cherry-pick their old heads or overwrite current baseline files.

- **PR #74:** baseline already has `organization_governance.SECURITY_OFFICE` and references it from `organizational.py`. The security charter has been ported to `docs/governance/IMI_SECURITY_INFORMATION_PROTECTION_AND_EXTERNAL_AI_ADMISSION.md`. Review the external-reviewer role as a missing incremental change only; do not replace the current organization manifest with the old branch version. Groq remains unapproved/unconfigured.
- **PR #65:** baseline already has `live_signal_emitter.py` with the newer pair-specific market-calendar gate and `signal_capacity.py` with capacity targets. Do not copy the older emitter or weaken calendar clearance. Ported `docs/IMI_AUTONOMOUS_ROADMAP.md` and `config/imi-14-day-objectives.json`; the roadmap was corrected to state IMI is independent of ELIA projects.
- **PR #63:** baseline already has `chief_decision_registry.py`, Chief decision/inbox APIs and the organization command model. The PR's older same-named registry is a competing schema; reconcile missing behavior only, never replace current ledger or create a second Chief registry.
- **PR #62:** baseline Android workflow already has a required emulator startup-smoke job and release dependency. Keep the existing blocking gate. Do not copy the older workflow wholesale.
- **PR #51:** old Android 1.2.4 changes are superseded by the newer baseline terminal. Inspect only discrete network recovery fixes absent from current code; preserve current package/version identity and provider provenance.
- **PR #43:** baseline `main.py` already persists scan-job state, recovers interrupted scans and exposes progress callbacks. Source adds `scan_job_state.py` and `paper_signal_emitter.py`; inspect as incremental candidates and integrate only if they improve the current durable job/paper lifecycle. Do not replace current `main.py` or copy unrelated workflow/secret changes.
- **PR #41:** baseline already contains the current `imi-android` terminal and secure API wiring; do not copy the old shell or app identity wholesale.
- **PR #19:** baseline does not contain `local_model_client.py`. The source adapter is loopback/private-service restricted and research-only, but its Compose overlay would create a second Ollama service and its example model is obsolete. Adapt the adapter to the already-installed host Ollama and exact `qwen2.5-coder:3b` model; no duplicate model container, external fallback, or signal authority.
- **PR #15:** compare against the baseline is identical; PR remains Draft. Do not merge or delete baseline.
- **PR #18:** Windows-specific bootstrap is deferred; current target is Ubuntu/VPS.
- **PR #64:** baseline already exposes contextual tool evidence/selection routes. Reject its non-blocking emulator-smoke relaxation. Keep emulator startup blocking.

Before any source branch deletion, complete full PR/branch inventory, inspect every open PR, preserve provenance and validate the final workbench. Unknown or still-useful branches stay.


## Workbench code port — 2026-12-29 (Popebot must continue from this commit)
- Ported the useful core of PR #19 into `independent_market_intelligence/app/research/local_model_client.py` and added `tests/test_local_model_client.py`.
- Adaptation is restricted to the already-existing Ollama host-gateway address `172.18.0.1:11434` (plus loopback), with the installed model `qwen2.5-coder:3b`; the obsolete example model and duplicate Ollama Compose service were not copied.
- The adapter verifies the manifest SHA-256, requires evidence-only/no-signal constraints, rejects raw-price manifests, enforces a strict JSON advisory response, and has no external fallback or trading authority.
- Commits: adapter `6c227577287327b13b4591266772fd40f83141ab`; tests `f5b66203c2642cc75699ddbc62ff951c4a68f4b9`.
- **Still required from Popebot:** inspect current independent-AI routing and specialist contract; wire this adapter into the existing advisory/review path without creating a second provider gateway or bypassing provider allowlists/Chief; add integration tests; run the complete backend and Android/WebView suites. Do not claim this adapter is operationally integrated until those tests pass.
- PR #43 code was reviewed selectively. Do not port its paper-signal emitter (it can create mechanical cards from diagnostic scores without the existing full validation/cost gates) or replace the baseline durable scan implementation. Revisit only specific stale-job/progress improvements that can be proven missing from current baseline.


## Execution update — 2026-12-29

- ThePopebot CLI 1.2.82 is installed and a disposable `init --no-managed` scaffold/audit succeeded (41 files match package templates). The generated temporary `.env` was deleted and no secret was persisted.
- Rootless Docker/Compose are available; the runner is not in the `docker` group. No Compose stack, event-handler, webhook, or agent coding task was started.
- The runner runtime environment has no configured public `APP_URL`, GitHub App/repository credential, persistent `AUTH_SECRET`, coding-agent backend/model, or Ollama URL. Secret values were not read or exposed.
- A live local-Qwen inference smoke succeeded, but this is not evidence that Popebot executed a coding task.
- **Owner blocker:** configure a public HTTPS `APP_URL` (preferably Cloudflare Tunnel) and a least-privilege GitHub App installation credential/webhook secret through secure storage. Then run the setup wizard and test a harmless read-only task. No raw tokens in chat; no paid provider.
- The canonical app development branch is `imi/popebot-qwen-workbench`; do not push to/merge into `main` or `independent-market-intelligence/bootstrap`. Chief approval, no-live-trading, and no agent signal publication remain mandatory.
