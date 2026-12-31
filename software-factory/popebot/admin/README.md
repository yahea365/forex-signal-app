# Restricted Popebot admin extension

This is an additive extension to the existing root-owned `imi-admin` wrapper. It adds only three fixed operations:

- `imi-admin popebot-status`: read-only status and HTTP probes.
- `imi-admin popebot-deploy`: validates the existing compose configuration, grants UID 1001 read-only access to the Bridge token file, and recreates only the existing `event-handler` service.
- `imi-admin popebot-restart`: restarts only the existing `event-handler` service.

It does not expose a shell, arbitrary Docker arguments, arbitrary paths, or access to other services.

The installer backs up the original wrapper and refuses to patch it if it cannot identify the existing default-deny case branch safely. It does not change sudoers; the existing `/usr/local/sbin/imi-admin *` rule remains the only sudo entry point.

Run once from the VPS after the Runner has staged the two scripts:

```bash
sudo bash /home/imi-runner/imi-runtime/software-factory/bridge/install-imi-admin-popebot.sh
```

Then the self-hosted Runner can invoke the fixed command through the existing sudo rule:
```bash
sudo -n /usr/local/sbin/imi-admin popebot-deploy
```
