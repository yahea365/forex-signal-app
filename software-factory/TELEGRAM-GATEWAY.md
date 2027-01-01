> **Production status (2027-01-01):** This document describes the legacy standalone Python intake adapter only. Do not deploy it as a second Telegram webhook or dispatcher. Production Telegram traffic is handled by the existing Popebot v1.2.82 Telegram adapter and its native command registry, which connects to the existing Factory Bridge V2.

## Current production path

- Telegram messages are received by the existing Popebot event-handler.
- Explicit natural-language Factory status requests route to /factory status.
- Explicit one-line build requests use کارخانه: بساز <goal> and route to /factory create <generated-project-id> <goal>.
- Native commands: /factory help, create, status, projects, logs, cancel, retry, approve, whoami, and register-chief.
- Implementation jobs are attached to the Factory task before the container starts.
- Verified implementation completion starts a separate read-only audit/QA worker.
- Audit/QA PASS advances to CHIEF_APPROVAL; a registered Chief must approve. There is no automatic merge or deployment.
- Status/logs and completion notifications are returned through the same Telegram chat.

Do not use the legacy telegram_gateway.py in parallel with Popebot. It is not the production command router.

# Telegram intake gateway

This gateway is an intake/status adapter, not a worker. It enqueues validated requests in the factory ledger and reports task IDs/state to the configured Telegram chat. It never runs message text as shell commands.

## Configuration (secret manager/systemd EnvironmentFile; never commit)

- `TELEGRAM_BOT_TOKEN`: bot API token
- `TELEGRAM_CHAT_ID`: one authorized owner chat ID
- `TELEGRAM_WEBHOOK_SECRET`: Telegram webhook secret header value
- `FACTORY_DB`: durable SQLite ledger path (default `software-factory/data/factory.sqlite3`)
- `FACTORY_WORKSPACE`: project workspace root (default `software-factory`)
- `FACTORY_GATEWAY_HOST`: default localhost `127.0.0.1`
- `FACTORY_GATEWAY_PORT`: default `8092`

Run from the software-factory directory with its Python package path available:
`python3 telegram_gateway.py`

Expose only `POST /telegram/webhook` through the existing authenticated HTTPS ingress. Configure Telegram's webhook with the secret token header using the bot token in the secret manager; do not put token values in shell history, source, or logs. The application currently binds localhost by default.

## Commands

- `/factory help`
- `/factory create project_id | short title | detailed goal`
- `/factory status task_uuid`

Create enqueues a task and returns its UUID and queued state. Status reads the factory ledger. Execution/result notification is not yet wired to the worker/bridge; do not describe this adapter alone as full Telegram-to-delivery E2E.

## Security and limits

- Single-chat allowlist, webhook secret, 64 KiB body limit, strict project ID and manifest validation.
- No arbitrary command execution or user-controlled shell.
- Telegram HTTP errors are returned as generic 502; request bodies and secrets are not logged.
- Run unit tests: `python3 -m unittest discover -s tests -v`
