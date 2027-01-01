# Factory Bridge source snapshot

This directory tracks the exact Bridge Python source captured from the active VPS runtime on 2027-01-01 14:11:48 UTC.

| Runtime file | Runtime path | SHA-256 at capture |
|---|---|---|
| server.py | /home/imi-runner/imi-runtime/software-factory/bridge/server.py | 027ed3c08645974029472b36877748567f272a5587c5d47fd2a7ac394f17015f |
| factory_api.py | /home/imi-runner/imi-runtime/software-factory/bridge/factory_api.py | 6ff30ba45b0c62083bda18650a3fce696470899b69039d3649ed8a379ea46ca7 |

Runtime contract:
- Bind: 172.18.0.1:8091
- Health: GET /health (HTTP 200, API version 2)
- Bridge token file: bridge/.bridge-token (secret value is not stored here)
- Database: /home/imi-runner/imi-runtime/software-factory/v2/data/factory.db
- API implementation is imported from this directory; the engine connection is imported from the versioned `v2/current` release.

This is a source-of-truth capture, not a deployment. It deliberately contains no environment files, token values, or database files. Deployments must be made from a reviewed commit and must preserve the live DB and token files.
