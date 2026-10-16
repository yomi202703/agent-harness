"""Structural invariants of the skill tree, checked by walking the tree.

This is a structural invariant, not a correctness check: whether a skill WORKS is
checked by its own tests and by `skillctl validate`. What is checked here is that
the tree still has the shape the harness assumes, so drift is a gate failure
rather than a hand-maintained "which skills are live" contract.

Why this exists as a separate direction rather than inside `skillctl validate`:
that validator iterates `registry.toml` and asks whether each entry resolves on
disk. It is registry-driven, so a directory that exists on disk and is in no
registry entry is invisible to it by construction. A guard that enumerates the
registry can only ever check the skills someone remembered to register. These
checks enumerate the filesystem and compare back, which is the direction that
catches an unregistered skill.

Exit codes are three-valued on purpose: 0 pass, 1 fail, 2 unevaluated. A check
that could not run (unreadable registry, no git) must never report as a pass.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_UNEVALUATED = 2

# Suffixes and name fragments that mean "a copy someone parked here". A parked
# variant is not dead weight, it is an abandoned fork of a live file: the next
# cold-context editor cannot tell which one the harness loads.
PARKED_SUFFIXES = (".bak", ".orig", ".rej", ".tmp", ".swp", ".old", ".canonical")
PARKED_FRAGMENTS = (".md.old", ".md.bak", ".flat_survivor", ".DELETE")


class Unevaluated(RuntimeError):
    """A check could not run. Never collapses into pass or fail."""


def tracked_files(repo: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "ls-files", "-z"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise Unevaluated(f"cannot list tracked files: {exc}") from exc
    paths = [repo / p for p in out.split("\0") if p]
    if not paths:
        raise Unevaluated("git ls-files listed no tracked files")
    return paths


def registered_sources(repo: Path) -> dict[str, Path]:
    registry_path = repo / "registry.toml"
    try:
        registry = tomllib.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise Unevaluated(f"cannot read {registry_path}: {exc}") from exc
    skills = registry.get("skills")
    if not skills:
        raise Unevaluated(f"no [skills] table in {registry_path}")
    return {
        name: (repo / config["source"]).resolve()
        for name, config in skills.items()
        if "source" in config
    }


def scan_roots(sources: dict[str, Path]) -> set[Path]:
    """Directories that hold skills, derived from the registry rather than hardcoded.

    Hardcoding "skills/" would miss `packages/*/skills/`, and would go stale the
    next time a skill is housed somewhere new.
    """
    return {source.parent for source in sources.values()}


def check_no_orphan_skill(repo: Path, sources: dict[str, Path]) -> list[str]:
    """Every skill directory carrying tracked content must be registered.

    An unregistered directory with real content is either a skill nothing can
    dispatch, or a parked competing copy of one that is registered. Both are
    abandonment: the tree says the work exists, the registry says it does not.
    """
    registered = set(sources.values())
    roots = scan_roots(sources)
    tracked_dirs: set[Path] = set()
    for path in tracked_files(repo):
        if not path.exists() and not path.is_symlink():
            continue
        for root in roots:
            try:
                rel = path.resolve().relative_to(root)
            except ValueError:
                continue
            if rel.parts:
                tracked_dirs.add(root / rel.parts[0])
    failures = []
    for candidate in sorted(tracked_dirs - registered):
        failures.append(
            f"unregistered skill directory: {candidate.relative_to(repo)}\n"
            f"    Register it in registry.toml or remove it "
            f"- do not park an undispatchable copy in the tree."
        )
    return failures


def check_no_parked_variant(repo: Path, sources: dict[str, Path]) -> list[str]:
    """No backup or scratch copies committed under a skill source."""
    roots = scan_roots(sources)
    failures = []
    for path in tracked_files(repo):
        resolved = path.resolve()
        if not any(_within(resolved, root) for root in roots):
            continue
        name = resolved.name
        parked = name.endswith(PARKED_SUFFIXES) or any(
            fragment in name for fragment in PARKED_FRAGMENTS
        )
        if parked:
            failures.append(
                f"parked variant committed: {resolved.relative_to(repo)}\n"
                f"    A second copy of a live file leaves the next editor "
                f"unable to tell which one the harness loads."
            )
    return failures


def check_registry_sources_exist(repo: Path, sources: dict[str, Path]) -> list[str]:
    """The forward direction, kept here only as a cheap consistency floor.

    `skillctl validate` checks this far more thoroughly (frontmatter, targets,
    ownership, nested SKILL.md). This is the one-line version so that seams.py
    can be run alone and still notice a registry entry pointing at nothing.
    """
    failures = []
    for name, source in sorted(sources.items()):
        if not (source / "SKILL.md").is_file():
            failures.append(
                f"registry entry {name!r} has no SKILL.md at "
                f"{source.relative_to(repo) if _within(source, repo) else source}"
            )
    return failures


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


CHECKS = (
    ("no_orphan_skill", check_no_orphan_skill),
    ("no_parked_variant", check_no_parked_variant),
    ("registry_sources_exist", check_registry_sources_exist),
)


def run(repo: Path) -> tuple[int, list[str]]:
    try:
        sources = registered_sources(repo)
    except Unevaluated as exc:
        return EXIT_UNEVALUATED, [f"unevaluated: {exc}"]
    lines: list[str] = []
    failed = False
    for name, check in CHECKS:
        try:
            failures = check(repo, sources)
        except Unevaluated as exc:
            return EXIT_UNEVALUATED, [f"unevaluated: {name}: {exc}"]
        if failures:
            failed = True
            for failure in failures:
                lines.append(f"{name}: {failure}")
        else:
            lines.append(f"{name}: ok")
    return (EXIT_FAIL if failed else EXIT_PASS), lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Structural invariants of the skill tree."
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (default: the repo containing this script)",
    )
    args = parser.parse_args(argv)
    code, lines = run(args.repo.resolve())
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
