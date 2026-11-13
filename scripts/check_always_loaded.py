#!/usr/bin/env python3
"""Validate size and decision-pointer rules for always-loaded documents.

Usage:
    python3 scripts/check_always_loaded.py [--json] [--decisions-root PATH] FILE...
    python3 scripts/check_always_loaded.py --self-test

Exit 0 means every named file passed, exit 1 means a repository rule fired,
and exit 2 means the requested files could not be evaluated.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_decision_records import unit_file  # noqa: E402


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
    details: tuple[dict[str, str], ...] = ()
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


def find_decisions_root(start: Path) -> Path | None:
    """Find a decisions root using the repository ledger search order."""
    candidates = _candidate_roots(start)
    return candidates[0] if candidates else None


def _frozen_ledger(root: Path) -> str | None:
    """Read concrete Markdown ledger paths from the frozen-prose README section.

    Repository-relative paths and README-relative paths are supported. Wildcard
    ADR inventories do not designate a single frozen ledger.
    """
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
    """Render the literal first 40 characters on one diagnostic line."""
    return text[:40].replace("\r", "\\r").replace("\n", "\\n")


def _bullets(text: str) -> list[str]:
    """Return top-level bullets, including continuation and nested lines.

    A bullet ends where Markdown ends the list item: at the next top-level
    bullet, at a heading, at a fence, or at a blank line whose next non-blank
    line is not indented. Until 2026-10-05 it ran to the next `- ` wherever
    that was, so the last bullet of one section carried the heading, the table
    and the paragraph of the next, and the role table was measured twice --
    once as a block and once inside the language-policy bullet above it. The
    two together sat under the cap by a margin smaller than one table row,
    which the fourth governance role needed (d-ah-20261005-013713). What
    follows a bullet after a blank line is still measured: `_unbulleted_blocks`
    collects it as a block of its own.
    """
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
    """Per line, whether it is a fence line or inside one."""
    out, inside = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            out.append(True)
            inside = not inside
        else:
            out.append(inside)
    return out


def _unbulleted_blocks(text: str) -> list[str]:
    """Rule-bearing blocks that are not dash bullets.

    Both per-bullet rules -- a decision pointer, and the byte cap -- stopped at
    the first line that was not a top-level `- `. A rule written as a table row,
    a numbered item or an indented paragraph was not inspected at all, and the
    layer's own role table is five such lines. Nothing said a rule may not be
    written that way, so the gap was reachable by writing ordinary Markdown
    rather than by evading anything (d-ah-20261001-231540).

    Headings carry no rule, and a fenced block is a literal -- the repository
    shape tree is one, and requiring a decision pointer inside it would mean
    writing one into the diagram. Everything else between blank lines is a
    block, measured and pointed at exactly as a bullet is.

    One exemption, found by running the rule against the root `AGENTS.md` of
    this repository: a block whose last line ends in a colon is a lead-in to the
    list below it, and the rules are in that list, each with its own pointer.
    Requiring one on the lead-in too would put the same id on two adjacent lines
    to say nothing new. The exemption is narrow on purpose -- a block ending in
    a colon that is followed by no list is still exempt, and that is the hole
    this reading accepts.
    """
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
                # A bullet ends an unbulleted block and is checked by _bullets;
                # its own continuation lines belong to it, not to a new block.
                # Until 2026-10-05 this advanced the variable of a `for` loop,
                # which the loop reassigned, so every continuation line came
                # back as a block and a wrapped bullet needed its pointer twice.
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
    """Check all paths without printing, so tests and self-test share the rules."""
    violations: list[str] = []
    errors: list[str] = []
    details: list[dict[str, str]] = []
    diagnostics: list[str] = []

    def violation(message: str, path: Path, rule: str, bullet: str) -> None:
        violations.append(message)
        details.append({"path": str(path), "rule": rule, "bullet": bullet})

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
            violation(
                f"{path}: file first 40 characters {file_preview!r} is "
                f"{file_size} UTF-8 bytes (limit {FILE_CAP})",
                path, "file-size", raw.decode("utf-8", errors="replace"),
            )
            # Size is deliberately checked before decoding. An over-cap binary
            # file is still a rule violation rather than an evaluation error.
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
                violation(
                    f"{path}: bullet first 40 characters {preview!r} is "
                    f"{bullet_size} UTF-8 bytes (limit {BULLET_CAP})",
                    path, "bullet-size", bullet,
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
                violation(
                    f"{path}: bullet first 40 characters {preview!r} has 0 "
                    "decision unit pointers (minimum 1)",
                    path, "no-pointer", bullet,
                )
                continue

            for unit_id in unit_ids:
                target = unit_file(root / "units", unit_id)
                measured = int(target.is_file())
                if measured == 0:
                    violation(
                        f"{path}: bullet first 40 characters {preview!r} "
                        f"pointer {unit_id} has {measured} target files at {target}",
                        path, "missing-target", bullet,
                    )

        for block in _unbulleted_blocks(text):
            preview = _preview(block)
            block_size = len(block.encode("utf-8"))
            if block_size > BULLET_CAP:
                violation(
                    f"{path}: block first 40 characters {preview!r} is "
                    f"{block_size} UTF-8 bytes (limit {BULLET_CAP})",
                    path, "block-size", block,
                )
            unit_ids = sorted(set(UNIT_ID_RE.findall(block)))
            if not unit_ids:
                violation(
                    f"{path}: block first 40 characters {preview!r} has 0 "
                    "decision unit pointers (minimum 1)",
                    path, "no-pointer", block,
                )
                continue
            for unit_id in unit_ids:
                target = unit_file(root / "units", unit_id)
                if not target.is_file():
                    violation(
                        f"{path}: block first 40 characters {preview!r} "
                        f"pointer {unit_id} has 0 target files at {target}",
                        path, "missing-target", block,
                    )

    return Result(tuple(violations), tuple(errors), tuple(details), tuple(diagnostics))


def _fenced_filler(size: int) -> str:
    """`size` bytes of literal, as a fence.

    Cap fixtures need bulk that carries no rule. Before blocks were inspected
    (d-ah-20261001-231540) a run of `x` was exactly that; now it is a block with
    no decision pointer, and the checker is right to say so. A fence is the
    shape the layer already uses for a literal -- the repository shape tree.
    """
    wrapper = "```text\n\n```\n"
    filler_size = size - len(wrapper.encode("utf-8"))
    if filler_size < 0:
        raise AssertionError(f"cannot make {size} bytes of fenced filler")
    text = "```text\n" + ("x" * filler_size) + "\n```\n"
    assert len(text.encode("utf-8")) == size
    return text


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
        too_large_file.write_text(_fenced_filler(FILE_CAP + 1), encoding="utf-8")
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
            _fenced_filler(prefix_size) + final_bullet,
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
    parser.add_argument(
        "--json", action="store_true", help="print full violation records as JSON"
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
    if args.json:
        print(json.dumps({"violations": result.details}, ensure_ascii=False))
    for message in result.diagnostics:
        print(message, file=sys.stderr)
    for message in result.violations:
        print(message, file=sys.stderr)
    for message in result.errors:
        print(message, file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
