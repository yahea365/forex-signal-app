# AutoForge Controller Sandbox — IMI

**Status:** PLAN / SAFE PREPARATION ONLY  
**Branch:** `imi/autoforge-controller-sandbox-20261229`  
**Parent baseline:** current head of `imi/popebot-qwen-workbench` at creation time  
**Production impact:** none intended

## Non-negotiable boundaries

- No changes to ELIA QUANT, ELIA98, YK65, protected branches, or production runtime.
- No merge, deployment, VPS restart, package installation, database migration, or live trading.
- No new paid service, VPS, API subscription, or external provider.
- No secrets in Git, issues, PR comments, logs, or chat.
- No agent may merge or independently advance workflow state.
- Any unknown or unverifiable state must become `BLOCKED`.

## Target responsibility model

- **AutoForge:** deterministic workflow/state controller; verifies GitHub evidence before transitions.
- **Popebot:** implementation/remediation worker only.
- **Qwen via Ollama/Pi adapter:** independent reviewer; read-only review by default.
- **GPT:** architecture, task decomposition, acceptance criteria, and oversight.
- **GitHub:** durable source of truth for issues, commits, checks, reviews, and PR state.
- **Human owner:** sole merge authority.

## Compatibility findings to prove before execution

1. AutoForge currently documents Claude Code/OpenCode as its default worker pair and Pi as an optional provider. A native Popebot provider is not documented.
2. Qwen may be testable through Pi with the existing Ollama endpoint, but this exact combination is not yet verified.
3. AutoForge's enforced Linux outer sandbox requires Linux 6.12+ and Landlock ABI 6. The existing IMI VPS kernel is 5.4 and is explicitly out of scope for upgrade.
4. AutoForge is Pre-Alpha; unattended production operation and its merge gate are not yet production-ready.
5. The existing IMI self-hosted Runner is on the primary VPS and must not be used for untrusted agent execution in this sandbox.

## Staged acceptance gates

### Gate 0 — Static compatibility review
- Pin an exact AutoForge commit/tag and inspect its license, security model, provider API, persistence/recovery, and test suite.
- Confirm whether an isolated GitHub-hosted runner can be used within the user's existing no-new-cost allowance. Do not start paid compute.

### Gate 1 — Disposable no-secret test
- Use a disposable test repository or isolated fixture.
- Run AutoForge's own deterministic/unit tests only; no worker credentials and no access to IMI production secrets.
- Verify restart/recovery and evidence-based state transitions.

### Gate 2 — Qwen adapter proof
- Test Pi-to-Ollama with `qwen2.5-coder:3b` using a local disposable fixture.
- If unsupported, document the exact interface needed for a dedicated adapter.
- Qwen must not author and approve the same change.

### Gate 3 — Popebot adapter proof
- Define a narrow provider contract for Popebot: task input, workspace boundary, timeout, exit status, changed-file manifest, commit/PR evidence.
- Run only a harmless task in the disposable fixture.
- Popebot must not merge, alter protected refs, or control orchestration state.

### Gate 4 — End-to-end shadow workflow
- Prove `BACKLOG → ANALYSIS → IMPLEMENTATION → TEST → INDEPENDENT_REVIEW → FINAL_VERIFICATION → READY_FOR_MERGE`.
- Any failed check, missing evidence, unexpected branch/ref, or ambiguous state must transition to `BLOCKED`.
- Merge remains disabled; no deployment or production checkout.

## Current execution limitation

GitHub branch and PR operations are available, but this session has no direct SSH/terminal access to create an isolated runtime on the VPS. The existing self-hosted Runner belongs to the primary VPS and is intentionally excluded. No runtime is claimed to have been installed or executed by this document.

## Exit criteria

This sandbox is not considered ready until all gates have machine-verifiable evidence, a separate independent review, and explicit human approval. A Draft PR is a review container only, not authorization to merge or deploy.
