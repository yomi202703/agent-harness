#!/usr/bin/env python3
"""Append a kept test's evidence line, from its RED and GREEN runs.

    record_evidence.py NODE_ID --red REV --contract TEXT [--source PATH ...]

The test runs once on a disposable worktree of REV with the current test file
copied in (RED: it must not pass) and once on the current tree (GREEN: it must
pass). The line carries the git blob hashes of the test file and the named
source files, holds TEXT, the session's statement of the contract the test
guards, as its contract ground, and is appended to the EVIDENCE.jsonl of the
suite the test is in. With an empty TEXT, on a RED run that passes, on a GREEN run that does not, or for
a guard that already has a line, nothing is written.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_test_evidence as evidence  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402


class Refused(Exception):
    pass


def git(root: Path, *args: str) -> str:
    done = subprocess.run(("git", "-C", str(root)) + args,
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise Refused(f"git {' '.join(args)}: {done.stderr.strip() or 'failed'}")
    return done.stdout.strip()


def run_test(where: Path, guard: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        (sys.executable, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider",
         "--rootdir", str(where), guard),
        cwd=where, capture_output=True, text=True, check=False, env=env)


def failure_line(output: str) -> str:
    """pytest's first exception line, else its short-summary reason, else the last line."""
    for line in output.splitlines():
        if re.match(r"E {3,7}\S", line):
            return line[1:].strip()
    for line in output.splitlines():
        if line.startswith(("FAILED ", "ERROR ")) and " - " in line:
            return line.split(" - ", 1)[1].strip()
    lines = [line for line in output.splitlines() if line.strip()]
    return lines[-1].strip() if lines else "no output"


def summary_line(output: str) -> str:
    lines = [line for line in output.splitlines() if line.strip()]
    last = lines[-1].strip("= ").strip() if lines else "no output"
    return re.sub(r" in [\d.]+s( \(.*\))?$", "", last)


def suite_of(root: Path, test_file: str) -> str:
    for directory in evidence.test_directories(root):
        if test_file.startswith(f"{directory}/"):
            if not (root / directory / evidence.EVIDENCE).is_file():
                raise Refused(f"{directory}/ has no {evidence.EVIDENCE}")
            return directory
    raise Refused(f"{test_file} is not under a test directory")


def named_guards(path: Path) -> set[str]:
    named = set()
    for text in path.read_text(encoding="utf-8").splitlines()[1:]:
        if text.strip():
            record = json.loads(text)
            if isinstance(record, dict) and isinstance(record.get("guard"), str):
                named.add(record["guard"])
    return named


def red_run(root: Path, revision: str, test_file: str, guard: str) -> subprocess.CompletedProcess:
    holder = Path(tempfile.mkdtemp(prefix="record-evidence-")).resolve()
    tree = holder / "red"
    try:
        git(root, "worktree", "add", "--detach", "--quiet", str(tree), revision)
        try:
            (tree / test_file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / test_file, tree / test_file)
            done = run_test(tree, guard)
            done.stdout = done.stdout.replace(str(tree), "<red worktree>")
            return done
        finally:
            git(root, "worktree", "remove", "--force", str(tree))
    finally:
        shutil.rmtree(holder, ignore_errors=True)


def record(root: Path, guard: str, red: str, contract: str,
           sources: list[str]) -> dict:
    if not contract.strip():
        raise Refused("an empty --contract was passed, so give the contract the kept test guards")
    if "::" not in guard:
        raise Refused(f"{guard} is not a node id (<file>::<test>)")
    test_file = guard.split("::", 1)[0]
    directory = suite_of(root, test_file)
    ledger = root / directory / evidence.EVIDENCE
    if guard in named_guards(ledger):
        raise Refused(f"{guard} already has a line in {directory}/{evidence.EVIDENCE}")
    present = evidence.node_ids((root / test_file).read_text(encoding="utf-8"), test_file)
    if guard not in present:
        raise Refused(f"{guard} names a test that does not exist")
    for source in sources:
        if not (root / source).is_file():
            raise Refused(f"source {source} is not a file")
    red_rev = git(root, "rev-parse", "--verify", f"{red}^{{commit}}")

    red_done = red_run(root, red_rev, test_file, guard)
    if red_done.returncode == 0:
        raise Refused(f"the RED run passed on {red_rev[:12]}, where it must fail")
    green_done = run_test(root, guard)
    if green_done.returncode != 0:
        raise Refused("the GREEN run did not pass on the current tree: "
                      f"{failure_line(green_done.stdout + green_done.stderr)}")

    head = git(root, "rev-parse", "HEAD")
    dirty = git(root, "status", "--porcelain", "--", test_file, *sources)
    line = {
        "guard": guard,
        "ground": "contract",
        "contract": contract,
        "red": {"rev": f"{red_rev} with the guard applied",
                "assertion": failure_line(red_done.stdout + red_done.stderr)},
        "green": {"rev": f"working tree based on {head}" if dirty else head,
                  "guard_blob": git(root, "hash-object", "--", test_file),
                  "source_blobs": {source: git(root, "hash-object", "--", source)
                                   for source in sources},
                  "assertion": summary_line(green_done.stdout)},
        "status": "VERIFIED",
    }
    problem = evidence.line_problem(line, directory)
    if problem:
        raise Refused(f"the built line is malformed: {problem}")
    text = ledger.read_text(encoding="utf-8")
    with ledger.open("a", encoding="utf-8") as handle:
        if text and not text.endswith("\n"):
            handle.write("\n")
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(description="Append a kept test's evidence line.")
    parser.add_argument("guard", help="the test's node id, <file>::<test>")
    parser.add_argument("--red", required=True, help="the RED revision")
    parser.add_argument("--contract", required=True,
                        help="the contract the test guards, in the session's words")
    parser.add_argument("--source", action="append", default=[],
                        help="a source file whose blob hash the line records (repeatable)")
    parser.add_argument("--root", default=None, help=f"the repository (default: {ROOT})")
    args = parser.parse_args(argv)
    root = (Path(args.root).expanduser() if args.root else ROOT).resolve()
    try:
        line = record(root, args.guard, args.red, args.contract, args.source)
    except Refused as exc:
        print(f"record-evidence: {exc}, and nothing was written", file=sys.stderr)
        return 1
    print(f"record-evidence: appended {line['guard']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
