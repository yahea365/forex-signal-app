# IMI Factory One-Command Build Contract

**Target command:** FACTORY_BUILD_IMI  
**Campaign request ID:** IMI-BUILD-20261229-001  
**Campaign task ID:** 310f3ff0757d  
**Scope:** IMI_ONLY

## User-facing intent

One authenticated command should start the complete IMI build campaign from the master specification and deliver a reviewable, reproducible source bundle with test and security evidence. The command is an orchestrator, not permission to bypass the stage gates.

## Required behavior

1. Resolve the existing task by stable request ID; do not create duplicates.
2. Verify the task scope is IMI_ONLY and its specification/architecture document hashes match the approved campaign inputs.
3. Produce an inventory and gap map of the existing IMI repository before modifying application code.
4. Verify the factory release and QA status, worker identity, disposable workspace isolation, branch/base SHA, no GitHub write token in the model process, and auto-merge disabled.
5. If any worker prerequisite is missing, emit a blocker report and stop before code execution.
6. Require authenticated Chief authorization bound to the exact architecture SHA before implementation.
7. Run bounded implementation in a disposable workspace. The worker may edit only the approved IMI source tree and a bounded output directory; arbitrary shell commands from manifests are prohibited.
8. Run deterministic tests and security checks in a separate trusted Runner step.
9. Run read-only Qwen review against the exact implementation SHA. Reject generic, fabricated, malformed, or source-uncited output.
10. Require QA and Qwen evidence to bind to the same exact implementation SHA.
11. Require a second authenticated Chief decision before marking the delivery READY_FOR_MERGE.
12. Produce a checksummed handover artifact containing source, build instructions, API/schema docs, migrations/rollback plan, runbooks, SBOM, test logs, review evidence, and known limitations.

## Output contract

The operation returns one of:
- BUILD_STARTED: all prerequisites passed and bounded implementation began.
- BLOCKED: one or more prerequisites or approvals are missing; no code execution occurred.
- DELIVERED_FOR_CHIEF_REVIEW: all required tests/review passed and a complete artifact is ready; no merge or deployment occurred.

The output includes campaign ID, source/base SHA, artifact SHA-256, test report, review report, blockers, and exact artifact path/URL.

## Safety invariants

- No changes to ELIA QUANT, ELIA98, or YK65.
- No live broker access, order execution, or automatic signal publication.
- No automatic commit, push, merge, or deployment.
- No secrets or broker credentials mounted into the worker.
- No model authority to approve tools, signals, or releases.
- Missing evidence, identity mismatch, stale version, SHA mismatch, or failed tests means BLOCKED.
- A partial prototype must never be labelled a complete IMI release.

## Runner command wiring

- FACTORY_BUILD_IMI runs the fail-closed campaign preflight and emits blockers without executing code.
- FACTORY_TASK_SPECIFY and FACTORY_TASK_ARCHITECT move the campaign through bounded planning and architecture stages, with document hashes stored as evidence.
- FACTORY_CHIEF_APPROVE_IMPLEMENTATION accepts only an explicit owner-authenticated approval manifest bound to the exact architecture blob SHA.
- FACTORY_TASK_EXECUTE applies only hash-pinned patches in a disposable temporary Git workspace; it rejects all paths outside IMI/docs and never modifies ELIA. It accepts no arbitrary commands and creates no commit, push, merge, or deploy.
- FACTORY_TASK_QWEN_REVIEW and FACTORY_TASK_QA recreate the exact implementation tree and bind review/tests to its Git tree SHA.
- FACTORY_CHIEF_APPROVE_RELEASE requires a second explicit owner-authenticated decision bound to the exact implementation SHA.
- FACTORY_DELIVER_IMI reruns task-specific Qwen review and full IMI QA on that exact tree, then packages an IMI-only checksummed handover artifact.

## Artifact packager

The repository includes an IMI-only delivery packager. It requires a full 40-character source SHA, a passing Qwen report and a passing QA report bound to that exact same SHA. It includes only the IMI application and build-specification paths plus explicitly allowed root build files; it excludes ELIA paths, environment files, credentials, private keys, databases, logs, virtual environments, and Git metadata. It emits a SHA-256 checksum and a delivery manifest. It cannot mark a partial prototype as complete.

## Current implementation status

The fail-closed FACTORY_BUILD_IMI Runner operation, bounded patch executor, task-specific Qwen/QA gates, Chief approval gates, and final delivery operation are wired. They have not yet been proven end-to-end; the campaign task remains at INTAKE and no build manifest or Chief approval has been submitted. The command is not fully operational because the current Popebot v1.2.82 worker hard-codes its base branch to main and has auto-merge enabled by default. A Runner capability audit found Claude Code and Red Queen unavailable on the dedicated Runner; rootless Docker 26.1.3 and the local qwen2.5-coder:3b model are available. Qwen has twice failed to produce a valid evidence-bound review (a generic report, then malformed JSON), so its review gate remains BLOCKED. The factory has not yet proven a safe code-writing executor or complete artifact handover pipeline. The full-build task is registered at INTAKE. These are explicit blockers, not conditions to bypass.
