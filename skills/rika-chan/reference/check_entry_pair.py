#!/usr/bin/env python3
"""Entry-pair checker for the rika-chan repo-shape pass.

Sound: repo-root AGENTS.md is a regular file, and CLAUDE.md is a symlink
whose resolve() is that same file, and neither is a path git would ignore.
CLEAN on repo-shape requires exit 0.

The ignore check is not decoration. An allow-list .gitignore (`/*` then a
list of `!` exceptions) silently excludes the entry pair, so `git add`
refuses it and a clone has no entry file at all, while a filesystem-only
check reports ok. Measured 2026-09-20: two of thirteen repositories in this
fleet were in exactly that state (n = 13). `git check-ignore` stops
reporting a path once it is in the index, so a tracked pair never trips
this and a newly written one that is merely uncommitted does not either.

usage:
  python3 check_entry_pair.py <repo>
  python3 check_entry_pair.py --self-test
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def ignored_by_git(repo: Path, names: list[str]) -> list[str]:
    """Names git would ignore here.

    Empty when this is not a git work tree, when git is unavailable, or when
    the path is already in the index -- check-ignore skips tracked paths, so
    a committed entry pair is sound however broad the ignore rules are.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "check-ignore", "--", *names],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def check(repo: Path) -> str | None:
    """Return None if the pair is sound, else a one-line reason."""
    if not repo.is_dir():
        return f"not a directory: {repo}"
    agents = repo / "AGENTS.md"
    claude = repo / "CLAUDE.md"
    if not agents.exists():
        return "AGENTS.md missing"
    if agents.is_symlink() or not agents.is_file():
        return "AGENTS.md is not a regular file"
    if not claude.exists() and not claude.is_symlink():
        return "CLAUDE.md missing"
    if not claude.is_symlink():
        return "CLAUDE.md is not a symlink"
    try:
        if claude.resolve() != agents.resolve():
            return f"CLAUDE.md target is {os.readlink(claude)!r}, not AGENTS.md"
    except OSError as e:
        return f"CLAUDE.md does not resolve: {e}"
    ignored = ignored_by_git(repo, ["AGENTS.md", "CLAUDE.md"])
    if ignored:
        return (
            f"git ignores {', '.join(ignored)}: the pair is on disk but would "
            "not survive a clone. Add it to the allow-list, then commit it."
        )
    return None


def _self_test() -> int:
    failures = 0

    def expect(repo: Path, want_ok: bool, note: str) -> None:
        nonlocal failures
        reason = check(repo)
        ok = reason is None
        if ok != want_ok:
            failures += 1
            print(f"FAIL {note}: ok={ok} reason={reason!r}", file=sys.stderr)

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        expect(root, False, "empty")
        (root / "AGENTS.md").write_text("body\n", encoding="utf-8")
        expect(root, False, "agents-only")
        (root / "CLAUDE.md").write_text("copy\n", encoding="utf-8")
        expect(root, False, "two-regular-files")
        (root / "CLAUDE.md").unlink()
        os.symlink("elsewhere.md", root / "CLAUDE.md")
        expect(root, False, "wrong-target")
        (root / "CLAUDE.md").unlink()
        os.symlink("AGENTS.md", root / "CLAUDE.md")
        expect(root, True, "sound")

    # The ignore case needs a real work tree: an allow-list .gitignore hides a
    # structurally perfect pair, and adding it to the index clears the fault.
    if shutil.which("git"):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            git = ["git", "-C", str(root)]
            subprocess.run([*git, "init", "-q"], check=True, capture_output=True)
            (root / ".gitignore").write_text("/*\n!/.gitignore\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("body\n", encoding="utf-8")
            os.symlink("AGENTS.md", root / "CLAUDE.md")
            expect(root, False, "git-ignored")
            subprocess.run(
                [*git, "add", "-f", "--", "AGENTS.md", "CLAUDE.md"],
                check=True,
                capture_output=True,
            )
            expect(root, True, "git-tracked-despite-ignore")
    else:
        print("skipped: git not on PATH (ignore case unverified)", file=sys.stderr)
    if failures:
        print(f"{failures} failed", file=sys.stderr)
        return 1
    print("ok")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return _self_test()
    if len(argv) != 1 or argv[0].startswith("-"):
        print("usage: check_entry_pair.py <repo> | --self-test", file=sys.stderr)
        return 2
    reason = check(Path(argv[0]).expanduser())
    if reason is None:
        print("ok")
        return 0
    print(reason, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
