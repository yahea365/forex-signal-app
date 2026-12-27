from pathlib import Path


def test_vps_installer_never_force_kills_the_running_imi_service():
    script = (
        Path(__file__).resolve().parents[1]
        / "deploy"
        / "install-vps-user-service.sh"
    ).read_text(encoding="utf-8")

    assert "pkill -TERM" in script
    assert "pkill -KILL" not in script
    assert "refusing forced termination" in script
    assert "exit 10" in script
