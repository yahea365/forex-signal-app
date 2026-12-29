# IMI Agent Integration Contracts (proposal; not implementation)

**Status:** contract proposal only. No agent process is invoked by this document.
**Applies to:** disposable AutoForge evaluation branch only.
**Security posture:** fail closed; no production/VPS/ELIA access; no credentials in worker processes.

## 0. Pinned upstream audit — source facts, not assumptions

Reviewed the actual upstream source at commit `74ef889db550093a76f40887f2fc7332306e0e81` (MIT; `pyproject.toml`, `README.md`, `docs/compatibility.md`, `docs/security.md`, `docs/agent-guides/architecture.md`, `docs/adr/0005-outer-sandbox-and-host-resource-capability-model.md`, `docs/pi.md`, `docs/pi-policy.md`, `Makefile`, and `.github/workflows/ci.yml`).

Verified facts:
- AutoForge is a **single-machine CLI**, not a distributed controller service. Its run state and journal are local to the checkout/state directory; GitHub is independently read back for remote evidence. A disposable runner that vanishes between jobs cannot be assumed to preserve resumable state.
- Supported CPython versions are 3.11 and 3.12; Python 3.12 is suitable for the sandbox evaluation.
- Built-in provider paths documented in the pinned source are Claude Code, OpenCode, and optional Pi. Pi is experimental/opt-in. There is no native Popebot provider in the pinned source; a Popebot integration would require a deliberate provider implementation against AutoForge's provider protocol, not just a command alias.
- The outer OS sandbox is **opt-in**. Only `sandbox.mode: required` is acceptable for worker execution in this project; never use `disabled` or a fallback that silently downgrades isolation.
- Enforced Linux outer sandbox prerequisites are Linux 6.12+, Landlock ABI 6, unprivileged user namespaces including PID and IPC namespaces, and bubblewrap 0.11+ with overlay-mount support. Kernel version alone is insufficient: the actual host capabilities must be measured.
- Even with the outer sandbox, AutoForge documents that agents retain the host network and run under the operator's UID. The sandbox is not a network-isolation boundary.
- AutoForge's credential guarantee is scoped: it withholds GitHub credentials through the environment and mechanisms it controls, but the upstream security record explicitly warns that a same-UID agent can read an operator credential file by absolute path unless the enforced sandbox hides it. Therefore do not treat "no GitHub token in env" as proof that no credential is reachable.
- Pi's adapter is RPC-based and has a provider-specific policy. Pi has no independent approval/sandbox layer. For Qwen review, use an explicit read-only tool allowlist (no `bash`, edit, or write tools) and independently verify the exact model ID and endpoint. Pi's experimental status does not prove Ollama compatibility.
- The upstream `make check` target already runs lock validation, pytest, lint, formatting and type checks. Running an extra bare `pytest` immediately after `make check` is redundant. The real bubblewrap backend is a separate target: `make test-sandbox-measured`, which first measures the host and then runs real-backend tests with typed skips where the host cannot enforce them.

Architecture consequences for IMI:
1. Do not execute agents on the existing VPS runner (kernel 5.4); do not upgrade that host as part of this work.
2. A future controller placement must solve durable local state across interruptions and must not rely on an ephemeral GitHub-hosted job filesystem without a verified persistence/recovery design.
3. Before any agent run, require `sandbox.mode: required`, verify the full capability probe, and fail closed if any prerequisite is missing.
4. Keep worker network policy and model-auth handling explicit. The upstream bubblewrap sandbox does not itself block host networking.
5. The controller must keep merge disabled. `READY_FOR_MERGE` is only a human handoff.

These facts are taken from the pinned source and must be rechecked if the upstream commit changes.

## 0.1 Popebot v1.2.82 source audit — adapter feasibility

Reviewed the official `stephengpope/thepopebot@v1.2.82` source: `package.json`, `bin/cli.js`, `docs/CLI.md`, `docs/ARCHITECTURE.md`, `api/index.js`, `lib/tools/create-agent-job.js`, and `templates/.github/workflows/auto-merge.yml`.

Verified facts:
- The `thepopebot` CLI is a project administration/scaffolding tool (`init`, `setup`, `upgrade`, `audit`, `diff`, `reset`, `sync`, etc.). It is not itself a non-interactive coding-worker CLI with a task/workspace/receipt contract.
- Agent jobs are launched through the event-handler API: `POST /api/create-agent-job`, authenticated by `x-api-key`, with body field `agent_job` and optional `llm_model`, `agent_backend`, `scope`, and `user_id`.
- The stock API creates an `agent-job/<uuid>` branch from the repository's `main` ref, writes a job-config record, and launches a local Docker container asynchronously. The API does not expose a target base-ref parameter in this version.
- The stock auto-merge workflow listens for opened PRs from `agent-job/*`. Auto-merge is enabled unless the repository variable `AUTO_MERGE=false`; by default the allowed path is `/logs`. Therefore the integration must not assume that agent-job PRs stay open.
- Agent containers run locally through the event handler and Docker socket. This is not a remote, isolated provider invocation that can be safely pointed at an arbitrary IMI branch by configuration alone.

