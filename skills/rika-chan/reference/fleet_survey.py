#!/usr/bin/env python3
"""Measure slot adoption across the owner's fleet, for the repo-shape pass.

This script is the authority on every adoption count. A count written into prose
is true on the day it is written and silently false afterwards, and repo-shape's
own text says a stale count is worse than none, so the doc names the slots and
this prints how many repos keep each one.

Fleet membership is measured too, not listed. A listed fleet goes stale the same
way a count does: it keeps naming repos that were deleted and misses repos that
were added.

  owner-authored  the majority of commits carry the owner's address, which is
                  what separates the owner's work from a cloned upstream
  distinct        a seat copy or a scratch duplicate shares its root commit with
                  the repo it came from, and is counted once

usage:
  fleet_survey.py                    the adoption table
  fleet_survey.py --json
  fleet_survey.py --self-test

exit: 0 on success, 1 when the fleet could not be read
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SEARCH_ROOTS = (Path.home() / "Projects", Path.home() / "harness", Path.home())
OWNER_SHARE = 0.5
CODE_EXT = (".py", ".sh", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".rs", ".go",
            ".rb", ".c", ".h", ".cpp", ".java", ".lua", ".ps1", ".mm")


def git(repo: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(("git", "-C", str(repo)) + args,
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def _handle(address: str) -> str:
    """The identity inside an address, normalised.

    One person commits under several addresses: a GitHub noreply with and
    without its numeric prefix, and a personal address that dots the same name.
    Matching one exact string calls the owner's own repositories foreign, so
    compare the handle rather than the address.
    """
    local = address.strip().lower().split("@", 1)[0]
    if "+" in local:
        local = local.split("+", 1)[1]
    return local.replace(".", "").replace("-", "").replace("_", "")


def owner_handle() -> str | None:
    out = subprocess.run(["git", "config", "--global", "user.email"],
                         capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return _handle(out.stdout) or None


def candidate_repos() -> list[Path]:
    seen: dict[Path, None] = {}
    for root in SEARCH_ROOTS:
        if not root.is_dir():
            continue
        try:
            entries = sorted(root.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            if (entry / ".git").exists():
                seen.setdefault(entry.resolve(), None)
    return list(seen)


def owner_share(repo: Path, handle: str) -> float:
    log = git(repo, "log", "--format=%ae", "-500")
    if not log:
        return 0.0
    lines = [l for l in log.split("\n") if l.strip()]
    if not lines:
        return 0.0
    mine = sum(1 for l in lines if _handle(l) == handle)
    return mine / len(lines)


def root_commit(repo: Path) -> str | None:
    out = git(repo, "rev-list", "--max-parents=0", "HEAD")
    if not out:
        return None
    return out.split("\n")[-1].strip()


def fleet(handle: str) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Return (fleet, excluded-with-reason)."""
    members: list[Path] = []
    excluded: list[tuple[Path, str]] = []
    by_root: dict[str, Path] = {}
    for repo in candidate_repos():
        if not git(repo, "log", "--format=%ae", "-1"):
            # No commit to read. That is silence about authorship, not a
            # verdict of foreign, so name it as its own reason.
            excluded.append((repo, "no commit yet, so authorship is unread"))
            continue
        share = owner_share(repo, handle)
        if share < OWNER_SHARE:
            excluded.append((repo, f"owner-authored {share:.0%} of commits"))
            continue
        root = root_commit(repo)
        if root and root in by_root:
            excluded.append((repo, f"same root commit as {by_root[root].name}"))
            continue
        if root:
            by_root[root] = repo
        members.append(repo)
    return sorted(members), sorted(excluded)


# --- slot detection --------------------------------------------------------

def _entry_pair(repo: Path) -> bool:
    agents, claude = repo / "AGENTS.md", repo / "CLAUDE.md"
    return (agents.is_file() and not agents.is_symlink()
            and claude.is_symlink())


def _governance_dir(repo: Path) -> str | None:
    """The one directory holding the four roles, whose name is the repo's own."""
    best: str | None = None
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d not in
                       ("node_modules", "__pycache__", "archive")]
        rel = Path(dirpath).relative_to(repo)
        if len(rel.parts) > 2:
            dirnames[:] = []
            continue
        names = set(filenames) | set(dirnames)
        roles = sum(1 for r in ("STATUS.md", "TODO.md") if r in names)
        roles += 1 if ("decisions" in names or "decisions.md" in names) else 0
        if roles >= 2:
            label = str(rel) if str(rel) != "." else "(repo root)"
            if best is None:
                best = label
    return best


def _view_layer(repo: Path) -> str | None:
    for name in (".ivy", ".lavish"):
        if (repo / name).is_dir():
            return name
    return None


def _data_root(repo: Path) -> str | None:
    for name in ("_data", "data"):
        if (repo / name).is_dir():
            return name
    return None


def _code_files_depth2(repo: Path) -> int:
    listed = git(repo, "ls-files", "-z")
    if listed is None:
        return 0
    n = 0
    for name in listed.split("\0"):
        if not name or not name.endswith(CODE_EXT):
            continue
        if len(Path(name).parts) <= 2:
            n += 1
    return n


SLOTS = {
    "entry pair (AGENTS.md + CLAUDE.md symlink)": _entry_pair,
    ".gitignore": lambda r: (r / ".gitignore").is_file(),
    ".env.example": lambda r: (r / ".env.example").is_file(),
    "src/": lambda r: (r / "src").is_dir(),
    "scripts/": lambda r: (r / "scripts").is_dir(),
    "tests/": lambda r: (r / "tests").is_dir(),
    "_dev/": lambda r: (r / "_dev").is_dir(),
    "_dev/plan/": lambda r: (r / "_dev" / "plan").is_dir(),
    "_dev/archive/": lambda r: (r / "_dev" / "archive").is_dir(),
    "governance dir": lambda r: _governance_dir(r) is not None,
    "view layer (.ivy/; .lavish/ = retired spelling)": lambda r: _view_layer(r) is not None,
    "narrative/": lambda r: (r / "narrative").is_dir(),
    "outputs/": lambda r: (r / "outputs").is_dir(),
    "data root (_data/ or data/)": lambda r: _data_root(r) is not None,
}


