# IMI AI roles and full-system audit — 2026-12-26

Continuation: AUTONOMOUS_IMI_CONTINUATION_2026-12-19
Repository: yahea365/forex-signal-app
Branch: independent-market-intelligence/bootstrap

## Required correct org chart (user-confirmed)

### Fifth family: Ollama AI
Ollama is the fifth AI family/provider in the IMI organization. It is an operational research and advisory family, not a human-style Chief role. Its remit:
- Generate research/signal candidates across the four established families: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT.
- Send candidate signals, analysis, evidence, uncertainty, source/data timestamps and warnings to the relevant family manager and Chief/Chief inbox.
- Serve as cross-organization AI adviser to every manager, tool, scanner, analyzer, research/invention lab, quality/audit/reporting function and other organizational levels.
- Support analysis and proposals only. No independent signal publication, no autonomous code/config/tool modification, no live trading. Chief remains final approver; publication remains gated.

### Qwen: Senior adviser to the Chief only
Qwen2.5-Coder:3B runs through Ollama on VPS (historically Ollama 0.40.26 at 127.0.0.1:11434; verify live). Qwen's specific organizational role is **Senior Chief Advisor & Independent System Auditor**:
- Advise the Chief directly on all four signal families, Ollama fifth-family recommendations, organization, research, tools, evidence, risks, reports, system quality and operational decisions.
- Conduct whole-system independent audit and report findings/recommendations directly to Chief, with durable audit record.
- Qwen is NOT a second fifth family and NOT a universal direct adviser to every manager/tool; that broad consultative role belongs to the Ollama fifth family.
- Qwen has no authority to approve/publish signals, change code/config, install tools, or trade live.

## Full end-to-end audit to execute using Qwen
Audit repository and deployed IMI runtime from beginning to end:
- org chart/role boundaries, four signal families and fifth Ollama family
- Chief approval workflow, AI candidate intake and evidence/audit log persistence
- code architecture, APIs, jobs/scheduler, data adapters, data provenance, timestamps, stale/future candle checks, market-closed/weekend/no-live-data behavior and fail-closed safety
- signal research/scanners/analyzers/tools, candidate quality and proof limits; never fabricate win-rate or live-data claims
- app UI, Android/WebView/APK build/startup, black-screen causes, navigation, responsive layout and errors
- Subframe UI state: all requested visual changes are saved in Subframe and 375px preview captured, but design is NOT yet ported to APK code, installed on phone, or device-tested. Track as explicit handoff/QA blocker; do not mark done.
- paper trading assumptions and constraints; live trading disabled
- dependencies, test coverage, secrets/security, services, logs, backups, monitoring, deploy/rollback and readiness

Output required:
1. Full report saved in docs/audit/ (or existing audit ledger location if suitable) with timestamp, commit/runtime scope, audit method, findings and evidence.
2. Severity-ranked findings (Critical/High/Medium/Low), confirmed defects vs risks vs missing tests vs unknowns, reproduction steps and recommended fixes.
3. Chief inbox/decision queue entry or durable route if the app has this facility; do not falsely claim routed if unavailable.
4. Integration tests: actual Ollama /api/tags and /api/generate or /api/chat call, correct model verified, Ollama fifth-family candidate/advisory pathway, Qwen Chief-only audit pathway, persistence and routing, negative tests proving no autonomous publication/code changes/live trades.
5. Tests/build health, service/readiness health, and truthful deployment status.
6. If implementation changes are necessary, additive changes only, keep trading and signal publication disabled, preserve ELIA QUANT/ELIA98/YK65 untouched, run tests before deployment, and report exact commit and evidence.

## Status tracking
Subframe design/375px preview: saved and previewed.
APK UI port: NOT DONE.
Android installation: NOT DONE.
Physical phone QA: NOT DONE.
Ollama/Qwen live integration and whole-system audit: MUST verify and execute, not infer from model installation or prior provider-configuration tests.
