#!/usr/bin/env python3
"""Keep the machine-wide git hooks in a copy no other tool can write.

Usage:
    python3 scripts/global_hooks.py install   # copy, make read-only, point global core.hooksPath at it
    python3 scripts/global_hooks.py check     # exit 0 when the copy matches this tree and is read-only

`core.hooksPath` used to name `scripts/git-hooks-global` in this working tree,
and `lefthook install` run in another project wrote its own pre-push there
(f-ah-20261005-111717, f-ah-20261005-112323).  The copy lives outside every
repository, in a directory and files without write permission, so such an
install fails instead of replacing the leak gate.  Rerun `install` after a
landing changes `scripts/git-hooks-global`; `check` names that case.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "git-hooks-global"
COPY_ENV = "AGENT_HARNESS_GLOBAL_HOOKS"


def copy_dir() -> Path:
    default = Path.home() / ".local" / "share" / "agent-harness" / "git-hooks-global"
    return Path(os.environ.get(COPY_ENV) or default)


def hooks(directory: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(directory.iterdir()) if p.is_file()}


def problems(source: Path, copy: Path) -> list[str]:
    if not copy.is_dir():
        return [f"{copy} does not exist"]
    found = []
    if hooks(copy) != hooks(source):
        found.append(f"{copy} differs from {source}")
    for path in [copy, *copy.iterdir()]:
        if path.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
            found.append(f"{path} is writable")
    configured = subprocess.run(["git", "config", "--global", "--get", "core.hooksPath"],
                                capture_output=True, text=True).stdout.strip()
    if Path(os.path.expanduser(configured or "")).resolve() != copy.resolve():
        found.append(f"global core.hooksPath is {configured or 'unset'}, not {copy}")
    return found


def install(source: Path, copy: Path) -> None:
    copy.parent.mkdir(parents=True, exist_ok=True)
    if copy.exists():
        copy.chmod(0o755)
        for path in copy.iterdir():
            path.chmod(0o755)
        shutil.rmtree(copy)
    copy.mkdir()
    for name, data in hooks(source).items():
        (copy / name).write_bytes(data)
        (copy / name).chmod(0o555)
    copy.chmod(0o555)
    subprocess.run(["git", "config", "--global", "core.hooksPath", str(copy)], check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("action", choices=("install", "check"))
    args = parser.parse_args(argv)
    copy = copy_dir()
    if args.action == "install":
        install(SOURCE, copy)
        print(f"global hooks: {copy} (read-only) is core.hooksPath")
    found = problems(SOURCE, copy)
    for line in found:
        print(f"global hooks: {line}", file=sys.stderr)
    if found:
        print("NEXT: python3 scripts/global_hooks.py install", file=sys.stderr)
        return 1
    print("GLOBAL-HOOKS-OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
