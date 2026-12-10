#!/usr/bin/env python3

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import governance_docs
from one_line_parser import OneLineParser

READ_BULLET_RE = re.compile(r"^- Read ")
BACKTICKED_RE = re.compile(r"`([^`]+)`")
TRIGGER_WORDS = ("when ", "before ", "after ", "whenever ")
HOME_PREFIX = "~/harness/agent-harness/"


@dataclass(frozen=True)
class Pointer:
    doc: Path
    line: int
    target: str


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


def _looks_like_a_path(text: str) -> bool:
    return "/" in text and not text.endswith("/") and " " not in text


def resolve_target(target: str, root: Path) -> Path:
    if target.startswith(HOME_PREFIX):
        return root / target[len(HOME_PREFIX):]
    return Path(target).expanduser()


def check_docs(
    docs: tuple[Path, ...],
    role_docs: tuple[Path, ...],
    root: Path,
) -> Result:
    contents: dict[Path, list[str]] = {}
    errors: list[str] = []
    for relative in docs:
        path = root / relative
        try:
            contents[relative] = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as error:
            errors.append(f"{relative}: could not read file: {error}")
    if errors:
        return Result(errors=tuple(errors))

    violations: list[str] = []
    pointers: list[Pointer] = []
    for relative, lines in contents.items():
        for number, line in enumerate(lines, 1):
            if not READ_BULLET_RE.match(line):
                continue
            targets = [
                span for span in BACKTICKED_RE.findall(line)
                if _looks_like_a_path(span)
            ]
            if len(targets) != 1:
                violations.append(
                    f"{relative}:{number}: a Read pointer names "
                    f"{len(targets)} backticked paths (exactly 1); a pointer "
                    "routes a reader to one document"
                )
                continue
            target = targets[0]
            if not (target.startswith("~/") or target.startswith("/")):
                violations.append(
                    f"{relative}:{number}: pointer {target!r} is relative, so "
                    "it resolves only from the repository root; write "
                    f"{HOME_PREFIX}{target} so it resolves for a reader whose "
                    "working directory is another repository"
                )
                continue
            resolved = resolve_target(target, root)
            if not resolved.is_file():
                violations.append(
                    f"{relative}:{number}: pointer {target!r} has 0 target "
                    f"files at {resolved}"
                )
                continue
            if not any(word in line for word in TRIGGER_WORDS):
                violations.append(
                    f"{relative}:{number}: pointer {target!r} says no "
                    "condition; name the job that sends a reader there with "
                    f"one of {', '.join(repr(w.strip()) for w in TRIGGER_WORDS)}"
                )
            pointers.append(Pointer(relative, number, target))

    for role in role_docs:
        absolute = (root / role).resolve()
        naming = [
            pointer for pointer in pointers
            if resolve_target(pointer.target, root).resolve() == absolute
        ]
        if len(naming) == 1:
            continue
        where = ", ".join(f"{p.doc}:{p.line}" for p in naming) or "nowhere"
        violations.append(
            f"{governance_docs.ALWAYS_LOADED}:0: {role} is pointed at by "
            f"{len(naming)} Read pointers (exactly 1), at {where}"
        )

    return Result(violations=tuple(violations))


def _parser() -> argparse.ArgumentParser:
    return OneLineParser()


def main(argv: list[str] | None = None) -> int:
    _parser().parse_args(argv)
    result = check_docs(
        governance_docs.GOVERNANCE_DOCS,
        governance_docs.ROLE_DOCS,
        governance_docs.ROOT,
    )
    for message in (*result.violations, *result.errors):
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print("DOC-POINTERS-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
