#!/usr/bin/env python3
"""Recreate an exact IMI implementation tree from a committed base and hash-pinned patches."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from independent_market_intelligence.scripts.factory_apply_patch_executor import apply_bundle, load_manifest


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, timeout=60,
    ).stdout.strip()


def recreate(source: Path, manifest_source: Path, workspace: Path, receipt: Path) -> dict:
    source = source.resolve()
    manifest_source = manifest_source.resolve()
    workspace = workspace.resolve()
    if not source.is_dir() or not (source / ".git").exists():
        raise RuntimeError("source must be a Git checkout")
    if source == workspace or source in workspace.parents or workspace in source.parents:
        raise RuntimeError("source and workspace must be separate")
    if workspace.exists():
        raise RuntimeError("workspace must not already exist")
    manifest = load_manifest(manifest_source)
    git("clone", "--shared", "--no-checkout", str(source), str(workspace), cwd=source)
    # The GitHub Actions checkout is intentionally shallow. Fetch only the
    # manifest-pinned base commit when it is not already present; never trust
    # an unpinned branch tip or alter the source checkout.
    try:
        git("cat-file", "-e", manifest["base_sha"] + "^{commit}", cwd=workspace)
    except subprocess.CalledProcessError:
        remote = git("remote", "get-url", "origin", cwd=source)
        git("fetch", "--no-tags", "--depth=1", remote, manifest["base_sha"], cwd=workspace)
    git("update-ref", "--no-deref", "HEAD", manifest["base_sha"], cwd=workspace)
    git("read-tree", manifest["base_sha"], cwd=workspace)
    tracked_paths = git("ls-tree", "-r", "--name-only", manifest["base_sha"], cwd=workspace).splitlines()
    allowed_paths = [p for p in tracked_paths if p.startswith(("independent_market_intelligence/", "imi-android/", "docs/imi-build/"))]
    hidden_paths = [p for p in tracked_paths if p not in allowed_paths]
    if not allowed_paths:
        raise RuntimeError("base commit contains no approved IMI source paths")
    if hidden_paths:
        git("update-index", "--skip-worktree", "--", *hidden_paths, cwd=workspace)
    git("checkout-index", "--", *allowed_paths, cwd=workspace)
    allowed_root = {".git", "independent_market_intelligence", "imi-android", "docs"}
    for candidate in list(workspace.iterdir()):
        if candidate.name not in allowed_root:
            if candidate.is_dir() and not any(candidate.rglob("*")):
                candidate.rmdir()
            else:
                raise RuntimeError("non-IMI files appeared in disposable build workspace: " + candidate.name)
    if {p.name for p in workspace.iterdir()} - allowed_root:
        raise RuntimeError("unexpected paths remain in disposable build workspace")

    command_dir = workspace / ".imi-commands"
    (command_dir / "patches").mkdir(parents=True, exist_ok=True)
    shutil.copy2(manifest_source, command_dir / "build-manifest.json")
    for item in manifest["patches"]:
        src = (source / item["path"]).resolve()
        if source not in src.parents or not src.is_file():
            raise RuntimeError("patch source missing or outside source checkout")
        dst = workspace / item["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    receipt_path = receipt.resolve()
    return apply_bundle(workspace, command_dir / "build-manifest.json", receipt_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Recreate a hash-pinned IMI implementation tree")
    parser.add_argument("--source", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    receipt = recreate(Path(args.source), Path(args.manifest), Path(args.workspace), Path(args.receipt))
    print("IMI_RECREATED_TREE_SHA=" + receipt["implementation_sha"])
    print("IMI_RECREATED_CHANGED_FILES=" + str(len(receipt["changed_files"])))
    print("IMI_RECREATED_RECEIPT=" + args.receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
