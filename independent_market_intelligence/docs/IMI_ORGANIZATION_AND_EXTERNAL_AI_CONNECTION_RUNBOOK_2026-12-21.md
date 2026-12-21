# IMI Organizational Completion & External AI Connection Runbook

**Status date:** 2026-12-21  
**Project:** Independent Market Intelligence — Autonomous Quantitative Research Lab  
**Repository/branch:** `yahea365/forex-signal-app` / `independent-market-intelligence/bootstrap`  
**Status:** Research-only, not deployed, not merged, no live trading.

## Safety and independence invariants

- Keep IMI independent from ELIA QUANT, ELIA98 and YK65. Do not copy their secrets, databases, data entitlements, app code, or service configuration into IMI.
- Keep this work on the dedicated IMI branch and inside the IMI directory until a separately approved physically independent repository is created.
- No merge to main, public deployment, broker connection, real-money execution, or paid hosting without separate explicit authorization.
- All external model output is advisory evidence only. It cannot emit trade orders, create BUY/SELL instructions, veto a family, approve a method, promote a strategy, or bypass scientific gates.
- Missing provider credentials, missing licensed data, unavailable AI, malformed output, timeout, or provider disagreement must fail closed to WAIT/ABSTAIN and preserve a visible audit reason.
- Never send raw candles or credentials to a model. Use the server-built, checksum-bound feature/evidence manifest. Avoid transmitting personal or account data.

## Organizational completion checklist

| Workstream | Current state | Remaining acceptance condition |
|---|---|---|
| Four research families | Implemented as isolated research lanes | Validate separately on approved real historical data |
| Chief/Research Director and evidence council | Code exists; some specialist checks are deterministic rules | External models may supplement only after contract and evidence validation |
| Immutable snapshots and checksum registries | Implemented | Configure a lawful provider, verify license/provenance and independent attestation |
| Walk-forward, temporal purge, costs and dependence-aware statistics | Implemented as research screens | Complete preregistration, adequate independent OOS evidence, multiplicity correction and scientific review |
| News, macro and cross-asset context | Generic adapter contracts / limited public reference data | Obtain independent, current, verifiable feed and license evidence; do not treat ECB reference data as live FX |
| External AI | Gateway client and evidence contract exist; no provider connected | Choose provider, obtain API key, set allowlist and gateway/model identity, test real HTTPS response, validate schema, store receipt, audit costs/latency |
| Dashboard and API | Local app exists | Host persistently; free GitHub Actions CI is not a permanent API service |
| Scheduled audit | Local scheduler and workflow exist | Persistently host API or configure an authorized runner with required secrets and durable storage |
| Repository isolation | Incomplete: IMI directory remains in shared repo | Create/confirm a separate IMI repository and migrate only IMI files with review; no merge into product repo |
| Scientific/operational release | Blocked by readiness gates | External independent review, reproducibility, licensing, security, and explicit release approval |

## External AI provider connection — exact procedure

The code currently supports an **operator-managed HTTPS gateway** at `POST /v1/specialist/review`, not a direct vendor API. The gateway must accept `imi-specialist-gateway-v1` and return a provider/model/role-bound output that passes the IMI specialist evidence contract.

Required server secrets/configuration (set in the hosting platform's secret manager; never commit them):
- `IMI_SPECIALIST_GATEWAY_URL` — HTTPS base URL for the gateway
- `IMI_SPECIALIST_GATEWAY_TOKEN` — bearer credential
- `IMI_SPECIALIST_GATEWAY_PROVIDER_ID` — exact provider ID
- `IMI_SPECIALIST_GATEWAY_MODEL_ID` — exact model ID/router
- `IMI_SPECIALIST_GATEWAY_MODEL_VERSION` — fixed model/version label
- `IMI_ALLOWED_SPECIALIST_GATEWAY_HOSTS` — exact hostname allowlist, no wildcards
- `IMI_APPROVED_SPECIALIST_PROVIDERS` — operator-reviewed provider IDs; must include the exact configured provider ID

Connection acceptance tests:
1. Confirm provider/gateway privacy, retention, data-use, pricing, rate limits, uptime and model identity from its current terms. Do not claim a free/unlimited tier unless the provider documents it.
2. Confirm HTTPS hostname is exact and allowlisted; redirects are disabled; outbound payload contains only the versioned feature manifest and evidence references.
3. Run a harmless connectivity/model-identity check, then a real snapshot-bound role review.
4. Reject any response with mismatched provider/model/version/role/request hash/snapshot/evidence refs, future timestamp, invalid schema, uncalibrated numeric confidence, or non-ABSTAIN response without required evidence.
5. Store validated output in the append-only evidence registry; label it `EXTERNAL_MODEL_OUTPUT_UNVERIFIED` and `ADVISORY_EVIDENCE_NOT_A_VOTE`.
6. Test timeout, 429, 5xx, invalid JSON, wrong identity, malicious instructions, abstention and provider disagreement. No fallback may fabricate a result.
7. Monitor request count, token usage, latency and spend. Set a hard budget/limit before production use.

## Current blockers — must not be disguised as completed

- No external AI provider or gateway credentials have been supplied/configured; therefore no live external AI connection can be truthfully reported yet.
- A provider API key and a reachable gateway (or a separately implemented direct-vendor adapter) are needed. Do not place secrets in GitHub files or chat.
- Render currently requires payment information for service creation; Railway trial has expired. No permanent public API is currently online.
- A free, fast, reliable and documented **unlimited** external model endpoint has not been verified. Free tiers may be capped or change; do not rely on them as a production guarantee.
- The lab has no approved licensed market/news/macro feed, so external AI reviews cannot establish market prediction quality by themselves.

## Safe next sequence

1. Keep all research and CI on the IMI branch; confirm the latest workflow passes.
2. Select an external AI provider/gateway only after reviewing current terms and a budget/rate limit. Supply its credentials through secret settings, not repository files.
3. Run contract and fault-injection tests; verify evidence receipt persistence and advisory-only behavior.
4. Complete lawful data-source and provenance configuration; test on historical data with costs.
5. Finish independent repository isolation and persistent hosting only when a no-card/free option or separately approved ≤$5/month host is available.
6. Require independent scientific review and explicit release approval before any operational status change.

**Truthful status:** AI integration boundary and validation client are implemented; live provider connection, persistent public hosting, approved data feeds, independent repository isolation and operational/scientific release remain incomplete.
