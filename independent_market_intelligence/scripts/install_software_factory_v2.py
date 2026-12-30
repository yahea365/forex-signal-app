#!/usr/bin/env python3
"""Install the additive IMI Software Factory v2 runtime without touching v1."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE = REPO_ROOT / "independent_market_intelligence" / "software_factory_v2"
HOME = Path.home()
FACTORY_ROOT = HOME / "imi-runtime" / "software-factory"
V2_ROOT = FACTORY_ROOT / "v2"
RELEASES = V2_ROOT / "releases"
DATA = V2_ROOT / "data"
REVISION = os.environ.get("GITHUB_SHA", "manual").replace("/", "-")
PACKAGE_FILES = (
    "engine.py", "cli.py", "task_manifest.py",
    "test_engine.py", "test_task_manifest.py", "test_cli.py", "__init__.py",
)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not SOURCE.is_dir():
        raise SystemExit(f"Factory source missing: {SOURCE}")

    # QA gate runs before any persistent runtime write.
    subprocess.run(
        [
            sys.executable, "-m", "unittest",
            "independent_market_intelligence.software_factory_v2.test_engine",
            "independent_market_intelligence.software_factory_v2.test_task_manifest",
            "independent_market_intelligence.software_factory_v2.test_cli", "-v",
        ],
        cwd=REPO_ROOT,
        check=True,
    )

    RELEASES.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    release = RELEASES / REVISION
    if release.exists():
        for name in PACKAGE_FILES:
            candidate = release / "software_factory_v2" / name
            if not candidate.is_file() or digest(candidate) != digest(SOURCE / name):
                raise SystemExit("Existing release differs from source; refusing overwrite.")
    else:
        temp = Path(tempfile.mkdtemp(prefix=".release-", dir=RELEASES))
        try:
            package = temp / "software_factory_v2"
            package.mkdir(mode=0o750)
            for name in PACKAGE_FILES:
                shutil.copy2(SOURCE / name, package / name)
                os.chmod(package / name, 0o640)
            os.chmod(package, 0o750)
            temp.rename(release)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise

    sys.path.insert(0, str(release))
    from software_factory_v2.engine import init_db

    db_path = DATA / "factory.db"
    init_db(db_path)

    # Atomically point "current" to the immutable, tested release.
    link = V2_ROOT / ".current.tmp"
    try:
        if link.exists() or link.is_symlink():
            link.unlink()
        link.symlink_to(release.relative_to(V2_ROOT), target_is_directory=True)
        os.replace(link, V2_ROOT / "current")
    finally:
        if link.exists() or link.is_symlink():
            link.unlink()

    print("FACTORY_V2_INSTALL=SUCCESS")
    print(f"FACTORY_V2_RELEASE={REVISION}")
    print(f"FACTORY_V2_DB={db_path}")
    print(f"FACTORY_V1_PRESERVED={(FACTORY_ROOT / 'factory.db').exists()}")
    print("FACTORY_SCOPE=IMI_ONLY")
    print("GIT_AUTOCOMMIT=DISABLED")
    print("GIT_AUTOPUSH=DISABLED")
    print("AUTO_MERGE=DISABLED")
    print("DEPLOYMENT=DISABLED")
    print("LIVE_TRADING=DISABLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
