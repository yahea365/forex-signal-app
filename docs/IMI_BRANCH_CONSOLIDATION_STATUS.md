# IMI branch consolidation status

- Integration branch: imi/popebot-qwen-workbench
- Baseline: independent-market-intelligence/bootstrap
- Default branch main: protected; do not change.
- Last known integration branch commit: d322cd22c4f5cd9b493d7a82a4b4dd1ad2ab6395
- Popebot task: docs/IMI_COMPLETION_MASTER_TASK_POPEBOT.md
- Qwen task: docs/IMI_COMPLETION_MASTER_TASK_QWEN.md
- Shared handoff: docs/POPEBOT_QWEN_HANDOFF.md

## Source review queue

| PR | Branch | Disposition |
|---|---|---|
| #89 | merged | Verify calendar/session fail-closed implementation in baseline; do not duplicate |
| #90 | merged | Verify deterministic Chief/Qwen inbox test in baseline; do not duplicate |
| #88 | merged | Verify Popebot CLI bootstrap and actual runner capability |
| #86 | merged | Verify current WebView regression suite in baseline |
| #74 | imi/security-office-external-ai-governance-2026-12-26 | Candidate: security office and fail-closed data-egress governance |
| #65 | feat/imi-live-data-signal-cards-20261224 | Candidate: real-data signal emitter, append-only lifecycle, provenance and capacity roadmap |
| #63 | feat/imi-chief-led-organization-command-center | Candidate: Chief governance and decision ledger; reconcile with existing organization code |
| #62 | fix/imi-android-launch-smoke-required | Candidate: mandatory emulator install/launch gate; preserve as blocking |
| #51 | imi/1.2.4-network-resilience | Candidate: per-route feed isolation and Android recovery |
| #43 | fix/imi-vps-scan-progress-and-timeout | Candidate: scan progress/stale-job recovery; inspect all commits and reject unrelated secret/workflow changes |
| #41 | native Android shell PR | Candidate only after security/API and current Android 1.4.4 comparison |
| #19 | imi/ollama-local-runtime | Candidate: loopback-only Ollama adapter |
| #15 | four-family research dashboard | Large draft; inspect latest commits and port only missing improvements |
| #18 | Windows VPS bootstrap | Defer unless concrete requirement exists |
| #64 | operational polish | Selective review; reject emulator smoke-test relaxation |

## Verified facts / blockers

- PRs #89, #90 and #88 are already merged to the baseline branch. Verify their code before porting anything.
- Candidate PRs above are based on older/different baseline SHAs; GitHub reports several as non-mergeable. Do not merge whole heads blindly.
- The previous issue-comment Popebot inspection failed before CLI inspection because its runner verification expected a different host identity. Actual Actions runner machine name is azar; use hostname -s and verify imi-runner.
- The workbench runner preflight must checkout the exact workbench SHA before reading docs or git metadata.
- Popebot CLI package installation does not prove a running Popebot service. Check Docker/Compose and actual CLI help/version.
- No branch cleanup has been performed. No candidate branch may be deleted until its useful work is integrated, PR handling is complete, and remote inventory is verified.

## Required end state

One active IMI engineering integration branch: imi/popebot-qwen-workbench. Preserve main, independent-market-intelligence/bootstrap, and all ELIA QUANT / ELIA98 / YK65 references. Do not deploy, restart services, migrate databases, alter credentials, activate paid/external providers, or enable live trading.

## Runner preflight retry — 2026-12-29

- Runner identity verified: user `imi-runner`, host `azar`, runner `IMI-RUNNER`.
- Exact workbench checkout verified at commit `25f29fb2bb2a5c6aab3136f933f775ed1972f0d5`.
- ThePopebot CLI is installed at `$HOME/.local/bin/thepopebot`, npm package `thepopebot@1.2.82`.
- Preflight run `52460714346` stopped because `thepopebot --help` prints usage but exits with status 1 under `set -euo pipefail`; Docker and Ollama checks were consequently skipped.
- Workflow correction committed as `ae87338f81d6df234088c284ae02fbbdf92ac92c`: capture the help exit status and continue to Docker/Ollama checks for status 0 or 1.
- This correction is not yet a verified successful rerun. No Popebot agent has been launched; no source branch has been consolidated or deleted.


## Runner preflight — verified success

