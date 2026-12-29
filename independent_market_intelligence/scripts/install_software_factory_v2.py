#!/usr/bin/env python3
"""Install the additive IMI Software Factory v2 runtime without touching v1."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "software_factory_v2"
HOME = Path.home()
FACTORY_ROOT = HOME / "imi-runtime" / "software-factory"
V2_ROOT = FACTORY_ROOT / "v2"
RELEASES = V2_ROOT / "releases"
DATA = V2_ROOT / "data"
REVISION = os.environ.get("GITHUB_SHA", "manual").replace("/", "-")
RELEASE = RELEASES / REVISION


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not SOURCE.is_dir():
        raise SystemExit(f"Factory source missing: {SOURCE}")
    test = importlib.util.spec_from_file_location("factory_v2_test", SOURCE / "test_engine.py")
    # Run the package tests before touching persistent runtime paths.
    import subprocess
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(SOURCE.parent), "-p", "test_engine.py", "-v"], check=True)

    RELEASES.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    if RELEASE.exists():
        for name in ("engine.py", "test_engine.py", "__init__.py"):
            if not (RELEASE / name).is_file() or digest(RELEASE / name) != digest(SOURCE / name):
                raise SystemExit("Existing release path differs from source; refusing overwrite.")
    else:
        temp = Path(tempfile.mkdtemp(prefix=".release-", dir=RELEASES))
        try:
            for name in ("engine.py", "test_engine.py", "__init__.py"):
                shutil.copy2(SOURCE / name, temp / name)
            os.chmod(temp, 0o750)
            for p in temp.iterdir():
                os.chmod(p, 0o640)
            temp.rename(RELEASE)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise

    sys.path.insert(0, str(RELEASE.parent))
    from importlib import import_module
    module = import_module("dummy") if False else None
    # Import by a temporary package directory named 'software_factory_v2'.
    package_parent = RELEASE.parent.parent
    package_dir = package_parent / "active_package"
    if not package_dir.exists():
        package_dir.mkdir(mode=0o750)
    for name in ("engine.py", "__init__.py"):
        target = package_dir / name
        if not target.exists():
            shutil.copy2(RELEASE / name, target)
            os.chmod(target, 0o640)
    spec = importlib.util.spec_from_file_location("imi_factory_v2_engine", package_dir / "engine.py")
    engine = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(engine)
    db_path = DATA / "factory.db"
    engine.init_db(db_path)
    tmp_link = V2_ROOT / ".current.tmp"
    try:
        if tmp_link.exists() or tmp_link.is_symlink():
            tmp_link.unlink()
        tmp_link.symlink_to(RELEASE.relative_to(V2_ROOT), target_is_directory=True)
        os.replace(tmp_link, V2_ROOT / "current")
    finally:
        if tmp_link.exists() or tmp_link.is_symlink():
            tmp_link.unlink()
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