def survey(members: list[Path]) -> dict:
    rows = {}
    for slot, test in SLOTS.items():
        adopters = []
        for repo in members:
            try:
                if test(repo):
                    adopters.append(repo.name)
            except OSError:
                continue
        rows[slot] = adopters
    detail = {}
    for repo in members:
        detail[repo.name] = {
            "path": str(repo).replace(str(Path.home()), "~"),
            "code_files_depth2": _code_files_depth2(repo),
            "governance_dir": _governance_dir(repo),
            "view_layer": _view_layer(repo),
            "data_root": _data_root(repo),
        }
    return {"total": len(members), "slots": rows, "repos": detail}


def report(result: dict, excluded: list[tuple[Path, str]], as_json: bool) -> int:
    if as_json:
        print(json.dumps(
            {"total": result["total"],
             "slots": {k: {"count": len(v), "adopters": v}
                       for k, v in result["slots"].items()},
             "repos": result["repos"],
             "excluded": [{"repo": str(p).replace(str(Path.home()), "~"),
                           "reason": r} for p, r in excluded]},
            ensure_ascii=False, indent=2))
        return 0
    n = result["total"]
    if not n:
        print("fleet_survey: no owner-authored repository found", file=sys.stderr)
        return 1
    print(f"fleet: {n} owner-authored repositories")
    print()
    print(f"{'slot':46} {'adoption':>9}  adopters")
    for slot, adopters in result["slots"].items():
        names = ", ".join(adopters) if adopters else "(none)"
        if len(names) > 60:
            names = names[:57] + "..."
        print(f"{slot:46} {len(adopters):>5}/{n:<3}  {names}")
    print()
    print(f"{'repo':30} {'code@d2':>7}  governance      view     data")
    for name, d in sorted(result["repos"].items()):
        print(f"{name:30} {d['code_files_depth2']:>7}  "
              f"{str(d['governance_dir'] or '-'):15} "
              f"{str(d['view_layer'] or '-'):8} {d['data_root'] or '-'}")
    if excluded:
        print()
        print(f"excluded ({len(excluded)}):")
        for p, reason in excluded:
            print(f"  {str(p).replace(str(Path.home()), '~'):44} {reason}")
    return 0


def _self_test() -> int:
    failures = 0
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t"}

    def make(path: Path, email: str) -> None:
        path.mkdir(parents=True)
        e = {**env, "GIT_AUTHOR_EMAIL": email, "GIT_COMMITTER_EMAIL": email}
        subprocess.run(["git", "init", "-q", str(path)], check=True, env=e)
        (path / "f.txt").write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(path), "add", "-A"], check=True, env=e)
        subprocess.run(["git", "-C", str(path), "commit", "-qm", "c"],
                       check=True, env=e)

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        mine, theirs = root / "mine", root / "theirs"
        make(mine, "me@example.com")
        make(theirs, "someone@example.com")

        h = _handle("1234+me@users.noreply.github.com")
        if _handle("m.e@example.com") != h:
            failures += 1
            print("FAIL handle: dotted form of the same name did not match",
                  file=sys.stderr)
        if _handle("someone@example.com") == h:
            failures += 1
            print("FAIL handle: a different person matched", file=sys.stderr)
        if owner_share(mine, h) < OWNER_SHARE:
            failures += 1
            print("FAIL owner_share: own repo read as foreign", file=sys.stderr)
        if owner_share(theirs, h) >= OWNER_SHARE:
            failures += 1
            print("FAIL owner_share: clone read as owner-authored",
                  file=sys.stderr)
        if root_commit(mine) == root_commit(theirs):
            failures += 1
            print("FAIL root_commit: distinct repos collided", file=sys.stderr)

        # entry pair: a second regular file is not the pair
        (mine / "AGENTS.md").write_text("body\n", encoding="utf-8")
        (mine / "CLAUDE.md").write_text("copy\n", encoding="utf-8")
        if _entry_pair(mine):
            failures += 1
            print("FAIL entry_pair: two regular files read as the pair",
                  file=sys.stderr)
        (mine / "CLAUDE.md").unlink()
        os.symlink("AGENTS.md", mine / "CLAUDE.md")
        if not _entry_pair(mine):
            failures += 1
            print("FAIL entry_pair: the real pair was not recognised",
                  file=sys.stderr)

        # governance dir: two of the three roles in one directory
        gov = mine / "report"
        gov.mkdir()
        (gov / "STATUS.md").write_text("s\n", encoding="utf-8")
        if _governance_dir(mine) is not None:
            failures += 1
            print("FAIL governance: one role counted as the dir",
                  file=sys.stderr)
        (gov / "TODO.md").write_text("t\n", encoding="utf-8")
        if _governance_dir(mine) != "report":
            failures += 1
            print(f"FAIL governance: got {_governance_dir(mine)!r}",
                  file=sys.stderr)

    if failures:
        print(f"{failures} failed", file=sys.stderr)
        return 1
    print("ok")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return _self_test()
    as_json = "--json" in argv
    handle = owner_handle()
    if handle is None:
        print("fleet_survey: git has no global user.email, so owner-authored "
              "cannot be decided", file=sys.stderr)
        return 1
    members, excluded = fleet(handle)
    return report(survey(members), excluded, as_json)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
