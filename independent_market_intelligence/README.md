# Independent Market Intelligence — Autonomous Quantitative Research Lab

This is a standalone research application in its own directory and branch. It does not change ELIA QUANT, ELIA98, or Railway.

## Run locally
Python 3.11+ is required.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. The dashboard displays SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT. API documentation is at `/docs`.

## Research architecture
- Four separate baseline research heuristics live in `app/research/engines.py`.
- `MarketDataProvider` is an explicit interface. The default provider is disabled and returns no snapshot.
- `ResearchDirector` runs all four families in shadow mode. Missing/invalid data produces WAIT/NO_DATA or WAIT/INVALID; it never invents prices.
- Six deterministic specialist roles (data, statistics, microstructure, signal engineering, risk/execution and adversarial audit) review candidates. These are rule-based software reviewers, not six external AI models.
- Five fail-closed acceptance gates cover mathematical, statistical, data-sufficiency, temporal/OOS and net-economic validity. A missing evidence record blocks promotion.
- `experiment_lab.py` creates versionable, isolated experiment proposals from an explicitly measured weakness. It does not rewrite or deploy a live method.
- Daily audit reports summarize stored outcomes by family, including descriptive TP/SL rates and unresolved sample limitations. Enable the scheduler with `IMI_ENABLE_SCHEDULER=true`; it writes one JSON report per local date at 22:30 Europe/Berlin under `data/audits/`.
- API: `POST /api/research/run` runs a shadow cycle; `GET /api/audit/latest` builds and returns the latest audit; `GET /api/signals` lists stored records.

## Security and research boundaries
- Local development is open by default. Before network exposure set `IMI_ENV=production` and a strong `IMI_API_TOKEN`; authenticated API calls use `Authorization: Bearer <token>`.
- No broker connection, order endpoint, or live execution exists.
- No live market-data provider is configured. Provider integration requires independent source, licensing, quality and credential review.
- The four included methods are baseline research heuristics, not validated profitable strategies. They are not approved for directional signal promotion.
- The current audit and specialist board are deterministic software components, not a cluster of autonomous AI agents or supercomputers.
- Automated code/model generation, automatic method replacement and parallel compute orchestration are not yet implemented. They require a restricted sandbox, reproducible datasets, experiment tracking, resource limits, adversarial review and rollback before being enabled.
- No win-rate, accuracy, or profitability claim is made without complete, cost-adjusted out-of-sample evidence.

## Tests
Run `pytest -q` from this directory. GitHub Actions is configured to run the tests when this project path changes.
