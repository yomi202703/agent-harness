#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser

ROOT = Path(__file__).resolve().parents[1]
REAL = "AGENTS.md"
LINK = "CLAUDE.md"


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


def check_root(root: Path) -> Result:
    if not root.is_dir():
        return Result(errors=(f"{root}: not a directory",))
    real, link = root / REAL, root / LINK
    has_real, has_link = os.path.lexists(real), os.path.lexists(link)
    if not has_real and not has_link:
        return Result()

    violations: list[str] = []
    if not has_real:
        violations.append(
            f"{root}: {LINK} is present with no {REAL} beside it; the real file "
            f"is {REAL} and {LINK} points at it, not the other way round")
        return Result(tuple(violations))
    if real.is_symlink():
        violations.append(
            f"{root}: {REAL} is a symlink to {os.readlink(real)}; the real file "
            "belongs in the repository, and a link into another tree makes the "
            "repository's own instructions live somewhere it does not own")
    if not has_link:
        violations.append(
            f"{root}: {REAL} is here and {LINK} is not; one agent reads the "
            f"instructions and the other reads nothing. Add {LINK} as a symlink "
            f"to {REAL}")
        return Result(tuple(violations))
    if not link.is_symlink():
        violations.append(
            f"{root}: {LINK} is a regular file, so the tree holds two "
            f"instruction documents that agree until one is edited. Make it a "
            f"symlink to {REAL}")
    else:
        target = os.readlink(link)
        if target != REAL:
            violations.append(
                f"{root}: {LINK} is a symlink to {target!r}, not {REAL!r}")
    return Result(tuple(violations))


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(
        )
    parser.add_argument("--root", default=None)
    parser.add_argument("--roots", nargs="+", default=None)
    args = parser.parse_args(argv)
    if args.root and args.roots:
        print("repo-doc-pair: pass --root or --roots, not both", file=sys.stderr)
        return 2

    roots = ([Path(r).expanduser() for r in args.roots] if args.roots
             else [Path(args.root).expanduser() if args.root else ROOT])
    violations: list[str] = []
    errors: list[str] = []
    for root in roots:
        result = check_root(root)
        violations.extend(result.violations)
        errors.extend(result.errors)
    for error in errors:
        print(f"repo-doc-pair: {error}", file=sys.stderr)
    for violation in violations:
        print(violation, file=sys.stderr)
    if errors:
        return 2
    if violations:
        return 1
    print(f"REPO-DOC-PAIR-OK {len(roots)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
