#!/usr/bin/env python3
"""Validate size and decision-pointer rules for always-loaded documents.

Usage:
    python3 scripts/check_always_loaded.py [--decisions-root PATH] FILE...
    python3 scripts/check_always_loaded.py --self-test

Exit 0 means every named file passed, exit 1 means a repository rule fired,
and exit 2 means the requested files could not be evaluated.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


FILE_CAP = 32_768
BULLET_CAP = 1_200
SELF_TEST_BULLET_SIZE = 3_865
LEDGER_DIRS = ("docs/decisions", "report/decisions", "decisions")
UNIT_ID_RE = re.compile(
    r"(?<![A-Za-z0-9-])d-[a-z][a-z0-9]*-\d{8}-\d+(?![A-Za-z0-9-])"
)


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


def find_decisions_root(start: Path) -> Path | None:
    """Find a decisions root using the repository ledger search order."""
    resolved = start.resolve()
    for base in (resolved, *resolved.parents):
        for relative in LEDGER_DIRS:
            candidate = base / relative
            if (candidate / "units").is_dir() and (
                candidate / "relations"
            ).is_dir():
                return candidate
    return None


def _valid_root(path: Path) -> bool:
    return (path / "units").is_dir() and (path / "relations").is_dir()


def _preview(text: str) -> str:
    """Render the literal first 40 characters on one diagnostic line."""
    return text[:40].replace("\r", "\\r").replace("\n", "\\n")


def _bullets(text: str) -> list[str]:
    """Return top-level bullets, including continuation and nested lines."""
    lines = text.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if line.startswith("- ")]
    result: list[str] = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        result.append("".join(lines[start:end]))
    return result


def check_files(
    paths: list[Path], decisions_root: Path | None = None
) -> Result:
    """Check all paths without printing, so tests and self-test share the rules."""
    violations: list[str] = []
    errors: list[str] = []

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
            # Size is deliberately checked before decoding. An over-cap binary
            # file is still a rule violation rather than an evaluation error.
            continue

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            errors.append(f"{path}: could not decode UTF-8: {error}")
            continue

        root = override or find_decisions_root(path.resolve().parent)
        if root is None:
            errors.append(
                f"{path}: no decisions root found while walking upward "
                f"(looked for {', '.join(LEDGER_DIRS)} containing units/ "
                "and relations/); pass --decisions-root"
            )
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
            if not unit_ids:
                violations.append(
                    f"{path}: bullet first 40 characters {preview!r} has 0 "
                    "decision unit pointers (minimum 1)"
                )
                continue

            for unit_id in unit_ids:
                target = root / "units" / f"{unit_id}.md"
                measured = int(target.is_file())
                if measured == 0:
                    violations.append(
                        f"{path}: bullet first 40 characters {preview!r} "
                        f"pointer {unit_id} has {measured} target files at {target}"
                    )

    return Result(tuple(violations), tuple(errors))


def _exact_bullet(size: int, unit_id: str) -> str:
    base = f"- {unit_id} "
    suffix = "\n"
    filler_size = size - len((base + suffix).encode("utf-8"))
    if filler_size < 0:
        raise AssertionError(f"cannot make a {size}-byte bullet")
    bullet = base + ("x" * filler_size) + suffix
    assert len(bullet.encode("utf-8")) == size
    return bullet


def self_test() -> None:
    """Exercise all four rules and both inclusive cap boundaries."""
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        root = base / "docs" / "decisions"
        units = root / "units"
        relations = root / "relations"
        units.mkdir(parents=True)
        relations.mkdir()

        present_id = "d-test-20260101-001"
        (units / f"{present_id}.md").write_text("fixture\n", encoding="utf-8")

        too_large_file = base / "file-too-large.md"
        too_large_file.write_bytes(b"x" * (FILE_CAP + 1))
        result = check_files([too_large_file], root)
        assert result.returncode == 1
        assert str(FILE_CAP + 1) in "\n".join(result.violations)

        too_large_bullet = base / "bullet-too-large.md"
        too_large_bullet.write_text(
            _exact_bullet(SELF_TEST_BULLET_SIZE, present_id), encoding="utf-8"
        )
        result = check_files([too_large_bullet], root)
        assert result.returncode == 1
        assert str(SELF_TEST_BULLET_SIZE) in "\n".join(result.violations)

        no_pointer = base / "no-pointer.md"
        no_pointer.write_text("- A rule with only 2026-01-01.\n", encoding="utf-8")
        result = check_files([no_pointer], root)
        assert result.returncode == 1
        assert "0 decision unit pointers" in "\n".join(result.violations)

        missing_id = "d-test-20260101-999"
        absent_pointer = base / "absent-pointer.md"
        absent_pointer.write_text(f"- rule ({missing_id})\n", encoding="utf-8")
        result = check_files([absent_pointer], root)
        assert result.returncode == 1
        assert missing_id in "\n".join(result.violations)

        bullet_at_cap = base / "bullet-at-cap.md"
        bullet_at_cap.write_text(
            _exact_bullet(BULLET_CAP, present_id), encoding="utf-8"
        )
        assert check_files([bullet_at_cap], root).returncode == 0

        file_at_cap = base / "file-at-cap.md"
        final_bullet = _exact_bullet(80, present_id)
        prefix_size = FILE_CAP - len(final_bullet.encode("utf-8"))
        file_at_cap.write_text(
            ("x" * (prefix_size - 1)) + "\n" + final_bullet,
            encoding="utf-8",
        )
        assert len(file_at_cap.read_bytes()) == FILE_CAP
        assert check_files([file_at_cap], root).returncode == 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--decisions-root",
        type=Path,
        help="decisions root containing units/ and relations/",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run synthetic boundary and rule fixtures",
    )
    parser.add_argument("paths", nargs="*", type=Path, metavar="FILE")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.self_test:
        if args.paths or args.decisions_root is not None:
            print("--self-test does not accept paths or --decisions-root", file=sys.stderr)
            return 2
        try:
            self_test()
        except (AssertionError, OSError) as error:
            print(f"always-loaded self-test failed: {error}", file=sys.stderr)
            return 2
        print("ALWAYS-LOADED-SELFTEST-OK")
        return 0

    if not args.paths:
        print("check_always_loaded.py: no paths given", file=sys.stderr)
        return 2

    result = check_files(args.paths, args.decisions_root)
    for message in result.violations:
        print(message, file=sys.stderr)
    for message in result.errors:
        print(message, file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
