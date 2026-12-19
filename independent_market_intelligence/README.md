# Independent Market Intelligence — Autonomous Quantitative Research Lab

This is a standalone research application in its own directory and branch. It does not change ELIA QUANT, ELIA98, or Railway.

## View the four-family signal dashboard
Run from this directory with Python 3.11+:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000/** on your phone or computer. The dashboard displays:
- SCALP
- SWING
- MULTI_DAY
- FUTURE_TURNING_POINT

Each card shows symbol, direction, reference price, entry range, stop, targets, estimated probability, data validity, timestamp, status and rationale. The page refreshes automatically every 60 seconds. Filter by family or status. API documentation is at `/docs`.

## Signal data contract
`POST /api/signals` stores a research signal. A directional BUY/SELL output is rejected unless `data_status=VALID`. Missing or unverified market data must be represented as WAIT; no synthetic quotes are generated. Signal history is stored in a local SQLite database. Status updates are available through `PATCH /api/signals/{id}/status` for later outcome review.

Example WAIT payload:
```json
{"family":"SCALP","symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA","rationale":"No validated market snapshot"}
```

## Security and research boundaries
- Local development is open by default. Before network exposure set `IMI_ENV=production` and a strong `IMI_API_TOKEN`; authenticated API calls use `Authorization: Bearer <token>`.
- No broker connection, order endpoint, or live execution exists.
- No live data provider is configured. Provider integration requires separate source/licensing review.
- A probability is a model estimate, not a guarantee or validated win rate.
- Research outputs are not production-approved trading instructions.

## Current implementation status
The four-family signal store, dashboard, API, and initial tests are committed. No market feed is active; no strategy performance is validated. Run `pytest` from this directory before deployment.
