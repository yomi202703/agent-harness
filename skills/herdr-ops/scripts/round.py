#!/usr/bin/env python3
"""Run one writer -> opposite-family reader round on an existing lane.

Required: --lane --worktree --branch --base --unit --row --round-dir.
--writer-kind defaults to codex; the reviewer is always the other family.
Round numbers are allocated under a lock from contiguous round-<N>.json records.
The open row in the worktree's docs/TODO.jsonl supplies both workers' assignment.
Both briefs name the queue and units, and include all earlier findings and
recorded needs_decision answers. Caller-written task files are not accepted.
Findings retain review_summary's text in `finding`; `prior` lists R:I references
(1-based indices) at the exact same path and line. Reviewers append the optional
`same_theme_as: R:I` suffix; the validator admits only earlier ids. `repeats`
counts marked findings, without changing verdicts or judging themes.

Exit codes: 0 ok; 10 changes-needed; 11 blocking; 12 needs_decision,
worker_blocked or recoverable delivery error; 2 refusal/error, with code/message/next.
Output is one JSON envelope capped at 1024 bytes, overflow at detail_path.
Records are published atomically at allocation and every stage, including errors.
Questions preserve tabs and open questions for the caller; no answer is sent.
Use --resume after the caller delivers an answer with --resolve-key or clears a
delivery block to continue the same round and attempt. Delivery errors can also
resume. Use --retry once for an interrupted/failed round, keeping its number and
commits; a second retry is refused. Each worker has a 60-minute deadline.
Completed reviews clean up only that round's ledger tabs, never the worktree.
Nothing lands a branch.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

import _common as C
import _run_state as R
import _worktree as W

VERB = "round"
SCRIPTS = Path(__file__).resolve().parent
EXITS = {"ok": 0, "changes-needed": 10, "blocking": 11,
         "needs_decision": 12, "worker_blocked": 12}
DEFAULT_TIMEOUT_MS = 60 * 60 * 1000


class RoundParser(argparse.ArgumentParser):
    def error(self, message):
        C.emit_error(VERB, "round_usage", message, exit_code=2)


class Refusal(Exception):
    def __init__(self, error):
        self.error = error
        self.exit_code = EXITS.get(error["code"], 2)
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
    match = (re.fullmatch(r"- \[(?:blocking|minor)\] (\S+):([1-9][0-9]*) \S.*", finding)
             if isinstance(finding, str) else None)
    if match is None:
        refuse("round_history", "a saved finding has an invalid location",
               "Repair the round record's finding shape before continuing.")
    return match.groups()


def prior_findings(previous):
    rows = []
    for record in previous:
        for index, old in enumerate(record["findings"], 1):
            text = old if isinstance(old, str) else old["finding"]
            location(text)  # refuse malformed history even when the new review has no findings
            rows.append({"id": f"{record['round']}:{index}", "finding": text})
    return rows


def annotate(findings, previous):
    rows = prior_findings(previous)
    return [{**finding, "prior": [row["id"] for row in rows
             if location(row["finding"]) == location(finding["finding"])]} for finding in findings]


def assignment(args):
    queue = Path(args.worktree) / "docs/TODO.jsonl"
    rows = [json.loads(line) for line in queue.read_text(encoding="utf-8").splitlines() if line.strip()]
    if any(not isinstance(row, dict) for row in rows):
        refuse("round_row", "queue contains a non-object row", "Repair the queue before retrying.")
    matches = [row for row in rows if row.get("id") == args.row]
    if len(matches) != 1:
        refuse("round_row", "row id must identify exactly one TODO row", "Pass an existing row id.")
    row = matches[0]
    if row.get("status") != "open":
        refuse("round_row", "row status must be open", "Work an open v2 row.")
    if row.get("decision") != args.unit:
        refuse("round_row", "row does not name the supplied unit", "Pass the row's decision unit.")
    return (f"Work TODO row {args.row}. Read it in {queue}.\n"
            f"Decision units live in {queue.parent / 'decisions/units'}; this row names {args.unit}.\n"
            "Build what the row and its unit state. If they do not say what to build, report needs_decision.\n"
            "Do not edit the TODO queue; report work for the reviewer to assess.\n")


def task_text(args, previous, record):
    text = assignment(args)
    findings = prior_findings(previous)
    if findings:
        text += "\nPrevious round findings:\n" + json.dumps(findings, ensure_ascii=False) + "\n"
    # Receipts are the only caller-authored addition to a generated assignment.
    answers = [R.read_json(path) for path in sorted(Path(args.round_dir).expanduser().resolve().rglob("delivery-*.json"))]
    record["answers"] = [answer for answer in answers if answer.get("question_kind") == "needs_decision"]
    if record["answers"]:
        text += "\nRecorded answers to needs_decision:\n" + json.dumps(record["answers"], ensure_ascii=False) + "\n"
    return text


def wait(entry, ledger, cutoff=0, checkpoint=lambda seq: None, deadline=None):
    while True:
        # A resumed caller may have already consumed result events, and answered
        # questions remain in the append-only event log after their key closes.
        saved = C.load_ledger(str(ledger))
        with R.lock(R.run_dir(ledger) / "state.lock"):
            state, _ = R.snapshot(R.run_dir(ledger), saved["run_id"])
        questions = list(state["open_questions"].values())
        if not questions and state["workers"].get(entry["attempt_id"], {}).get("terminal") == "result":
            checkpoint(state["last_seq"])
            return state["last_seq"]
        if questions:
            batch = {"open_questions": questions, "last_seq": state["last_seq"], "events": []}
        else:
            options = []
            if deadline is not None:
                remaining = int((deadline - time.time()) * 1000)
                if remaining <= 0:
                    refuse("timeout", "worker did not report before its deadline", "Retry this round once with --retry; after that ask the owner.")
                options = ["--timeout-ms", min(remaining, 30000)]
            batch = call("wait_any.py", "--created-file", ledger, "--after-seq", cutoff, *options)
        checkpoint(batch["last_seq"])
        # Questions survive concurrent report publication and never get answered.
        questions = batch.get("open_questions", [])
        if questions:
            question = questions[0]
            raise Refusal({"code": question["kind"], "message": question["line"],
                           "next": "Deliver the caller's answer with --resolve-key, then rerun round.py --resume.",
                           "questions": questions, "ledger": str(ledger)})
        for event in batch.get("events", []):
            if event["attempt_id"] != entry["attempt_id"]:
                continue
            kind = event["kind"]
            # Closed status questions are historical evidence, not new questions.
            if kind in ("needs_decision", "worker_blocked"):
                continue
            if kind == "blocked":
                raise Refusal({"code": "worker_blocked", "message": str(event["payload"]),
                               "next": "Resolve the pane block, then rerun round.py --resume.",
                               "event": event, "ledger": str(ledger)})
            if kind in ("died", "failed", "worker_error"):
                refuse(kind, str(event["payload"]), "Inspect the round ledger and worker before retrying.")
        if any(e["kind"] == "result" and e["attempt_id"] == entry["attempt_id"]
               for e in batch.get("events", [])):
            return batch["last_seq"]
        cutoff = batch["last_seq"]
        if batch.get("kind") == "run_complete":
            refuse("missing_result", "run completed without this attempt's result", "Inspect the round ledger.")


def cleanup_retry(record, ledger):
    # A dead spawn may have published attempts the controller never saved.
    # Retire every tab recorded by this round before starting a replacement.
    # Clean a copy so the active ledger remains available for the new attempt.
    saved = C.load_ledger(ledger)
    retired = Path(record["paths"]["directory"]) / "retry-retired-ledger.json"
    R.atomic_json(retired, saved)
    record["retry_cleanup"] = call("cleanup.py", "--created-file", retired)


def prepare_retry(args, record, save):
    if record.get("retry_count", 0) >= 1:
        refuse("round_retry_exhausted", "this round has already been retried once",
               "Ask the owner; keep this round record and its commits.")
    ledger = record["paths"].get("ledger")
    if ledger and Path(ledger).exists():
        saved = C.load_ledger(ledger)
        with R.lock(R.run_dir(ledger) / "state.lock"):
            state, _ = R.load(R.run_dir(ledger), saved["run_id"])
        if state["open_questions"]:
            refuse("round_retry_question", "resolve the open question before recovery",
                   "Deliver the answer with --resolve-key, then use --resume.")
        record["wait_seq"] = state["last_seq"]
    record.setdefault("retries", []).append({"stage": record["stage"], "error": record.get("error"),
        "writer": dict(record["writer"]), "reviewer": dict(record["reviewer"]), "at": C.now_iso()})
    record["retry_count"] = 1
    save()  # spend the single retry durably before any external action
    if record["stage"] == "allocated":
        record["stage"] = "spawn_writer"
    if record["stage"] in ("spawn_writer", "spawn_reviewer") and ledger and Path(ledger).exists():
        cleanup_retry(record, ledger)
    if record["stage"].startswith(("wait_", "deliver_")):
        role = record["stage"].split("_", 1)[1]
        entry = record[role]
        if entry.get("report") and Path(entry["report"]).is_file():
            record["stage"] = "wait_" + role
        else:
            # If only the controller died, a still-working attempt can finish
            # its own commits. Otherwise replace the failed/missing reporter.
            observed = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
            status = (((observed["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
            if observed["exit"] != 0 or status != "working" or record.get("error", {}).get("code") == "timeout":
                cleanup_retry(record, ledger)
                record[role] = {"kind": entry["kind"], "model": None}
                record["stage"] = "spawn_" + role
            else:
                record["stage"] = "wait_" + role
        record[role].pop("deadline", None)
    save()


def run(args, previous, record, save, resume=False):
    directory = Path(record["paths"]["directory"])
    if "ledger" not in record["paths"]:
        record["pin"] = call("pin_check.py")
        save()
        directory.mkdir(exist_ok=True)
        ledger = directory / "ledger.json"
        task = directory / "task.txt"
        registry = directory / "prior-findings.json"
        R.atomic_json(registry, prior_findings(previous))
        record["paths"].update(ledger=str(ledger), task=str(task), prior_findings=str(registry))
    if resume:
        record.pop("error", None)
        record.pop("exit_code", None)
        record["verdict"] = None
    ledger = Path(record["paths"]["ledger"])
    task = Path(record["paths"]["task"])
    registry = directory / "prior-findings.json"
    task.write_text(task_text(args, previous, record), encoding="utf-8")
    # Legacy exit-12 records did not carry the registry or sequence checkpoint.
    R.atomic_json(registry, prior_findings(previous))
    if resume and "wait_seq" not in record and ledger.exists():
        saved = C.load_ledger(str(ledger))
        with R.lock(R.run_dir(ledger) / "state.lock"):
            state, events = R.snapshot(R.run_dir(ledger), saved["run_id"])
        record["wait_seq"] = state["last_seq"]
        record["writer"].setdefault("last_seq", max((event["seq"] for event in events
            if event["attempt_id"] == record["writer"].get("attempt_id") and event["kind"] == "result"), default=0))
    record["paths"]["prior_findings"] = str(registry)
    first_role = record["stage"].split("_", 1)[-1] if resume else "writer"
    for role in ("writer", "reviewer"):
        if resume and first_role in ("summary", "cleanup"):
            continue
        if role == "writer" and first_role == "reviewer":
            continue
        if not resume or role != first_role or record["stage"] in ("allocated", "spawn_" + role):
            record["stage"] = "spawn_" + role
            save()
            kind = record[role]["kind"]
            lane = re.sub(r"[^a-z0-9_-]", "-", args.lane.lower())[:8]
            name = f"{role[0]}-{lane}-r{record['round']}-{uuid.uuid4().hex[:12]}"
            options = ["--write", "--worktree", args.worktree] if role == "writer" else []
            entry = call("spawn.py", "--name", name, "--kind", kind, "--cwd", args.worktree,
                         "--created-file", ledger, *options)
            record[role].update({key: entry.get(key) for key in
                                 ("model", "attempt_id", "report", "status_file", "pane_id")})
            record[role]["deadline"] = time.time() + args.timeout_ms / 1000
            record["stage"] = "deliver_" + role
            save()
        if record["stage"] == "deliver_" + role:
            # A blocked delivery sent no task. Resume reuses the saved attempt
            # but must deliver its original brief before entering the wait stage.
            entry = record[role]
            options = ["--writer"] if role == "writer" else ["--reviewer", "--base", args.base,
                "--branch", args.branch]
            if role == "reviewer" and record["round"] > 1:
                options += ["--prior-findings", registry]
            try:
                call("deliver.py", "--target", entry["pane_id"], "--created-file", ledger,
                     "--attempt-id", entry["attempt_id"], "--task-file", task, *options)
            except Refusal as exc:
                # Once input was accepted, resume waits on that attempt rather
                # than delivering the brief a second time.
                if exc.error.get("prompt_sent"):
                    record["stage"] = "wait_" + role
                if exc.error["code"] == "blocked":
                    exc.error["code"] = "worker_blocked"
                # Delivery recovery reuses this attempt; it is an exit-12
                # pause, never an uncounted recovery from a died controller.
                exc.exit_code = 12
                raise
        record["stage"] = "wait_" + role
        save()
        def checkpoint(seq):
            record["wait_seq"] = seq
            save()
        # The reviewer starts after the writer's last durable batch, not at zero.
        cutoff = record.get("wait_seq", record["writer"].get("last_seq", 0))
        record[role].setdefault("deadline", time.time() + args.timeout_ms / 1000)
        record[role]["last_seq"] = wait(record[role], ledger, cutoff, checkpoint, record[role]["deadline"])
        save()
    record["stage"] = "review_summary"
    save()
    summary = call("review_summary.py", "--report", record["reviewer"]["report"], "--prior-findings", registry)
    record.update(summary, findings=annotate(summary["findings"], previous))
    record["repeats"] = sum("same_theme_as" in finding for finding in record["findings"])
    record["stage"] = "cleanup"
    save()
    record["cleanup"] = call("cleanup.py", "--created-file", ledger)
    record.update(stage="complete", exit_code=EXITS[record["verdict"]])
    save()


def main(argv=None):
    parser = RoundParser(description=__doc__)
    for flag in ("lane", "worktree", "branch", "base", "unit", "row", "round-dir"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--writer-kind", choices=("codex", "claude"), default="codex")
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--resume", action="store_true", help="continue a saved delivery or wait after resolving its question or delivery error")
    recovery.add_argument("--retry", action="store_true", help="retry the latest interrupted/failed round once, preserving its number and commits")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS, help="deadline per writer/reviewer (default 3600000)")
    args = parser.parse_args(argv)
    if args.timeout_ms <= 0:
        parser.error("--timeout-ms must be positive")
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
        assignment(args)  # refuse a missing/non-open row before any worker starts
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
            for index, old in enumerate(previous):
                if any(old[k] != v for k, v in identity.items()):
                    refuse("round_identity", "round directory belongs to a different assignment", "Use its original assignment or a new round directory.")
                if old["stage"] != "complete" and not ((args.resume or args.retry) and index == len(previous) - 1):
                    refuse("round_incomplete", "a prior round is unfinished", "Resolve a question/delivery error with --resume, or retry an interrupted/failed round once with --retry.")
            prior_findings(previous)  # validate history before creating any worker
            if args.resume or args.retry:
                if not previous or previous[-1]["stage"] == "complete":
                    refuse("round_resume", "there is no unfinished round to recover", "Omit recovery flags to start a new round.")
                record = previous.pop()
                number = record["round"]
                if args.resume and (record.get("exit_code") != 12 or record["stage"] not in
                                    ("wait_writer", "wait_reviewer", "deliver_writer", "deliver_reviewer")):
                    refuse("round_resume", "only an exit-12 delivery or wait can resume", "Use --retry once for an interrupted/failed round.")
            else:
                number = len(previous) + 1
            path = directory / f"round-{number}.json"
            if not (args.resume or args.retry):
                record = {**identity, "round": number, "stage": "allocated", "verdict": None,
                      "retry_count": 0, "retries": [],
                      "checks": None, "diffstat": None, "findings": [], "repeats": 0,
                      "writer": {"kind": args.writer_kind, "model": None},
                      "reviewer": {"kind": "claude" if args.writer_kind == "codex" else "codex", "model": None},
                      "paths": {"record": str(path), "directory": str(directory / f"round-{number}")}}
            def save():
                R.atomic_json(path, record)
            if args.retry:
                prepare_retry(args, record, save)
            elif args.resume and record.get("exit_code") == 12:
                # Owner wait time is not worker execution time.
                role = record["stage"].split("_", 1)[1]
                record[role].pop("deadline", None)
            save()
            try:
                run(args, previous, record, save, resume=args.resume or args.retry)
            except Refusal as exc:
                record.update(error=exc.error, exit_code=exc.exit_code)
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
        C.emit_error(VERB, error["code"], error["message"], exit_code=exc.exit_code,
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
