#!/usr/bin/env python3
"""Validate evidence and execute the reset's registered guards within 600 seconds.

EVIDENCE.jsonl has a {"base": "<revision>"} header and a record per guard:
node id, contract or accepted finding, RED rev/assertion, GREEN rev and
VERIFIED status. External repositories keep the original static check and
base grandfathering. This repository's adopted reset uses Git's empty tree
as the base, so legacy tests cannot bypass evidence.

The execution witness independently checks collection and all test phases;
missing, skipped, xfailed, deselected and failed guards fail acceptance.
Unchanged chatgpt-app guards and live E2E retain their separate acceptance.
The controller explicitly deferred leak-check/scripts/tests to another lane.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import signal
import tempfile
import time
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EVIDENCE = "EVIDENCE.jsonl"
TEST_DIRECTORIES = ("tests", "skills/*/scripts/tests", "skills/*/tests", "harness/farm/tests")
TEST_FILE_PATTERNS = ("test_*.py", "*_test.py")
GROUNDS = ("finding", "contract")
STATUSES = ("VERIFIED", "UNVERIFIED")
# Its presence marks this repository's adopted reset; elsewhere the original check holds.
RESET_SPEC = "_dev/plan/evidence-driven-review-spec.md"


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
    """Test node ids a file defines, by its syntax tree alone."""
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
            # A file that did not parse at the base grandfathers nothing.
            continue
    return found


def resolves(root: Path, revision: str) -> bool:
    return (git(root, "rev-parse", "--verify", "--quiet",
                f"{revision}^{{commit}}").returncode == 0
            or revision == empty_tree(root))


def empty_tree(root: Path) -> str:
    """Git's built-in empty tree, in this repository's object format.

    No -w: setup leaves the branch, index and object store alone. Git can
    ls-tree this value even when the object store has never held it.
    """
    return subprocess.run(
        ("git", "-C", str(root), "hash-object", "-t", "tree", "--stdin"),
        input="", capture_output=True, text=True, check=True).stdout.strip()


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def line_problem(record: object, directory: str) -> str | None:
    """Why a guard line is malformed, or None when it is well formed."""
    if not isinstance(record, dict):
        return "not a JSON object"
    guard = record.get("guard")
    if not (isinstance(guard, str) and guard.strip() and "::" in guard):
        return "guard is not a node id (<file>::<test>)"
    if not guard.startswith(f"{directory}/"):
        return f"guard {guard!r} is not under {directory}/"
    ground = record.get("ground")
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

    named: dict[str, int] = {}
    for number, record in records[1:]:
        problem = line_problem(record, directory)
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
    """Matched directories holding a file Git does not ignore.

    A suite deleted by a merge leaves its directory behind when ignored
    files such as __pycache__ remain; that leftover holds no tests.
    """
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


# The unchanged chatgpt-app guards/live e2e have their own admitted acceptance.
# leak-check/scripts/tests is explicitly deferred by controller answer
# 9cbd2d3a6db04b799a3888198d687b08; this reset cannot edit that suite.
DEFERRED = {"skills/leak-check/scripts/tests"}
SEPARATE_ACCEPTANCE = {"skills/chatgpt-app/scripts/tests"}


def registered_guards(root):
    guards = []
    for directory in test_directories(root):
        if directory in SEPARATE_ACCEPTANCE:
            continue
        path = root / directory / EVIDENCE
        if directory in DEFERRED and not path.is_file():
            continue  # the follow-up is automatically bound once it adds evidence
        if not path.is_file():
            raise ValueError(f"{directory}: reset scope requires {EVIDENCE}")
        records = [json.loads(line) for line in path.read_text().splitlines()]
        if records[0]["base"] != empty_tree(root):
            raise ValueError(f"{directory}: reset cannot grandfather legacy tests")
        guards.extend(record["guard"] for record in records[1:])
    return guards


class ExecutionWitness:
    """Record collection and every execution phase independently of test prose."""
    def __init__(self):
        self.collected = []
        self.deselected = []
        self.reports = {}
        self.collection_errors = []

    def pytest_collection_finish(self, session):
        self.collected = [item.nodeid for item in session.items]

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors.append(report.nodeid)

    def pytest_runtest_logreport(self, report):
        self.reports.setdefault(report.nodeid, {})[report.when] = (
            report.outcome if not hasattr(report, "wasxfail") else "xfail-or-xpass")

    def problems(self, expected):
        errors = []
        collected = set(self.collected)
        for guard in expected:
            matches = [node for node in collected if node == guard or node.startswith(guard + "[")]
            if not matches:
                errors.append(f"{guard}: not collected")
            for node in matches:
                if self.reports.get(node) != dict(setup="passed", call="passed", teardown="passed"):
                    errors.append(f"{node}: did not pass every execution phase")
        for node in collected:
            if not any(node == guard or node.startswith(guard + "[") for guard in expected):
                errors.append(f"{node}: executed without an evidence record")
        if self.deselected:
            errors.append("guards were deselected: " + ", ".join(self.deselected))
        if self.collection_errors:
            errors.append("collection failed: " + ", ".join(self.collection_errors))
        return errors


def pytest_worker(root, manifest, receipt):
    import pytest
    expected = json.loads(Path(manifest).read_text())
    witness = ExecutionWitness()
    files = sorted({guard.split("::", 1)[0] for guard in expected})
    os.chdir(root)
    # With -c /dev/null, pytest would otherwise walk from / down to root, listing every sibling.
    code = pytest.main(["-q", "--import-mode=importlib", "-o", "addopts=", "-c", "/dev/null",
                        "--rootdir", str(root), "--confcutdir", str(root), "--basetemp", str(Path(receipt).parent / "pytest"),
                        *files], plugins=[witness])
    problems = witness.problems(expected)
    Path(receipt).write_text(json.dumps({"exit": int(code), "problems": problems,
        "collected": witness.collected, "reports": witness.reports}) + "\n")
    return 0 if code == 0 and not problems else 1


def run_guards(root, expected, timeout_s):
    if not expected:
        raise ValueError("reset acceptance has no registered guards")
    with tempfile.TemporaryDirectory(prefix="test-evidence-") as temporary:
        directory = Path(temporary)
        manifest, receipt = directory / "guards.json", directory / "executed.json"
        manifest.write_text(json.dumps(expected))
        environment = {**os.environ, "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                       "PYTHONDONTWRITEBYTECODE": "1"}
        # The child group is ours. Timeout is failed verification, never a skip.
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--root", str(root),
            "--pytest-worker", str(manifest), str(receipt)], cwd=root, env=environment,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        deadline = time.time() + timeout_s
        try:
            while True:
                try:
                    remaining = deadline - time.time()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(process.args, timeout_s)
                    output, _ = process.communicate(timeout=min(remaining, 1))
                    break
                except subprocess.TimeoutExpired:
                    if time.time() >= deadline:
                        raise
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            output, _ = process.communicate()
            print(output, end="")
            raise
        print(output, end="")
        if not receipt.is_file():
            raise ValueError("guard execution produced no readable completion receipt")
        result = json.loads(receipt.read_text())
        for problem in result["problems"]:
            print("test-evidence: " + problem, file=sys.stderr)
        if process.returncode or result["exit"] or result["problems"]:
            return 1
        print(f"GUARD-EXECUTION-OK registered={len(expected)} collected={len(result['collected'])}")
        return 0


def main(argv: list[str] | None = None) -> int:
    started = time.time()
    parser = argparse.ArgumentParser(description="Validate guard evidence and run registered reset guards.")
    parser.add_argument("--root", default=None, help=f"the tree to check (default: {ROOT})")
    parser.add_argument("--pytest-worker", nargs=2, metavar=("MANIFEST", "RECEIPT"), help=argparse.SUPPRESS)
    parser.add_argument("--static", action="store_true",
                        help="check the ledgers only; scripts/check.py runs every suite itself")
    args = parser.parse_args(argv)
    root = (Path(args.root).expanduser() if args.root else ROOT).resolve()
    if args.pytest_worker:
        return pytest_worker(root, *args.pytest_worker)
    result = check_root(root)
    for error in result.errors + result.violations:
        print(f"test-evidence: {error}", file=sys.stderr)
    if result.returncode:
        return result.returncode
    # Repositories using the original evidence gate retain their static check.
    reset = (root / RESET_SPEC).is_file()
    if reset and not args.static:
        try:
            expected = registered_guards(root)
            remaining = 600 - (time.time() - started)
            if remaining <= 0:
                raise subprocess.TimeoutExpired("evidence validation", 600)
            code = run_guards(root, expected, remaining)
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            print(f"test-evidence: verification incomplete: {exc}", file=sys.stderr)
            return 1
        if code or time.time() - started > 600:
            return 1
    for directory in result.unbound:
        print(f"test-evidence: {directory}/ has no {EVIDENCE}; unbound")
    print(f"TEST-EVIDENCE-OK bound={len(result.bound)} unbound={len(result.unbound)} "
          f"elapsed_s={time.time() - started:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
