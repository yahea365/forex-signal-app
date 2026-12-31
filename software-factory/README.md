# Software Factory Workspace (incremental foundation)

Independent project factory: intake → task manifest → orchestration → build/test/audit gates → artifact/report delivery. This package is additive to the VPS runtime and does not modify ELIA QUANT, ELIA98, YK65, or the live Factory deployment.

## Current implementation
- Durable SQLite task ledger with explicit lifecycle states, timestamps, audit events, and idempotency keys.
- Validated project/task manifests with bounded scope and workspace path containment.
- Task claiming with leases to support worker restart/recovery.
- Status, cancellation, retry and append-only event trail.
- Telegram/Popebot integration contract documented; credentials supplied only by deployment secret store.

## Run
Python 3.10+: `python -m unittest discover -s tests -v`

This is a core library, not a claim that the deployed Telegram → Popebot → Bridge → Factory → Telegram chain is already connected. Deployment and end-to-end tests are tracked in the central ledger.
