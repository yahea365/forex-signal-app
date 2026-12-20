# IMI Operational Activation — Blocker Log

**Recorded:** 2026-12-20  
**Branch:** `independent-market-intelligence/bootstrap`  
**Status:** BLOCKED — shadow research only; no deployment or live operation performed.

## Verified in repository
- Generic HTTPS market-data adapter exists and validates provider/dataset/licence identifiers, requested symbol/timeframe, and OHLC history. It fails closed and does not synthesize candles.
- Generic HTTPS NEWS/MACRO context adapter exists and validates provider, kind, licence reference, and dataset identity.
- Public ECB daily EUR/USD reference-rate reader exists. It is explicitly reference context only, not executable FX pricing or intraday candles.
- External AI specialist gateway, strict output contract, advisory evidence ledger, and specialist panel endpoint exist.
- Readiness is fail-closed and explicitly keeps trading disabled.
- A repeatable external specialist connection smoke-test script and verification procedure were added in this branch.

## Latest verification (2026-12-20)

- Branch head: `089c57b4a55bde7208e90aaec9fcd7d06c2af482`.
- GitHub Actions run [50674456253](https://github.com/yahea365/forex-signal-app/actions/runs/50674456253) completed successfully on this exact head.
- Both CI jobs succeeded: `test` and `source-package`. Python compilation and dashboard JavaScript syntax validation passed; **795 tests passed, 1 warning in 31.57s**.
- The dashboard now has three navigable pages: (1) project workspace with stored research signal cards and distinct colored entry range, stop-loss and take-profit levels; (2) autonomous project history combining the authenticated Chief inbox, registered inventions and experiments; and (3) the report book with persisted nightly, daily and weekly audit reports.
- Nightly audit runs are now archived individually while the stable latest-report file remains available. The read-only audit-history API lists archived nightly reports and daily audit records without triggering a new audit. Weekly reports use the existing append-only Quality Office registry and are generated only when an authorized user explicitly selects the dashboard action.
- The signal cards render only stored signal records. They do not create synthetic signals or prices; signal emission, broker routing, order execution and automatic promotion remain disabled.
- This CI validates code, dashboard syntax, tests and packaging only. It does not validate live data, vendor licences, predictive performance, scientific claims, external AI connectivity, infrastructure egress, or production readiness.
- PR #15 remains open and Draft. No merge or deployment was performed. The current branch remains in the shared repository.

## Hard blockers — cannot be safely or truthfully completed from repository access alone
1. **Licensed price feed:** no real vendor, dataset, licence proof, endpoint, or credentials are configured. The generic adapter needs a vendor that implements the documented snapshot contract or a vendor-specific adapter, plus operator-approved instrument/timeframe coverage.
2. **NEWS/MACRO feed:** no real vendor, licence proof, endpoint, or credentials are configured. A context provider must supply verifiable timestamped, source-attributed evidence and the agreed NEWS/MACRO envelope.
3. **External AI specialists:** no gateway URL/token/provider/model/version or approved provider ID is configured. No successful live model response has been verified.
4. **Transaction costs:** spread, commission, slippage, and swap settings are blank in the sample configuration and require instrument-, venue-, and account-specific approved values.
5. **Physical repository isolation:** this project still resides under `yahea365/forex-signal-app`. PR #15 explicitly requires a separate repository and independent isolation review before merge/deployment.
6. **Infrastructure egress security:** exact hostname allowlists exist in application code, but DNS/IP pinning and outbound firewall enforcement require infrastructure-level configuration and verification.
7. **Independent validation:** real licensed-data ingestion, data-quality monitoring, scientific review, calibration, and prospective out-of-sample evaluation are not established by code presence or CI success.
8. **Deployment/release:** PR #15 is explicitly Draft and says do not merge or deploy before isolation, independent scientific/security review, and separate release approval. The existing Railway service was previously identified as linked to a different ELIA branch; it must not be repointed as a shortcut.

## Required operator-supplied items
- Approved price-data vendor, instrument list, timeframes, dataset IDs, licence/redistribution terms, API endpoint and secret-manager credential.
- Approved NEWS/MACRO vendor, coverage (calendar releases, actual/forecast/previous values, revisions, central-bank/rates data), licence terms, endpoint and credential.
- Approved external model vendor/gateway, exact model/version, data-processing approval, endpoint, credential, and approved provider identifier.
- Actual transaction-cost schedules for the intended instruments and venue.
- A separately provisioned isolated GitHub repository and approved infrastructure target, plus authorization for any release/deployment.
- Network egress/DNS controls and an independent reviewer for data licensing, security and scientific validity.

## Safety decision
No provider credentials, licences, vendor identities, prices, news, model outputs, or deployment approvals may be fabricated. Do not copy credentials from ELIA QUANT/ELIA98/YK65. Do not merge or deploy this branch, enable order routing, or claim operational/live readiness while any blocker remains. Continue only after the missing operator inputs and the separate approvals above are available.

## Exit criteria
The organization may be described as **operational for shadow research** only after licensed live feeds and the external model pass recorded end-to-end tests, costs and provenance are persisted, DNS/IP egress is enforced, and independent validation is complete. Any production release additionally requires repository isolation and explicit release approval. Live trading is not an exit criterion and remains disabled.
