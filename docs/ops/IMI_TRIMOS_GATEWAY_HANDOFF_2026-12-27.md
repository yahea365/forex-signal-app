# IMI Trimos handoff — Autonomous Execution Gateway

## Objective
Enable ChatGPT to direct real IMI repository and dedicated VPS operations through the repository's existing GitHub Actions self-hosted runner. Use the existing repository only:
- Repository: yahea365/forex-signal-app
- IMI branch: independent-market-intelligence/bootstrap
- VPS: azar.win2612211
- Runner OS user: imi-runner
- Checkout: /opt/imi/repo/independent_market_intelligence

## Required operator actions (Trimos)
1. Inspect GitHub Actions settings for yahea365/forex-signal-app and confirm the self-hosted runner is online, assigned to this repository, and labeled exactly Linux, X64. Confirm runner service is active on azar.win2612211 as imi-runner.
2. Confirm workflow_dispatch is allowed for the IMI branch and the workflow file exists:
   .github/workflows/imi-autonomous-execution-gateway.yml
3. Do NOT expose SSH private keys, PATs, API tokens, runtime.env contents, signing keys, or any secret values in chat, logs, artifacts, PRs, or public repository files.
4. Do NOT grant unrestricted root, arbitrary shell execution, or broad organization/repository administration to ChatGPT. Keep the runner as imi-runner with its existing restricted sudo policy. Report any permissions that would need to be expanded before changing them.
5. Check that the runner workspace is the actual IMI checkout and not ELIA, and that the expected local runtime paths and health endpoint exist. Do not repair by guessing paths.
6. If workflow_dispatch is available, manually run the gateway on branch independent-market-intelligence/bootstrap with input:
   operation=read_only_audit
   confirm_scope=IMI_ONLY
   Then run:
   operation=test_shadow_runtime
   confirm_scope=IMI_ONLY
7. Collect and return workflow run URL/ID, each job's result and logs, runner identity check, IMI branch and deployed commit, API health response, resource snapshot (load/RAM/swap/disk), service status, and exact failures. Redact secrets and sensitive values.
8. Do not run backup script with guessed arguments. First read its help/documentation and identify the documented backup-only command; verify retention, destination, archive integrity and secret exclusion before proposing execution.
9. Do not merge Draft PRs, deploy new commits, restart services, migrate SQLite/PostgreSQL, alter firewall/DNS, install packages, run Qwen inference, call external AI providers, sign/publish APKs, or enable any live trading without separate explicit owner approval.
10. Preserve all IMI components add-only. Never touch ELIA QUANT, ELIA98, YK65 or their APK/reference branches.

## ChatGPT operating contract
After gateway access is verified, accept one owner master command and execute the full authorized workflow in stages: baseline audit -> backup verification -> code/repository audit -> remediation on isolated IMI branch -> tests/CI -> Draft PR with evidence -> shadow-only deployment only when explicitly included in the owner's authorization -> post-deploy health and rollback readiness -> final evidence report.
Use fail-closed gates. Stop and report when a required permission, backup, test, source/license validation, or rollback condition is missing. Never claim an operation ran unless its GitHub Actions/VPS evidence is available.
The gateway currently supports only bounded read-only audit and health-only shadow runtime test. It is not yet a general remote command executor or deployment workflow.
