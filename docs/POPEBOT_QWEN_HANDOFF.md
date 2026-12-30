# IMI — Single-Branch Consolidation Handoff

**ONLY integration branch:** imi/popebot-qwen-workbench
**Baseline:** independent-market-intelligence/bootstrap
**Default branch:** main (protected; do not change)
**Owner:** Chief / project owner
**Implementer:** Popebot
**Independent reviewer:** Qwen/Ollama (read-only)

## Mission
Consolidate all useful, non-duplicative IMI improvements into this one integration branch. Popebot performs implementation and tests. Qwen independently reviews the resulting diff and evidence. Do not merge divergent branch heads wholesale; several candidate PRs are based on old baseline SHAs and GitHub reports them non-mergeable. Port useful commits/file-level changes and resolve overlaps deliberately.

## Task files
- Popebot implementation order: docs/IMI_COMPLETION_MASTER_TASK_POPEBOT.md
- Qwen independent review order: docs/IMI_COMPLETION_MASTER_TASK_QWEN.md
- Branch and PR inventory: docs/IMI_BRANCH_CONSOLIDATION_STATUS.md
- Runner preflight: .github/workflows/imi-popebot-qwen-preflight.yml
- Research roadmap: docs/IMI_AUTONOMOUS_ROADMAP.md
- Machine-readable 14-day objectives: config/imi-14-day-objectives.json
- Security and external-AI admission charter: docs/governance/IMI_SECURITY_INFORMATION_PROTECTION_AND_EXTERNAL_AI_ADMISSION.md

## Source queue
- Already merged into baseline; verify and do not duplicate: PR #89 (pair-specific market calendar/session fail-closed gate), #90 (Chief/Qwen inbox test), #88 (GitHub CLI and ThePopebot CLI user-scope bootstrap), #86 (current WebView regression suite).
- Candidate integrations: PR #74 security office; #65 real-data signal emitter and append-only lifecycle; #63 Chief command center and decision ledger; #62 mandatory emulator install/launch gate; #51 network/feed resilience; #43 scan progress and stale-job recovery; #41 native Android shell; #19 loopback Ollama adapter; #15 four-family research dashboard.
- Defer unless justified: PR #18 Windows VPS bootstrap.
- Selectively inspect PR #64 tool routing, but reject its non-blocking emulator-smoke relaxation. PR #62 launch gate must remain blocking.
- Popebot must discover and inspect every additional IMI branch and open PR, including paper lifecycle, live data adapters, WebView fixes, VPS fixes and calendar/session work.

## Runner discovery — verified 2026-12-29
- Dedicated Actions runner: `IMI-RUNNER`; machine/short hostname: `azar`; execution user: `imi-runner`.
- Successful workbench preflight run #9: `52461052893`, checkout SHA `887a990ebc77cc8b61c56ba72ef35307ea0393ce`. Checkout identity, CLI inspection, Docker and Ollama checks passed.
- ThePopebot CLI: `$HOME/.local/bin/thepopebot`, npm package `1.2.82`. Its help lists project setup/admin commands; this preflight did not establish a running agent service or launch an implementation task.
- Docker Engine available; Docker Compose `v2.35.1`.
- Ollama reachable from the Runner at `http://172.18.0.1:11434`; exact model `qwen2.5-coder:3b` confirmed. The Runner's own `127.0.0.1:11434` is not the host Ollama endpoint.
- Preflight is read-only; it did not run inference, modify runtime files, deploy, restart services, or change databases.
- Never run git reset/clean on the persistent VPS checkout. Use a disposable worktree/clone and preserve all pre-existing user data.
## Required execution order
1. Verify runner, Popebot CLI, Docker/Compose, Ollama model, current workbench and baseline SHAs.
2. Inventory all source branches, PRs, commits, patches, changed files, checks and PR states.
3. Port useful, non-duplicative IMI changes into this branch with separate provenance commits.
4. Preserve Chief final approval, four independent signal families, advisory-only Qwen, no fabricated signals/performance, and paper-only trading.
5. Preserve strict Android emulator install/launch as a blocking APK publication gate.
6. Run backend tests, security/contracts, compile checks, Android build, WebView/Playwright and emulator install/launch where supported. Record exact outcomes.
7. Qwen independently reviews final source diff, test logs, security and governance; Popebot fixes findings and reruns affected checks.
8. Only after useful changes are integrated and verified, close/retarget obsolete PRs and delete redundant IMI source branches. Verify the final remote branch list. Do not delete unknown, protected or active references.
9. Update the inventory and this handoff with accepted/rejected/deferred items, exact SHAs, tests, deleted and preserved branches.

## Strict boundaries
- IMI only. Never touch ELIA QUANT, ELIA98, ELIA65/YK65 branches, APKs, packages, runtime or data.
- No live trading, broker orders, external provider activation, paid service, production deployment, service restart, credential change, destructive migration/reset, database wipe or secret disclosure.
- Chief alone approves signals, new tools and production changes. Qwen cannot publish signals, modify code/config/tools or trade.
- Four families: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT. Qwen/Ollama is advisory fifth family.
- $100 paper balance and 0.01 lot preference; paper mode remains behind Chief approval.
- Preserve existing data, runtime and user changes. No unsupported performance or test claims.

## Completion receipt
Consolidated commit SHAs; exact source PRs/commits integrated; rejected/deferred sources and reasons; changed files; test commands and actual counts; APK/emulator evidence; Qwen review result; deleted/preserved branch names; unresolved blockers. No claim of completion while any required evidence or cleanup remains missing.

## Verified execution receipt — 2026-12-29

### GitHub / CI
- Canonical branch: `imi/popebot-qwen-workbench`; 66 commits ahead, 0 behind the protected bootstrap; PR #93 is Draft/open/mergeable.
- Workbench CI run 3872: **1,224 passed, 1 warning**; workflow syntax, dependency audit, compileall, shell/JS syntax, Compose, container image build, hardened-container smoke, and source archive checks passed. Secret-history scan 286 also passed on the same commit.
- PR #62 was closed as superseded by the newer required Android startup-smoke pipeline; its source branch was not deleted. All other source branches remain preserved. No changes to main, bootstrap, or ELIA/YK65.

### Popebot
- CLI 1.2.82 installed; disposable scaffold and template audit passed (41 files match).
- Docker/Compose rootless mode verified; runner is not in the docker group.
- No persistent Popebot service, webhook, or coding task was launched. No persistent setup variables or GitHub credentials were present in the runner runtime environment.
- Activation requires the owner's public HTTPS `APP_URL` and least-privilege GitHub App installation credentials/webhook secret. Do not send tokens in chat; add them through secure secret storage.

### Qwen
- Live local adapter inference succeeded with `qwen2.5-coder:3b`.
- Market-advisory run 52474221802 completed: 4 verified BiQuote snapshots; 1 SCALP/M5 USDJPY candidate delivered to Chief (`IAI-cd9ee580fc0b4aa68a3a5df34c30a1d3`, `PENDING_CHIEF_REVIEW)); 3 horizons deferred by resource guard; 0 failed requests.
- No signal publication, broker execution, or live trading. A temporary loopback proxy was job-scoped and did not widen the persistent egress allowlist.
- Qwen engineering review remains a smoke-tested adapter, not yet a full Popebot code-review cycle.

### Outstanding completion gates
Persistent Popebot activation and an actual harmless coding task; Qwen engineering review of Popebot's PR; selective review of all remaining IMI branches/PRs; resource-safe completion of deferred Qwen horizons in the next approved weekly cycle. No branch deletion or protected-branch merge is authorized by this receipt.
