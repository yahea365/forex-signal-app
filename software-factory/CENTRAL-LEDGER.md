# Factory Central Ledger — continuation 2026-12-31

## Goal
Independent, reusable software factory. IMI is one future product, not the factory's scope. Qwen is paused (⏸️). ELIA QUANT, ELIA98, and YK65 are protected and out of scope.

## Evidence-backed current state
- Self-hosted GitHub Runner executes on VPS `azar.win2612211` as `imi-runner`.
- Existing Popebot CLI and `/home/imi-runner/popebot-imi` exist.
- Existing runtime: `/home/imi-runner/imi-runtime/software-factory/v2/current`.
- systemd bridge `imi-factory-bridge.service` is active, but its port binding has been observed on Docker host address `172.18.0.1:8091`; loopback `127.0.0.1:8091` test failed.
- Existing bridge `server.py` dispatches `create_task` only with scope `IMI_ONLY`; not a general project-factory API.
- Telegram discovery workflow could not inspect Popebot compose config because `.env` permissions deny access to `imi-runner`; expected Popebot event-handler container was not found under the queried image. No token was printed.
- Existing runner workflow commands are read-only. No production files or services changed in this execution.

## Work added in repository\n- Telegram parser syntax and test syntax defects repaired on feature branch in commits `6986be2` and `07cefca`; CI run #13 (`52996327700`) is queued, not passed yet.
- `software-factory/factory_core.py`: durable task lifecycle ledger, idempotent intake, worker lease/recovery, constrained manifests, artifact path validation, event history.
- `software-factory/tests/test_factory_core.py`: unit tests for idempotency, path containment, state transitions, and event records.
- `software-factory/README.md`: project scope and run instructions.

## Linear execution workspace\nCanonical project: **P-YAH-1 Software Factory — Central Registry**.\n- Parent execution issue: **YAH-4** (In Progress / High).\n- **YAH-7** gateway parser + CI proof.\n- **YAH-8** secure Telegram→existing Popebot command integration.\n- **YAH-9** Bridge→Factory V2 general multi-project scope, durable DB/lease/recovery.\n- **YAH-10** isolated stage workers Design→Build→Test→Audit→Chief approval→Delivery.\n- **YAH-11** task status, retry/cancel, evidence and artifact delivery to Telegram.\n- **YAH-12** Runner/VPS deployment, health checks, rollback/runbook and true E2E.\n- GitHub tracking: PR #99 (open draft, unmerged); Issue #100 defines full E2E acceptance criteria.\n\n## Completion gates (not yet passed)
1. Run core unit tests on VPS or CI and capture proof.
2. Connect existing Telegram/Popebot ingress to task manifest API without exposing secrets.
3. Configure Bridge service to reach Factory safely and support general project scope (current IMI_ONLY restriction remains).
4. Add worker adapters for design/build/test/audit/delivery with approved execution sandbox and allowlisted tools.
5. Implement Telegram status/result delivery and correlate task IDs.
6. Run end-to-end Telegram→Popebot→Bridge→Factory→artifact/report→Telegram test.
7. Backup/rollback docs and operator guide.

## Security
Never print bot tokens or environment values. Avoid arbitrary shell execution from chat input. Keep commands allowlisted, use project workspace isolation, require operator approval for destructive/paid/external actions, and record all task state transitions.


---

## 2027-01-01 Operational Update — supersedes earlier status where contradicted

### Confirmed Telegram behavior
- The owner's 11:05 message reached the existing Popebot bot. Telegram ingress/webhook and token were already functioning; the defect was in the response/command path.
- Production uses the existing Popebot v1.2.82 Telegram adapter and native POST_AUTH command registry. No second webhook, dispatcher, or parallel task database was added.
- Workspace/tool activity and reactions are suppressed from user-facing Telegram output. Stream errors and empty-tool-result cases now produce text fallback.
- Natural-language Factory status requests normalize to the native /factory status command.
- Explicit one-line build requests in the form کارخانه: بساز <goal> normalize to /factory create tg-<telegram-message-id> <goal>.
- The existing event-handler container was redeployed and health-checked successfully: GitHub Actions run 53114249095.

### Live Factory lifecycle now implemented
1. /factory create creates the private project repository and Factory task.
2. Popebot creates the implementation job in deferred mode.
3. The Bridge records the job ID/branch first; only then does Popebot start the agent container.
4. The completion callback verifies the matching task/job/repository/branch, exit code, source diff, commit SHA and PR.
5. Verified implementation moves the task to INDEPENDENT_REVIEW.
6. Popebot launches a separate agents/software-factory-auditor worker against the exact implementation SHA.
7. Auditor source access is read-only by policy. Its only permitted repository change is logs/<job-id>/audit-report.json; Bridge rejects any non-logs diff.
8. Bridge validates exact reviewed/tested SHA, independent reviewer identity, review PASS/PASS_WITH_NOTES, QA PASS, empty blockers, actual command/result evidence and report URL.
9. Successful audit+QA moves the task to CHIEF_APPROVAL. Chief approval is explicit via /factory approve <task-id> <approval_ref>, producing READY_FOR_MERGE. No automatic merge or deployment occurs.
10. Failed implementation/audit goes to BLOCKED; audit retry at INDEPENDENT_REVIEW starts a fresh auditor worker.

### Status, logs and notifications
- /factory status reports current stage, last recorded action, next executable step, PR and auditor status.
- /factory logs <task-id> combines implementation and auditor/QA logs.
- Completion, audit PASS and BLOCKED outcomes are returned as Persian text to the originating Telegram chat. Duplicate completion callbacks are idempotent and do not resend.
- The owner-scoped Bridge worker-attachment endpoint and idempotent completion callback are deployed on the existing Bridge service.

### Deployment and test evidence
- Bridge deployment with DB backup/health/rollback: run 53114166641.
- Popebot preparation with Compose backup, auditor scope and helper mount: run 53114209307.
- Existing Popebot event-handler deployment and health verification: run 53114249095.
- Canonical CI: 17 Python Bridge tests PASS and 22 Node tests PASS (8 Factory command, 7 Telegram adapter/intent, 7 completion/audit helper); existing smoke project build PASS: run 53114523744.
- Software Factory core suite: 9 tests PASS: run 53114527287.
- The live source branch remains factory-workspace-completion-2026-12-31; PR #99 remains open and unmerged.

### Acceptance still pending
- A real post-deploy owner Telegram message must confirm the visible response in the actual chat. The Runner cannot initiate an outbound test without the owner's Telegram chat identity.
- A real product task has not yet been run through implementation → independent audit/QA → Chief approval. The state machine, callbacks, retries and gates are unit-tested, but this is not yet an end-to-end product acceptance.
- Final operator runbook sign-off remains open. Do not mark the factory DONE until those live acceptance gates pass.



### Post-deploy runtime verification — 2027-01-01
- Restricted command imi-admin popebot-status reports the existing Popebot event-handler container Up and healthy, image stephengpope/thepopebot:event-handler-1.2.82, bound on host port 8080.
- Factory Bridge systemd service is active/running; listener 172.18.0.1:8091 is present.
- Popebot /api/ping returned HTTP 200.
- Read-only verification workflow: run 53114927986 PASS.
- This verifies deployment/runtime health, not yet a real Telegram conversation or a real product job through the entire worker chain.
