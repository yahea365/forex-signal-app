# IMI Organization Implementation Status

**Project:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**Branch:** `independent-market-intelligence/bootstrap`  
**Status:** Research application / shadow workflow. No broker execution or live-trading authority.

## Implemented and connected in code

- Four separately identified research families: SCALP, SWING, MULTI_DAY, FUTURE_TURNING_POINT; family manager reports and risk/exit policy registries.
- Fifth independent AI candidate generator with four scope IDs, AI provider/model/prompt lineage, derived-feature evidence validation, counter-evidence, server-derived reference/targets, immutable candidate ledger, and Chief-facing AI review routes.
- Organization Chief inbox now includes AI candidates explicitly tagged `AI` and `direct_to_chief`.
- Chief decision endpoint now resolves real stored candidates before accepting a decision. Family identity must match. Evidence must include verified snapshot ID and checksum; AI review additionally requires candidate content checksum.
- Candidate generation explicitly records `PENDING_CHIEF_REVIEW` and `PENDING_CHIEF_APPROVAL`; it is not itself organization-approved output.
- Chief-approved research output API lists only evidence-bound candidates with an APPROVE decision, resolves candidate again, and keeps broker/live execution disabled.
- Premium Persian mobile terminal includes Chief decision form/ledger/inbox, Chief-approved signal cards, AI index + pending review tags, and four horizon families.
- Free public adapters/routes exist for GDELT headline metadata, Yahoo chart history, Frankfurter/ECB reference rates, Stooq historical FX/index, Eurostat macro series, and BiQuote indicative quotes/OHLC. Source labels and retrieval/market timestamps are shown where provided.
- Yahoo chart route and terminal selector now expose M5, M15, H1, D1. Unsupported provider intervals return errors; no synthetic bars are substituted.
- GDELT articles receive stable `news_id` identifiers from article URL + publication time, so news can be referenced in research context/tool routing.
- Nightly report registry/scheduler defaults to 22:30 Europe/Berlin; weekly quality office defaults to Sunday 20:00. They remain process-quality reviews, not claims of forecast profitability.
- Tool specialization is evidence-led and keyed by tool/version, family, pair, session, and news event; promotion requires adequate matured OOS evidence, cost accounting, and review.
- Invention pipeline includes need reporting, invention registration, independent assessment, and Chief-controlled adoption policy. No automatic self-promotion.

## Safety and output semantics

- A generated technical candidate is a rule-based research trade plan from validated provider candles and a current indicative BiQuote quote; it is **not** a performance-validated or calibrated signal.
- Chief APPROVE currently means **organization-approved research card inside the app** only. It does not activate broker execution, order routing, or live trading.
- AI candidate generation is a separate external model hypothesis; shared market snapshots mean statistical independence is not established.
- The app must not show made-up win rates, fabricated news, synthetic holiday candles, or proxy prices as live data.
- Any provider outage, missing credentials, stale data, invalid evidence, or unknown source remains visible as a blocker/no-data state.

## External AI runtime

The code supports a server-side Groq-compatible external AI provider, allowlisting, candidate generation, and status reporting. The sample configuration enables the independent AI generator and lists a Groq provider preset, but **a sample file is not proof of runtime secret configuration or successful model calls**. The production connection is verified only when the authenticated generator status reports a successful model call/candidate. Never expose the provider key in the APK or UI.

## Remaining verification / work

1. Confirm current production server environment has the required private provider secret and approved gateway/provider settings, then run an authenticated model call and record the result. No secret is read from the repository or APK.
2. Finish and verify current CI run after the latest Chief gate, multi-timeframe chart, and news-ID changes.
3. Confirm APK installation and launch on an Android device/emulator, not just package/signature success.
4. Verify scheduled nightly/weekly executions and Chief report delivery in runtime logs; code/schedule configuration alone is not proof of a successful run.
5. Expand family-specific signal science beyond the current common EMA20/EMA50 + RSI14 + 20-bar breakout + ATR risk baseline. Add rigorously validated wave/structure, macro/news/DXY-aware analysis and distinct family-specific detectors before calling the analysis suite comprehensive.
6. Build a matured, source-bound outcome dataset and complete independent OOS calibration, cost-adjusted expectancy, robustness, and sample-size gates before any performance claim or demo execution authorization.

## Verification rule

A feature is called **implemented** when source and tests exist; **CI verified** only after a passing workflow on the relevant commit; **runtime verified** only after a live authenticated integration/test; **production enabled** only after explicit operator approval. These labels must not be conflated.