- Successful run: `52461052893` (workflow run #9), exact checkout `887a990ebc77cc8b61c56ba72ef35307ea0393ce`.
- Runner identity: `imi-runner` on `azar`; workbench checkout and task documents verified.
- Popebot CLI: `$HOME/.local/bin/thepopebot`, package `1.2.82`; CLI help captured. This confirms CLI availability only, not a configured Popebot agent/service or an executed task.
- Docker Engine: available; Docker Compose `v2.35.1`.
- Ollama reachable from the Runner through host gateway `172.18.0.1:11434`; exact model `qwen2.5-coder:3b` confirmed.
- Preflight is read-only. No Popebot agent was launched, no Qwen inference was performed, no source PR changes were consolidated, and no branches were deleted.


## Source comparison findings — 2026-12-29

- Inventory: 74 branches matched the `imi` branch-name query; the next page was empty. This is a name-scoped inventory, not proof that unrelated naming patterns contain no IMI work.
- Baseline is newer than most PR heads (many source branches are hundreds of commits behind and diverged); no full-head merges are safe.
- Baseline verified present: `live_signal_emitter.py` with calendar gate; `signal_capacity.py`; `chief_decision_registry.py`; `organizational_api.py`; `organization_governance.py` with SIPO mandate; durable scan-job state/restart recovery/progress callback in `main.py`; contextual tool evidence APIs; Android startup smoke and release dependency.
- Missing from baseline at inspected paths: PR #43 `scan_job_state.py`, `paper_signal_emitter.py`; PR #19 `local_model_client.py`; PR #65 roadmap and objectives config (now ported); PR #74 security charter (now ported).
- PR #15 branch compares identical to baseline. PR #62 strict launch gate is already represented by the newer baseline workflow. PR #63 registry and PR #65 emitter are older than current baseline and must not overwrite it.
- No source PR code has yet been cherry-picked. No source branch has been deleted. PR #15 and other open PRs remain open pending agent review/decision.
- Workbench commits for new material: `e34bba40219e6bf752cb56d8b965ff5c397f4173` (roadmap), `8c47e4935912fe105312aeb57dd54733c59bd85c` (objectives), `b9c5ecd73b2b34575f1cb02d55ccf1017c48c31b` (SIPO charter).


## Current workbench checkpoint

- Current branch head before this receipt: `e3a922baf79cf4c3930682e933d805cd75fb7d33`.
- Workbench is `21` commits ahead of and `0` commits behind `independent-market-intelligence/bootstrap`.
- Latest completed preflight: run `52461510183` (#14), conclusion `success`, exact SHA `e3a922baf79cf4c3930682e933d805cd75fb7d33`.
- Current branch additions are task/handoff/workflow documentation, roadmap, objectives config and SIPO charter. No application source-code PR changes have yet been ported; no source branches have been deleted. This distinction is intentional and remains an open completion blocker.


## Exact IMI-name branch inventory (2026-12-29)

Search query: `imi`; first page returned all matches and the continuation page was empty. These branches remain present; none was deleted:

- `imi/add-webview-navigation-regression-tests-20261228`
- `imi/ai-evidence-index-no-broker-20261223`
- `imi/android-apk-delivery-20261223`
- `imi/biquote-live-market-terminal`
- `imi/bound-yahoo-feed-probe`
- `imi/deploy-qwen-resource-deferral-20261228`
- `imi/diagnose-vps-shadow-startup`
- `imi/engineering-tools-bootstrap-20261228`
- `imi/external-ai-vps-operationalization`
- `imi/fix-biquote-scheduler-test`
- `imi/fix-groq-runtime-route-config`
- `imi/fix-host-deploy-approval-gates-2026-12-27`
- `imi/fix-live-signals-premium-terminal-20261223`
- `imi/fix-vps-runner-validation`
- `imi/fix-vps-scan-timer-env`
- `imi/fix-webview-html-navigation-final-20261228`
- `imi/fix-webview-html-truncation-current-20261228`
- `imi/fix-webview-html-truncation-current-v2-20261228`
- `imi/free-public-data`
- `imi/free-public-data-only`
- `imi/full-audit-remediation-20261226`
- `imi/gate-external-ai-cost-approval`
- `imi/groq-specialist-provider`
- `imi/live-data-vendor-adapters`
- `imi/ollama-local-runtime`
- `imi/operational-polish-20261224`
- `imi/operational-signals-paper-20261227`
- `imi/paper-portfolio-lifecycle-20261227`
- `imi/popebot-qwen-workbench`
- `imi/portable-vps-install-copy`
- `imi/release-runner-for-deploy`
- `imi/release-vps-runner-2`
- `imi/remediation-2026-12-27`
- `imi/reuse-fresh-scan-validation`
- `imi/scan-subset-validation-fix`
- `imi/security-office-external-ai-governance-2026-12-26`
- `imi/test-bounded-scanner-window`
- `imi/thepopebot-vps-preflight-20261228`
- `imi/trigger-vps-runner-validation-on-bootstrap`
- `imi/verify-live-signal-generation`
- `imi/vps-runtime-health-fix-20261223`
- `imi/windows-vps-bootstrap-hardening-20261222`
- `imi/1.2.4-network-resilience`
- `imi-android-startup-black-screen-fix-20261226`
- `imi-android-webview-diagnostics-20261226`
- `imi-candidate-feed-vps-smokecheck-20261223`
- `imi-complete-subframe-terminal-20261226`
- `imi-cron-deploy-restart-runtime-20261223`
- `imi-deploy-cron-fallback-verify-20261223`
- `imi-deploy-health-readiness-separate-20261223`
- `imi-deploy-verify-health-only-20261223`
- `imi-inapp-research-signal-feed-20261223`
- `imi-installer-readiness-auth-fix-20261223`
- `imi-professional-terminal-v1`
- `imi-safe-invention-compiler`
- `imi-safe-invention-compiler-final`
- `imi-safe-invention-compiler-v2`
- `imi-vps-import-cwd-fix-20261223`
- `imi-vps-import-path-fix-20261223`
- `imi-vps-readiness-auth-fix-20261223`
- `imi-vps-runtime-health-fix-20261223`
- `chore/imi-workflow-dispatch-discovery`
- `feat/imi-chief-led-organization-command-center`
- `feat/imi-fail-closed-market-calendar-gate-20261228`
- `feat/imi-full-android-terminal-biquote-signals`
- `feat/imi-live-data-signal-cards-20261224`
- `feat/imi-paper-signal-cards`
- `feat/imi-premium-quant-terminal`
- `fix/imi-android-chief-qwen-audit-report-test-20261228`
- `fix/imi-android-launch-smoke-required`
- `fix/imi-android-network-queue-1.2.3`
- `fix/imi-vps-scan-progress-and-timeout`
- `qa/imi-android-startup-1-3-1`
- `test/imi-android-launch-smoke-required`


## Final checkpoint for agent handoff

- Branch head: `cac0973c38941df36a3ed9c10ea0316f4cb2ade4`.
- Runner preflight run #16: `52461660105`, completed `success` on this exact SHA.
- All 74 IMI-name branches are inventoried above; zero branches deleted.
- Agent task documents and supporting roadmap/config/security charter are committed on the integration branch.
- Application-source consolidation, full code test suite, Qwen inference/review and branch cleanup remain pending. The current CLI preflight proves Popebot CLI installation, not that an autonomous Popebot implementation task was launched.


## Actual source-code port checkpoint — 2026-12-29
- New adapter: `independent_market_intelligence/app/research/local_model_client.py` — commit `6c227577287327b13b4591266772fd40f83141ab`.
- New tests: `independent_market_intelligence/tests/test_local_model_client.py` — commit `f5b66203c2642cc75699ddbc62ff951c4a68f4b9`.
- Popebot implementation order updated: `53388b466492fa9d7281d651804d57dccb1606db`.
- Qwen independent audit order updated: `ba746d02ad0745362e0d924d89dcea938f6f7fe0`.
- Source: PR #19, selectively adapted to existing host Ollama at `172.18.0.1:11434` and installed model `qwen2.5-coder:3b`. No second Ollama container or external fallback.
- PR #43's paper-signal emitter was rejected from this consolidation because it creates unvalidated mechanical paper cards outside the complete existing cost/risk approval path. Its older scan implementation does not replace the newer baseline durable scan state.
- This is a source-code port, not a test-pass claim. Popebot integration into the existing advisory route, full tests, Qwen review, and safe branch cleanup remain pending. No source branch has been deleted.

 
## Execution evidence — 2026-12-29 (supersedes historical preflight-only statements above)

### Git and pull-request state
- The canonical workbench `imi/popebot-qwen-workbench` is **66 commits ahead and 0 behind** `independent-market-intelligence/bootstrap`, with 15 changed files in the comparison. PR #93 remains Draft, open, and mergeable; it contains 73 commits total (66 ahead of bootstrap). No merge into the protected bootstrap or main branch was performed.
- GitHub inventory: 99 branches total; 74 branch names match the IMI query. All source branches remain preserved.
- Before closing the superseded Android PR, there were 17 open PRs (12 IMI and 5 ELIA). PR #62 was closed with an explanatory comment because its single-workflow emulator gate is superseded by the newer baseline split build → startup-smoke → publish pipeline. Its source branch was retained. The other PRs remain open pending selective content review.
- PR #15 is the protected baseline branch itself: head `independent-market-intelligence/bootstrap`, base `main`; comparison reports 2,810 commits ahead, 26 behind, 515 changed files. Do not close, merge, or rewrite its history.
- No changes were made to `main`, `independent-market-intelligence/bootstrap`, ELIA QUANT, ELIA98, or YK65.
- Selective content from PR #74 (security charter), PR #65 (roadmap/objectives), and PR #19 (local-model client) is represented in the workbench. PR #43's unvalidated paper-signal emitter remains rejected. No whole-head merge of the divergent source PRs was attempted.

### CI evidence on the workbench head
- GitHub Actions run **3872** on commit `55c812c1498e69c1f7c9db1a30cd71b1c91d9b9d`: **1,224 passed, 1 warning**; all test, dependency-audit, workflow-syntax, runtime-image build, hardened-container smoke, source-archive, and artifact jobs succeeded. Secret-history scan run **286** on the same commit also passed.
- Workflow YAML parsing, dependency audit, Python compileall, installer shell syntax, dashboard JavaScript syntax, Docker Compose validation, runtime image build, hardened-container smoke test, clean source archive validation, and artifact upload all passed.
- Deployment/persistence jobs remained skipped; no production deployment or runtime restart occurred.

### Qwen execution evidence
- Live local-model adapter inference succeeded using `qwen2.5-coder:3b` through Ollama (run `52472309577`).
- Bounded market-advisory run `52474221802` completed using four verified BiQuote snapshots across M5, M15, H1 and D1:
  - One SCALP/M5 USDJPY research candidate was delivered to Chief: `IAI-cd9ee580fc0b4aa68a3a5df34c30a1d3`, status `PENDING_CHIEF_REVIEW`.
  - Three other horizons were deferred by the existing VPS resource guard; zero failed requests.
  - Signal emission and broker/live trading remained disabled.
- A temporary loopback-only job proxy bridged runner `127.0.0.1:11434` to the host Ollama listener. The IMI loopback-only egress allowlist and persistent runtime configuration were not changed; no API restart was performed.
- The market adviser is operationally exercised. The engineering-review adapter has a successful inference smoke test but is **not yet integrated into a full Popebot code-review cycle**.

### Popebot execution evidence and owner blocker
- ThePopebot CLI 1.2.82 is installed. A disposable `init --no-managed` scaffold and template audit passed: 41 files matched package templates. Its generated temporary `.env` was deleted; no persistent secret was stored.
- Rootless Docker/Compose are available; the runner is not in the `docker` group. No Popebot Compose stack, event-handler, webhook, or coding task was started.
- The runner runtime environment contains none of the checked Popebot bootstrap inputs: public `APP_URL`, GitHub repository credentials, persistent `AUTH_SECRET`, coding-agent provider/model, or Ollama URL. Secret values were not read or exposed.
- Owner action required for activation: select a public HTTPS `APP_URL` (preferably via Cloudflare Tunnel) and configure a least-privilege GitHub App installation credential plus webhook secret through secure secret storage. Then run the setup wizard and verify the local Pi/Ollama agent container. No paid provider is needed or approved.

### Remaining work
- Popebot persistent setup, harmless coding-task execution, PR creation, and independent Qwen engineering review remain blocked on the owner inputs above.
- Full selective review of every remaining IMI source PR/branch is not complete. All branches remain preserved; only PR #62 was closed as superseded.
- Three Qwen market horizons were deferred by the resource guard; do not lower or bypass that guard. Revisit on the next approved weekly research cycle.
- PR #93 remains Draft and unmerged. The workbench is the single consolidation branch; protected references remain unchanged.


## Authoritative GitHub inventory refresh — 2026-12-29 (latest verified snapshot)

This section supersedes earlier numeric checkpoints above where they conflict. The repository was queried directly through the connected GitHub account.

### Repository and branch facts
- Repository: `yahea365/forex-signal-app`; default branch: `main`; connected account has admin, maintain and push permissions.
- Full branch inventory: **99 branches**. **74** names match the IMI naming filter; all 99 names were returned on the first inventory page. No branch was deleted in this pass.
- Canonical workbench: `imi/popebot-qwen-workbench`.
- Exact comparison against protected `independent-market-intelligence/bootstrap`: **75 commits ahead, 0 behind**, 75 commits in comparison; 15 changed paths.
- Current verified workbench head at inventory time: `45ad7c627486db9bc9796656ea9d9d3a79696529`.
- PR #93 is open, Draft, mergeable, targets `independent-market-intelligence/bootstrap`, and has 75 commits. It is intentionally not merged.

### Pull-request inventory
- **88 PRs** returned by the repository-wide PR search; **16 remain open**.
- Open IMI candidates requiring disposition: #93, #74, #65, #64, #63, #51, #43, #41, #19, #18, #15.
- Other open PRs requiring scope confirmation: #14 and #12 (ELIA 98), #5 (ELIA QUANT), #2 (isolated Elia Trade AI), and #3 (legacy DXY/news UI; scope not yet conclusively classified).
- PR #15 is the protected baseline relationship itself: base `main`, head `independent-market-intelligence/bootstrap`; preserve it and do not close, merge, or rewrite it.
- No open PR was bulk-closed. No source branch was deleted. This avoids losing unique work before complete path-level and test-level verification.

### Selective source review decisions
- PR #74: the SIPO charter is already present in the workbench. Its divergent source branch also changes organizational code and adds tests; do not merge the entire old head. Remaining code/test deltas require path-level comparison against the current baseline before closing the PR.
- PR #65: the 14-day objectives configuration and autonomous roadmap are already present. Its older live-signal emitter and scheduler changes must not overwrite the newer baseline implementation with calendar/session gates. Keep the source PR pending final delta review.
- PR #63: its Chief registry/organizational work is already represented by newer baseline components according to the existing code audit. The old branch is 24 commits ahead and 764 behind the workbench; do not merge wholesale.
- PR #19: its local Ollama adapter and tests were selectively ported and adapted to the installed `qwen2.5-coder:3b` model and host Ollama. Do not bring back its obsolete model default or a second Ollama container. Its remaining compose/example/documentation delta still needs review.
- PR #43: do not port its old paper-signal emitter; it lacks the newer complete risk/cost/calendar approval path. The current baseline already has durable scan-state/recovery logic; do not overwrite it with the older branch. Its workflow changes require security review.
- PR #51 and #41: old Android/network implementation branches are deeply behind the current workbench; do not merge their full heads. Review only any independently missing fix against current Android code.
- PR #64: reject any change that removes resilient retries or relaxes mandatory Android emulator startup verification; inspect only isolated, demonstrably safe improvements.
- PR #18: defer Windows VPS bootstrap unless a concrete supported target exists.
- PR #15: preserve as the protected baseline PR described above.
- ELIA/ELIA98 PRs are outside this IMI consolidation and remain untouched.

### Current CI evidence
- Workbench preflight run `52475483326` completed with conclusion `success` on SHA `45ad7c627486db9bc9796656ea9d9d3a79696529`.
- This is a workflow preflight result, not proof of full Popebot activation or a full Qwen review of a Popebot-generated PR.
- Popebot remains blocked from a persistent agent task by missing owner-provided public HTTPS `APP_URL`, least-privilege GitHub App installation credentials/webhook secret, persistent `AUTH_SECRET`, and selected coding-agent backend/model configuration.
- Qwen/Ollama has successful inference and bounded market-advisory evidence; independent engineering review of an actual Popebot-generated PR is still outstanding.

### Cleanup status and safe completion boundary
- All 99 branch names remain preserved. The 16 open PRs remain open pending the dispositions above; PR #93 remains Draft and unmerged.
- This is deliberate: branch deletion and PR closure are destructive history-management operations. They are not justified until every branch's unique commits and every PR's useful file-level delta have been reconciled with the canonical workbench.
- Protected branches `main` and `independent-market-intelligence/bootstrap` were not modified. No ELIA QUANT, ELIA98, or YK65 code/configuration was changed. No deployment, service restart, database migration, broker connection, or live trading was performed.
