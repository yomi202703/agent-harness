#!/usr/bin/env python3
"""List git repos under --roots that carry the four governance roles.

Four-role test: TODO.md, and STATUS.md or 台帳.md, and decisions.md or a
decisions directory, and an archive directory (empty, gitignored, and
module-nested all count). Git worktrees (.git is a file) are skipped.
--also paths skip the four-role test and are included as given.

usage:
  python3 list_six_role_targets.py --roots <dir> [<dir>...] [--also <abs-path>]...
  python3 list_six_role_targets.py --self-test
"""
from __future__ import annotations

import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
}

USAGE = (
    "usage: list_six_role_targets.py --roots <dir> [<dir>...] "
    "[--also <abs-path>]... | --self-test"
)


def collect(roots: list[str], also: list[str]) -> tuple[list[str], str | None]:
    """Return sorted abs paths, or ( [], error ) on a missing --also path."""
    out: set[str] = set()
    for raw in also:
        path = Path(raw).expanduser()
        if not path.exists():
            return [], f"missing: {raw}"
        out.add(str(path.resolve()))
    for raw in roots:
        root = Path(raw).expanduser()
        if not root.exists():
            continue
        root = root.resolve()
        if not root.is_dir():
            continue
        pending = [root]
        while pending:
            cur = pending.pop()
            git = cur / ".git"
            try:
                git_exists = git.exists()
            except OSError:
                continue
            if git_exists:
                if git.is_dir():
                    has_todo = False
                    has_status = False
                    has_decisions = False
                    has_archive = False
                    try:
                        walker = os.walk(cur, followlinks=False)
                    except OSError:
                        walker = iter(())
                    for _dirpath, dirnames, filenames in walker:
                        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                        names = set(filenames)
                        if "TODO.md" in names:
                            has_todo = True
                        if "STATUS.md" in names or "台帳.md" in names:
                            has_status = True
                        if "decisions.md" in names or "decisions" in dirnames:
                            has_decisions = True
                        if "archive" in dirnames:
                            has_archive = True
                        if has_todo and has_status and has_decisions and has_archive:
                            out.add(str(cur.resolve()))
                            break
                continue
            try:
                with os.scandir(cur) as entries:
                    children = [
                        Path(e.path)
                        for e in entries
                        if e.is_dir(follow_symlinks=False) and e.name not in SKIP_DIRS
                    ]
            except OSError:
                continue
            pending.extend(children)
    return sorted(out), None


def _self_test() -> int:
    failures = 0

    def fail(note: str) -> None:
        nonlocal failures
        failures += 1
        print(f"FAIL {note}", file=sys.stderr)

    def capture(argv: list[str]) -> tuple[int, str, str]:
        stdout = StringIO()
        stderr = StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            rc = main(argv)
        return rc, stdout.getvalue(), stderr.getvalue()

    def write(path: Path, text: str = "x\n") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def make_git_dir(repo: Path) -> None:
        (repo / ".git").mkdir(parents=True, exist_ok=True)

    def expect(
        roots: list[str],
        also: list[str],
        want: set[str] | None,
        note: str,
        want_err: str | None = None,
    ) -> None:
        paths, err = collect(roots, also)
        if want_err is not None:
            if err is None or want_err not in err or paths:
                fail(f"{note}: paths={paths!r} err={err!r}")
            return
        if err is not None:
            fail(f"{note}: err={err!r}")
            return
        got = set(paths)
        if got != want:
            fail(f"{note}: got={sorted(got)} want={sorted(want)}")

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)

        good = root / "good"
        make_git_dir(good)
        write(good / "TODO.md")
        write(good / "STATUS.md")
        write(good / "decisions.md")
        (good / "archive").mkdir()

        nested = root / "nested"
        make_git_dir(nested)
        write(nested / "module" / "成果物" / "TODO.md")
        write(nested / "module" / "成果物" / "台帳.md")
        (nested / "module" / "成果物" / "decisions").mkdir(parents=True)
        (nested / "_dev" / "archive").mkdir(parents=True)
        write(nested / ".gitignore", "archive/\nTODO.md\n")

        worktree = root / "worktree"
        worktree.mkdir(parents=True, exist_ok=True)
        (worktree / ".git").write_text("gitdir: /nowhere\n", encoding="utf-8")
        write(worktree / "TODO.md")
        write(worktree / "STATUS.md")
        write(worktree / "decisions.md")
        (worktree / "archive").mkdir()

        incomplete = root / "incomplete"
        make_git_dir(incomplete)
        write(incomplete / "TODO.md")
        write(incomplete / "STATUS.md")
        write(incomplete / "decisions.md")

        also_dir = root / "also-me"
        make_git_dir(also_dir)
        write(also_dir / "README.md")

        want_roots = {str(good.resolve()), str(nested.resolve())}
        expect([str(root)], [], want_roots, "roots-only")

        expect(
            [str(root)],
            [str(also_dir), str(good)],
            {
                str(good.resolve()),
                str(nested.resolve()),
                str(also_dir.resolve()),
            },
            "also",
        )

        missing = str(root / "no-such-repo")
        expect([str(root)], [missing], None, "missing-also", want_err=missing)
        rc, out, err = capture(["--roots", str(root), "--also", missing])
        if rc != 1:
            fail(f"missing-also rc={rc}")
        if out:
            fail(f"missing-also stdout={out!r}")
        if err.count("\n") != 1 or not err.endswith("\n"):
            fail(f"missing-also stderr lines={err!r}")
        if missing not in err:
            fail(f"missing-also stderr missing path: {err!r}")

        rc, out, err = capture(["--roots", str(root)])
        if rc != 0:
            fail(f"roots-only rc={rc} err={err!r}")
        elif not out.endswith("\n"):
            fail("roots-only missing trailing newline")
        elif set(out.splitlines()) != want_roots:
            fail(f"roots-only stdout got={sorted(out.splitlines())}")

        rc, out, err = capture(["--roots"])
        if rc != 2:
            fail(f"--roots empty rc={rc}")

        rc, out, err = capture([])
        if rc != 2:
            fail(f"no-args rc={rc}")

        rc, out, err = capture(["--also", str(also_dir)])
        if rc != 2:
            fail(f"also-without-roots rc={rc}")

    if failures:
        print(f"{failures} failed", file=sys.stderr)
        return 1
    print("ok")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return _self_test()
    roots: list[str] = []
    also: list[str] = []
    i = 0
    parsed_ok = True
    while i < len(argv):
        arg = argv[i]
        if arg == "--roots":
            i += 1
            if i >= len(argv) or argv[i].startswith("-"):
                parsed_ok = False
                break
            while i < len(argv) and not argv[i].startswith("-"):
                roots.append(argv[i])
                i += 1
            continue
        if arg == "--also":
            i += 1
            if i >= len(argv) or argv[i].startswith("-"):
                parsed_ok = False
                break
            also.append(argv[i])
            i += 1
            continue
        parsed_ok = False
        break
    if not parsed_ok or not roots:
        print(USAGE, file=sys.stderr)
        return 2
    paths, err = collect(roots, also)
    if err is not None:
        print(err, file=sys.stderr)
        return 1
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
