# IMI Operationalization Runbook — 2026-12-20

## Current verified state
- PR #15 is OPEN and Draft on `independent-market-intelligence/bootstrap`; head commit: `104c950e18ffb1fc74dba5e2c782d30dc2ff257b`.
- Research app is shadow-only. Broker execution, order routing, automatic strategy promotion, and real-money trading are explicitly disabled.
- Existing adapters are generic HTTPS contracts, not turnkey vendor integrations: market candles at `/v1/candles/snapshot`; NEWS/MACRO envelopes at `/v1/context/snapshot`.
- Provider configuration must not be filled with guessed IDs, licence references, datasets, or arbitrary endpoints. Configuration is not proof of licence or data quality.
- The latest PR head has no Actions runs returned for its head SHA in this inspection; prior run IDs mentioned in PR text refer to earlier commits, not the current head.
- The existing repo is shared with ELIA QUANT. Keep PR Draft and do not merge/deploy. No Railway services or secrets were altered.

## Required path to a credible live-data shadow demo
1. **Isolate repo first:** create a separately owned/private IMI repository only with explicit operator authorization; move the IMI tree/history and update CI, secrets, and service source. Until then, no deployment.
2. **Choose actual vendors:** operator selects providers and obtains their official API credentials and written licence/usage terms. Verify permitted live use, historical storage, redistribution, symbols, timeframes, quotas, and cost. No provider is accepted solely because a free tier exists.
3. **Implement vendor adapters:** map official response schemas to the existing strict snapshot contract; include server-side timestamps, dataset IDs, instrument/timeframe, provenance and licence evidence. Add unit/contract tests using vendor-published samples. No synthetic/fallback candles.
4. **Validate feed quality:** run read-only collection for EURUSD, GBPUSD, USDJPY and DXY/approved proxy; check missing/duplicate/out-of-order bars, stale timestamps, timezone/DST, symbol mapping, spread and gaps. Reject stale or incomplete feed.
5. **Context feed:** wire licensed news and macro source separately; verify event timestamps, currency impact, source identity and corrections. Do not invent impact labels or treat context as a hard signal vote.
6. **Costs & evidence:** set documented spread, commission, slippage and swap values per symbol/account type; persist source and timestamp. Run walk-forward and demo-only paper broker tests; account for open-position mark-to-market, capital occupancy, leverage/margin and concurrent exposure before interpreting portfolio equity.
7. **Broker demo only:** only after data/security/scientific gates pass, integrate a broker's official demo API or terminal bridge with credentials stored in secrets, strict demo-account identity check, order-size caps, kill switch, idempotency, audit logs, and no real-account fallback. This integration is not currently present.
8. **Run continuously:** shadow signals → paper ledger → demo broker, compare expected/actual fills and costs, monitor outages/drift, and require independent review before any budget or real account.
9. **Release gate:** separate repo, approved/licensed sources, verified feed, complete cost model, security review, sufficient OOS independent sample, documented drawdown/risk limits, demo broker reconciliation, rollback and explicit human approval. A win-rate target is not a guarantee.

## Blocker log
- **BLOCKED: vendor connection** — no named/approved vendor, credentials, licence proof or dataset contract configured.
- **BLOCKED: news/macro feed** — no independently verified provider configured.
- **BLOCKED: broker demo** — no broker selected or demo credentials/API; no order-routing implementation; must remain disabled.
- **BLOCKED: deployment isolation** — code remains in shared repo; do not merge/deploy.
- **BLOCKED: current-head CI evidence** — no Actions run for latest PR head found in this check; trigger/check CI before claiming latest commit green.
- **BLOCKED: scientific promotion** — historical licensed market evaluation and independent review remain outstanding.

## Next operator inputs needed
Provide the chosen vendor(s) and official API/license details or authorize a provider-selection research phase. Never share broker passwords or API secrets in chat; add them only to the isolated service's secret manager after review.


## Verification update — 2026-12-20 (latest branch head)

- Current PR #15 head checked: `83ff7fdb8f7430e6f4df56b05e6becfe9eeac0e3`.
- GitHub Actions run `50671570536` for this head completed with conclusion **success**. The workflow is “Independent Market Intelligence tests and package”.
- This supersedes the earlier “current-head CI evidence” blocker above: latest-head CI is now green. Keep the historical note as an audit trail; the blocker is closed for this commit only.
- PR #15 remains **OPEN / DRAFT / NOT MERGED**. No deployment, Railway edit, external feed, broker connection, signal emission, or trading was performed or authorized.
- Current remaining blockers are external/approval-dependent: physical repository separation; named vendor selection plus official credentials/licensing; NEWS/MACRO source; external AI model/provider activation; network egress/DNS controls; licensed real-market OOS validation and independent scientific/security review; and a broker demo implementation only after the preceding gates.
- Next safe work without credentials or release authorization: prepare a vendor-neutral provider comparison and integration acceptance checklist, using public vendor documentation only; do not select a provider, mark a feed connected, or write secrets into source control.


## Nightly family performance & tool audit UI (2026-12-20)

- Dashboard's **Daily Audit** section now displays a family-by-family summary for SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT: signal count, TP/profitable count, SL/loss count, active/waiting count, resolved count, and a 0–100 observed win-rate score.
- Score definition is explicitly descriptive: `TP / (TP + SL) × 100`. It is not a forecast or scientifically validated family rating; fewer than 20 resolved outcomes are marked `MINIMUM_SAMPLE_NOT_MET`. No resolved trades means score is unavailable.
- The report lists tool IDs recorded on signals by family, appended tool-evidence records, and same-day registered invention/research proposals. Newly registered invention entries are explicitly labeled as **research proposals, not implemented software tools**. Tool-evidence provenance is marked caller-attested, not vendor-authenticated; promotion remains forbidden.
- API: `GET /api/audit/latest`. Scheduled nightly run remains `22:30 Europe/Berlin` (configurable via `IMI_AUDIT_HOUR`, `IMI_AUDIT_MINUTE`, `IMI_TIMEZONE`); the dashboard's “show latest audit” button refreshes the report on demand.
- Added automated test `tests/test_nightly_family_audit.py`. CI for this new commit is pending; do not claim the feature is runtime-verified until the workflow completes.

- CI initially caught a duplicated scheduler keyword argument during integration; this was removed in commit `fd65ce67696fce1b6d5c986b9f1dcec89a24bc24`. A fresh CI run on the corrected branch head is required before this feature can be marked green.