Adapter consequence:
1. Do not treat `thepopebot --version` or `thepopebot <command>` as the implementation-worker contract.
2. Do not call `/api/create-agent-job` for IMI implementation until the stock branch-target limitation and auto-merge behavior are resolved and machine-verified.
3. No Popebot job may be launched while auto-merge could be active. A required safety test must prove that `AUTO_MERGE=false` is effective and no alternate merge path exists.
4. The integration must explicitly bind the job to the approved IMI base branch and exact base SHA; the stock v1.2.82 API's hard-coded `main` base is insufficient.
5. The event-handler API key, GitHub token, Docker socket and model credentials must remain outside the untrusted worker's reach. The API's local Docker execution model needs a separate security review before use.
6. If those properties cannot be achieved without modifying the installed Popebot service/package, the adapter remains `BLOCKED`; do not alter the VPS installation under this PR.

## 0.2 Actual VPS Runner Popebot CLI inspection — verified receipt

A read-only inspection was completed on 2026-12-29 through GitHub Actions run `52504889667`:
https://github.com/yahea365/forex-signal-app/actions/runs/52504889667

The workflow verified runner identity (`imi-runner` on `azar.win2612211`) and ran only `thepopebot --version` and `thepopebot --help`, then read the installed package metadata. It did not invoke any project/task command, API, Docker job, Git write, or agent. The Qwen step was skipped.

Observed installed binary: `/home/imi-runner/.local/bin/thepopebot`.
Observed package version: `thepopebot 1.2.82`.
Observed CLI surface: `init`, `upgrade/update`, `setup`, `setup-ssl`, `reset-auth`, `reset`, `reset-all`, `audit`, `diff`, `sync`, `set-var`, and `user:password`. No direct non-interactive coding-task command is exposed by this CLI help.

The workflow artifact `imi-command-evidence-issue-95` (artifact ID `18137147465`, 1,525 bytes) contains:
- `POPEBOT_CAPABILITY_INSPECTION.txt`: CLI help, package version/metadata, and explicit no-task/no-file-change statement.
- `runner-receipt.txt`: runner identity and statement that the IMI checkout was not required or accessed.

Result: the earlier inspection blocker is resolved. This proves the installed CLI identity and its visible command surface only; it does **not** prove that the Popebot worker API is safe, branch-targetable, or isolated. Do not launch an agent job until those separate controls are proven.

## 1. Authority boundaries

| Component | Allowed | Forbidden |
|---|---|---|
| AutoForge controller | Own lifecycle state; validate evidence; schedule bounded steps; stop as BLOCKED | Treat worker prose as proof; merge; deploy |
| Popebot adapter | Receive one bounded task; operate only in an assigned disposable workspace; return structured execution receipt | GitHub credentials; change protected refs; merge; deploy; change controller state |
| Qwen reviewer adapter | Read an immutable patch/commit snapshot; return structured findings | Write workspace; author the same revision it reviews; merge; deploy |
| GitHub Actions | Run no-secret validation and publish immutable evidence | Expose secrets to agents; execute on primary self-hosted VPS runner |
| Human owner | Decide whether to merge after review | N/A |
| GPT architect | Define scope, acceptance criteria, risk analysis and task decomposition | Claim execution or test evidence it did not observe |

The controller must independently reconcile GitHub state. A worker's statement such as "tests passed" is not evidence unless a trusted CI check or verifiable receipt proves it.

## 2. Common task envelope

Every adapter request is a versioned JSON object with:
- `schema_version`: exact protocol version (initially `1`).
- `task_id`: stable unique identifier.
- `repository`, `base_ref`, `work_ref`: explicit repository and refs.
- `base_sha`: immutable starting commit.
- `acceptance_criteria`: non-empty, testable list.
- `allowed_paths`: explicit path allowlist; empty means no writes.
- `forbidden_paths`: protected paths and all ELIA/ELIA98/YK65 paths.
- `timeout_seconds`, `max_attempts`: bounded positive integers.
- `network_policy`: `none` by default.
- `credential_policy`: `no_credentials` for worker processes.

Reject unknown schema versions, missing fields, unexpected refs, path escapes, symlinks escaping the workspace, and attempts to access network or credentials.

## 3. Popebot implementation adapter

