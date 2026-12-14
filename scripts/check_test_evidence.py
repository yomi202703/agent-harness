#!/usr/bin/env python3
from __future__ import annotations

import ast
import json
import time
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser
import repo_policy

ROOT = Path(__file__).resolve().parents[1]

EVIDENCE = "EVIDENCE.jsonl"
TEST_DIRECTORIES = ("tests", "skills/*/scripts/tests", "skills/*/tests", "harness/farm/tests",
                    "harness/workers/scripts/tests", "harness/leak-check/tests")
TEST_FILE_PATTERNS = ("test_*.py", "*_test.py")
GROUNDS = ("finding", "contract")
STATUSES = ("VERIFIED", "UNVERIFIED")
RESET_SPEC = "_dev/archive/plan/evidence-driven-review-spec.md"


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    bound: tuple[str, ...] = ()
    unbound: tuple[str, ...] = ()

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


def is_test_file(name: str) -> bool:
    return any(Path(name).match(pattern) for pattern in TEST_FILE_PATTERNS)


def node_ids(source: str, relative: str) -> set[str]:
    tree = ast.parse(source, filename=relative)
    found: set[str] = set()

    def walk(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test"):
                    found.add(f"{prefix}::{node.name}")
            elif isinstance(node, ast.ClassDef):
                walk(node.body, f"{prefix}::{node.name}")

    walk(tree.body, relative)
    return found


def current_tests(root: Path, directory: str) -> tuple[set[str], list[str]]:
    found: set[str] = set()
    problems: list[str] = []
    for path in sorted((root / directory).rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        if "__pycache__" in path.parts or not is_test_file(path.name):
            continue
        try:
            found |= node_ids(path.read_text(encoding="utf-8"), relative)
        except (SyntaxError, UnicodeDecodeError) as exc:
            problems.append(f"{root}: {relative} does not parse, so its tests "
                            f"cannot be read: {exc}")
    return found, problems


def base_tests(root: Path, base: str, directory: str) -> set[str]:
    listing = git(root, "ls-tree", "-r", "-z", "--name-only", base, "--",
                  f"{directory}/")
    if listing.returncode != 0:
        raise RuntimeError(f"git ls-tree {base} {directory}/: "
                           f"{listing.stderr.strip() or 'failed'}")
    found: set[str] = set()
    for relative in listing.stdout.split("\0"):
        if not relative or not is_test_file(Path(relative).name):
            continue
        shown = git(root, "show", f"{base}:{relative}")
        if shown.returncode != 0:
            raise RuntimeError(f"git show {base}:{relative}: "
                               f"{shown.stderr.strip() or 'failed'}")
        try:
            found |= node_ids(shown.stdout, relative)
        except SyntaxError:
            continue
    return found


def resolves(root: Path, revision: str) -> bool:
    return (git(root, "rev-parse", "--verify", "--quiet",
                f"{revision}^{{commit}}").returncode == 0
            or revision == empty_tree(root))


def empty_tree(root: Path) -> str:
    return subprocess.run(
        ("git", "-C", str(root), "hash-object", "-t", "tree", "--stdin"),
        input="", capture_output=True, text=True, check=True).stdout.strip()


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def merge_base(root: Path) -> str | None:
    try:
        ref = repo_policy.selected_main_ref(repo_policy.settings(root, required=True))
    except (repo_policy.PolicyError, KeyError, OSError, ValueError):
        return None
    base = git(root, "merge-base", "HEAD", ref)
    if base.returncode or not base.stdout.strip():
        return None
    return base.stdout.strip()


def inherited_contract(root: Path, directory: str, base: str | None) -> frozenset[str]:
    if base is None:
        return frozenset()
    shown = git(root, "show", f"{base}:{directory}/{EVIDENCE}")
    if shown.returncode:
        return frozenset()
    found = set()
    for line in shown.stdout.splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and record.get("ground") == "contract":
            found.add(record.get("guard"))
    return frozenset(found)


def test_module_imports(source: str) -> list[tuple[int, str, str]]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            pairs = [(alias.name.split(".")[0], alias.name) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            pairs = [(node.module.split(".")[0], alias.name) for alias in node.names]
        else:
            continue
        found.extend((node.lineno, module, name) for module, name in pairs
                     if is_test_file(f"{module}.py"))
    return found


def test_import_problems(root: Path, directory: str, base: str | None) -> list[str]:
    out: list[str] = []
    for path in sorted((root / directory).rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        try:
            found = test_module_imports(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        if not found:
            continue
        held: set[tuple[str, str]] = set()
        shown = git(root, "show", f"{base}:{relative}") if base else None
        if shown is not None and not shown.returncode:
            try:
                held = {(module, name) for _, module, name in test_module_imports(shown.stdout)}
            except SyntaxError:
                held = set()
        for number, module, name in found:
            if (module, name) not in held:
                out.append(f"{root}: {relative}:{number}: imports {name} from the test module "
                           f"{module}: what a test uses from another file is kept in a module "
                           "that is not a test module, so import it from there")
    return out


def line_problem(record: object, directory: str, inherited: frozenset[str] = frozenset()) -> str | None:
    if not isinstance(record, dict):
        return "not a JSON object"
    guard = record.get("guard")
    if not (isinstance(guard, str) and guard.strip() and "::" in guard):
        return "guard is not a node id (<file>::<test>)"
    if not guard.startswith(f"{directory}/"):
        return f"guard {guard!r} is not under {directory}/"
    ground = record.get("ground")
    if ground == "contract" and guard not in inherited:
        return ("ground is contract: a test whose ground is a Spec or other written "
                "contract is not kept on main, so delete it or name the defect it reproduces")
    if ground not in GROUNDS:
        return f"ground is not one of {', '.join(GROUNDS)}"
    if not nonempty(record.get(ground)):
        return f"ground is {ground} and no {ground!r} key names it"
    red = record.get("red")
    if not (isinstance(red, dict) and nonempty(red.get("rev"))
            and nonempty(red.get("assertion"))):
        return "red is not an object with a rev and an assertion"
    green = record.get("green")
    if not (isinstance(green, dict) and nonempty(green.get("rev"))):
        return "green is not an object with a rev"
    if record.get("status") not in STATUSES:
        return f"status is not one of {', '.join(STATUSES)}"
    return None


def check_directory(root: Path, directory: str, reset: bool = False) -> list[str]:
    evidence = root / directory / EVIDENCE
    shown = f"{directory}/{EVIDENCE}"
    lines = evidence.read_text(encoding="utf-8").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    out: list[str] = []
    records: list[tuple[int, object]] = []
    for number, text in enumerate(lines, start=1):
        try:
            records.append((number, json.loads(text)))
        except json.JSONDecodeError as exc:
            out.append(f"{root}: {shown}:{number}: malformed line, not JSON "
                       f"({exc.msg})")
    if not records or records[0][0] != 1:
        out.append(f"{root}: {shown}:1: malformed, the first line must be "
                   '{"base": "<revision>"}')
        return out
    header = records[0][1]
    base = header.get("base") if isinstance(header, dict) else None
    if not (isinstance(header, dict) and set(header) == {"base"}
            and isinstance(base, str) and base.strip()):
        out.append(f"{root}: {shown}:1: malformed, the first line must be "
                   '{"base": "<revision>"} and nothing else')
        return out
    if not resolves(root, base):
        out.append(f"{root}: {shown}:1: base {base!r} is not a commit this "
                   "clone holds or Git's empty tree, so nothing can be "
                   "grandfathered from it")
        return out

    judged_base = merge_base(root)
    inherited = inherited_contract(root, directory, judged_base)
    out.extend(test_import_problems(root, directory, judged_base))
    named: dict[str, int] = {}
    for number, record in records[1:]:
        problem = line_problem(record, directory, inherited)
        if problem or not isinstance(record, dict):
            out.append(f"{root}: {shown}:{number}: malformed line, {problem}")
            continue
        guard = record["guard"]
        if guard in named:
            out.append(f"{root}: {shown}:{number}: {guard} is already named "
                       f"on line {named[guard]}")
            continue
        if reset and record["status"] != "VERIFIED":
            out.append(f"{root}: {shown}:{number}: {guard} is UNVERIFIED")
        named[guard] = number

    present, problems = current_tests(root, directory)
    out.extend(problems)
    grandfathered = base_tests(root, base, directory)
    for guard, number in sorted(named.items(), key=lambda item: item[1]):
        if guard not in present:
            out.append(f"{root}: {shown}:{number}: {guard} names a test that "
                       "does not exist")
    for test in sorted(present - grandfathered - set(named)):
        out.append(f"{root}: {test} was added after {base[:12]} and "
                   f"{shown} has no line naming it")
    return out


def test_directories(root: Path) -> list[str]:
    found: list[str] = []
    for pattern in TEST_DIRECTORIES:
        for path in sorted(root.glob(pattern)):
            if not path.is_dir():
                continue
            relative = path.relative_to(root).as_posix()
            listed = git(root, "ls-files", "--cached", "--others", "--exclude-standard",
                         "--", relative)
            if listed.returncode != 0 or listed.stdout.strip():
                found.append(relative)
    return found


def check_root(root: Path) -> Result:
    if not root.is_dir():
        return Result(errors=(f"{root}: not a directory",))
    toplevel = git(root, "rev-parse", "--show-toplevel")
    if toplevel.returncode != 0:
        return Result(errors=(f"{root}: not a git repository",))
    actual = Path(toplevel.stdout.strip()).resolve()
    if actual != root.resolve():
        return Result(errors=(
            f"{root}: inside a repository but not its root, which is {actual}; "
            "node ids are paths from the root",))
    violations: list[str] = []
    bound: list[str] = []
    unbound: list[str] = []
    try:
        for directory in test_directories(root):
            if not (root / directory / EVIDENCE).is_file():
                unbound.append(directory)
                continue
            bound.append(directory)
            violations.extend(check_directory(root, directory, (root / RESET_SPEC).is_file()))
    except RuntimeError as exc:
        return Result(errors=(str(exc),))
    return Result(tuple(violations), (), tuple(bound), tuple(unbound))


def main(argv: list[str] | None = None) -> int:
    started = time.time()
    parser = OneLineParser()
    parser.add_argument("--root", default=None)
    args = parser.parse_args(argv)
    root = (Path(args.root).expanduser() if args.root else ROOT).resolve()
    result = check_root(root)
    for error in result.errors + result.violations:
        print(f"test-evidence: {error}", file=sys.stderr)
    if result.returncode:
        return result.returncode
    for directory in result.unbound:
        print(f"test-evidence: {directory}/ has no {EVIDENCE}; unbound")
    print(f"TEST-EVIDENCE-OK bound={len(result.bound)} unbound={len(result.unbound)} "
          f"elapsed_s={time.time() - started:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
