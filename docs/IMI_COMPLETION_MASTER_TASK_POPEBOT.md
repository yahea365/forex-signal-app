# IMI COMPLETION MASTER TASK — QWEN / POPEBOT

## Assignment
Independently assess whether you can directly implement, test, and take Independent Market Intelligence (IMI) to a professional, operational, user-testable state. This is an execution task, not a generic roadmap or documentation-only PR.

## Repo and safety
- Repo: https://github.com/yahea365/forex-signal-app
- Branch: independent-market-intelligence/bootstrap
- Work only in IMI-owned source, workflow, config-template, test and docs paths.
- Absolutely do not modify ELIA QUANT, ELIA98, ELIA65, their APKs, branches, packages, runtime or data.
- No live trading, broker orders, fabricated quotes/signals/win rates/test evidence, secret disclosure, destructive migration/reset, production deployment or service restart without explicit approval.
- Preserve current data and compatibility; use incremental fixes and tests.

## First deliverable: capability proof + immediate execution
Inspect actual repository, branch/SHA, workflows, source, test suite, VPS/Runner/Ollama availability, market providers and current APK/build/runtime evidence. State what you can actually read/write/run/build/dispatch/deploy and what exact permission/tool is missing. Identify defects with evidence, file/symbol/line, severity, impact and fix. Then begin safe, concrete code/test fixes immediately; do not stop at an audit or plan.

## Required operational IMI
1. **Real market data:** app/backend connection; valid provider data with source, timestamp, timezone, freshness, spread/quality and provider health. Fail closed on missing/stale/invalid/closed-market/low-quality prices; explain scan blockers. No fallbacks that silently fake data.
2. **Calendar/sessions:** economic calendar, trading sessions and official holidays across major forex centers; closures, reduced liquidity, altered hours and stale prices; store source/timezone/update/freshness.
3. **Four independent signal engines:** SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT; distinct logic/manager/config, tests and reports. Real-data candidates include pair, direction, time/source, entry/zone, SL, targets, rationale, risk, invalidation, quality, lifecycle. Show candidates and rejection reasons transparently; avoid Chief over-filtering valid signals.
4. **Chief governance:** Chief is final approver for every signal and every new operational tool. Evidence-based approve/reject, reason and audit log. No publish or paper trade without approval.
5. **AI / research:** QWEN+Ollama together are ONE fifth advisory family for all four managers; they cannot publish signals, add tools, change code/config or trade. External independent AI adviser is separate; if unavailable, label unavailable, never pretend connected. AI Board must show source/time/evidence/caveats. Invention lab proposals require Chief approval and tests.
6. **Evaluation:** reproducible back/forward/OOS testing; costs/spread/slippage assumptions, sample size, expectancy, drawdown, win rate and statistical uncertainty. Never claim performance without recorded evidence.
7. **Paper trading only:** $100 starting balance, 0.01 lot preference; approved signals only, risk controls, lifecycle, P&L/equity and persistent ledger. Live trading remains disabled.
8. **Professional UI:** premium institutional dark Android/web terminal, functional navigation and screens for Chief, four families, AI Board, invention lab, signals, charts, DXY/news/calendar, audits/reports, paper ledger, data/model labs. UI must actually connect to API and show real status/error states.
9. **Engineering/security:** API integration, auth/config/secrets, validated input, persistence and source-of-truth consistency; investigate SQLite/PostgreSQL/Redis and 35-SQLite issue; backups/restore, logs/metrics, monitoring and safe failures. No credentials committed.
10. **Android evidence:** build debug APK, install/start on emulator/device, capture logcat/activity/screenshot, test backend connection/data refresh/scan/approval/paper ledger/failure states, record version and checksum. Debug APK is user-testable only; don't call release-ready without release-signing/release checks.

## Execution order
A. Establish state and inspect latest failures; separate build success, Playwright, emulator install/start, and actual app/backend functionality.
B. Run unit/integration/security/contract tests; reproduce failures; audit workflow triggers, shell compatibility, permissions/secrets, branch/SHA, and jobs that falsely claim success.
C. Test provider/API health read-only and trace data through signal engines and Chief approval.
D. Fix concrete blockers in source/tests; no roadmap-only PRs.
E. Implement highest-priority missing operations in safe increments, preserving user data.
F. Build and verify APK + backend connectivity + real data + scan + Chief gate + paper ledger + reports + fail states.
G. Return execution receipt: commits/PRs, changed files, commands/workflows, evidence/artifacts, tests pass/fail, actual runtime status, remaining blockers and next tasks.

## Honest status
For each requirement mark IMPLEMENTED+TESTED, IMPLEMENTED+NOT TESTED, PARTIAL, BLOCKED or NOT IMPLEMENTED. Include evidence, time, SHA and logs. A build/UI alone is not operational completion. If unable to write/run, provide exact patch or Runner job and identify the blocker. Work autonomously on safe IMI-only code; ask only for genuinely required access or risky production approval.

**Start now:** inspect, diagnose, execute safe fixes, and determine whether you can deliver an operational user-testable IMI. Report real results, not just intentions.