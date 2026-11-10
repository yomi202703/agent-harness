#!/usr/bin/env python3
"""Move stale scratch directories out of a repository's `_dev/explore/` into the Trash.

`_dev/explore/` is drawn as disposable and gitignored, and nothing ever emptied it:
on 2026-11-04 agent-harness held 12 GB there, 50 directories of whole-repository
copies from rounds that had finished weeks before. It is not all scratch, though:
`scripts/investigate.py` keeps an investigation's `status.json` there, which
`/adopt` reads back, and earlier investigations kept their `owner-words.md`,
so the sweep cannot be "delete everything".

A direct child directory is swept only when all of these hold:
  - it is a real directory, not a symlink;
  - it holds no `owner-words.md` or `status.json` (investigate's records);
  - neither it nor any regular file under it with a single link changed within
    `--days` days. Files with more than one link are skipped for age: a
    `git clone --local` hardlinks the origin's packs, so their mtime is the
    origin's, and it kept every clone looking fresh (measured: one pack shared by
    881 links, touched the same day by the origin repository);
  - no running process has a file open under it (one `lsof` listing).

Default is a dry run that prints `sweep` / `keep <reason>` per directory. `--apply`
puts the swept ones in the Trash with `/usr/bin/trash` (Finder's Put Back restores
them). When the open-file listing cannot be read, `--apply` refuses rather than guess.
`--discover DIR` adds every repository with `_dev/explore/` under DIR; the launchd
agent harness/launchd/com.ivymee.explore-sweep.plist runs it daily over ~/Projects
and ~/harness (d-ah-20261104-203331).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

EXPLORE = Path("_dev") / "explore"
RECORDS = ("owner-words.md", "status.json")


def open_paths() -> list[str] | None:
    """Every path some process holds open, or None when lsof cannot say."""
    try:
        out = subprocess.run(["lsof", "-n", "-Fn"], capture_output=True, text=True,
                             errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"explore_sweep: lsof: {exc}", file=sys.stderr)
        return None
    if out.returncode not in (0, 1) or not out.stdout:
        print(f"explore_sweep: lsof exit {out.returncode}, {len(out.stdout)} bytes: "
              f"{out.stderr.strip()[:300]}", file=sys.stderr)
        return None
    return [line[1:] for line in out.stdout.splitlines() if line.startswith("n/")]


def newest_own_change(directory: Path) -> float:
    """Latest mtime of the directory itself and of its single-link regular files."""
    newest = directory.lstat().st_mtime
    for base, _dirs, files in os.walk(directory, followlinks=False):
        for name in files:
            try:
                st = os.lstat(os.path.join(base, name))
            except OSError:
                continue
            if st.st_nlink == 1 and st.st_mtime > newest:
                newest = st.st_mtime
    return newest


def judge(directory: Path, cutoff: float, held: list[str]) -> str | None:
    """None to sweep, else the reason to keep."""
    if directory.is_symlink():
        return "symlink"
    for record in RECORDS:
        if (directory / record).exists():
            return f"investigate record {record}"
    real = os.path.realpath(directory)
    prefix = real + os.sep
    if any(p == real or p.startswith(prefix) for p in held):
        return "open by a running process"
    if newest_own_change(directory) >= cutoff:
        return "changed recently"
    return None


def size_of(directory: Path) -> int:
    total = 0
    for base, _dirs, files in os.walk(directory, followlinks=False):
        for name in files:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
            except OSError:
                pass
    return total


def human(n: float) -> str:
    for unit in ("B", "K", "M", "G"):
        if n < 1024 or unit == "G":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n}"


def trash_target(trash: Path, name: str) -> Path:
    target = trash / name
    step = 2
    while target.exists() or target.is_symlink():
        target = trash / f"{name}-{step}"
        step += 1
    return target


TRASH_CMD = "/usr/bin/trash"      # macOS 15+: Finder's Trash, with Put Back
SKIP_WALK = {".git", "node_modules", ".venv", "venv", "__pycache__", "Library"}


def discover(bases: list[str], depth: int = 3) -> list[Path]:
    """Repository roots holding `_dev/explore/` within `depth` levels under each base.

    Hidden directories and dependency trees are not entered, and nothing below a
    found `_dev/` is searched, so the round copies inside an explore directory are
    never mistaken for repositories of their own."""
    roots: list[Path] = []
    for base in bases:
        base_path = Path(base).expanduser().resolve()
        start = len(base_path.parts)
        for current, dirs, _files in os.walk(base_path, followlinks=False):
            here = Path(current)
            if (here / EXPLORE).is_dir() and not (here / EXPLORE).is_symlink():
                roots.append(here)
            if len(here.parts) - start >= depth:
                dirs[:] = []
                continue
            dirs[:] = sorted(d for d in dirs
                             if not d.startswith(".") and d not in SKIP_WALK and d != "_dev")
    return sorted(set(roots))


def to_trash(directory: Path, trash: Path | None) -> str | None:
    """Trash one directory; None on success, else the reason it stayed."""
    if trash is not None:
        trash.mkdir(parents=True, exist_ok=True)
        shutil.move(str(directory), str(trash_target(trash, directory.name)))
        return None
    done = subprocess.run([TRASH_CMD, str(directory)], capture_output=True, text=True)
    if done.returncode != 0 or directory.exists():
        return (done.stderr or done.stdout or f"exit {done.returncode}").strip()
    return None


def sweep_root(root: Path, cutoff: float, held: list[str], apply: bool,
               trash: Path | None) -> tuple[int, int, int]:
    """(swept, bytes, failures) for one repository root."""
    explore = root / EXPLORE
    if not explore.is_dir():
        print(f"explore_sweep: {explore} does not exist; nothing to do")
        return 0, 0, 0
    print(f"== {root}")
    swept = freed = failed = 0
    for directory in sorted(p for p in explore.iterdir() if p.is_dir() or p.is_symlink()):
        reason = judge(directory, cutoff, held)
        if reason:
            print(f"keep  {directory.name}  ({reason})")
            continue
        size = size_of(directory)
        if apply:
            problem = to_trash(directory, trash)
            if problem:
                print(f"FAIL  {directory.name}  ({problem})")
                failed += 1
                continue
        print(f"sweep {directory.name}  {human(size)}")
        swept += 1
        freed += size
    return swept, freed, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--root", action="append", default=[],
                        help="repository root; repeatable (default: . when no --discover)")
    parser.add_argument("--discover", action="append", default=[], metavar="DIR",
                        help="also sweep every repository with _dev/explore/ up to 3 levels under DIR")
    parser.add_argument("--days", type=float, default=7.0,
                        help="keep anything changed within this many days (default: 7)")
    parser.add_argument("--apply", action="store_true",
                        help=f"put the swept directories in the Trash ({TRASH_CMD})")
    parser.add_argument("--trash", help="move into this directory instead of the Trash (tests)")
    args = parser.parse_args(argv)

    roots = [Path(r).resolve() for r in args.root] + discover(args.discover)
    if not roots:
        roots = [Path(".").resolve()]
    held = open_paths()
    if held is None:
        if args.apply:
            print("explore_sweep: cannot list open files (lsof); refusing --apply",
                  file=sys.stderr)
            return 2
        print("explore_sweep: cannot list open files (lsof); open directories are not detected")
        held = []
    trash = Path(args.trash) if args.trash else None
    if args.apply and trash is None and not os.access(TRASH_CMD, os.X_OK):
        print(f"explore_sweep: {TRASH_CMD} is not available; refusing --apply", file=sys.stderr)
        return 2
    cutoff = time.time() - args.days * 86400

    swept = freed = failed = 0
    for root in dict.fromkeys(roots):
        s, f, x = sweep_root(root, cutoff, held, args.apply, trash)
        swept, freed, failed = swept + s, freed + f, failed + x
    where = str(trash) if trash else "the Trash"
    verb = f"moved to {where}" if args.apply else "would move (dry run; --apply to move)"
    print(f"explore_sweep: {time.strftime('%Y-%m-%d %H:%M')} {len(roots)} roots, "
          f"{swept} directories, {human(freed)} {verb}"
          + (f", {failed} failed" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
