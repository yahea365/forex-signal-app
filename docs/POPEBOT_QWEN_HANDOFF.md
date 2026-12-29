# IMI — Single-Branch Consolidation Handoff

**ONLY WORK BRANCH:** `imi/popebot-qwen-workbench`  
**IMI runtime baseline:** `independent-market-intelligence/bootstrap`  
**Protected references:** `main`, `independent-market-intelligence/bootstrap`, all ELIA QUANT / ELIA98 / YK65 branches and artifacts.  
**Scope:** IMI only. Never modify or delete protected references.

## Mission
Popebot is the implementation agent. Qwen/Ollama is the independent engineering and market-research reviewer. Consolidate every useful, non-duplicative, IMI-scoped change into this one work branch. When both agents connect, give them this file and assign the tasks below. Do not ask the project owner to repeat the instructions.

## Mandatory execution order
1. Fetch the repository and this branch. Record the starting HEAD and working-tree state. Preserve all uncommitted work.
2. Inspect every candidate branch and its associated PR diff, commits, checks, review comments, and current relevance. Compare against this branch and the IMI runtime baseline. Branch heads are highly divergent; never merge whole branch heads blindly.
3. For each candidate, select only discrete useful commits or file-level changes. Port changes with minimal diffs onto this branch. Resolve overlaps deliberately and retain newer/better implementations.
4. Run all relevant Python tests, Android compile/package/signature checks, JavaScript syntax checks, security tests, and repository CI. Do not claim a test passed without its actual result.
5. Qwen independently reviews the final diff, test logs, security boundaries, regressions, and omissions. Popebot fixes findings and reruns affected tests.
6. Update this document with exact accepted/rejected/deferred changes, commit SHAs, test evidence, and final branch inventory.
7. Only after consolidation is verified, remove redundant IMI feature/fix/test branches and obsolete temporary branches. Preserve this work branch and the protected references above. Do not delete a branch with an open PR until its useful work is integrated and the PR is closed or retargeted. Do not delete unknown/non-IMI branches.
8. No deployment, service restart, database migration, credential change, paid provider activation, broker connection, or live trading.

## Candidate queue — inspect and selectively integrate

| PR | Candidate branch | Required decision |
|---|---|---|
| #74 | `imi/security-office-external-ai-governance-2026-12-26` | Integrate security office, fail-closed data-egress policy, sanitized external-review boundaries and tests. External reviewer remains unconfigured/unapproved. |
| #65 | `feat/imi-live-data-signal-cards-20261224` | Integrate evidence-gated live-data signal emitter, append-only persistence, provenance, idempotency, capacity objectives and roadmap. Never fabricate signals or performance. |
| #63 | `feat/imi-chief-led-organization-command-center` | Integrate Chief authority, four independent signal families, advisory AI family, decision ledger and organization UI/API. |
| #62 | `test/imi-android-launch-smoke-required` | Preserve strict emulator install/launch gate before APK publication. Do not weaken it to make CI green. |
| #51 | `imi/1.2.4-network-resilience` | Selectively integrate per-route feed isolation, quote handling and Android network recovery without synthetic data or fallbacks. |
| #43 | `fix/imi-vps-scan-progress-and-timeout` | Selectively integrate scan-stage diagnostics and bounded validation polling; verify current implementation first. |
| #19 | `imi/ollama-local-runtime` | Integrate loopback-only Ollama adapter/config/tests after reconciling actual host model and CPU/RAM limits. No external fallback. |
| #64 | `imi/operational-polish-20261224` | Review API/tool routing changes separately. REJECT its non-blocking emulator smoke-test relaxation; retain the strict launch gate from #62. |
| #41 | `(read PR head ref from GitHub)` | Review native Android terminal, secure API allowlist, build and delivery workflow; preserve research-only and no-trading boundaries. |
| #18 | `(read PR head ref from GitHub)` | Windows bootstrap is optional and must remain isolated; do not prioritize over active Ubuntu/VPS path. |
| #15 | `(read PR head ref from GitHub)` | Review only for useful, non-duplicative four-family research architecture changes; compare carefully with newer Chief-led organization work. |

Also inspect all remaining open IMI PRs and all `imi/*`, `feat/imi-*`, `fix/imi-*`, and `test/imi-*` branches. Discover their PRs before deciding. Do not assume a branch is useless merely because it is old, or useful merely because it exists.

## Governance constraints
- Chief is final approver for every signal, tool, and production change.
- Four independent signal families: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT. AI is advisory only and cannot publish signals, alter code, add tools, or trade.
- No synthetic signals or unverified performance claims. >70% win-rate and volume targets are goals, not guarantees.
- Signal-only / paper-only. No live broker execution.
- Preserve existing IMI runtime and data; no destructive migrations.
- Do not touch ELIA QUANT / ELIA98 / YK65 files, branches, release artifacts, or runtime.
- No unapproved external transmission of proprietary code or confidential IMI data. Qwen/Ollama local review is preferred.

## Branch cleanup acceptance criteria
- Exactly one active IMI engineering work branch remains: `imi/popebot-qwen-workbench`, alongside protected project baselines/references.
- Every deleted branch must have its useful changes integrated or explicitly recorded as rejected/obsolete.
- Close or retarget associated PRs before deleting their heads.
- Never delete protected branches, default branch, baseline branch, ELIA/ELIA98/YK65 references, or any branch whose ownership/scope is uncertain.
- Verify the final remote branch list after cleanup. Report deleted names and preserved names.

## Final report required
Return only a concise completion report with: consolidated commit SHAs; accepted/rejected/deferred PRs and branches; changed files; test commands and actual outcomes; Qwen findings; deleted branch names; preserved branch names; unresolved blockers. Do not claim completion while any required check or cleanup remains unverified.
