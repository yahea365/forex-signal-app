# IMI market-data provider assessment — 2026-12-27

## Decision

BiQuote is the currently configured free-first source for IMI's indicative FX Bid/Ask and OHLC research data and its public economic calendar. It is not an exchange-authoritative feed, not a guaranteed executable price, and has no contractual service-level guarantee. It must remain freshness-gated and source-labelled.

No paid provider, key purchase, or new external AI service is enabled by this assessment.

## Evidence from the IMI VPS

Read-only workflow: \`IMI BiQuote and VPS read-only provider probe\`  
Run: https://github.com/yahea365/forex-signal-app/actions/runs/52160632369

At 2026-12-27T19:35:25Z, on the self-hosted runner identified as \`imi-runner@azar.win2612211\`:

- BiQuote \`/health\`: HTTP 200, status \`healthy\`.
- BiQuote \`/api/calendar/upcoming?limit=10&importance=high\`: HTTP 200; 10 events passed required identity, timezone, and numeric/null value checks.
- BiQuote \`/api/EURUSD?allowStale=false\`: HTTP 404, correctly treated as no fresh quote while the market was closed.
- Last-known EURUSD response reported market state \`closed\`, stale \`true\`, timestamp \`2026-12-24T21:58:34Z\`.
- Therefore the provider's network/API reachability was verified, but a fresh live FX quote was NOT verified. Do not generate a current signal from that stale quote.

Follow-up read-only workflow: https://github.com/yahea365/forex-signal-app/actions/runs/52161570770

At 2026-12-27T19:43:20Z, on the same VPS:
- \`/api/calendar/upcoming?limit=10&importance=high\`: HTTP 200; 10 events passed schema checks.
- \`/api/calendar?from=...&to=...&countries=US,GB,DE&importance=high&limit=10\`: HTTP 200; 3 events passed schema checks.
- \`/api/calendar/countries\`: HTTP 200; 57 country/currency rows returned.
- EURUSD strict live quote remained HTTP 404 (market closed/stale); last-known quote remained stale at 2026-12-24T21:58:34Z.
- VPS resources remained low CPU/load and memory use around 1.0 GiB of 5.8 GiB; swap remained fully used at 2.0 GiB.

The range and country endpoints are now verified reachable from the VPS. This still does not independently prove calendar completeness or fresh live FX prices.

## Provider terms and limits

BiQuote Terms of Use: https://api.biquote.io/terms.html  
API documentation: https://api.biquote.io/docs/

The published terms state:
- Free use without key/signup for use and display inside a product, including storage/caching for that product.
- Raw-feed resale/redistribution and offering a competing raw-data service are prohibited.
- The provider aggregates third-party prices; values are indicative and may be delayed, interrupted, incomplete, wrong, or differ from executable prices at a broker.
- No order-book depth or fundamentals are supplied.
- The published anonymous REST limit is 15,000 requests/minute/IP, subject to change.
- No SLA or uptime guarantee is provided.
- A visible attribution is appreciated.
- The terms do not make the data exchange-licensed, official-index, regulated-benchmark, or guaranteed tradable prices.

IMI must preserve attribution and provenance and must not expose raw BiQuote feeds as a public data-vending API. The terms may be changed by the provider and third-party source rights may apply.

## IMI acceptance rules

1. Only a quote whose provider freshness state is \`FRESH\`, market state is open, and age is within the adapter threshold can anchor a new paper fill or a signal candidate.
2. \`allowStale=true\` data may be shown only as explicitly stale/last-known context; it cannot anchor a new signal or paper fill.
3. OHLC snapshots must contain validated, chronological, closed, non-backfilled candles and immutable source/license/dataset metadata.
4. Actual, Forecast, Previous and revised values remain null when the provider has not published them.
5. Economic-calendar coverage is provider-claimed, not independently audited. Calendar feed completeness must not be asserted.
6. If the provider is unavailable, rate-limited, stale, or outside market hours, the affected operation fails closed; no synthetic fallback is allowed.
7. No independent order-book or true interbank order-flow feed is configured. Liquidity/order-flow analysis must identify its proxy limitations rather than infer depth from candles.

## Alternatives

Tiingo publishes FX market-data documentation including Bid/Ask, but its API requires an account token. It is not configured in IMI and cannot be treated as an active fallback without a user-authorized credential and a separate terms/cost review.

Documentation: https://www.tiingo.com/documentation/forex

## Current blockers

- Fresh live quotes: blocked at the Sunday probe because the market was closed and the last quote was stale. Re-run during an open FX session.
- Intraday data coverage and candle freshness across all requested symbols/timeframes: not yet verified by an open-market VPS run.
- Independent provider redundancy: not configured.
- DXY: the last observed Yahoo historical series was stale at 2026-12-24; it is not a live DXY source.
- Calendar completeness and event coverage: not independently audited, even after schema validation.
- Order-book depth, exchange-grade liquidity and true order-flow: unavailable from the current configured source.

This assessment is an evidence record, not a claim that the live market-data subsystem is fully production-certified.
