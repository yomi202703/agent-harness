#!/usr/bin/env python3
from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser

ROOT = Path(__file__).resolve().parents[1]
COMMON_IGNORE = ROOT / "harness/global/gitignore.common"

ENV = ".env"
ENV_EXAMPLE = ".env.example"
SECRETS = ".secrets/"
GITIGNORE = ".gitignore"
ORIENTATION = ("README.md", "AGENTS.md")
GOVERNANCE = ("docs/TODO.jsonl", "docs/rows", "docs/decisions")
DEV = "_dev"
FROZEN = "_dev/archive/"
PLAN = "_dev/plan"
ARCHIVED_PLAN = "_dev/archive/plan"
DATA = "data"
DATA_README = "data/README.md"
DATA_README_LINE = ("Originals exchanged with people, received or sent, kept by the "
                    "day of the exchange in received/YYYYMMDD/.")
DATA_DRAWN = frozenset(("README.md", "received", "processed"))
DATA_DATED = ("received", "processed")
DATA_ENTRIES = ("data/", DATA_README, "data/received/", "data/processed/", "outputs/")
DATE_NAME = re.compile(r"[0-9]{8}")
TEAM = "TEAM.md"
TEAM_HEADER = "| name | role |"
TEAM_DELIMITER = re.compile(r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|")
REQUIRED = (
    "AGENTS.md", TEAM, "CONTRIBUTING.md", GITIGNORE, ENV_EXAMPLE, ENV, SECRETS,
    *DATA_ENTRIES,
    "contracts/",
    "docs/", "docs/rows/", "docs/lanes/opened/",
    "docs/decisions/", "docs/decisions/README.md",
    "docs/decisions/units/", "docs/decisions/relations/",
    "docs/failures/", "docs/specs/", "docs/sources.md",
    "_dev/", "_dev/archive/", "_dev/explore/",
    "tests/", "tests/EVIDENCE.jsonl",
)
NOT_TRACKED = frozenset((ENV, SECRETS, *DATA_ENTRIES, "_dev/", "_dev/archive/", "_dev/explore/"))
RECORD_STORES = {"docs/rows/": "docs/TODO.jsonl", "docs/lanes/opened/": "contracts/lanes.jsonl"}
RECORD_DIRS = frozenset((
    "docs/rows", "docs/human-input/items", "docs/human-input/answers",
    "docs/human-input/withdrawals", "docs/lanes/opened", "docs/lanes/closed",
    "docs/failures/records", "docs/failures/status",
    "docs/failures/events", "docs/failures/discarded",
))
EXPLORE = "_dev/explore"
PROBE = ".repo-shape-probe"
DOCS_FILES = frozenset((
    "docs/TODO.jsonl", "docs/TODO.done.jsonl", "docs/TODO.policy.json",
    "docs/archive/TODO.v2.jsonl", "docs/human-input.jsonl",
    "docs/sources.md", "docs/decisions/README.md",
))
DOCS_FILE_PARENTS = frozenset((
    "docs/decisions/units", "docs/decisions/relations", "docs/failures",
))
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
    result = git(root, "check-ignore", "-q", "--", relative)
    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"git check-ignore {relative}: {result.stderr.strip() or 'failed'}")
    return result.returncode == 0


def ignores_contents(root: Path, directory: str) -> bool:
    return is_ignored(root, f"{directory}/{PROBE}")


def drawn_tracked(entries: tuple[str, ...]) -> tuple[str, ...]:
    out: list[str] = []
    for entry in entries:
        if entry not in NOT_TRACKED:
            out.append(entry)
        if entry == "AGENTS.md":
            out.append("CLAUDE.md")
    return tuple(out)


def ignore_rule(root: Path, relative: str, *options: str) -> str:
    result = subprocess.run(
        ("git", "-C", str(root), "check-ignore", "-v", "-z", *options, "--stdin"),
        input=f"{relative}\0", capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"git check-ignore -v {relative}: {result.stderr.strip() or 'failed'}")
    return ":".join(result.stdout.split("\0")[:3])


