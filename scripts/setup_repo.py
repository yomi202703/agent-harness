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
Every entry of a retired `_dev/plan/` moves, with its whole subtree, to the
same name under `_dev/archive/plan/`, and the emptied `_dev/plan/` is removed
(docs/specs/plan-retire.md).
A new AGENTS.md holds only its title line, and CLAUDE.md is created as a
symlink to it in the same run; TEAM.md starts as the empty name and role
table, and CONTRIBUTING.md holds the four team rules (docs/specs/team-repo.md).

`--all` sets up every git repository under ~/Projects and ~/harness, one after
another: a directory holding a `.git` directory, never a worktree's `.git`
file, and the search does not go inside a directory holding `.git` of either
kind. After setup each tree is checked by check_repo_shape.py's rules and its
remaining violations are printed. A refused tree is reported and the run goes
on; the exit is 2 if any setup was refused, else 1 if any tree keeps a
violation, else 0 (docs/specs/setup-command.md).

`--root PATH --landing-remote NAME` writes only `.agent-harness.json` at the
root, from that remote's URL and default branch, and does none of the shaping
above: `service` from the URL's host (`github.com` or `ssh.bitbucket.org`),
`repository` from its path, `remote` NAME, `main_branch` from
`refs/remotes/NAME/HEAD`, and `landing_mode` `pr`. It stages and commits
nothing (docs/specs/bitbucket-landing.md item 8).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from check_repo_shape import (ARCHIVED_PLAN, COMMON_IGNORE, PLAN, REQUIRED, TEAM_HEADER,
                               check_root, git)
from check_test_evidence import empty_tree


SEARCH_ROOTS = (Path("~/Projects"), Path("~/harness"))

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

    retire_plan(root)


def retire_plan(root: Path) -> None:
    """Move each `_dev/plan/` entry to `_dev/archive/plan/` and drop the empty directory."""
    plan = root / PLAN
    if not plan.is_dir() or plan.is_symlink():
        return
    archive = root / ARCHIVED_PLAN
    archive.mkdir(parents=True, exist_ok=True)
    for entry in sorted(plan.iterdir()):
        # An archived entry is frozen and never overwritten; one that would
        # collide stays in `_dev/plan/`, which the shape check then reports.
        if not os.path.lexists(archive / entry.name):
            entry.rename(archive / entry.name)
    if not any(plan.iterdir()):
        plan.rmdir()


def landing_setting(root: Path, remote: str) -> Path:
    """Write `.agent-harness.json` for landing through `remote`'s PRs."""
    import repo_policy
    top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root:
        raise ValueError(f"{root}: --root must name a git repository's root")
    url = git(root, "remote", "get-url", remote)
    if url.returncode != 0:
        raise ValueError(f"{root}: no remote {remote}: {url.stderr.strip()}")
    url = url.stdout.strip()
    found = [(service, name) for service in repo_policy.SERVICES
             if (name := repo_policy.repository_url(service, url))]
    if not found:
        raise ValueError(f"{root}: {remote} ({url}) is neither github.com nor ssh.bitbucket.org")
    service, repository = found[0]
    head = git(root, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    if head.returncode != 0:
        raise ValueError(f"{root}: refs/remotes/{remote}/HEAD is not set "
                         f"(git remote set-head {remote} --auto)")
    config = dict(service=service, repository=repository, remote=remote,
                  main_branch=head.stdout.strip().removeprefix(f"{remote}/"), landing_mode="pr")
    text = json.dumps(config, indent=2) + "\n"
    repo_policy.parse_config(text)
    path = root / repo_policy.CONFIG
    if path.is_symlink():
        raise ValueError(f"{path}: setup will not write through a symlink")
    path.write_text(text, encoding="utf-8")
    return path


def repositories(bases: tuple[Path, ...] = SEARCH_ROOTS) -> list[Path]:
    """Every directory under bases holding a `.git` directory, not inside one."""
    found: list[Path] = []
    for base in bases:
        base = base.expanduser()
        if not base.is_dir():
            continue
        for current, dirs, _files in os.walk(base):
            marker = Path(current) / ".git"
            if marker.exists() or marker.is_symlink():
                if marker.is_dir() and not marker.is_symlink():
                    found.append(Path(current))
                dirs[:] = []
                continue
            dirs.sort()
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    form = parser.add_mutually_exclusive_group(required=True)
    form.add_argument("--root", type=Path, help="one tree to set up and check")
    form.add_argument("--all", action="store_true",
                      help="every git repository under ~/Projects and ~/harness")
    parser.add_argument("--landing-remote", metavar="NAME",
                        help="write only .agent-harness.json for PR landing through this remote")
    args = parser.parse_args(argv)
    if args.landing_remote:
        if not args.root:
            parser.error("--landing-remote needs --root")
        try:
            path = landing_setting(args.root.expanduser().resolve(), args.landing_remote)
        except (OSError, ValueError) as exc:
            print(f"repo-setup: {exc}", file=sys.stderr, flush=True)
            return 2
        print(f"repo-setup: {path}: written", flush=True)
        return 0
    roots = repositories() if args.all else [args.root]
    refused = violated = False
    for given in roots:
        root = given.expanduser().resolve()
        try:
            setup(root)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"repo-setup: {exc}", file=sys.stderr, flush=True)
            refused = True
            continue
        print(f"repo-setup: {given}: ready", flush=True)
        result = check_root(root)
        for error in result.errors:
            print(f"repo-shape: {error}", file=sys.stderr, flush=True)
        for violation in result.violations:
            print(violation, file=sys.stderr, flush=True)
        refused = refused or bool(result.errors)
        violated = violated or bool(result.violations)
    if refused:
        return 2
    return 1 if violated else 0


if __name__ == "__main__":
    raise SystemExit(main())
