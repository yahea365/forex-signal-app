# Canonical IMI Factory scripts

These scripts are a compatibility-preserving repair of the existing runtime at
`/opt/imi/factory`. They do not create a second factory, task database, Telegram
dispatcher, or Docker daemon.

## Changes

- Run Docker directly when the caller is already `imi-runner`; use `runuser`
  only when invoked by root. This fixes the observed `runuser: may not be used
  by non-root users` failure.
- Skip `chown` when project creation is already running as `imi-runner`.
- Validate project and image names before filesystem or Docker operations.
- Add read-only `status`, `projects`, and `logs` commands to the existing CLI.
- Preserve the existing Python template, rootless Docker socket, no-network test
  containers, 512 MiB memory limit and 128 PID limit.
- Keep task cancellation, retries, approvals and event history in the existing
  Factory V2 ledger/Bridge; this CLI does not fake those operations.

## Commands

`factoryctl create NAME [python]`, `build NAME`, `pipeline NAME`,
`list|projects`, `status [NAME]`, `logs NAME`.

## Test

`bash software-factory/canonical/tests/test_factoryctl.sh`

The test uses a temporary factory root and a stub Docker executable. It does not
write to `/opt/imi/factory`, contact Docker, or change any running service.
