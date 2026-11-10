#!/usr/bin/env python3
"""Replay one failure's structured trial and atomically record its proof.

Usage: python3 scripts/try_failure.py <id>
Runs from the repository being proved. Historical trials run in disposable,
clean clones; the current tree is never substituted for either commit.

One trial proves the id's whole same-failure group (the links under
docs/failures/links/): on success every record of the group becomes enforced
with the same check, tried and prevented, each by a new status record under
docs/failures/status/ (docs/specs/local-main-pr-only.md item 2); the record
it tries is the failure at its current status. A repository that keeps
failures.jsonl instead has its lines rewritten under the failure lock. A stop trial also replays tried.input at
tried.before through the Claude Code hooks that commit's
harness/config/hooks.toml declares for the input's event and tool; it is
refused unless every one of them lets the operation through.
"""
from __future__ import annotations

from contextlib import contextmanager
import argparse
import json
import os
from pathlib import Path
import re
import shlex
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


def validate_history(root: Path, record: dict, proof: str | None = None) -> None:
    """proof is the group member whose id the check carries; default the record's own."""
    proof = proof or record["id"]
    tried = record["tried"]
    for key in ("commit", "before"):
        sha = tried[key]
        result = git(root, "cat-file", "-t", sha)
        if result.returncode or result.stdout.strip() != "commit":
            raise ValueError(f"tried.{key} is not an existing commit")
    blob = git(root, "show", tried["commit"] + ":" + record["check"])
    if blob.returncode or proof not in blob.stdout:
        raise ValueError("check must be tracked at tried.commit and contain the failure id")
    if tried["before"] == tried["commit"] or git(
            root, "merge-base", "--is-ancestor", tried["before"], tried["commit"]).returncode:
        raise ValueError("tried.before must be a strict ancestor of tried.commit")
    if tried["kind"] == "fix":
        with checkout(root, tried["commit"]) as after:
            one_item(after, record)


def declared_hooks(tree: Path, operation: str) -> list[tuple[str, str, float]]:
    """(id, command, timeout) of each Claude Code hook tree's hooks.toml declares for
    the operation's event and tool, rendered from that hooks.toml by the current
    renderer: scripts and external scripts alike, with their arguments."""
    try:
        call = json.loads(operation)
    except ValueError:
        call = None
    if not isinstance(call, dict) or not isinstance(call.get("hook_event_name"), str):
        raise ValueError("a stop trial's tried.input must be the Claude Code hook input of the "
                         "failing operation, naming its hook_event_name, so it can be replayed at tried.before")
    import render_harness
    event, tool = call["hook_event_name"], call.get("tool_name") or ""
    try:
        claude, _ = render_harness.render_hooks(render_harness.machine_context(repo=tree))
    except KeyError as exc:
        # An earlier hooks.toml the current renderer cannot render cannot be
        # replayed; the trial is refused like any other unreplayable one.
        raise ValueError(f"hooks.toml at tried.before does not render: missing {exc}") from exc
    hooks = []
    for group in claude["hooks"].get(event, []):
        matcher = group.get("matcher", "")
        if matcher not in ("", "*") and tool and not re.fullmatch(matcher, tool):
            continue
        for hook in group["hooks"]:
            hook_id = shlex.split(hook["command"])[0].split("=", 1)[1]
            hooks.append((hook_id, hook["command"], hook["timeout"]))
    return hooks


def replay_before(tree: Path, record: dict, proof: str) -> list[dict]:
    """Each declared hook's result for the failing operation at tried.before.

    Only a replay that every hook lets through shows that the failure
    happened before; a stop by any hook, related or not, refuses the trial."""
    operation = record["tried"]["input"]
    results = []
    for hook_id, command, timeout in declared_hooks(tree, operation):
        try:
            result = subprocess.run(command, shell=True, cwd=tree, input=operation.encode("utf-8"),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=clean_env(),
                                    timeout=timeout)
            code, output = result.returncode, result.stdout
        except subprocess.TimeoutExpired as exc:
            # Claude Code lets the operation through a hook past its timeout.
            code, output = -9, exc.output or b""
        entry = dict(hook=hook_id, exit_code=code, output=output.decode("utf-8", errors="replace"))
        if not form.lets_through(entry, proof):
            raise ValueError(f"hook {hook_id} stopped the operation at tried.before; "
                             "the failure is not shown to have happened before, nothing recorded")
        results.append(entry)
    return results


