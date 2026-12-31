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
