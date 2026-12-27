from pathlib import Path


def test_vps_installer_never_force_kills_the_running_imi_service():
    script = (
        Path(__file__).resolve().parents[1]
        / "deploy"
        / "install-vps-user-service.sh"
    ).read_text(encoding="utf-8")

    assert "pkill -TERM" in script
    assert "pkill -KILL" not in script
    assert "refusing forced termination" not in script
    assert "maintenance lock remains for rollback" in script


def test_cron_supervisor_defers_restarts_while_deployment_lock_exists():
    script = (
        Path(__file__).resolve().parents[1]
        / "deploy"
        / "install-vps-user-service.sh"
    ).read_text(encoding="utf-8")

    lock_setup = script.index('MAINTENANCE_LOCK="$APP_HOME/.maintenance.lock"')
    source_copy = script.index('tar --exclude=.env --exclude=.venv -cf -')
    supervisor_guard = script.index('IMI maintenance lock active; supervisor defers restart.')
    assert lock_setup < source_copy
    assert supervisor_guard < script.index('if ! curl --fail --silent http://127.0.0.1:8018/health')
    assert "trap cleanup_maintenance_lock EXIT" in script
