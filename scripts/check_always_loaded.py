#!/usr/bin/env python3

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser


FILE_CAP = 32_768
BULLET_CAP = 1_200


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


def _preview(text: str) -> str:
    return text[:40].replace("\r", "\\r").replace("\n", "\\n")


def _bullets(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    fenced = _fenced(lines)
    result: list[str] = []
    index = 0
    while index < len(lines):
        if fenced[index] or not lines[index].startswith("- "):
            index += 1
            continue
        end = index + 1
        while end < len(lines):
            following = lines[end]
            if fenced[end] or following.startswith("- ") or following.startswith("#"):
                break
            if not following.strip():
                look = end + 1
                while look < len(lines) and not lines[look].strip():
                    look += 1
                if look >= len(lines) or fenced[look] or not lines[look][:1].isspace():
                    break
            end += 1
        result.append("".join(lines[index:end]))
        index = end
    return result


def _fenced(lines: list[str]) -> list[bool]:
    out, inside = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            out.append(True)
            inside = not inside
        else:
            out.append(inside)
    return out


def _unbulleted_blocks(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    fenced = _fenced(lines)
    blocks: list[str] = []
    current: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        skip = fenced[index] or line.startswith("#") or not line.strip()
        if skip or line.startswith("- "):
            if current:
                blocks.append("".join(current))
                current = []
            if line.startswith("- "):
                while index + 1 < len(lines) and lines[index + 1].strip() \
                        and not fenced[index + 1] \
                        and not lines[index + 1].startswith("- ") \
                        and not lines[index + 1].startswith("#"):
                    index += 1
            index += 1
            continue
        current.append(line)
        index += 1
    if current:
        blocks.append("".join(current))
    return [block for block in blocks if not block.rstrip().endswith(":")]


def check_files(paths: list[Path]) -> Result:
    violations: list[str] = []
    errors: list[str] = []

    for path in paths:
        try:
            raw = path.read_bytes()
        except (OSError, ValueError) as error:
            errors.append(f"{path}: could not read file: {error}")
            continue

        file_size = len(raw)
        if file_size > FILE_CAP:
            file_preview = _preview(raw.decode("utf-8", errors="replace"))
            violations.append(
                f"{path}: file first 40 characters {file_preview!r} is "
                f"{file_size} UTF-8 bytes (limit {FILE_CAP})"
            )
            continue

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            errors.append(f"{path}: could not decode UTF-8: {error}")
            continue

        for kind, parts in (("bullet", _bullets(text)), ("block", _unbulleted_blocks(text))):
            for part in parts:
                size = len(part.encode("utf-8"))
                if size > BULLET_CAP:
                    violations.append(
                        f"{path}: {kind} first 40 characters {_preview(part)!r} is "
                        f"{size} UTF-8 bytes (limit {BULLET_CAP})"
                    )

    return Result(tuple(violations), tuple(errors))


def _parser() -> argparse.ArgumentParser:
    parser = OneLineParser()
    parser.add_argument("paths", nargs="*", type=Path, metavar="FILE")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.paths:
        print("check_always_loaded.py: no paths given", file=sys.stderr)
        return 2

    result = check_files(args.paths)
    for message in result.violations:
        print(message, file=sys.stderr)
    for message in result.errors:
        print(message, file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
