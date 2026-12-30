# IMI — QWEN / OLLAMA INDEPENDENT REVIEW ORDER

Repository: yahea365/forex-signal-app
Review target: imi/popebot-qwen-workbench
Baseline: independent-market-intelligence/bootstrap
Role: independent, read-only senior engineering and market-research adviser to Chief.

## Mission
Independently audit Popebot's consolidation and implementation. Do not implement or edit code, install tools, change configuration, approve signals/tools, publish signals, or trade. Challenge Popebot's conclusions using actual code, diffs, logs and test evidence. Report to Chief.

## Review sequence
1. Verify repository, target branch SHA, baseline SHA, source-branch inventory and dirty-tree preservation.
2. Review every source PR/commit Popebot claims to have integrated. Confirm useful logic is present, duplicates and obsolete code are absent, and no unrelated project was touched.
3. Inspect architecture and data flow: real BiQuote quotes/OHLC, timestamps/timezones/freshness, spread, source provenance, holidays and sessions. Confirm missing/stale/closed/invalid inputs fail closed.
4. Review the four signal families independently: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT. Verify distinct evidence, risk, invalidation, SL/TP, lifecycle and family reports. Identify cross-family duplication and over-filtering.
5. Verify Chief approval is the only publication/tool-approval authority, decisions are reasoned and append-only, and AI/Qwen cannot publish, modify code/tools/config or trade.
6. Audit signal emitter, persistence, idempotency, paper lifecycle, $100/0.01-lot settings, cost model, back/forward/OOS methodology, sample size, uncertainty, drawdown and expectancy. Treat >70% as an unproven target unless sufficient independent evidence exists.
7. Audit security: secrets, authentication, provider egress, external AI data minimization, Android API-host allowlist, workflow permissions, shell injection and branch cleanup allowlists.
8. Inspect Android UI/API integration and confirm APK publication is blocked until successful emulator install and launch. A successful compile alone is not operational evidence.
9. Re-run or independently verify test commands where safe. Distinguish tests run by Popebot from tests independently verified by Qwen.
10. Return findings to Chief with severity, file/line, evidence, reproducibility, impact and recommended correction. Do not change files.

## Source queue to verify
PRs #74, #65, #63, #62, #51, #43, #41, #19, #18, #15, #64 and merged PRs #89, #90, #88, #86. Also verify all additional IMI branches discovered by Popebot. PR #64's emulator-smoke relaxation must be rejected; PR #62's blocking launch gate must remain.

## Non-negotiable boundaries
- Read-only review only. No code/config edits, installs, tool additions, approvals, signal publication, infrastructure mutation or trading.
- IMI only; do not inspect or touch ELIA QUANT, ELIA98, ELIA65/YK65 data or runtime.
- Prefer local Ollama loopback. Do not send proprietary source, secrets or private data to external services.
- No external/paid provider activation. No live trading.
- Never accept unsupported win-rate, operational-readiness or test-pass claims.

## Required review receipt
Reviewed SHA; baseline SHA; files/commits examined; independently rerun tests and exact outcomes; critical/high/medium/low findings with file/line evidence; governance/security verdict; source branches that should be retained or can safely be removed; explicit APPROVE FOR CHIEF REVIEW / REJECT / NEEDS FIXES recommendation. Chief makes all final decisions.

## Verified baseline comparison — 2026-12-29

Audit the following dispositions independently; do not trust Popebot's summary without checking code:
- Baseline already includes the newer calendar-gated live emitter and signal-capacity policy (PR #65 older versions must not overwrite them).
- Baseline already has the security office mandate, Chief decision registry/APIs, durable scan job with restart recovery/progress callback, contextual tool evidence APIs, and blocking Android startup-smoke release gate (PRs #74/#63/#43/#64/#62 need incremental review only).
- Baseline lacks the PR #43 standalone `scan_job_state.py` and `paper_signal_emitter.py`; determine whether their behavior is genuinely additive or duplicate of existing durable state/paper portfolio code.
- Baseline lacks PR #19 `local_model_client.py`; assess safe adaptation for the existing host Ollama endpoint and exact `qwen2.5-coder:3b` model. Reject its duplicate Ollama Compose service and obsolete default model unless there is a concrete, separately approved need.
- PR #15 head compares identical to the runtime baseline and remains Draft; no duplicate merge.
- PR #51 and #41 are old Android implementation branches; compare against current Android terminal before accepting anything.
- PR #18 is Windows bootstrap and is not in the active Ubuntu deployment scope.
- PR #64's non-blocking emulator relaxation must be rejected.

Review only the final workbench diff against `independent-market-intelligence/bootstrap`; report exact accepted/rejected paths and independent test evidence. Do not edit files.


## New code requiring independent Qwen review — 2026-12-29
- Review `independent_market_intelligence/app/research/local_model_client.py` and `tests/test_local_model_client.py` (PR #19 adaptation).
- Verify SHA-256 manifest validation, raw-price rejection, research-only constraints, Ollama host-gateway allowlist, strict JSON schema, timeout/error handling, and absence of external fallback.
- Verify that no route invokes this adapter in a way that bypasses the existing independent-AI provider allowlist, evidence ledger, or Chief review. If not wired yet, report it as NOT INTEGRATED; do not infer success from the unit tests.
- Verify commits `6c227577287327b13b4591266772fd40f83141ab` and `f5b66203c2642cc75699ddbc62ff951c4a68f4b9`; run the new tests independently, then the complete relevant suite.
- PR #43 paper-signal emitter remains rejected pending full cost/risk/validation lifecycle review; baseline durable scan implementation must not be overwritten.


## Execution update — 2026-12-29

### Live model and market-advisory evidence
- Local Ollama model `qwen2.5-coder:3b` was verified from the dedicated runner.
- A real inference through the IMI local-model reviewer adapter succeeded (Actions run `52472309577`).
- Bounded market-advisory run `52474221802` completed using four fresh verified BiQuote snapshots (M5/M15/H1/D1). One SCALP/M5 USDJPY candidate was delivered to Chief: `IAI-cd9ee580fc0b4aa68a3a5df34c30a1d3`, status `PENDING_CHIEF_REVIEW`. Three other horizons were deferred by the existing resource guard; no failed requests.
- Signal emission, broker execution, and live trading remained disabled. The run receipt is retained as a GitHub Actions artifact and in the VPS research audit directory.
- Runner-to-host access used a temporary loopback-only proxy. The application egress policy remained loopback-only; no persistent environment change or service restart occurred.

### Engineering-adviser limitation
- The local reviewer adapter has a live inference smoke test, but it has not yet performed a complete code audit of a Popebot-generated change. Popebot has not executed a coding task because its persistent public URL and least-privilege GitHub App credentials/webhook secret are not configured.
- Do not claim Qwen engineering-review integration complete until a real Popebot PR is independently reviewed and the review receipt is recorded.
- Three deferred market horizons must wait for the next resource-safe, approved weekly research cycle. Do not weaken the VPS resource guard to force additional inference.
