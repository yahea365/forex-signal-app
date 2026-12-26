# IMI Full-System Audit and Remediation Record — 2026-12-26

## Scope and safety boundary

This work is isolated on branch `imi/full-audit-remediation-20261226`. It does not modify ELIA QUANT / ELIA98 / YK65, deploy to the VPS, restart services, migrate databases, enable paid AI usage, enable live trading, or remove existing IMI components. The Android native shell found during inspection contains ELIA 98 notification branding; it is outside this IMI remediation scope and was not changed.

## Subframe workspace audit

Workspace inspected: `IMI Android App` in Subframe.

Initial findings:
- Ten existing pages were present.
- Two settings pages were empty.
- The Paper Trading Desk used a light background and white cards while the core command, Chief and division pages use the institutional dark system.
- The Command Dashboard showed hard-coded market prices, signal cards, win-rate/expectancy figures, active counts, agent states and proposal counts without live-data provenance. These were unsafe to present as verified live performance.
- The Command Dashboard and several other pages had no configured click interactions. Chief and Division had only partial navigation.
- The launcher/intro page displayed a stale 1.3.2 label.
- AI was described inside the Chief/Division workspace but had no dedicated fifth-family advisory hub.

Changes made in Subframe:
- Added a dedicated `IMI Fifth Family · AI Advisory Hub` page with advisory coverage for Chief, all four family managers, research tools/sciences, invention, quality, risk and organization objectives.
- Made AI governance explicit: advisory authority only; no independent signal publication, tool approval, code changes, deployment or trading.
- Added explicit external-AI verification state; no successful external response is claimed until a real receipt exists.
- Added nightly/weekly review and evidence-receipt requirements to the AI hub.
- Connected the Chief AI navigation item and Division AI item to the new AI hub; added a return link to the Chief room.
- Rebuilt both previously empty settings pages as Appearance & Themes and Data & Governance views.
- Appearance settings define the Institutional Dark palette, IBM Plex typography and four family color identities.
- Data settings define IANA session timezones, UTC storage, holiday-calendar provenance and authority boundaries.
- Replaced the dashboard's visible sample quotes, signal levels, performance figures, active counts, timestamps and agent status claims with explicit NOT VERIFIED / unavailable states. The decorative chart still needs to be clearly marked as a non-live visual placeholder or replaced by an empty data state.
- Converted the Paper Trading Desk from a light theme to the institutional dark palette and corrected key warning/empty-state contrast. A dense ledger section still needs a dedicated mobile table/card treatment.
- Replaced the launcher page's stale 1.3.2 label with an explicit statement that the Android package remains unverified pending build and device cold-start checks.
- Connected Command bottom navigation for Signals, Charts, News and Ledger to the available destination pages. Some top-bar and secondary controls remain without verified interactions.
- Screenshots were checked at a 390px mobile viewport. The AI hub is taller than one viewport and was reviewed in two captures; Paper Trading and Command Dashboard were also reviewed at mobile width.

Not yet complete in Subframe:
- Paper Trading is now dark but still needs a dense-ledger mobile layout pass and a full click-by-click interaction audit.
- The Command Dashboard chart remains a decorative preview; it must not be interpreted as verified live candles.
- Some secondary navigation and top-bar controls remain unconnected. Settings pages exist but are not yet fully linked from every workspace.
- The design prototype is not yet implemented as Android runtime UI.
- This is a Subframe design prototype; settings do not yet mutate Android runtime preferences.

## Engineering changes in this branch

### Four differentiated family engines

Added `app/research/family_market_engines.py` and connected it to `FamilyManager.scan` via `scanner_suite.run_specialist_scanners(snapshot, family=...)`.

- SCALP: short-horizon candle-pressure and range-expansion proxy. It explicitly reports that tick direction, bid/ask spread, order-book depth and trade volume are unavailable.
- SWING: multi-window trend, higher-high/higher-low structure and ATR-normalized pullback diagnostics.
- MULTI_DAY: longer-horizon drift, trend-efficiency and realized-volatility-regime diagnostics. It explicitly reports missing macro rates, inflation surprises, DXY/cross-asset and carry inputs.
- FUTURE_TURNING_POINT: uses the confirmed-pivot/reversal diagnostic engine and never emits a probability or trade signal.

