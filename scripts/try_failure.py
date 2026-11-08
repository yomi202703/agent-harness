#!/usr/bin/env python3
"""Replay one failure's structured trial and atomically record its proof.

Usage: python3 scripts/try_failure.py <id>
Runs from the repository being proved. Historical trials run in disposable,
clean clones; the current tree is never substituted for either commit.
"""
from __future__ import annotations

from contextlib import contextmanager
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import check_failure_records as form


def clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    # One selected item stays one item, independently of the caller's pytest flags.
    env["PYTEST_ADDOPTS"] = ""
    return env


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, env=clean_env())


@contextmanager
def checkout(root: Path, commit: str):
    with tempfile.TemporaryDirectory(prefix="failure-trial-") as tmp:
        path = Path(tmp) / "checkout"
        cloned = git(root, "-c", "core.hooksPath=/dev/null", "clone", "--quiet", "--shared", "--no-checkout", "--", str(root), str(path))
        if cloned.returncode:
            raise ValueError("cannot create clean trial checkout: " + cloned.stderr.strip())
        result = git(path, "-c", "core.hooksPath=/dev/null", "checkout", "--quiet", "--detach", commit)
        if result.returncode:
            raise ValueError("cannot check out trial commit: " + result.stderr.strip())
        yield path


def interpreter(command: list[str]) -> list[str]:
    """The stored argv with its fixed leading `python3` run as this interpreter.

    The record's form keeps the literal `python3`; a machine whose launcher is
    `python` or `py` (WINDOWS.md) has no such executable on PATH.
    """
    return [sys.executable, *command[1:]] if command[:1] == ["python3"] else list(command)


def run_command(root: Path, record: dict) -> dict:
    tried = record["tried"]
    # Bytes, decoded here: text mode would turn a lone "\r" into "\n" and so
    # split one longer line into a separate marker line.
    result = subprocess.run(interpreter(tried["command"]), cwd=root, input=tried.get("input", "").encode("utf-8"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=clean_env())
    return dict(exit_code=result.returncode, output=result.stdout.decode("utf-8", errors="replace"))


# Counts the items pytest itself collected, so neither the repository's
# addopts nor its verbosity can hide or reshape the count.
COUNT_ITEMS = (
    "import sys, pytest\n"
    "class Count:\n"
    "    n = 0\n"
    "    def pytest_collection_finish(self, session):\n"
    "        Count.n = len(session.items)\n"
    "code = pytest.main(['--collect-only', '-q', sys.argv[1]], plugins=[Count()])\n"
    "print('collected-items=%d' % Count.n)\n"
    "sys.exit(int(code))\n"
)


def one_item(root: Path, record: dict) -> None:
    node = record["tried"]["command"][5]
    result = subprocess.run([sys.executable, "-c", COUNT_ITEMS, node],
                            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=clean_env())
    counts = re.findall(r"^collected-items=(\d+)$", result.stdout, re.MULTILINE)
    if result.returncode != 0 or counts[-1:] != ["1"]:
        raise ValueError("fix command must collect exactly one test item")


def validate_history(root: Path, record: dict) -> None:
    tried = record["tried"]
    for key in ("commit", "before") if tried["kind"] == "fix" else ("commit",):
        sha = tried[key]
        result = git(root, "cat-file", "-t", sha)
        if result.returncode or result.stdout.strip() != "commit":
            raise ValueError(f"tried.{key} is not an existing commit")
    blob = git(root, "show", tried["commit"] + ":" + record["check"])
    if blob.returncode or record["id"] not in blob.stdout:
        raise ValueError("check must be tracked at tried.commit and contain the failure id")
    if tried["kind"] == "fix":
        if tried["before"] == tried["commit"] or git(
                root, "merge-base", "--is-ancestor", tried["before"], tried["commit"]).returncode:
            raise ValueError("tried.before must be a strict ancestor of tried.commit")
        with checkout(root, tried["commit"]) as after:
            one_item(after, record)


def run_trial(root: Path, record: dict) -> dict:
    problems = form.record_shape(record)
    if problems:
        raise ValueError("; ".join(problems))
    if "check" not in record or "tried" not in record:
        raise ValueError("trial requires check and tried")
    # Collection has its own checkout: importing a test while collecting it
    # must not leave files or other state in either actual trial checkout.
    validate_history(root, record)
    tried = record["tried"]
    with checkout(root, tried["commit"]) as after:
        if tried["kind"] == "fix":
            test = (after / record["check"]).read_bytes()
            with checkout(root, tried["before"]) as before:
                target = before / record["check"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(test)
                red = run_command(before, record)
            if red["exit_code"] == 0 or form.has_marker(red["output"], record["id"]):
                raise ValueError("before trial must fail without the marker")
        result = run_command(after, record)
    if not form.has_marker(result["output"], record["id"]):
        raise ValueError("trial did not output the whole protection marker line")
    if tried["kind"] == "fix":
        if result["exit_code"] != 0:
            raise ValueError("after trial must pass")
        result["before"] = red
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id")
    args = parser.parse_args(argv)
    root = form._repo_root(Path.cwd())
    if root is None:
        parser.error("run inside the repository whose failure is being tried")
    directory = root / "docs/failures"
    path = directory / form.JSON_NAME
    try:
        # Hold through the trial, read and replacement so a concurrent filer
        # cannot be lost between our snapshot and rename.
        with form.failure_lock(directory):
            records, issues = form.parse_json(path.read_text(encoding="utf-8"), path)
            if issues:
                raise ValueError("; ".join(i.message for i in issues))
            matches = [r for r in records if r.get("id") == args.id]
            if len(matches) != 1:
                raise ValueError("trial requires exactly one matching record")
            record = matches[0]
            proof = run_trial(root, record)
            record.update(status="enforced", prevented=proof)
            form.replace_json(path, records)
    except (OSError, ValueError) as exc:
        print(f"failure trial refused: {exc}", file=sys.stderr)
        return 1
    print(f"failure trial recorded for {args.id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
