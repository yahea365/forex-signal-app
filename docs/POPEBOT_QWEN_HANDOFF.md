# IMI — Popebot / Qwen Consolidation Handoff

**Work branch:** `imi/popebot-qwen-workbench`  
**Baseline:** `independent-market-intelligence/bootstrap`  
**Default branch:** `main` (do not change)  
**Scope:** IMI only. ELIA QUANT and ELIA98 are strictly out of scope.

## Mission
Use this branch as the single IMI engineering workbench. Popebot is the implementation agent; Qwen/Ollama is an independent reviewer. Work from this branch only unless the Chief explicitly assigns a source branch.

## Required sequence
1. Fetch and inspect this branch; preserve the existing working tree and all uncommitted work.
2. Review each candidate source branch below against this branch. Do not blindly merge whole branch heads.
3. Select only changes that are IMI-scoped, useful, non-duplicative, and compatible with the current baseline.
4. Integrate changes in small, reviewable commits. Resolve conflicts deliberately; never overwrite newer work.
5. Run relevant tests, Android build/smoke tests, security checks, and inspect the final diff.
6. Qwen independently reviews the implementation, tests, security boundaries, and regressions.
7. Report accepted, rejected, deferred, conflicting, and unverified changes. Do not claim tests passed unless logs prove it.
8. No deployment, service restart, database migration, credential change, paid provider activation, broker connection, or live trading.

## Candidate sources to evaluate (not pre-approved merges)
- `feat/imi-live-data-signal-cards-20261224` — PR #65; signal lifecycle, quality targets, validation and reporting roadmap.
- `feat/imi-chief-led-organization-command-center` — PR #63; Chief authority, organization UI and decision ledger.
- `test/imi-android-launch-smoke-required` — PR #62; emulator launch gate and APK publication ordering.
- `imi/1.2.4-network-resilience` — PR #51; feed isolation and Android network recovery.
- `fix/imi-vps-scan-progress-and-timeout` — PR #43; VPS scan diagnostics (verify current relevance).
- `imi/ollama-local-runtime` — PR #19; local-only Qwen/Ollama adapter (verify model name and resource limits; current installed model may differ).
- `imi/operational-polish-20261224` — PR #64; review carefully because it weakens emulator smoke-test enforcement.
- `imi/security-office-external-ai-governance-2026-12-26` — PR #74; security governance proposal. Keep external AI fail-closed and do not send proprietary code or confidential IMI data externally.

## Governance constraints
- Chief is final approver for every signal, tool, and production change.
- Four signal families remain independent; AI is advisory only and cannot publish signals, alter code, add tools, or trade.
- No synthetic signals or unverified performance claims. >70% win-rate and volume targets are goals, not guarantees.
- Signal-only / paper-only. No live broker execution.
- Preserve the existing IMI runtime and data; no destructive migrations.
- Do not touch ELIA QUANT / ELIA98 files, branches, release artifacts, or runtime.

## Git hygiene / branch cleanup
The repository currently has many branches and multiple open PRs. Do not delete source branches until their useful commits have been integrated or explicitly archived and all open PR references have been reviewed. The GitHub connection used to create this workbench does not expose a branch-delete operation; perform deletion only through an authorized GitHub UI/API workflow after the owner confirms the final three-branch set.

## Completion report
Provide: exact commits integrated, files changed, tests and outcomes, Qwen findings, unresolved conflicts, and the precise list of branches safe to delete.