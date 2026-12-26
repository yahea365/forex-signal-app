# IMI Security Office & External Reviewer — Minimal Activation Plan

**Status:** Governance and organization-chart foundations committed to the isolated draft branch. Runtime activation is intentionally pending.
**Scope:** IMI only. No ELIA changes, no live trading, and no interference with the active QWEN/Ollama audit.

## What is prepared

- Central organizational role `SECURITY-INFORMATION-PROTECTION-OFFICE-001`.
- External reviewer role `EXTERNAL-AI-QUALITY-REVIEWER-001`.
- Organization manifest exposes the security office, its reporting line, fail-closed egress authority, prohibited data classes, and reviewer schedule.
- Nightly reviewer target: after internal audit, 22:30 Europe/Berlin.
- Weekly reviewer target: Sunday 20:00 Europe/Berlin.
- Reports are addressed to the Chief and project owner and retained in the internal append-only register.
- Groq is only a provider candidate. It is not connected, approved, or activated by this change.

## Minimal operator involvement target

The eventual activation is intentionally limited to at most two operator actions:

1. Create a Groq API key and place it in the existing protected runtime secret file at `$HOME/.config/imi/runtime.env` as `GROQ_API_KEY`. Do not send the key in chat, commit it, put it in APK assets, or pass it as a shell argument. File permissions must remain 0600.
2. After the external report-review adapter, security gateway, tests, and scheduler are implemented and the QWEN audit has completed, run one reviewed activation/preflight command supplied by the IMI maintainer.

**Do not run the existing `deploy/install-vps-user-service.sh` for this task while QWEN is active:** it can replace/restart the IMI application process. It is not a safe setup shortcut during an in-progress audit.

## Why activation is not a two-command task yet

The repository already has a Groq-compatible specialist-panel client that sends a server-built derived-feature manifest. That is not the same as an independent nightly/weekly quality-reviewer workflow. The latter still needs:
- a separate report-only adapter and strict allowlisted aggregate schema;
- local redaction/classification and a fail-closed security gate;
- append-only reviewer report persistence and delivery to Chief/project owner;
- independent nightly/weekly scheduling that cannot block or restart QWEN;
- tests for leakage attempts, prompt injection, quotas, provider outage, and zero-cost behavior;
- verified current Groq free-tier and privacy terms for the actual account/model/endpoint.

Until those items pass review, no API key should be requested for this workflow and no external request should be sent. This avoids collecting a key before it can be used safely.

## Non-interference

External reviewer errors, timeouts, quotas, or outages must only skip/queue the external review. They must never stop, retry, restart, reconfigure, or alter the current QWEN audit, Ollama, GitHub Runner, databases, or production service.


## Update 2026-12-26 — second-AI foundation

The provider-neutral second-AI architecture, security gates, free-tier cost lock, privacy conditions, implementation sequence, and two-action operator target are now specified in:

`independent_market_intelligence/docs/IMI_EXTERNAL_SECOND_AI_FOUNDATION_001_FA.md`

This is a design/acceptance specification only. It does not mean that the external reviewer adapter, SIPO runtime gate, append-only reviewer workflow, scheduler, provider connection, or API key is implemented. Current status remains `DESIGNED_NOT_IMPLEMENTED`.

**Operator instruction:** Do not create or submit a provider API key yet. Wait for the implementation and security-test evidence, completion of the active QWEN audit, and explicit Chief approval. The existing VPS service installer remains prohibited during the active QWEN audit because it may restart the application.