def run_trial(root: Path, record: dict, proof: str | None = None) -> dict:
    """proof is the id whose marker the trial must show: the record's own, or
    for a member of a same-failure group, the id the group was tried under."""
    proof = proof or record["id"]
    problems = form.record_shape(record, {proof})
    if problems:
        raise ValueError("; ".join(problems))
    if "check" not in record or "tried" not in record:
        raise ValueError("trial requires check and tried")
    # Collection has its own checkout: importing a test while collecting it
    # must not leave files or other state in either actual trial checkout.
    validate_history(root, record, proof)
    tried = record["tried"]
    with checkout(root, tried["commit"]) as after:
        if tried["kind"] == "stop":
            with checkout(root, tried["before"]) as before:
                hooks = replay_before(before, record, proof)
        if tried["kind"] == "fix":
            test = (after / record["check"]).read_bytes()
            with checkout(root, tried["before"]) as before:
                target = before / record["check"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(test)
                red = run_command(before, record)
            if red["exit_code"] == 0 or form.has_marker(red["output"], proof):
                raise ValueError("before trial must fail without the marker")
        result = run_command(after, record)
    if not form.has_marker(result["output"], proof):
        raise ValueError("trial did not output the whole protection marker line")
    if tried["kind"] == "fix":
        if result["exit_code"] != 0:
            raise ValueError("after trial must pass")
        result["before"] = red
    else:
        result["before"] = hooks
    return result


def store_trial(root: Path, directory: Path, identity: str) -> int:
    """Try one failure of the one-file-per-record store and write a status
    record for every member of its group; nothing is rewritten."""
    try:
        records, links, _, issues = form.read_store(form.worktree_files(directory))
        if issues:
            raise ValueError("; ".join(i.format() for i in issues))
        matches = [r for r in records if r.get("id") == identity]
        if len(matches) != 1:
            raise ValueError("trial requires exactly one matching record")
        record = matches[0]
        proof = run_trial(root, record)
        group = form.groups([r["id"] for r in records], links)[identity]
        # Finished 8: the one trial resolves every record of the group.
        for member in sorted(group):
            form.write_store(directory, form.STATUS_DIR, dict(
                failure=member, status="enforced", check=record["check"], tried=record["tried"],
                prevented=proof))
    except (OSError, ValueError) as exc:
        print(f"failure trial refused: {exc}", file=sys.stderr)
        return 1
    members = sorted(group - {identity})
    print(f"failure trial recorded for {identity}" + (f" and its group {', '.join(members)}" if members else ""))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id")
    args = parser.parse_args(argv)
    root = form._repo_root(Path.cwd())
    if root is None:
        parser.error("run inside the repository whose failure is being tried")
    directory = root / "docs/failures"
    path = directory / form.JSON_NAME
    if form.record_store(directory):
        return store_trial(root, directory, args.id)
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
            links = []
            if (directory / form.RELATIONS_NAME).is_file():
                links = form.parse_links((directory / form.RELATIONS_NAME).read_text(encoding="utf-8"),
                                         directory / form.RELATIONS_NAME, [r.get("id") for r in records])[0]
            group = form.groups([r["id"] for r in records if isinstance(r.get("id"), str)], links)[args.id]
            # Finished 8: the one trial resolves every record of the group.
            for member in records:
                if member.get("id") in group:
                    member.update(status="enforced", check=record["check"], tried=record["tried"],
                                  prevented=proof)
            form.replace_json(path, records)
    except (OSError, ValueError) as exc:
        print(f"failure trial refused: {exc}", file=sys.stderr)
        return 1
    members = sorted(group - {args.id})
    print(f"failure trial recorded for {args.id}" + (f" and its group {', '.join(members)}" if members else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