def tracked_under(root: Path, directory: str) -> list[str]:
    result = git(root, "ls-files", "--", directory)
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def in_history(root: Path, relative: str) -> bool:
    result = git(root, "log", "--all", "--format=%H", "-1", "--", relative)
    if result.returncode != 0:
        return False
    return bool(result.stdout.strip())


def staged_rewrites(root: Path, prefix: str) -> list[str]:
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
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    own = git(root, "rev-parse", "--path-format=absolute", "--git-dir")
    return (common.returncode == 0 and own.returncode == 0
            and common.stdout.strip() != own.stdout.strip())


def missing_entries(root: Path, entries: tuple[str, ...] = REQUIRED) -> list[str]:
    out: list[str] = []
    for entry in entries:
        path = root / entry.rstrip("/")
        present = path.is_dir() if entry.endswith("/") else path.is_file()
        if (entry == f"{EXPLORE}/" and not path.exists()
                and not path.is_symlink() and ignores_contents(root, EXPLORE)):
            continue
        if (linked_worktree(root) and not path.exists() and not path.is_symlink()
                and (ignores_contents(root, entry.rstrip("/")) if entry.endswith("/")
                     else is_ignored(root, entry))):
            continue
        if not present and entry in RECORD_STORES and (root / RECORD_STORES[entry]).is_file():
            continue
        if not present:
            out.append(entry)
    return out


def missing_message(root: Path, missing: list[str]) -> list[str]:
    if not missing:
        return []
    return [f"{root}: missing {len(missing)} drawn shape entr"
            f"{'y' if len(missing) == 1 else 'ies'}: {', '.join(missing)}"]


def explore_violations(root: Path) -> list[str]:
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


def is_os_file(name: str) -> bool:
    return name == ".DS_Store" or name.startswith("._")


def data_violations(root: Path) -> list[str]:
    out: list[str] = []
    result = git(root, "ls-files", "-z", "--", f"{DATA}/")
    if result.returncode != 0:
        raise RuntimeError(f"git ls-files {DATA}/: {result.stderr.strip() or 'failed'}")
    stray = sorted(p for p in result.stdout.split("\0") if p and p != DATA_README)
    if stray:
        shown = ", ".join(repr(p) for p in stray[:3]) + (
            f" and {len(stray) - 3} more" if len(stray) > 3 else "")
        out.append(
            f"{root}: {len(stray)} tracked file(s) under {DATA}/ ({shown}). "
            f"Only {DATA_README} may be tracked, as the marker that makes the "
            "directory survive a clone")
    if linked_worktree(root):
        return out
    data = root / DATA
    if data.is_dir():
        for entry in sorted(os.listdir(data)):
            if entry not in DATA_DRAWN and not is_os_file(entry):
                out.append(
                    f"{root}: {DATA}/{entry!s} is not drawn in {DATA}/, which "
                    "holds README.md, received/ and processed/ only")
        readme = root / DATA_README
        if readme.is_file() and readme.read_bytes() != (DATA_README_LINE + "\n").encode():
            out.append(
                f"{root}: {DATA_README} does not hold exactly its one line and "
                "a newline")
    for name in DATA_DATED:
        directory = root / DATA / name
        if not directory.is_dir():
            continue
        for entry in sorted(os.listdir(directory)):
            if not is_os_file(entry) and not DATE_NAME.fullmatch(entry):
                out.append(
                    f"{root}: {DATA}/{name}/{entry!s} is not named by eight "
                    "ASCII digits, the day of the exchange (YYYYMMDD)")
    return out


def kept_out_violations(root: Path) -> list[str]:
    out: list[str] = []
    for entry in drawn_tracked(("README.md", *REQUIRED)):
        name = entry.rstrip("/")
        if entry.endswith("/"):
            if not ignores_contents(root, name):
                continue
            rule, what = ignore_rule(root, f"{name}/{PROBE}"), "what is placed in it"
        else:
            if not is_ignored(root, name):
                continue
            rule, what = ignore_rule(root, name), "it"
        out.append(f"{root}: git keeps {entry} out of history: {rule} ignores {what}")
    return out


