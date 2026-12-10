#!/usr/bin/env python3

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_decision_records import unit_file
from one_line_parser import OneLineParser


FILE_CAP = 32_768
BULLET_CAP = 1_200
LEDGER_DIRS = ("docs/decisions", "report/decisions", "decisions")
UNIT_ID_RE = re.compile(
    r"(?<![A-Za-z0-9-])d-[a-z][a-z0-9]*-\d{8}-\d+(?![A-Za-z0-9-])"
)


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    diagnostics: tuple[str, ...] = ()

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


def _candidate_roots(start: Path) -> list[Path]:
    resolved = start.resolve()
    for base in (resolved, *resolved.parents):
        candidates = [
            base / relative for relative in LEDGER_DIRS
            if _valid_root(base / relative)
        ]
        if candidates:
            return candidates
    return []


def _frozen_ledger(root: Path) -> str | None:
    readme = root / "README.md"
    if not readme.exists():
        return None
    text = readme.read_text(encoding="utf-8")
    section = re.search(
        r"^## [^\n]*[Ff]rozen[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S
    )
    if not section:
        return None
    names = re.findall(r"`([^`\n]+\.md)`|\[[^\]]*\]\(([^)]+\.md)\)", section[1])
    repo = (root.parent if root.parent.name not in ("docs", "report")
            else root.parent.parent)
    for pair in names:
        name = pair[0] or pair[1]
        if any(char in name for char in "*?{}"):
            continue
        relative = Path(name)
        if relative.is_absolute():
            candidates = [relative]
        elif name.startswith(("./", "../")):
            candidates = [root / relative]
        else:
            candidates = [repo / relative, root / relative]
        target = next((path for path in candidates if path.is_file()), candidates[0])
        try:
            return target.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise OSError(f"frozen ledger {target}: could not read: {error}") from error
    return None


LEGACY_SEQUENCE_RE = re.compile(r"続[0-9]+")
LEGACY_DATE_RE = re.compile(
    r"(?<![A-Za-z0-9_])decisions\s*([0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])"
)


def _valid_root(path: Path) -> bool:
    return (path / "units").is_dir() and (path / "relations").is_dir()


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


def check_files(
    paths: list[Path], decisions_root: Path | None = None
) -> Result:
    violations: list[str] = []
    errors: list[str] = []
    diagnostics: list[str] = []

    override = decisions_root.resolve() if decisions_root is not None else None
    if override is not None and not _valid_root(override):
        names = ", ".join(LEDGER_DIRS)
        return Result(
            errors=(
                f"{override}: decisions root must contain units/ and relations/ "
                f"(the walk otherwise looks for {names})",
            )
        )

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

        candidates = [] if override else _candidate_roots(path.resolve().parent)
        root = override or (candidates[0] if candidates else None)
        if len(candidates) > 1:
            diagnostics.append(
                f"{path}: multiple decisions roots: {', '.join(map(str, candidates))}; "
                f"using {root} (LEDGER_DIRS order); --decisions-root overrides"
            )
        if root is None:
            errors.append(
                f"{path}: no decisions root found while walking upward "
                f"(looked for {', '.join(LEDGER_DIRS)} containing units/ "
                "and relations/); pass --decisions-root"
            )
            continue

        try:
            frozen = _frozen_ledger(root)
        except (OSError, UnicodeError) as error:
            errors.append(f"{path}: {error}")
            continue

        for bullet in _bullets(text):
            preview = _preview(bullet)
            bullet_size = len(bullet.encode("utf-8"))
            if bullet_size > BULLET_CAP:
                violations.append(
                    f"{path}: bullet first 40 characters {preview!r} is "
                    f"{bullet_size} UTF-8 bytes (limit {BULLET_CAP})"
                )

            unit_ids = sorted(set(UNIT_ID_RE.findall(bullet)))
            legacy = frozen is not None and (
                any(token in frozen for token in LEGACY_SEQUENCE_RE.findall(bullet))
                or any(
                    re.search(rf"^## {re.escape(date)}(?:[^0-9]|$)", frozen, re.M)
                    for date in LEGACY_DATE_RE.findall(bullet)
                )
            )
            if not unit_ids and not legacy:
                violations.append(
                    f"{path}: bullet first 40 characters {preview!r} has 0 "
                    "decision unit pointers (minimum 1)"
                )
                continue

            for unit_id in unit_ids:
                target = unit_file(root / "units", unit_id)
                measured = int(target.is_file())
                if measured == 0:
                    violations.append(
                        f"{path}: bullet first 40 characters {preview!r} "
                        f"pointer {unit_id} has {measured} target files at {target}"
                    )

        for block in _unbulleted_blocks(text):
            preview = _preview(block)
            block_size = len(block.encode("utf-8"))
            if block_size > BULLET_CAP:
                violations.append(
                    f"{path}: block first 40 characters {preview!r} is "
                    f"{block_size} UTF-8 bytes (limit {BULLET_CAP})"
                )
            unit_ids = sorted(set(UNIT_ID_RE.findall(block)))
            if not unit_ids:
                violations.append(
                    f"{path}: block first 40 characters {preview!r} has 0 "
                    "decision unit pointers (minimum 1)"
                )
                continue
            for unit_id in unit_ids:
                target = unit_file(root / "units", unit_id)
                if not target.is_file():
                    violations.append(
                        f"{path}: block first 40 characters {preview!r} "
                        f"pointer {unit_id} has 0 target files at {target}"
                    )

    return Result(tuple(violations), tuple(errors), tuple(diagnostics))


def _parser() -> argparse.ArgumentParser:
    parser = OneLineParser()
    parser.add_argument(
        "--decisions-root",
        type=Path,
    )
    parser.add_argument("paths", nargs="*", type=Path, metavar="FILE")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.paths:
        print("check_always_loaded.py: no paths given", file=sys.stderr)
        return 2

    result = check_files(args.paths, args.decisions_root)
    for message in result.diagnostics:
        print(message, file=sys.stderr)
    for message in result.violations:
        print(message, file=sys.stderr)
    for message in result.errors:
        print(message, file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
