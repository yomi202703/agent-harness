#!/usr/bin/env python3
"""A repository's shape, for the rules one git command decides.

The always-loaded layer draws a repository's shape as a tree with an annotation
on each line. Most of those annotations are prose a reader applies. Some are
not: they name a file that is there or is not, a path that is ignored or is
not, a change that is staged or is not. A five-seat panel inventoried n=143
governance rules on 2026-10-01 and found n=21 that one command decides and no
script did (d-ah-20261001-214241, superseded by d-ah-20261001-222844
and d-ah-20261001-223631). The ones about THIS tree were scripted that
day. The ones here are about an arbitrary repository's shape, which is why they
take `--root` and live in no repository's own route by default.

The original rules below were measured across the nine repositories on this
machine before they were written, and the count is in each comment. A rule that held
nowhere is not here; a rule that held everywhere is here because a break would
then be a real break rather than the normal state of every tree.
The docs shape rule was added by owner choice on 2026-10-07, with no exemption
for existing paths (d-ah-20261007-005440). It names `docs/specs/` for JSON
specs, the one location d-ah-20261009-165958 chose for them, and for the
Markdown specs of TODO v3 (docs/specs/todo-v3.md section 2.1), which also
adds `docs/archive/TODO.v2.jsonl` and `docs/human-input.jsonl` to the named
docs files.

Specs, the settled designs, live under `docs/specs/` in every repository,
not under `_dev/plan/`, which is no longer drawn or required
(docs/specs/work-placement.md item 5). `_dev/plan/` is retired: a tree whose
working tree still has it is reported, and
`setup_repo.py --root PATH --hosting local|github|bitbucket` moves what it
holds to the same names under `_dev/archive/plan/`, so a citation of
`_dev/plan/X` is read at `_dev/archive/plan/X` (docs/specs/plan-retire.md).

Every entry the shape tree draws is required on disk, empty if there is
nothing to put in it, gitignored entries included (d-ah-20261014-121625). That
replaced "measured to hold everywhere" for presence: measured trees described
what repositories happened to be, not the minimum they should be, and left
`docs/` and `_dev/` optional. The source directory keeps its existing name, so
it is the one drawn entry not checked by name. `_dev/explore/` holds disposable
exploration and never lands (d-ah-20261014-120258, superseded by d-ah-20261014-133351), so git must ignore it and
nothing may be tracked under it; it may be absent when ignored. Farm data
requires `contracts/` (d-ah-20261015-132529). The shape keeps one file per
record (docs/specs/local-main-pr-only.md item 2, docs/specs/new-repo-shape.md
item 2): it draws `docs/rows/` and `docs/lanes/opened/`, and a tree that still
holds the shared file `docs/TODO.jsonl` or `contracts/lanes.jsonl` satisfies
that entry; its record directories are named docs paths. Credential files
go in `.secrets/`, a drawn directory like the others, which a linked worktree
may lack when git ignores it there (docs/specs/new-repo-shape.md item 1).
Every repository's .gitignore starts with
the block in harness/global/gitignore.common (d-ah-20261014-140538).
Every repository also holds AGENTS.md, TEAM.md and CONTRIBUTING.md; TEAM.md
holds exactly one table headed `| name | role |`, and the AGENTS.md and
CLAUDE.md pair is checked here by check_repo_doc_pair.py's rule, in any
repository (docs/specs/team-repo.md).

The client data rule is the one rule that is not applied unless asked for, with
`--client`. It was left out entirely at first, because measured across all nine
trees "required" described none of them; the owner then ruled that it binds
client engagements only and that the directory is ignored as a whole
(d-ah-20261001-234831, superseded by d-ah-20261002-001017; its `_data/`-first
naming superseded by d-ah-20261003-090732). Nothing inside a tree says whether it
is a client engagement, so the flag says it and the caller owns that.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON_IGNORE = ROOT / "harness/global/gitignore.common"

ENV = ".env"
ENV_EXAMPLE = ".env.example"
SECRETS = ".secrets/"
GITIGNORE = ".gitignore"
ORIENTATION = ("README.md", "AGENTS.md")
# The ledger and the queue are what the drafts directory used to carry.
GOVERNANCE = ("docs/TODO.jsonl", "docs/rows", "docs/decisions")
DEV = "_dev"
FROZEN = "_dev/archive/"
# Retired; setup_repo.py moves its entries under ARCHIVED_PLAN (docs/specs/plan-retire.md).
PLAN = "_dev/plan"
ARCHIVED_PLAN = "_dev/archive/plan"
# `data/` first: the drawn shape names it, and the owner withdrew the 2026-07-10
# `_data/` ruling (d-ah-20261003-090732; d-ah-20261201-140445 supersedes it only
# on declaring linked names, not on this name, and is itself partly superseded
# by d-ah-20261203-224947). `_data/` is still accepted while
# TDF and lab_akatsuki_pipeline move off it on their own queues.
CLIENT_DATA = ("data", "_data")
# One tracked file is allowed at the top of it, and only this name. An ignored
# directory does not survive a clone, so a marker that says what belongs there
# is how a recipient learns the directory exists at all; lab_akatsuki tracks
# exactly this file and nothing else.
DATA_MARKER = "README.md"
TEAM = "TEAM.md"
# The one table TEAM.md holds starts with this header row (docs/specs/team-repo.md).
TEAM_HEADER = "| name | role |"
TEAM_DELIMITER = re.compile(r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|")
# Every entry the shape tree in harness/global/CLAUDE.md draws, in its order,
# except README.md, which the orientation rule below answers, and the source
# directory, which keeps its existing name (d-ah-20261014-121625). A trailing
# slash is a directory; anything else is a file. CLAUDE.md is drawn beside
# AGENTS.md as its symlink and checked as the pair, not as an entry.
REQUIRED = (
    "AGENTS.md", TEAM, "CONTRIBUTING.md", GITIGNORE, ENV_EXAMPLE, ENV, SECRETS,
    "data/", "data/raw/", "data/received/",
    "contracts/",
    "docs/", "docs/rows/", "docs/lanes/opened/",
    "docs/decisions/", "docs/decisions/README.md",
    "docs/decisions/units/", "docs/decisions/relations/",
    "docs/failures/", "docs/specs/", "docs/sources.md",
    "_dev/", "_dev/archive/", "_dev/explore/",
    "tests/", "tests/EVIDENCE.jsonl",
)
# A tree that still keeps the shared file of an older form satisfies the drawn
# record directory with it (docs/specs/new-repo-shape.md item 2).
RECORD_STORES = {"docs/rows/": "docs/TODO.jsonl", "docs/lanes/opened/": "contracts/lanes.jsonl"}
RECORD_DIRS = frozenset((
    "docs/rows", "docs/human-input/items", "docs/human-input/answers",
    "docs/human-input/withdrawals", "docs/lanes/opened", "docs/lanes/closed",
    "docs/failures/records", "docs/failures/status",
    "docs/failures/events", "docs/failures/discarded",
))
EXPLORE = "_dev/explore"
DOCS_FILES = frozenset((
    "docs/TODO.jsonl", "docs/TODO.done.jsonl", "docs/TODO.policy.json",
    "docs/archive/TODO.v2.jsonl", "docs/human-input.jsonl",
    "docs/sources.md", "docs/decisions/README.md",
))
DOCS_FILE_PARENTS = frozenset((
    "docs/decisions/units", "docs/decisions/relations", "docs/failures",
))
# Keep the existing JSON spec form and v3 Markdown specs (todo-v3 section
# 2.1). A Markdown file there counts as a spec only when its staged blob holds
# the five headings of section 2.3, so notes or a README are still refused;
# whether the headings are filled in well is todo_v3.py's question.
DOCS_SPECS = "docs/specs"
DOCS_SPEC_SUFFIX = ".json"
DOCS_DIRECTORIES = DOCS_FILE_PARENTS | {"docs", "docs/decisions", DOCS_SPECS}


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


def ignores_contents(root: Path, directory: str) -> bool:
    """Whether a path placed inside `directory` would be ignored.

    Asking about the directory by its own name answers a different question.
    `check-ignore` will not call a path ignored while the index holds anything
    there, so a directory that is wholly ignored except for one deliberately
    tracked marker file reads as not ignored at all -- and that is precisely
    the arrangement that lets an ignored directory survive a clone. Isolated
    2026-10-01: with `_data/` in .gitignore and nothing tracked, `check-ignore
    _data` matches; add one tracked `_data/README.md` and the same command
    reports no match, while a probe inside still matches.

    A probe path is a name git has never seen, so the index cannot speak for
    it, and a directory-only pattern matches it through its parent.
    """
    return is_ignored(root, f"{directory}/.repo-shape-probe")


def tracked_under(root: Path, directory: str) -> list[str]:
    result = git(root, "ls-files", "--", directory)
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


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


def linked_worktree(root: Path) -> bool:
    """Whether root is a linked worktree rather than the main checkout."""
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    own = git(root, "rev-parse", "--path-format=absolute", "--git-dir")
    return (common.returncode == 0 and own.returncode == 0
            and common.stdout.strip() != own.stdout.strip())


def missing_entries(root: Path) -> list[str]:
    """Drawn entries absent or the wrong kind, except ignored exploration."""
    out: list[str] = []
    for entry in REQUIRED:
        path = root / entry.rstrip("/")
        present = path.is_dir() if entry.endswith("/") else path.is_file()
        if (entry == f"{EXPLORE}/" and not path.exists()
                and not path.is_symlink() and ignores_contents(root, EXPLORE)):
            continue
        # A linked worktree (a lane, a PR check) never holds the local-only
        # entries git ignores, such as .env and data/; the main checkout does.
        if (linked_worktree(root) and not path.exists() and not path.is_symlink()
                and (ignores_contents(root, entry.rstrip("/")) if entry.endswith("/")
                     else is_ignored(root, entry))):
            continue
        if not present and entry in RECORD_STORES and (root / RECORD_STORES[entry]).is_file():
            continue
        if not present:
            out.append(entry)
    return out


def explore_violations(root: Path) -> list[str]:
    """Exploration is disposable: git ignores it and nothing of it lands."""
    out: list[str] = []
    result = git(root, "ls-files", "-z", "--", f"{EXPLORE}/")
    if result.returncode != 0:
        raise RuntimeError(
            f"git ls-files {EXPLORE}/: {result.stderr.strip() or 'failed'}")
    for path in sorted(p for p in result.stdout.split("\0") if p):
        out.append(
            f"{root}: {path!r} is tracked under {EXPLORE}/. Exploration "
            "never lands")
    if (root / EXPLORE).is_dir() and not ignores_contents(root, EXPLORE):
        out.append(
            f"{root}: {EXPLORE}/ is not ignored by git, so exploration is one "
            "`git add` away from landing")
    return out


def client_data_violations(root: Path) -> list[str]:
    """A client engagement keeps its received material in one ignored place.

    Measured 2026-10-01 across the three client trees. TDF holds `_data/` with
    nothing tracked under it; lab_akatsuki_pipeline holds `_data/` with one
    tracked `README.md` and ignores the rest; MSprimary holds `data/` with 16
    tracked files beneath it, which is the divergence.
    """
    present = [name for name in CLIENT_DATA if (root / name).is_dir()]
    if not present:
        return [f"{root}: a client engagement and no {CLIENT_DATA[0]}/. "
                "Material received from a client needs one place that git "
                "never takes, and every reader needs to know which place"]
    out: list[str] = []
    for name in present:
        if not ignores_contents(root, name):
            out.append(
                f"{root}: {name}/ is not gitignored, so what a client sent is "
                "one `git add` away from the remote")
        stray = [p for p in tracked_under(root, name)
                 if p != f"{name}/{DATA_MARKER}"]
        if stray:
            shown = ", ".join(stray[:3]) + (f" and {len(stray) - 3} more"
                                            if len(stray) > 3 else "")
            out.append(
                f"{root}: {len(stray)} tracked file(s) under {name}/ "
                f"({shown}). Only {name}/{DATA_MARKER} may be tracked, as the "
                "marker that makes the directory survive a clone")
    return out


def team_violations(root: Path) -> list[str]:
    """TEAM.md holds exactly one table whose header row is TEAM_HEADER.

    A table is a run of consecutive lines starting with `|`. Headings and prose
    around it are free, and its data rows are not read.
    """
    path = root / TEAM
    if not path.is_file():
        return []
    tables: list[list[str]] = []
    previous = False
    for line in path.read_text(encoding="utf-8").splitlines():
        row = line.strip().startswith("|")
        if row:
            if not previous:
                tables.append([])
            tables[-1].append(line.strip())
        previous = row
    if len(tables) != 1:
        return [f"{root}: {TEAM} holds {len(tables)} tables; it holds exactly "
                f"one, headed {TEAM_HEADER!r}"]
    table = tables[0]
    if table[0] != TEAM_HEADER or len(table) < 2 or not TEAM_DELIMITER.fullmatch(table[1]):
        return [f"{root}: {TEAM}'s table does not start with the header row "
                f"{TEAM_HEADER!r} and a delimiter row such as '| --- | --- |'"]
    return []


def is_markdown_spec(root: Path, path: str) -> bool:
    """Whether the index blob at ``path`` carries every section 2.3 heading."""
    import todo_v3
    try:
        blob = git(root, "show", f":{path}")
    except UnicodeDecodeError:
        return False
    if blob.returncode != 0:
        return False
    try:
        found = todo_v3.sections(blob.stdout)
    except todo_v3.V3Error:
        return False
    return all(heading in found for heading in todo_v3.HEADINGS)


def docs_shape_violations(root: Path) -> list[str]:
    """Report stray tracked files, collapsing each first unnamed directory.

    Only the index decides presence: untracked files do not count, and a
    tracked file removed from disk still counts until its deletion is staged.
    NUL delimiters preserve git paths containing newlines or quoting characters.
    """
    result = git(root, "ls-files", "-z", "--", "docs/")
    if result.returncode != 0:
        raise RuntimeError(f"git ls-files docs/: {result.stderr.strip() or 'failed'}")
    stray: set[str] = set()
    for path in result.stdout.split("\0"):
        if not path:
            continue
        parent = path.rsplit("/", 1)[0]
        if path in DOCS_FILES or parent in DOCS_FILE_PARENTS or (
                parent in RECORD_DIRS and path.endswith(".json")):
            continue
        if parent == DOCS_SPECS and path.endswith(DOCS_SPEC_SUFFIX):
            continue
        if parent == DOCS_SPECS and path.endswith(".md") and is_markdown_spec(root, path):
            continue
        parts = path.split("/")
        reported = path
        for end in range(2, len(parts)):
            directory = "/".join(parts[:end])
            if directory not in DOCS_DIRECTORIES:
                reported = directory + "/"
                break
        stray.add(reported)
    return [f"{root}: {path!r} is not named by the docs/ governance shape"
            for path in sorted(stray)]


def check_root(root: Path, client: bool = False) -> Result:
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
        # Measured 9 of 9 on 2026-10-01. Every other rule here reads it, which
        # is why it keeps its own message rather than joining the list below.
        if not (root / GITIGNORE).is_file():
            violations.append(
                f"{root}: no {GITIGNORE}. Every rule below about what a tree "
                "keeps out of git is unanswerable without one")
        elif not (root / GITIGNORE).read_bytes().startswith(COMMON_IGNORE.read_bytes()):
            violations.append(
                f"{root}: .gitignore does not begin with the common block "
                "from harness/global/gitignore.common")

        # Every drawn entry, on disk, whether git tracks it or ignores it
        # (d-ah-20261014-121625). One line per tree, naming what it lacks.
        missing = [e for e in missing_entries(root) if e != GITIGNORE]
        if missing:
            violations.append(
                f"{root}: missing {len(missing)} drawn shape entr"
                f"{'y' if len(missing) == 1 else 'ies'}: {', '.join(missing)}")

        # Measured 9 of 9 once the rule was written as its purpose. It asked
        # for README.md alone at first and fired on the owner's self-analysis
        # vault, whose AGENTS.md opens "Two things live here and they answer
        # different questions" -- orientation under the other name. A rule
        # that names a filename where it means a job finds the trees that did
        # the job differently (d-ah-20261001-234802 retrigger, superseded by d-ah-20261002-001045).
        if not any((root / name).is_file() for name in ORIENTATION):
            violations.append(
                f"{root}: none of {' or '.join(ORIENTATION)}. A tree with no "
                "orientation file makes its first reader guess what it is")

        violations.extend(team_violations(root))

        # The AGENTS.md and CLAUDE.md pair in every repository, by the same
        # rule check_repo_doc_pair.py applies to this one (docs/specs/team-repo.md).
        import check_repo_doc_pair
        violations.extend(check_repo_doc_pair.check_root(root).violations)

        env = root / ENV
        if env.exists():
            # Measured 3 of 3: every tree that holds secrets ignores them.
            if not is_ignored(root, ENV):
                violations.append(
                    f"{root}: {ENV} is present and NOT gitignored. This is the "
                    "one shape in this check that leaks on the next commit")

        # Measured 9 of 9 clean. The rule holds whether or not .env exists now,
        # because what matters is whether it was ever committed.
        if in_history(root, ENV):
            violations.append(
                f"{root}: {ENV} appears in the available history. Ignoring it "
                "now does not remove what is already committed; treat every "
                "secret it held as disclosed")

        # What the rule is for is that the writing which needs history has
        # history. `ivy` ignores `_dev/` at .gitignore:6 and says why in the
        # five comment lines above it: the governance moved out of `_dev/` into
        # `docs/decisions/` and `docs/TODO.jsonl`, both tracked, on an owner
        # ruling that day (d-ah-20261001-121754), leaving drafts run on disk.
        # So the exception is not "ivy" but the condition ivy satisfies, and a
        # tree that ignores its drafts while keeping no ledger still fails.
        if (root / DEV).is_dir() and ignores_contents(root, DEV):
            if not any(tracked_under(root, path) for path in GOVERNANCE):
                violations.append(
                    f"{root}: {DEV}/ is ignored wholesale and no ledger is "
                    f"tracked either ({' or '.join(GOVERNANCE)}), so nothing "
                    "this repository decided is in any history")

        violations.extend(explore_violations(root))

        if (root / PLAN).is_dir():
            violations.append(
                f"{root}: {PLAN}/ is retired and still present; "
                f"`setup_repo.py --root {root} --hosting local|github|bitbucket` moves it to {ARCHIVED_PLAN}/")

        # Client engagements only, and only when asked: a repository that
        # takes no material from a client needs no place to keep it, and
        # nothing in a tree says which kind it is (d-ah-20261001-234831, superseded by
        # d-ah-20261002-001017 and, for the name, d-ah-20261003-090732).
        if client:
            violations.extend(client_data_violations(root))

        # Every present tracked item is checked; legacy prose ledgers and
        # unnamed directories have no grandfather exemption (d-ah-20261007-005440).
        violations.extend(docs_shape_violations(root))

        # A staged-state rule rather than a tree-state one: it has nothing to
        # say until something is staged, which is also when it can say it.
        for rewritten in staged_rewrites(root, FROZEN):
            violations.append(
                f"{root}: staged change rewrites {rewritten}. {FROZEN} holds "
                "frozen drafts; add one, never change one")
    except (RuntimeError, OSError) as exc:
        return Result(errors=(str(exc),))

    return Result(tuple(violations))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A repository's shape, for the rules one git command decides.")
    parser.add_argument("--root", default=None,
                        help=f"the tree to check (default: {ROOT})")
    parser.add_argument("--roots", nargs="+", default=None,
                        help="several trees, each checked and reported by path")
    parser.add_argument("--client", action="store_true",
                        help="also apply the client-engagement data rule")
    args = parser.parse_args(argv)
    if args.root and args.roots:
        print("repo-shape: pass --root or --roots, not both", file=sys.stderr)
        return 2

    roots = ([Path(r).expanduser() for r in args.roots] if args.roots
             else [Path(args.root).expanduser() if args.root else ROOT])
    violations: list[str] = []
    errors: list[str] = []
    for root in roots:
        result = check_root(root, client=args.client)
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
