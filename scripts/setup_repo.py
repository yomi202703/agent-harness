#!/usr/bin/env python3
"""Bring a git repository or empty directory into the global shape.

The required paths and common ignore block come from check_repo_shape.py.
An empty directory is initialized as a git repository; existing files are kept.
The farm registry at contracts/lanes.jsonl starts empty.
TODO.policy.json uses the queue validator's empty grandfathered list;
EVIDENCE.jsonl binds to HEAD, or Git's empty tree in an unborn repository.
Git resolves that tree in every clone without an object or ref being written,
and it grandfathers no tests. Empty directories stay on disk;
setup does not add placeholder files or stage anything.
A new AGENTS.md holds only its title line, and CLAUDE.md is created as a
symlink to it in the same run; TEAM.md starts as the empty name and role
table, and CONTRIBUTING.md holds the four team rules (docs/specs/team-repo.md).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from check_repo_shape import COMMON_IGNORE, REQUIRED, TEAM_HEADER, git
from check_test_evidence import empty_tree


CONTRIBUTING = """# Contributing

1. Work on a branch through a PR.
2. One PR carries one piece of work.
3. The person who used AI is responsible for the change and reviews it themselves.
4. No secrets and no real data are committed.
"""


def evidence_base(root: Path) -> str:
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}")
    if head.returncode == 0:
        return head.stdout.strip()
    return empty_tree(root)


def setup(root: Path) -> None:
    top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 and root.is_dir() and not any(root.iterdir()):
        initialized = git(root, "init")
        if initialized.returncode != 0:
            raise ValueError(f"{root}: git init: {initialized.stderr.strip()}")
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
            elif entry in ("README.md", "AGENTS.md"):
                content = f"# {root.name}\n"
            elif entry == "TEAM.md":
                content = f"{TEAM_HEADER}\n| --- | --- |\n"
            elif entry == "CONTRIBUTING.md":
                content = CONTRIBUTING
            else:
                content = ""
            with path.open("x", encoding="utf-8") as output:
                output.write(content)
            if entry == "AGENTS.md":
                os.symlink("AGENTS.md", root / "CLAUDE.md")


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
