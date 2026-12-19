# Independent Market Intelligence — Autonomous Quantitative Research Lab

An isolated, research-only quantitative lab. It does not execute trades and does not modify ELIA QUANT or ELIA98.

## Safety posture
- No live provider is configured by default. Missing or invalid observations produce `WAIT` / `NO_DATA`, never synthetic prices.
- All research outputs are proposals until they pass the five evidence gates and a human release decision.
- Candidate code is not dynamically executed by the application.
- No broker, order, or trading endpoint exists.
- Daily audit is scheduled for 22:30 in `Europe/Berlin`.

## Run locally
Python 3.11+:
```bash
cd independent_market_intelligence
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `/docs`; health: `/health`.

## Configuration
Copy `.env.example` to `.env`. Set a long random `IMI_API_TOKEN` before exposing the service. No secrets are committed.

## Initial scope
The first version provides typed observation contracts, evidence registry, deterministic specialist review interfaces, five-gate evaluation, shadow-only candidate registry, daily audit scheduler and API. It intentionally ships without a market-data vendor adapter. Add one only after source licensing, credentials and data schema are independently reviewed.

## Status
Infrastructure scaffold only. No strategy has been validated, no historical performance claim is made, and no market feed is active. Tests are provided under `tests/`.
