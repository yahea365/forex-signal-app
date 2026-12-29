# IMI Software Factory v2

## Purpose

A bounded, fail-closed workflow controller for IMI engineering tasks. It is separate from the IMI trading application runtime and does not modify ELIA QUANT, ELIA98, or YK65.

## Runtime on the dedicated VPS

- Runner identity: `imi-runner` on `azar.win2612211`.
- Runtime root: `/home/imi-runner/imi-runtime/software-factory/v2`.
- Immutable releases: `releases/<source-sha>/software_factory_v2/`.
- Active release: `current` symlink.
- Durable SQLite state: `data/factory.db`.
- Existing v1 runtime and database are preserved.

## Command channel

The GitHub Actions workflow `.github/workflows/imi-popebot-qwen-runner-dispatch.yml` accepts only exact, allowlisted command markers and exact JSON operation payloads. It checks the dedicated runner identity and checks out the triggering source SHA into a separate temporary workspace. It does not modify the persistent IMI Git checkout.

Current bounded operations include:
- `FACTORY_BOOTSTRAP` / `FACTORY_BOOTSTRAP_RETRY`: run unit tests, install a versioned v2 release, initialize the v2 database, atomically update the current release pointer.
- `FACTORY_TASK_CREATE`: validate a strict task manifest and create an idempotent IMI-only intake record.
- `FACTORY_QWEN_REVIEW`: read-only review using the exact local `qwen2.5-coder:3b` model through Ollama.
- `FACTORY_QA`: independent deterministic tests and static checks.
- `FACTORY_TASK_STATUS`: read the task from the installed v2 runtime.

Manifests have a strict schema and cannot contain shell commands, code, arbitrary paths, or arbitrary operations. Runner receipts and artifacts bind results to the exact Git commit SHA.

## Governance

- Chief is the final authority for implementation authorization and READY_FOR_MERGE.
- Chief identity is bound to an authenticated owner event; passing `--role chief` or `--actor Chief` is not accepted.
- Other role transitions are bound to authenticated allowlisted runner events.
- Qwen is read-only and advisory; it cannot edit code or approve a release.
- QA produces test evidence only; it cannot approve a release.
- Popebot is intended to be project manager and executor, but it is not allowed to launch a worker until its API, target-branch control, auto-merge-off state, and isolation are proven.

## Hard safety limits

- No arbitrary shell execution from task manifests.
- No automatic Git commit, push, merge, or deployment.
- No production deployment.
- No ELIA project access or modification.
- No live trading or automatic signal publication.
- Missing evidence, unknown identity, invalid transitions, SHA mismatch, or failed tests must block the task.

## Current implementation state

- v2 deterministic SQLite engine, append-only audit, versioned releases, strict task manifest, CLI, and role-bound transitions are implemented.
- 16 unit tests passed on the dedicated VPS Runner.
- Independent QA passed on the same reviewed source revision.
- A task intake record exists for completing the remaining factory integration; it remains at `INTAKE`.
- Qwen review is a separate read-only workflow and its structured result is required before accepting the engineering review gate.
- Popebot worker execution remains blocked: the installed v1.2.82 configuration has no GitHub owner/repository/token or public app URL configured, and the stock worker API creates branches from `main` without a verified target-branch override. Its auto-merge behavior must be disabled and independently verified before any agent job is launched.

## No merge or deployment

All work is kept on the isolated workbench PR branch `imi/popebot-qwen-workbench` targeting `independent-market-intelligence/bootstrap`. This branch is not merged automatically.

## Full IMI build campaign

The authoritative product target is documented in:
- `docs/imi-build/IMI_MASTER_BUILD_SPEC.md`
- `docs/imi-build/IMI_BUILD_WORK_PACKAGES.md`
- `docs/imi-build/IMI_TARGET_ARCHITECTURE.md`
- `docs/imi-build/IMI_EXISTING_BASELINE_AUDIT.md`
- `docs/imi-build/FACTORY_ONE_COMMAND_CONTRACT.md`

The full-build request was accepted into the installed factory runtime:
- Request ID: `IMI-BUILD-20261229-001`
- Task ID: `310f3ff0757d`
- Initial stage: `INTAKE`
- Scope: `IMI_ONLY`

The task intake operation performed no code execution or repository mutation. It is a build campaign record, not a completed IMI application.

## Verified changes and remaining blockers

- Independent deterministic QA passed 17 tests on source revision `e4797432af011aba7c306455187a440d6711da8c`.
- Factory actor attribution now rejects actor labels that do not match the authorized role.
- A Qwen review on revision `99b09d8a721b904c1cf60307499077cdfda87bb5` returned a generic, unsupported security report and was correctly marked `BLOCKED`.
- A stricter JSON-schema and exact-source-line evidence validator has been added; its next review is pending.
- Popebot worker launch remains blocked until target branch isolation, auto-merge-off, credential isolation, and worker execution behavior are independently proven.
- The factory does not yet have a production-ready bounded code-writing executor or complete artifact handover pipeline. Do not describe the factory or IMI as complete until these are implemented and tested end-to-end.

- Second Qwen review attempt on revision `986937b2003d11533145f25f962b9cd9e0c5d0fe` also remained BLOCKED: the model emitted malformed JSON and fabricated source findings; exact-line validation rejected it.
- Read-only worker capability audit: Claude Code MISSING, Red Queen MISSING, rootless Docker 26.1.3 AVAILABLE, local qwen2.5-coder:3b AVAILABLE. No worker was launched.
- The next Qwen attempt is narrowed to the core authorization/manifest/CLI source and exactly eight distinct evidence checks. This remains advisory; if it fails validation, the factory stays blocked.

- The unsafe Popebot worker has not been enabled. For IMI task management, a bounded Factory Orchestrator replaces the unverified Popebot project-manager action; code changes use a hash-pinned patch executor in a disposable sparse checkout.
- The patch executor allows only additions/updates under independent_market_intelligence/ and docs/imi-build/, rejects deletions and path traversal, verifies patch SHA-256, computes a Git tree SHA without creating a commit, and has dedicated isolation tests.
- Explicit Chief implementation approval is now represented by an owner-authenticated push marker plus a strict manifest bound to the exact architecture blob SHA. No approval has been submitted.
