# Software Factory v2 — IMI Product Lane

## Purpose

A bounded, fail-closed software factory currently delivering the IMI product lane. IMI is one product of the wider factory; general-purpose core expansion follows the IMI delivery milestone. It is separate from the IMI runtime and has no authority to publish signals, trade, merge, or deploy.

## Runtime on the dedicated VPS

- Runner identity: `imi-runner` on `azar.win2612211`.
- Runtime root: `/home/imi-runner/imi-runtime/software-factory/v2`.
- Immutable releases: `releases/<source-sha>/software_factory_v2/`.
- Active release: `current` symlink.
- Durable SQLite state: `data/factory.db`.
- Existing v1 runtime and database are preserved.

## Command channel

The GitHub Actions workflow `.github/workflows/imi-popebot-qwen-runner-dispatch.yml` accepts exact allowlisted command markers and strict JSON payloads. It checks the dedicated runner identity and checks out the triggering source SHA into a temporary command workspace. It does not modify the persistent IMI checkout.

The command channel now wires these bounded stages:

- `FACTORY_BOOTSTRAP_RETRY`: install an immutable v2 release and initialize the v2 database.
- `FACTORY_TASK_CREATE`: create an idempotent IMI-only intake record from a strict manifest.
- `FACTORY_TASK_SPECIFY`: record specification evidence and document blob hashes.
- `FACTORY_TASK_ARCHITECT`: bind the architecture stage to an exact architecture-document blob SHA.
- `FACTORY_CHIEF_APPROVE_IMPLEMENTATION`: require an explicit owner-authenticated approve/reject manifest bound to that architecture SHA.
- `FACTORY_TASK_EXECUTE`: apply only hash-pinned patches in a disposable worktree; no arbitrary commands, commit, push, merge, or deploy.
- `FACTORY_TASK_ENGINEERING_REVIEW`: run deterministic, non-Qwen engineering review on the reconstructed IMI tree and bind its result to the exact implementation tree SHA.
- `FACTORY_TASK_QA`: run full IMI tests, Bandit high-severity scan, and dependency audit against the same implementation tree SHA.
- `FACTORY_CHIEF_APPROVE_RELEASE`: require a second explicit owner-authenticated decision bound to exact review and QA evidence.
- `FACTORY_DELIVER_IMI`: rerun task-specific review and QA, then package an IMI-only checksummed handover artifact.
- `FACTORY_QWEN_REVIEW` / `FACTORY_QA`: self-review and independent QA of the factory implementation itself.
- `FACTORY_TASK_STATUS`: read the persisted task state.

## Bounded executor and isolation

Popebot's installed worker is not enabled. Its stock worker path has an unverified target-branch override and auto-merge defaults that are unsafe for IMI. A bounded Factory Orchestrator handles the project-management stage, and a deterministic patch executor handles implementation.

The patch executor:
- Accepts only a strict manifest with a fixed task ID, request ID, base Git SHA, patch paths, and SHA-256 hashes.
- Materializes only `independent_market_intelligence/`, `imi-android/`, and `docs/imi-build/` into the disposable worktree. Non-IMI files are not checked out.
- Rejects paths outside the IMI/docs allowlist, path traversal, deletions, symlinks, credentials, environment secrets, and runtime databases.
- Uses fixed Git operations only; manifests cannot contain shell commands or arbitrary code to execute.
- Computes a Git tree SHA without creating a commit.
- Keeps ELIA_QUANT, ELIA98, and YK65 unmodified and excludes them from delivery.

Qwen is PAUSED (⏸️) and is not invoked, required, or a blocker in the active factory workflow. The current non-Qwen engineering review is deterministic and limited to workspace-boundary, symlink, text-decoding, and Python AST syntax checks; it is not a semantic or security certification. Independent QA supplies separate execution/test evidence. Neither reviewer nor QA can approve a release; Chief remains the final authority.

## Self-hosted Runner security

The repository is public, so the persistent self-hosted Runner is deliberately limited to owner-authenticated push events on the two approved IMI branches; these Runner workflows do not run on pull-request events. Their GitHub Actions dependencies are pinned to full commit SHAs. This reduces exposure but does not make a persistent self-hosted runner equivalent to an ephemeral clean VM. GitHub recommends ephemeral/JIT runners for stronger isolation and warns that untrusted workflow code can persistently compromise self-hosted runners. A future hardening step is to move this command channel to an ephemeral runner or a private control repository.

## Safety limits

- No arbitrary shell execution from task manifests.
- No automatic Git commit, push, merge, or deployment.
- No production deployment.
- No ELIA source files checked out in the build worktree, modified, or included in delivery.
- No live trading or automatic signal publication.
- Missing evidence, unknown identity, invalid transitions, SHA mismatch, or failed tests block the task.

## Current implementation state

- Factory v2 engine, strict manifest, CLI, append-only audit, immutable releases, and role-bound transitions are installed.
- Latest verified independent factory QA before the current correction series passed 35 tests with static security scan PASS. A fresh QA run is required after the current changes.
- IMI build task: request `IMI-BUILD-20261229-001`, task `310f3ff0757d`, scope `IMI_ONLY`.
- Chief approved architecture blob SHA `3311664414bed4060a9a1a3a8f81623ab9b29c3e`; implementation authorization is recorded.
- WP-00A reuse/gap matrix is present in `docs/imi-build/IMI_EXISTING_BASELINE_AUDIT.md`. It is source-tree mapping only; the 441-versus-418 inventory discrepancy and the remaining closure gaps are unresolved.
- The first executor run applied the zero-context insertion patch twice because the workflow called the applying recreation helper and then invoked the patch executor again. This produced task SHA `8cc5a5057bdef8b8a5815a98c07a779b95ce2f4f`. Independent reconstruction with one application produced `f5fd8c87d3333482a6622ee731b53a9132428ebf`. The workflow was corrected to apply the patch once, and an append-only Chief-controlled SHA/goal correction command has been added; it has not yet been executed.
- Qwen is PAUSED (⏸️). The authoritative build specification and active reviewer path use the deterministic non-Qwen reviewer plus independent QA. Qwen must not be invoked or required.
- The end-to-end IMI review, full product QA, Chief release approval, and delivery package are still pending. No claim of completed IMI product implementation is made.

## No merge or deployment

All work remains on the isolated workbench PR branch `imi/popebot-qwen-workbench`, targeting `independent-market-intelligence/bootstrap`. The branch is not merged automatically. A delivery artifact is handed over for human review; it does not deploy or activate trading.