These are algorithmically distinct research diagnostics, not statistically independent data sources and not validated strategies. OHLC-only data cannot establish true order flow, liquidity or adverse selection. All four outputs remain research-only with signal voting and trading disabled.

### Turning-point research

The existing turning-point detector confirms local pivot location and a subsequent directional candle break. It returns no calibrated probability and no win-rate claim. It remains research-only. A preregistered chronological walk-forward/out-of-sample study with sufficient real historical data, cost modelling and independent review is still required before any probability or production signal is permitted.

### SL/TP scientific validation

The current structural/ATR exit planner explicitly marks its search parameters as `UNVALIDATED_RESEARCH_PARAMETERS_REQUIRE_PREREGISTERED_OOS_TESTS`. It does not account for all real execution costs, gaps or event jumps and does not size positions. No scientific optimization or out-of-sample validation is claimed in this branch. Existing risk geometry remains research-only.

### External AI

The generic, keyless OVH connectivity probe passed in GitHub CI using model `gpt-oss-20b` (HTTP response and JSON contract valid; latency 2,422 ms; response SHA-256 `a1193cc62feac6a1f368dcebf0865875f48bb43986b3830ff09fa6ee32a958e0`; provider did not return a request ID). A redacted append-only JSONL CI evidence receipt was uploaded as an artifact. This proves the anonymous endpoint can answer a generic test prompt from the CI runner; it does not prove that the live IMI application gateway is configured or that the response was written into the runtime specialist evidence ledger. No paid provider or credit was activated.

### Nightly and weekly reviews

The scheduler already has nightly and weekly jobs and a persistent executive report. This branch adds a matured-outcome join from the append-only outcome ledger and adds a nightly signal review stage when an outcome-ledger contract is supplied. Weekly quality reports can now embed the same matured-outcome review. The review does not fabricate R-multiples: where the ledger only contains net basis points, the report labels expectancy as BPS and leaves net R null.

Actual VPS scheduler execution and Chief/AI receipt delivery have not yet been re-verified. A source-level scheduler change is not proof of runtime execution.

### Session/DST/calendar

`session_tool_routing.py` now evaluates Tokyo, London and New York sessions in their own IANA timezones, making DST transitions independent and explicit. It accepts a versioned holiday calendar with closed days and early-close records. Without a supplied calendar, the returned holiday status is explicitly `NOT_CONFIGURED`; the code does not pretend that hard-coded dates constitute a complete real-market holiday calendar.

A trusted calendar data source and production feed integration are still required for definitive holiday/early-close decisions.

## Tests added

- `tests/test_market_session_calendar.py`: IANA/DST transitions, London–New York overlap, Tokyo local time, weekend handling, versioned holiday closure, early close, missing-calendar status and invalid timezone handling.
- `tests/test_family_market_engines.py`: family-specific engine versions, diagnostic-only safety, missing-input disclosure, family-manager dispatch and fail-closed data sufficiency.
- `tests/test_matured_outcome_review_integration.py`: immutable ledger join, BPS expectancy semantics and invalid-ledger rejection.

Synthetic test fixtures verify code mechanics only. They are not market evidence and must never be used to claim win rate, expectancy or profitability.

## Acceptance gates still required before a complete release

1. Run the full repository test suite and resolve all failures.
2. Run the Android/WebView build, static asset checks, cold-start and deep-link tests; inspect logcat and device screenshots on the target Android phone.
3. Convert Paper Trading and all remaining UI pages to the shared dark design system; wire and test every navigation/control interaction.
4. Run turning-point and SL/TP preregistered walk-forward studies on licensed, timestamped historical data with spread, commission, slippage, swap and event/gap assumptions.
5. Perform a real external-AI call through the approved provider path and persist a verifiable receipt in the IMI evidence ledger. Any paid provider requires separate approval.
6. Connect a versioned market holiday/early-close calendar feed and test all relevant DST transitions.
7. Verify nightly and weekly executions on the VPS and retrieve the actual report/Chief delivery receipts.
8. Only after all gates pass, prepare a release candidate. Do not infer runtime readiness from source tests or a merged PR.

## Current release posture

`RESEARCH_ONLY`; live trading disabled; no production promotion; no VPS deployment performed by this branch. The 70% win-rate figure remains an objective, not a measured result or guarantee.
