#!/usr/bin/env python3
"""Run one writer -> opposite-family reader round on an existing lane.

Required: --lane --worktree --branch --base --unit --row --task-file --round-dir.
--writer-kind defaults to codex; the reviewer is always the other family.
Round numbers are allocated under a lock from contiguous round-<N>.json records.
The original task plus previous findings becomes the task file for both workers.
Findings retain review_summary's text in `finding`; `prior` lists R:I references
(1-based indices) at the exact same path and line, without judging themes.

Exit codes: 0 ok; 10 changes-needed; 11 blocking; 12 needs_decision or
worker_blocked (including pane blocked); 2 refusal/error, with code/message/next.
Output is one JSON envelope capped at 1024 bytes, overflow at detail_path.
Records are published atomically at allocation and every stage, including errors.
Questions preserve tabs and open questions for the caller; no answer is sent.
An unfinished/error round refuses another invocation: inspect its ledger and
record rather than spawning duplicate work. Completed reviews clean up only
that round's ledger tabs, never the worktree. Nothing lands a branch.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import _common as C
import _run_state as R
import _worktree as W

VERB = "round"
SCRIPTS = Path(__file__).resolve().parent
EXITS = {"ok": 0, "changes-needed": 10, "blocking": 11,
         "needs_decision": 12, "worker_blocked": 12}


class RoundParser(argparse.ArgumentParser):
    def error(self, message):
        C.emit_error(VERB, "round_usage", message, exit_code=2)


class Refusal(Exception):
    def __init__(self, error):
        self.error = error
        super().__init__(error["message"])


def refuse(code, message, next_step):
    raise Refusal({"code": code, "message": message, "next": next_step})


def call(script, *args):
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True)
    try:
        out = json.loads(proc.stdout)
        pointer = out.get("detail_path") or out.get("result", {}).get("detail_path")
        if pointer:
            out = R.read_json(pointer)
        if proc.returncode or "error" in out:
            raise Refusal(out.get("error") or {"code": "child_failed", "message": script,
                                               "next": "Inspect the round record and ledger."})
        return out["result"]
    except (ValueError, KeyError, TypeError) as exc:
        refuse("child_output", f"{script}: invalid JSON envelope: {exc}",
               "Inspect the round record and child trace before retrying.")


def location(finding):
    return re.fullmatch(r"- \[(?:blocking|minor)\] (\S+):([1-9][0-9]*) \S.*", finding).groups()


def annotate(findings, previous):
    return [{"finding": finding, "prior": [f"{record['round']}:{index}"
             for record in previous for index, old in enumerate(record["findings"], 1)
             if location(old["finding"]) == location(finding)]} for finding in findings]


def wait(entry, ledger):
    cutoff = 0
    while True:
        batch = call("wait_any.py", "--created-file", ledger, "--after-seq", cutoff)
        # Questions survive concurrent report publication and never get answered.
        questions = batch.get("open_questions", [])
        if questions:
            question = questions[0]
            raise Refusal({"code": question["kind"], "message": question["line"],
                           "next": "Handle the question through the caller; inspect the round ledger.",
                           "questions": questions, "ledger": str(ledger)})
        for event in batch.get("events", []):
            kind = event["kind"]
            if kind in ("needs_decision", "worker_blocked", "blocked"):
                raise Refusal({"code": "worker_blocked" if kind == "blocked" else kind,
                               "message": str(event["payload"]), "next": "Inspect the worker; caller decides.",
                               "event": event, "ledger": str(ledger)})
            if kind in ("died", "failed", "worker_error"):
                refuse(kind, str(event["payload"]), "Inspect the round ledger and worker before retrying.")
        if any(e["kind"] == "result" and e["attempt_id"] == entry["attempt_id"]
               for e in batch.get("events", [])):
            return
        cutoff = batch["last_seq"]
        if batch.get("kind") == "run_complete":
            refuse("missing_result", "run completed without this attempt's result", "Inspect the round ledger.")


def run(args, previous, record, save):
    directory = Path(record["paths"]["directory"])
    record["pin"] = call("pin_check.py")
    save()
    directory.mkdir()
    ledger = directory / "ledger.json"
    task = directory / "task.txt"
    text = Path(args.task_file).read_text(encoding="utf-8")
    if previous:
        text += "\n\nPrevious round findings:\n" + json.dumps(previous[-1]["findings"], ensure_ascii=False) + "\n"
    task.write_text(text, encoding="utf-8")
    record["paths"].update(ledger=str(ledger), task=str(task))
    for role in ("writer", "reviewer"):
        record["stage"] = "spawn_" + role
        save()
        kind = record[role]["kind"]
        name = f"{role[0]}-r{record['round']}"
        options = (["--write", "--worktree", args.worktree] if role == "writer"
                   else [])
        entry = call("spawn.py", "--name", name, "--kind", kind, "--cwd", args.worktree,
                     "--created-file", ledger, *options)
        record[role].update({key: entry.get(key) for key in
                             ("model", "attempt_id", "report", "status_file", "pane_id")})
        record["stage"] = "deliver_" + role
        save()
        options = ["--writer"] if role == "writer" else ["--reviewer", "--base", args.base, "--branch", args.branch]
        try:
            call("deliver.py", "--target", entry["pane_id"], "--created-file", ledger,
                 "--attempt-id", entry["attempt_id"], "--task-file", task, *options)
        except Refusal as exc:
            if exc.error["code"] == "blocked":
                exc.error["code"] = "worker_blocked"
            raise
        record["stage"] = "wait_" + role
        save()
        wait(entry, ledger)
    record["stage"] = "review_summary"
    save()
    summary = call("review_summary.py", "--report", record["reviewer"]["report"])
    record.update(summary, findings=annotate(summary["findings"], previous))
    record["stage"] = "cleanup"
    save()
    record["cleanup"] = call("cleanup.py", "--created-file", ledger)
    record.update(stage="complete", exit_code=EXITS[record["verdict"]])
    save()


def main(argv=None):
    parser = RoundParser(description=__doc__)
    for flag in ("lane", "worktree", "branch", "base", "unit", "row", "task-file", "round-dir"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--writer-kind", choices=("codex", "claude"), default="codex")
    args = parser.parse_args(argv)
    record = None
    try:
        if os.environ.get("HERDR_ENV") != "1":
            refuse("not_in_herdr", "HERDR_ENV is not 1", "Run inside a herdr pane.")
        args.worktree = str(Path(args.worktree).expanduser().resolve())
        if W.branch_of(Path(args.worktree)) != args.branch:
            refuse("branch_mismatch", "worktree is not on the given branch", "Pass the lane's checked-out branch.")
        args.base = W.git(args.worktree, "rev-parse", "--verify", args.base + "^{commit}").stdout.strip()
        if W.git(args.worktree, "merge-base", "--is-ancestor", args.base, "HEAD", check=False).returncode:
            refuse("base_mismatch", "base is not an ancestor of the lane", "Pass the lane's base commit.")
        directory = Path(args.round_dir).expanduser().resolve()
        directory.mkdir(parents=True, exist_ok=True)
        C.set_trace_path(str(directory / "round.json"))
        C.begin()
        with R.lock(directory / "round.lock", blocking=False):
            paths = list(directory.glob("round-*.json"))
            previous = sorted((R.read_json(p) for p in paths), key=lambda r: r["round"])
            if [r["round"] for r in previous] != list(range(1, len(previous) + 1)):
                refuse("round_history", "round records are not contiguous", "Inspect the round directory.")
            identity = dict(lane=args.lane, branch=args.branch, base=args.base, unit=args.unit,
                            row=args.row, worktree=args.worktree)
            for old in previous:
                if any(old[k] != v for k, v in identity.items()):
                    refuse("round_identity", "round directory belongs to a different assignment", "Use its original assignment or a new round directory.")
                if old["stage"] != "complete":
                    refuse("round_incomplete", "a prior round is unfinished", "Inspect its record and ledger; do not start duplicate work.")
            number = len(previous) + 1
            path = directory / f"round-{number}.json"
            record = {**identity, "round": number, "stage": "allocated", "verdict": None,
                      "checks": None, "diffstat": None, "findings": [],
                      "writer": {"kind": args.writer_kind, "model": None},
                      "reviewer": {"kind": "claude" if args.writer_kind == "codex" else "codex", "model": None},
                      "paths": {"record": str(path), "directory": str(directory / f"round-{number}")}}
            def save():
                R.atomic_json(path, record)
            save()
            try:
                run(args, previous, record, save)
            except Refusal as exc:
                record.update(error=exc.error, exit_code=EXITS.get(exc.error["code"], 2))
                if record["exit_code"] == 12:
                    record["verdict"] = exc.error["code"]
                save()
                raise
        envelope = {"id": "herdr-ops:round", "result": record}
        print(C.output_line(envelope, VERB), end="")
        raise SystemExit(record["exit_code"])
    except R.LockBusy:
        C.emit_error(VERB, "round_busy", "another command holds the round lock", exit_code=2,
                     extra={"next": "Keep the running round; inspect its record."})
    except Refusal as exc:
        error = exc.error
        C.emit_error(VERB, error["code"], error["message"], exit_code=EXITS.get(error["code"], 2),
                     extra={**error, **({"round": record} if record else {})})
    except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
        if record:
            record.update(error={"code": "round_error", "message": str(exc)}, exit_code=2)
            R.atomic_json(record["paths"]["record"], record)
        C.emit_error(VERB, "round_error", str(exc), exit_code=2,
                     extra={"next": "Inspect the round record and ledger before retrying.",
                            **({"round": record} if record else {})})


if __name__ == "__main__":
    main()
