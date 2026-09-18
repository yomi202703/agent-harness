#!/usr/bin/env python3
"""Entry-pair checker for the rika-chan repo-shape pass.

Sound: repo-root AGENTS.md is a regular file, and CLAUDE.md is a symlink
whose resolve() is that same file. CLEAN on repo-shape requires exit 0.

usage:
  python3 check_entry_pair.py <repo>
  python3 check_entry_pair.py --self-test
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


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
