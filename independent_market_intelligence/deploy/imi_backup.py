#!/usr/bin/env python3
"""Create a permission-restricted IMI backup without exposing runtime secrets.

Backs up PostgreSQL plus consistent SQLite snapshots and non-database research
artifacts. It deliberately does not copy .env/runtime.env or Redis queue state.
"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse


APP_HOME = Path(__file__).resolve().parents[1]
DATA_DIR = APP_HOME / "data"
HOME = Path.home()
ENV_FILE = HOME / ".config" / "imi" / "runtime.env"
BACKUP_DIR = HOME / "backups" / "imi"
SAFE_CONFIG_KEYS = (
    "IMI_ENV", "IMI_TIMEZONE", "IMI_ENABLE_SCHEDULER",
    "IMI_AUDIT_HOUR", "IMI_AUDIT_MINUTE",
    "IMI_WEEKLY_QUALITY_HOUR", "IMI_WEEKLY_QUALITY_MINUTE",
    "IMI_MARKET_DATA_PROVIDER",
)
RETENTION_DAYS = 14


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


def postgres_dump(database_url: str, destination: Path, work: Path) -> dict:
    parsed = urlparse(database_url)
    require(parsed.scheme in {"postgres", "postgresql"}, "Unsupported PostgreSQL URL scheme")
    host = parsed.hostname or "127.0.0.1"
    require(host in {"127.0.0.1", "localhost", "::1"}, "Refusing non-local PostgreSQL backup target")
    require(parsed.username and parsed.password and parsed.path.strip("/"),
            "PostgreSQL URL is missing required connection fields")
    port = str(parsed.port or 5432)
    database = unquote(parsed.path.lstrip("/"))
    username = unquote(parsed.username)
    password = unquote(parsed.password)
    pgpass = work / "pgpass"
    pgpass.write_text(
        ":".join(pgpass_escape(v) for v in (host, port, database, username, password)) + "\n",
        encoding="utf-8",
    )
    os.chmod(pgpass, 0o600)
    env = os.environ.copy()
    env["PGPASSFILE"] = str(pgpass)
    command = [
        "pg_dump", "--no-password", "--host", host, "--port", port,
        "--username", username, "--dbname", database,
        "--format=custom", "--no-owner", "--no-acl", "--file", str(destination),
    ]
    try:
        subprocess.run(command, env=env, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(
            ["pg_restore", "--list", str(destination)],
            env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        return {"host": host, "database": database, "format": "pg_custom", "verified": True}
    finally:
        pgpass.unlink(missing_ok=True)


def snapshot_sqlite(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True, timeout=30)
    dst = sqlite3.connect(str(destination), timeout=30)
    try:
        src.backup(dst, pages=256, sleep=0.05)
        result = dst.execute("PRAGMA quick_check").fetchone()
        require(bool(result) and result[0] == "ok", f"SQLite integrity check failed: {source.name}")
        dst.commit()
    finally:
        dst.close()
        src.close()
    os.chmod(destination, 0o600)


def copy_research_artifacts(destination: Path) -> int:
    require(DATA_DIR.is_dir(), f"Research data directory missing: {DATA_DIR}")

    def ignore_sqlite(_directory: str, names: list[str]) -> set[str]:
        ignored = set()
        for name in names:
            lower = name.lower()
            if lower.endswith((".sqlite", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".db-wal", ".db-shm")):
                ignored.add(name)
        return ignored

    shutil.copytree(DATA_DIR, destination / "data", ignore=ignore_sqlite)
    databases = sorted(p for p in DATA_DIR.rglob("*") if p.is_file() and p.suffix.lower() in {".sqlite3", ".sqlite", ".db"})
    for source in databases:
        relative = source.relative_to(DATA_DIR)
        snapshot_sqlite(source, destination / "sqlite_snapshots" / relative)
    return len(databases)


def main() -> int:
    require(ENV_FILE.is_file(), "Runtime environment file is missing")
    require(DATA_DIR.is_dir(), "Application data directory is missing")
    require(shutil.which("pg_dump") and shutil.which("pg_restore"),
            "PostgreSQL client utilities are not installed")
    # The caller must source the protected runtime.env with export semantics.
    # Never parse credentials into logs or include the source file in the archive.
    config = os.environ.copy()
    database_url = config.get("IMI_DATABASE_URL")
    require(bool(database_url), "IMI_DATABASE_URL is not configured; refusing incomplete backup")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(BACKUP_DIR, 0o700)
    lock_path = BACKUP_DIR / ".backup.lock"
    with lock_path.open("w", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        final_archive = BACKUP_DIR / f"imi-backup-{timestamp}.tar.gz"
        fd, temp_name = tempfile.mkstemp(prefix=".imi-backup-", suffix=".tar.gz.tmp", dir=BACKUP_DIR)
        os.close(fd)
        temp_archive = Path(temp_name)
        try:
            with tempfile.TemporaryDirectory(prefix="imi-backup-stage-", dir=BACKUP_DIR) as stage_name:
                stage = Path(stage_name)
                db_info = postgres_dump(str(database_url), stage / "postgresql.dump", stage)
                sqlite_count = copy_research_artifacts(stage)
                safe_settings = {key: config[key] for key in SAFE_CONFIG_KEYS if config.get(key) is not None}
                (stage / "safe-settings.json").write_text(
                    json.dumps(safe_settings, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                metadata = {
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "host": os.uname().nodename,
                    "application_home": str(APP_HOME),
                    "postgresql": db_info,
                    "sqlite_databases_snapshotted": sqlite_count,
                    "secrets_included": False,
                    "redis_queue_included": False,
                    "retention_days": RETENTION_DAYS,
                }
                (stage / "backup-manifest.json").write_text(
                    json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                with tarfile.open(temp_archive, mode="w:gz") as archive:
                    for item in sorted(stage.iterdir()):
                        archive.add(item, arcname=item.name, recursive=True)
            require(temp_archive.stat().st_size > 0, "Backup archive is empty")
            os.chmod(temp_archive, 0o600)
            os.replace(temp_archive, final_archive)
            cutoff = datetime.now(timezone.utc).timestamp() - RETENTION_DAYS * 86400
            for old in BACKUP_DIR.glob("imi-backup-*.tar.gz"):
                if old != final_archive and old.stat().st_mtime < cutoff:
                    old.unlink(missing_ok=True)
            print(f"BACKUP_STATUS=SUCCESS")
            print(f"BACKUP_FILE={final_archive}")
            print(f"BACKUP_BYTES={final_archive.stat().st_size}")
            print(f"SQLITE_DATABASES={sqlite_count}")
            print("POSTGRES_DUMP=VERIFIED")
            print("SECRETS_INCLUDED=NO")
            print("OFFSITE_COPY=NOT_CONFIGURED")
            return 0
        except Exception:
            temp_archive.unlink(missing_ok=True)
            raise


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BACKUP_STATUS=FAILED ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
