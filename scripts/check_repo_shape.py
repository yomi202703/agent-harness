#!/usr/bin/env python3
"""A repository's shape, for the rules one git command decides.

The always-loaded layer draws a repository's shape as a tree with an annotation
on each line. Most of those annotations are prose a reader applies. Some are
not: they name a file that is there or is not, a path that is ignored or is
not, a change that is staged or is not. A five-seat panel inventoried n=143
governance rules on 2026-10-01 and found n=21 that one command decides and no
script did (d-ah-20261001-214241). The ones about THIS tree were scripted that
day. The ones here are about an arbitrary repository's shape, which is why they
take `--root` and live in no repository's own route by default.

Each rule below was measured across the nine repositories on this machine
before it was written, and the count is in its comment. A rule that held
nowhere is not here; a rule that held everywhere is here because a break would
then be a real break rather than the normal state of every tree.

What is deliberately NOT a rule, and why:

  - `data/ required; gitignored`. Measured 2026-10-01: eight of nine trees have
    no `data/` at all, and the one that does -- MSprimary -- carries `!/data/`
    in its .gitignore and tracks 16 files under it while ignoring five named
    subdirectories that hold the heavy and the sensitive ones. So the single
    implementation of this rule is selective by design, and the simple form
    ("the directory is ignored") would report the only tree that implements the
    rule as the only tree that breaks it. The rule as drawn is also
    self-defeating under git: a wholly ignored directory does not survive a
    clone, so "required" and "gitignored" cannot both hold on a fresh checkout
    without a negation pattern the shape does not mention.
  - `docs/TODO.jsonl`, `docs/decisions/units/`. The governance table says when
    each role is read and written, not that every tree holds one. Three of the
    nine have no `docs/` and two of those three -- a document shelf and the
    owner's self-analysis -- are not trees a queue would help.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ENV = ".env"
ENV_EXAMPLE = ".env.example"
GITIGNORE = ".gitignore"
README = "README.md"
DEV = "_dev"
FROZEN = "_dev/archive/"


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


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(("git", "-C", str(root)) + args,
                          capture_output=True, text=True, check=False)


def is_ignored(root: Path, relative: str) -> bool:
    """Whether git would ignore `relative`, by git's own answer and no other.

    `check-ignore` exits 0 when the path is ignored and 1 when it is not, and
    128 when it cannot answer at all -- which is not "not ignored", so it is
    raised rather than returned as a False that would read as a pass.
    """
    result = git(root, "check-ignore", "-q", "--", relative)
    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"git check-ignore {relative}: {result.stderr.strip() or 'failed'}")
    return result.returncode == 0


def in_history(root: Path, relative: str) -> bool:
    """Whether `relative` appears anywhere in the history this clone has.

    `--all` covers every ref, not just the current branch. A shallow clone can
    only answer for what it holds, which is why the rule and its message both
    say "available history" rather than claiming the file was never committed.
    """
    result = git(root, "log", "--all", "--format=%H", "-1", "--", relative)
    if result.returncode != 0:
        # A repository with no commits yet has no history to search, and git
        # says so with a non-zero exit rather than an empty answer.
        return False
    return bool(result.stdout.strip())


def staged_rewrites(root: Path, prefix: str) -> list[str]:
    """Staged paths under `prefix` that are modified, deleted or renamed.

    An added file is not a rewrite: the directory holds frozen drafts, and
    freezing a new one is how it grows. What it must not do is change or lose
    one that is already frozen.
    """
    result = git(root, "diff", "--cached", "--name-status", "-z")
    if result.returncode != 0:
        return []
    fields = result.stdout.split("\0")
    out: list[str] = []
    index = 0
    while index < len(fields):
        status = fields[index]
        if not status:
            break
        # A rename or copy carries two paths; every other status carries one.
        if status[0] in ("R", "C"):
            source, destination = fields[index + 1], fields[index + 2]
            index += 3
            if source.startswith(prefix):
                out.append(f"{source} -> {destination}")
            continue
        path = fields[index + 1]
        index += 2
        if status[0] in ("M", "D") and path.startswith(prefix):
            out.append(f"{path} ({'deleted' if status[0] == 'D' else 'modified'})")
    return out


def check_root(root: Path) -> Result:
    if not root.is_dir():
        return Result(errors=(f"{root}: not a directory",))
    toplevel = git(root, "rev-parse", "--show-toplevel")
    if toplevel.returncode != 0:
        return Result(errors=(f"{root}: not a git repository",))
    # Every rule here is about a path at the root of a repository, and git
    # answers from inside a subdirectory just as readily.  Checking a
    # subdirectory would report a missing README and a missing .gitignore for
    # every subdirectory of every tree, which is noise wearing a violation's
    # name, so the mismatch is an error rather than a finding.
    actual = Path(toplevel.stdout.strip()).resolve()
    if actual != root.resolve():
        return Result(errors=(
            f"{root}: inside a repository but not its root, which is "
            f"{actual}; these rules are about a tree's top level",))

    violations: list[str] = []
    try:
        # Measured 9 of 9 on 2026-10-01. Every other rule here reads it.
        if not (root / GITIGNORE).is_file():
            violations.append(
                f"{root}: no {GITIGNORE}. Every rule below about what a tree "
                "keeps out of git is unanswerable without one")

        # Measured 8 of 9. The one tree without a README is the owner's
        # self-analysis vault, which has no remote and still needs orientation.
        if not (root / README).is_file():
            violations.append(
                f"{root}: no {README}. A tree with no orientation file makes "
                "its first reader guess what it is")

        env = root / ENV
        if env.exists():
            # Measured 3 of 3: every tree that holds secrets ignores them.
            if not is_ignored(root, ENV):
                violations.append(
                    f"{root}: {ENV} is present and NOT gitignored. This is the "
                    "one shape in this check that leaks on the next commit")
            # Measured 3 of 3, and absent in the other six.
            if not (root / ENV_EXAMPLE).is_file():
                violations.append(
                    f"{root}: {ENV} is here and {ENV_EXAMPLE} is not, so the "
                    "names a new checkout must fill are written down nowhere")

        # Measured 9 of 9 clean. The rule holds whether or not .env exists now,
        # because what matters is whether it was ever committed.
        if in_history(root, ENV):
            violations.append(
                f"{root}: {ENV} appears in the available history. Ignoring it "
                "now does not remove what is already committed; treat every "
                "secret it held as disclosed")

        # Measured 8 of 9. `ivy` ignores `_dev/` at .gitignore:6 and tracks
        # none of the architecture note, the plans or the archive beneath it.
        if (root / DEV).is_dir() and is_ignored(root, DEV):
            violations.append(
                f"{root}: {DEV}/ is ignored wholesale, so the drafts and the "
                "frozen archive under it are in no history at all. Ignore the "
                "paths inside it that must not be kept, not the directory")

        # A staged-state rule rather than a tree-state one: it has nothing to
        # say until something is staged, which is also when it can say it.
        for rewritten in staged_rewrites(root, FROZEN):
            violations.append(
                f"{root}: staged change rewrites {rewritten}. {FROZEN} holds "
                "frozen drafts; add one, never change one")
    except RuntimeError as exc:
        return Result(errors=(str(exc),))

    return Result(tuple(violations))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A repository's shape, for the rules one git command decides.")
    parser.add_argument("--root", default=None,
                        help=f"the tree to check (default: {ROOT})")
    parser.add_argument("--roots", nargs="+", default=None,
                        help="several trees, each checked and reported by path")
    args = parser.parse_args(argv)
    if args.root and args.roots:
        print("repo-shape: pass --root or --roots, not both", file=sys.stderr)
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
        print(f"repo-shape: {error}", file=sys.stderr)
    for violation in violations:
        print(violation, file=sys.stderr)
    if errors:
        return 2
    if violations:
        return 1
    print(f"REPO-SHAPE-OK {len(roots)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