def team_violations(root: Path) -> list[str]:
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


def check_root(root: Path, data_only: bool = False) -> Result:
    if not root.is_dir():
        return Result(errors=(f"{root}: not a directory",))
    toplevel = git(root, "rev-parse", "--show-toplevel")
    if toplevel.returncode != 0:
        return Result(errors=(f"{root}: not a git repository",))
    actual = Path(toplevel.stdout.strip()).resolve()
    if actual != root.resolve():
        return Result(errors=(
            f"{root}: inside a repository but not its root, which is "
            f"{actual}; these rules are about a tree's top level",))

    violations: list[str] = []
    try:
        if data_only:
            violations.extend(missing_message(root, missing_entries(root, DATA_ENTRIES)))
            violations.extend(data_violations(root))
            return Result(tuple(violations))

        if not (root / GITIGNORE).is_file():
            violations.append(
                f"{root}: no {GITIGNORE}. Every rule below about what a tree "
                "keeps out of git is unanswerable without one")
        elif not (root / GITIGNORE).read_bytes().startswith(COMMON_IGNORE.read_bytes()):
            violations.append(
                f"{root}: .gitignore does not begin with the common block "
                "from harness/global/gitignore.common")

        violations.extend(missing_message(
            root, [e for e in missing_entries(root) if e != GITIGNORE]))

        if not any((root / name).is_file() for name in ORIENTATION):
            violations.append(
                f"{root}: none of {' or '.join(ORIENTATION)}. A tree with no "
                "orientation file makes its first reader guess what it is")

        violations.extend(team_violations(root))

        import check_repo_doc_pair
        violations.extend(check_repo_doc_pair.check_root(root).violations)

        env = root / ENV
        if env.exists():
            if not is_ignored(root, ENV):
                violations.append(
                    f"{root}: {ENV} is present and NOT gitignored. This is the "
                    "one shape in this check that leaks on the next commit")

        if in_history(root, ENV):
            violations.append(
                f"{root}: {ENV} appears in the available history. Ignoring it "
                "now does not remove what is already committed; treat every "
                "secret it held as disclosed")

        if (root / DEV).is_dir() and ignores_contents(root, DEV):
            if not any(tracked_under(root, path) for path in GOVERNANCE):
                violations.append(
                    f"{root}: {DEV}/ is ignored wholesale and no ledger is "
                    f"tracked either ({' or '.join(GOVERNANCE)}), so nothing "
                    "this repository decided is in any history")

        violations.extend(explore_violations(root))

        violations.extend(kept_out_violations(root))

        if (root / PLAN).is_dir():
            violations.append(
                f"{root}: {PLAN}/ is retired and still present; "
                f"`setup_repo.py --root {root} --hosting local|github|bitbucket` moves it to {ARCHIVED_PLAN}/")

        violations.extend(data_violations(root))

        violations.extend(docs_shape_violations(root))

        for rewritten in staged_rewrites(root, FROZEN):
            violations.append(
                f"{root}: staged change rewrites {rewritten}. {FROZEN} holds "
                "frozen drafts; add one, never change one")
    except (RuntimeError, OSError) as exc:
        return Result(errors=(str(exc),))

    return Result(tuple(violations))


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(
        )
    parser.add_argument("--root", default=None)
    parser.add_argument("--roots", nargs="+", default=None)
    parser.add_argument("--data", action="store_true")
    args = parser.parse_args(argv)
    if args.root and args.roots:
        print("repo-shape: pass --root or --roots, not both", file=sys.stderr)
        return 2

    roots = ([Path(r).expanduser() for r in args.roots] if args.roots
             else [Path(args.root).expanduser() if args.root else ROOT])
    violations: list[str] = []
    errors: list[str] = []
    for root in roots:
        result = check_root(root, data_only=args.data)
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
