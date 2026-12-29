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
