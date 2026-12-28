# Engineering tools bootstrap — 2026-12-28

This workflow installs only user-scoped tooling for the dedicated IMI runner:
- GitHub CLI under `$HOME/.local/bin`, verified with the workflow-scoped GitHub token (not persisted).
- ThePopebot npm CLI under `$HOME/.local`.

It does not run ThePopebot's interactive setup wizard, create tokens, configure paid providers, expose ports, install system packages, change services, or deploy containers.

Docker Engine/Compose remain a separate blocker: the latest VPS preflight found no daemon, no sudo, and no approved admin wrapper. Rootless helper binaries were also missing. The workflow reports this rather than attempting a privileged workaround.

ThePopebot's documented full installation requires Docker and Docker Compose in addition to Node.js, Git, and GitHub CLI. Therefore, a successful CLI install is not equivalent to a working ThePopebot service.
