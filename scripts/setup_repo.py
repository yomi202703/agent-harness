#!/usr/bin/env python3
"""Bring a git repository into the global shape without replacing its files.

The required paths and common ignore block come from check_repo_shape.py.
TODO.policy.json uses the queue validator's empty grandfathered list;
EVIDENCE.jsonl binds to HEAD, or an unreferenced empty commit in an unborn
repository. That object gives the evidence validator a valid base without
changing the branch, index or working files. Empty directories stay on disk;
setup does not add placeholder files or stage anything.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from check_repo_shape import COMMON_IGNORE, REQUIRED, git


def evidence_base(root: Path) -> str:
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}")
    if head.returncode == 0:
        return head.stdout.strip()
    # git plumbing only: no initial commit on the owner's branch and no
    # requirement for the owner's identity to be configured.
    tree = subprocess.run(
        ("git", "-C", str(root), "hash-object", "-t", "tree", "-w", "--stdin"),
        input="", capture_output=True, text=True, check=True).stdout.strip()
    identity = dict(os.environ, GIT_AUTHOR_NAME="Repository setup",
                    GIT_AUTHOR_EMAIL="setup@example.invalid",
                    GIT_COMMITTER_NAME="Repository setup",
                    GIT_COMMITTER_EMAIL="setup@example.invalid")
    return subprocess.run(
        ("git", "-C", str(root), "-c", "commit.gpgsign=false", "commit-tree", tree),
        input="Empty test evidence base\n", capture_output=True, text=True,
        env=identity, check=True).stdout.strip()


def setup(root: Path) -> None:
    top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root:
        raise ValueError(f"{root}: --root must name a git repository's root")

    entries = ("README.md", *REQUIRED)
    # Keep an existing source directory's name, including Python packages.
    if not (any((root / name).is_dir() for name in ("src", "scripts", "source"))
            or any(p.is_dir() and (p / "__init__.py").is_file()
                   for p in root.iterdir())):
        entries += ("source/",)
    for entry in entries:
        path = root / entry.rstrip("/")
        if path.is_symlink():
            raise ValueError(f"{path}: setup will not write through a symlink")
        if path.exists() and not (path.is_dir() if entry.endswith("/") else path.is_file()):
            raise ValueError(f"{path}: existing entry has the wrong kind")

    block = COMMON_IGNORE.read_bytes()
    ignore = root / ".gitignore"
    existing = ignore.read_bytes() if ignore.exists() else b""
    if not existing.startswith(block):
        ignore.write_bytes(block + existing)

    for entry in entries:
        path = root / entry.rstrip("/")
        if entry.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
        elif not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry == "docs/TODO.policy.json":
                content = '{"grandfathered": []}\n'
            elif entry == "tests/EVIDENCE.jsonl":
                content = json.dumps({"base": evidence_base(root)}) + "\n"
            elif entry == "README.md":
                content = f"# {root.name}\n"
            else:
                content = ""
            with path.open("x", encoding="utf-8") as output:
                output.write(content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        setup(args.root.expanduser().resolve())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"repo-setup: {exc}", file=sys.stderr)
        return 2
    print(f"repo-setup: {args.root}: ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