The adapter must be written only after inspecting the actual installed Popebot CLI/API and recording:
1. executable/API identity and version;
2. exact non-interactive invocation and input format;
3. timeout/cancellation behavior;
4. workspace and filesystem isolation behavior;
5. exit-code semantics;
6. how changed paths and final revision are reported;
7. whether it can be forced to run without network credentials.

Normalized response:
- `task_id`, `adapter_version`, `worker_version`;
- `status`: `completed | failed | timed_out | cancelled`;
- `base_sha`, `result_sha` (when committed);
- `changed_paths[]`;
- `exit_code`;
- `started_at`, `finished_at`;
- `stdout_digest`, `stderr_digest` (never include secrets);
- `limitations[]`.

Do not infer a CLI contract from the product name. If the installed interface cannot satisfy the restrictions, return `BLOCKED`; do not weaken the boundary.

## 4. Qwen independent-review adapter

Reviewer input must be an immutable tuple: `task_id + base_sha + candidate_sha + patch_digest + acceptance_criteria_digest`.
The reviewer is read-only and receives no write-capable GitHub token. The controller must verify that the reviewer did not author the candidate commit and that the reviewed candidate SHA still equals the PR head SHA at final verification.

Normalized review:
- `reviewed_sha`, `patch_digest`, `reviewer_model_id`, `reviewer_adapter_version`;
- `verdict`: `approve | request_changes | inconclusive`;
- `findings[]`: severity, file, line/range, evidence, required_action;
- `coverage[]`: acceptance criterion and `verified | not_verified`;
- `limitations[]`.

The model identifier must be the exact installed identifier (expected candidate: `qwen2.5-coder:3b`), not an alias inferred by the adapter. Model output is untrusted data and must be schema-validated. Empty or malformed output is `inconclusive`, never approval.

## 5. Lifecycle state machine

Allowed forward path:

`BACKLOG -> ANALYSIS -> IMPLEMENTATION -> TEST -> INDEPENDENT_REVIEW -> FINAL_VERIFICATION -> READY_FOR_MERGE`

Any state may transition to `BLOCKED`. No worker may request or perform a state transition.

A transition is accepted only when the controller records:
- prior and next state;
- task ID and controller version;
- repository, branch, base SHA and candidate SHA;
- evidence references (run/job/check/review IDs and digests);
- actor identity and timestamp;
- reason and failed predicates, if any.

Required invariants:
- State is reconstructed from durable GitHub evidence after restart; local memory is not authoritative.
- Candidate SHA must remain unchanged from test through review and final verification.
- Tests must run on the exact candidate SHA.
- Reviewer must review the exact candidate SHA and patch digest.
- Required checks must be completed successfully; pending, skipped, missing or stale checks fail closed.
- The allowed path set is checked against the actual changed-file list.
- Attempts are bounded (initial policy: at most 3 implementation/review cycles); exhaustion becomes `BLOCKED`.
- Unknown state, missing evidence, API error, rate-limit ambiguity, or reconciliation conflict becomes `BLOCKED`.
- `READY_FOR_MERGE` means evidence is complete and human review is possible. It does not merge or deploy.

## 6. Required disposable-fixture tests

1. Valid transition sequence reaches READY_FOR_MERGE only with complete receipts.
2. Missing/failed/pending check is BLOCKED.
3. Candidate SHA changes after tests or review: BLOCKED.
4. Reviewer SHA or patch digest mismatch: BLOCKED.
5. Reviewer and author identity collision: BLOCKED.
6. Forbidden path or workspace escape: BLOCKED.
7. Worker attempts GitHub write, merge, deploy, or state mutation: denied and BLOCKED.
8. Restart/resume reconstructs state from GitHub evidence.
9. Replayed/duplicate/stale receipts are rejected.
10. Three-cycle limit is enforced; no fourth implementation attempt.
11. GitHub API timeout/rate limit/reconciliation mismatch fails closed.
12. No-secret assertion: workers have no GitHub token, repository secrets, VPS credentials, or production endpoints.

## 7. Gates and exit criteria

- **G0 static review:** upstream license, pinned source, security boundary, provider interface, persistence/recovery and supported host requirements documented.
- **G1 upstream validation:** upstream checks pass on a GitHub-hosted runner with no secrets and no agents.
- **G2 Qwen proof:** Pi/Ollama/model protocol tested only in an approved disposable local fixture; no public Ollama endpoint.
- **G3 Popebot proof:** real installed CLI/API inspected, then harmless fixture task proves isolation and receipt protocol.
- **G4 controller fixture:** all state-machine and restart/reconciliation tests pass.
- **G5 shadow E2E:** exact-SHA implementation, tests, independent review and final verification complete; merge disabled.

No gate is passed by documentation alone. Record each gate as `PASS`, `FAIL`, or `BLOCKED` with a machine-verifiable evidence URL and commit SHA. Production readiness is out of scope for this PR.
