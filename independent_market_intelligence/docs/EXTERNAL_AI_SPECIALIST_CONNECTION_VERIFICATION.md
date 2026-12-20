# External AI Specialist Gateway — Connection Verification

**Scope:** Independent Market Intelligence (IMI) only. This does not touch ELIA QUANT, ELIA98, YK65, Railway deployment, broker access, live orders, or strategy promotion.

## Truthful implementation status
The code already contains an operator-configured HTTPS gateway client, strict provider/model/role response identity checks, a specialist panel endpoint, output validation, and an append-only specialist evidence registry. The API runs requested expert roles in parallel (up to four workers), and its response explicitly marks outputs as advisory evidence, Chief Engineer-only decision authority, no signal emission, and promotion forbidden.

The existence of this code does **not** prove a vendor/model is configured, reachable, responding, or scientifically useful. The default sample configuration leaves all gateway credentials/identities/host allowlists blank. No secret values or live runtime logs were inspected.

## Supported connection contract
Configure the gateway operator-side to accept:
- `POST /v1/specialist/review`
- Contract marker `imi-specialist-gateway-v1`
- A role from the IMI specialist role registry
- A server-built, checksum-bound input manifest (derived features/evidence only; no raw candle payload)
- Exact configured provider ID, model ID, and model version

The gateway response must be JSON with an output object echoing the configured provider ID, model ID, model version, and requested role. The existing output validator checks its evidence contract before the API persists it. Authentication is Bearer token over HTTPS; exact host allowlisting and network-level egress controls remain required.

## Real connection smoke test
Use a previously stored, checksum-valid research snapshot and the authenticated IMI API. From a trusted operator environment:

```bash
export IMI_API_BASE_URL="https://<your-imi-api-host>"
export IMI_API_TOKEN="<secret-from-secret-manager>"
python scripts/specialist_connection_smoke_test.py --snapshot-id "<existing-snapshot-id>" --family SWING --horizon SWING --role CRITICAL_AUDITOR
```

The script calls the existing `POST /api/research/specialists/panel/{snapshot_id}` route with one role. The API validates the gateway response and writes accepted specialist evidence to its ledger. The script creates a local JSON audit record containing UTC timestamps, duration, HTTP/panel status, model identity, evidence IDs, and sanitized failure information. It never writes the token to the audit file or stdout.

A successful result means one configured external model completed one valid advisory response and the API accepted/persisted it. It does **not** mean model quality, calibration, independence, truthfulness, or strategy profitability has been established. A failure result distinguishes API/configuration/network/contract failure at a basic level; inspect protected server logs for provider-side diagnosis without logging secrets.

## Required operator acceptance checklist
1. Confirm vendor terms, data processing/privacy terms, retention, and API access authorization.
2. Store URL, token, provider ID, model ID/version, approved provider list, and exact hostname allowlist in secret/config management; never commit secrets.
3. Enforce outbound DNS/IP egress policy at infrastructure level; host allowlist alone is not DNS pinning.
4. Run smoke test against an existing valid snapshot; preserve JSON audit output and server evidence-ledger record ID.
5. Repeat after model/version, gateway, auth, or schema changes; monitor timeout, invalid JSON, identity mismatch, HTTP failure, and partial panel results.
6. Evaluate outputs prospectively and blind against frozen baselines; report calibration and quality only after an independent evaluation protocol.
7. Keep specialist outputs advisory: no veto, signal issuance, auto-promotion, order routing, or live trading.

## Status vocabulary
- `NOT_CONNECTED`: gateway settings absent.
- `GATEWAY_CONFIGURED_CONNECTION_NOT_VERIFIED`: config is syntactically present and provider ID allowlisted; no successful live call implied.
- `CONNECTION_SMOKE_TEST_PASSED`: only use this phrase in a specific audit record after a real valid response and persistence are confirmed.
- `SCIENTIFICALLY_EVALUATED`: reserved for a separately preregistered, independently assessed evaluation—not a connectivity test.

## Current limitation
This repository task can add the repeatable smoke-test procedure and tooling, but cannot truthfully claim a live external connection until an operator supplies approved gateway endpoint/credentials and runs it against a reachable gateway. No provider keys are invented or committed.
