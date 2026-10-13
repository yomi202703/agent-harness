#!/usr/bin/env python3
"""Run one writer -> opposite-family reader round on an existing lane.

Required: --lane --worktree --branch --base --unit --row --round-dir.
--writer-kind defaults to codex; the reviewer is always the other family.
Round numbers are allocated under a lock from contiguous round-<N>.json records.
The open row in the worktree's docs/TODO.jsonl supplies both workers' assignment.
Both briefs name the queue and units, and include all earlier findings and
recorded needs_decision answers. A row carrying `quote` puts its file and
text in both briefs, with the reviewer's duty to raise every change whose
basis is not in it and every citation too vague to decide that
(d-ah-20261007-111159). Caller-written task files are not accepted.
Findings retain review_summary's text in `finding`; `prior` lists R:I references
(1-based indices) at the exact same path and line. Reviewers append the optional
`same_theme_as: R:I <label>` suffix; the validator admits only earlier ids and
the labels left_behind, introduced and moved. `repeats` counts marked findings.
Only a left_behind finding (a recurrence, d-ah-20261010-130955) stops for the
owner: the round completes with exit 13, `left_behind` true, and the next round
in this directory is refused until the owner's decision is passed as
--owner-continue. An introduced or moved repeat is an ordinary finding.

Exit codes: 0 ok; 10 changes-needed; 11 blocking; 12 needs_decision;
13 left_behind (the owner decides); 2 died, exhausted or terminal, with
code/message/next. Persisted stop_state
controls recovery: only an answered needs_decision resumes; only died retries.
Output is one JSON envelope capped at 1024 bytes, overflow at detail_path.
Records are published atomically at allocation and every stage, including errors.
Questions preserve tabs for the caller; only recorded answers are replayed.
Use --resume after the caller records the question's answer with
--resolve-key. Use --retry once for a died round, keeping its number and commits;
a failed retry is exhausted and goes to the owner. Terminal refusals permit
neither recovery flag. Each worker has a 60-minute deadline.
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
import _worker_failure as F
import _worktree as W
import wait_any as A

VERB = "round"
SCRIPTS = Path(__file__).resolve().parent
EXITS = {"ok": 0, "changes-needed": 10, "blocking": 11}
LEFT_BEHIND_EXIT = 13
STOP_STATES = {"needs_decision", "died", "exhausted", "terminal"}
DEFAULT_TIMEOUT_MS = 60 * 60 * 1000


class RoundParser(argparse.ArgumentParser):
    def error(self, message):
        C.emit_error(VERB, "round_usage", message, exit_code=2)


class Refusal(Exception):
    def __init__(self, error, stop_state="terminal", exit_code=None):
        self.error = error
        self.event, self.stop_state, default_exit = F.refusal(error, stop_state)
        self.exit_code = exit_code if exit_code is not None else default_exit
        super().__init__(error["message"])


def refuse(code, message, next_step, stop_state="terminal"):
    raise Refusal({"code": code, "message": message, "next": next_step}, stop_state)


def run_child(script, args):
    """A child script as a process: (exit code, stdout). Tests of logic replace this one function."""
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout


def call(script, *args):
    returncode, stdout = run_child(script, args)
    try:
        out = json.loads(stdout)
        pointer = out.get("detail_path") or out.get("result", {}).get("detail_path")
        if pointer:
            out = R.read_json(pointer)
        if returncode or "error" in out:
            error = out.get("error") or {"code": "child_failed", "message": script,
                                          "next": "Inspect the round record and ledger."}
            raise Refusal(error, F.child_event(error, returncode, script))
        return out["result"]
    except (ValueError, KeyError, TypeError) as exc:
        refuse("child_output", f"{script}: invalid JSON envelope: {exc}",
               "Inspect the round record and child trace before retrying.",
               F.child_event({}, returncode, script))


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


REVIEW_QUOTATION = ("Reviewer: find every change whose basis is not in the row's quotation "
                    "and every citation too vague to decide that, and raise each as a finding.\n")


def quotation(args):
    """The row's quotation and the reviewer's duty toward it, or "" when the
    row carries none. Read apart from assignment, which a caller may replace."""
    queue = Path(args.worktree) / "docs/TODO.jsonl"
    for line in queue.read_text(encoding="utf-8").splitlines():
        row = json.loads(line) if line.strip() else None
        if isinstance(row, dict) and row.get("id") == args.row:
            quote = row.get("quote")
            if not isinstance(quote, dict):
                return ""
            return (f"\nThis row builds the passage it quotes, verbatim, from {quote.get('file')}:\n"
                    + json.dumps(quote, ensure_ascii=False) + "\n" + REVIEW_QUOTATION)
    return ""


def task_text(args, previous, record):
    text = assignment(args) + quotation(args)
    findings = prior_findings(previous)
    if findings:
        text += "\nPrevious round findings:\n" + json.dumps(findings, ensure_ascii=False) + "\n"
    # Durable answers are the only caller-authored addition to an assignment.
    answers = [R.read_json(path) for path in Path(args.round_dir).expanduser().resolve().rglob("answer-*.json")]
    answers.sort(key=lambda a: (a["question_key"], a["sequence"]))
    record["answers"] = [answer for answer in answers if answer.get("question_kind") == "needs_decision"]
    if record["answers"]:
        text += "\nRecorded answers to needs_decision:\n" + "\n\n".join(R.answer_prompt(a) for a in record["answers"]) + "\n"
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
                    refuse("timeout", "worker did not report before its deadline", "Retry this round once with --retry; after that ask the owner.", F.TRANSIENT_FAILURE)
                options = ["--timeout-ms", min(remaining, 30000)]
            batch = call("wait_any.py", "--created-file", ledger, "--after-seq", cutoff, *options)
        checkpoint(batch["last_seq"])
        # Questions survive concurrent report publication and never get answered.
        questions = batch.get("open_questions", [])
        if questions:
            question = next((q for q in questions if q["kind"] == "needs_decision"), questions[0])
            raise Refusal({"code": question["kind"], "message": question["line"],
                           "questions": questions, "ledger": str(ledger)},
                          F.normalize(condition=question["kind"]))
        for event in batch.get("events", []):
            if event["attempt_id"] != entry["attempt_id"]:
                continue
            kind = event["kind"]
            # Closed status questions are historical evidence, not new questions.
            if kind in ("needs_decision", "worker_blocked"):
                continue
            if kind == "blocked":
                raise Refusal({"code": "worker_blocked", "message": str(event["payload"]),
                               "next": "Retry this round once with --retry.",
                               "event": event, "ledger": str(ledger)},
                              event["payload"].get("failure_event") or F.normalize(condition=kind))
            if kind in ("died", "failed", "worker_error"):
                refuse(kind, str(event["payload"]), "Inspect the round ledger and worker before retrying.",
                       event["payload"].get("failure_event") or F.normalize(condition=kind))
        if any(e["kind"] == "result" and e["attempt_id"] == entry["attempt_id"]
               for e in batch.get("events", [])):
            return batch["last_seq"]
        cutoff = batch["last_seq"]
        if batch.get("kind") == "run_complete":
            refuse("missing_result", "run completed without this attempt's result", "Inspect the round ledger.", F.TRANSIENT_FAILURE)


def cleanup_retry(record, ledger):
    # A dead spawn may have published attempts the controller never saved.
    # Retire every tab recorded by this round before starting a replacement.
    # Clean a copy so the active ledger remains available for the new attempt.
    saved = C.load_ledger(ledger)
    retired = Path(record["paths"]["directory"]) / "retry-retired-ledger.json"
    R.atomic_json(retired, saved)
    record["retry_cleanup"] = call("cleanup.py", "--created-file", retired)
    with R.lock(R.run_dir(ledger) / "state.lock"):
        state, _ = R.load(R.run_dir(ledger), saved["run_id"])
        attempts = {R.attempt(entry) for entry in saved["created"]}
        for aid in attempts:
            state["workers"].setdefault(aid, {})["terminal"] = "retired"
        state["open_questions"] = {k: q for k, q in state["open_questions"].items()
                                   if q["attempt_id"] not in attempts}
        R.commit(R.run_dir(ledger), state, [])


def worker_evidence(ledger, entry):
    """Reconcile the worker's report/status before any recovery pane action."""
    saved = C.load_ledger(str(ledger))
    directory = R.run_dir(ledger)
    with R.lock(directory / "state.lock"):
        state, _ = R.load(directory, saved["run_id"])
        worker = state["workers"].get(entry.get("attempt_id"), {})
        # A report published after a death observation still completes the work.
        if entry.get("report") and Path(entry["report"]).is_file() and worker.get("terminal") != "result":
            worker.pop("terminal", None)
        state, events = A.scan(saved, state, 0, observe_panes=False)
        R.commit(directory, state, events)
        state, _ = R.load(directory, saved["run_id"])
    return state


def prepare_retry(args, record, save):
    if record.get("retry_count", 0) >= 1:
        refuse("round_retry_exhausted", "this round has already been retried once",
               "The row goes to the owner; keep this round record and its commits.", F.TRANSIENT_FAILURE)
    ledger = record["paths"].get("ledger")
    if ledger and Path(ledger).exists():
        saved = C.load_ledger(ledger)
        role = record["stage"].split("_", 1)[-1]
        state = worker_evidence(ledger, record.get(role, {}))
        questions = [q for q in state["open_questions"].values() if q["kind"] == "needs_decision"]
        if questions:
            role = next((role for role in ("writer", "reviewer")
                         if record[role].get("attempt_id") == questions[0]["attempt_id"]), None)
            if role is None:
                refuse("round_state", "question names no recorded worker", "Preserve the round for inspection.")
            record["stage"] = "wait_" + role
            raise Refusal({"code": "needs_decision", "message": questions[0]["line"],
                           "questions": questions, "ledger": str(ledger)}, "needs_decision")
        record["wait_seq"] = state["last_seq"]
    record.setdefault("retries", []).append({"stage": record["stage"], "error": record.get("error"),
        "writer": dict(record["writer"]), "reviewer": dict(record["reviewer"]), "at": C.now_iso()})
    record["retry_count"] = 1
    record["stop_state"] = None
    record.pop("exit_code", None)
    save()  # spend the single retry durably before any external action
    if record["stage"] == "allocated":
        record["stage"] = "spawn_writer"
    role = record["stage"].split("_", 1)[-1]
    entry = record.get(role, {})
    if (record["stage"] == "spawn_" + role
            and all(entry.get(k) for k in ("attempt_id", "pane_id", "report"))):
        record["stage"] = "wait_" + role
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
            failure = F.observation(observed)
            worker_evidence(ledger, entry)
            answered = any(a["attempt_id"] == entry["attempt_id"]
                           for a in R.answers(R.run_dir(ledger), saved["run_id"]))
            if entry.get("report") and Path(entry["report"]).is_file():
                record["stage"] = "wait_" + role
            elif failure == F.TERMINAL_REFUSAL:
                raise Refusal({"code": "retry_observation", "message": str(observed["json"])}, failure)
            elif (failure is not None or (status != "working" and not (status and answered))
                  or record.get("error", {}).get("code") == "timeout"):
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
        record["stop_state"] = None
        record.pop("question", None)
        save()  # A controller lost during replay is died, never another answer wait.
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
        elif record["stage"] in ("deliver_" + role, "wait_" + role):
            state = worker_evidence(ledger, record[role])
            if Path(record[role]["report"]).is_file() or state["open_questions"]:
                record["stage"] = "wait_" + role
            elif record["stage"] == "wait_" + role:
                saved = C.load_ledger(str(ledger))
                latest = {a["question_key"]: a for a in R.answers(directory, saved["run_id"])
                          if a["attempt_id"] == record[role]["attempt_id"]}
                for answer in latest.values():
                    state = worker_evidence(ledger, record[role])
                    if Path(record[role]["report"]).is_file() or state["open_questions"]:
                        break
                    call("deliver.py", "--target", record[role]["pane_id"], "--created-file", ledger,
                         "--answer-id", answer["answer_id"])
        if record["stage"] == "deliver_" + role:
            # Only a counted retry can re-enter delivery after a failed send.
            # An answered needs_decision always resumes at the wait stage.
            entry = record[role]
            options = ["--writer"] if role == "writer" else ["--reviewer", "--base", args.base,
                "--branch", args.branch]
            if role == "reviewer" and record["round"] > 1:
                options += ["--prior-findings", registry]
            try:
                call("deliver.py", "--target", entry["pane_id"], "--created-file", ledger,
                     "--attempt-id", entry["attempt_id"], "--task-file", task, *options)
            except Refusal as exc:
                # Acceptance is independent of confirmation. A counted retry
                # can wait on this attempt without delivering its brief again.
                if exc.error.get("prompt_sent"):
                    record["stage"] = "wait_" + role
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
    record.update(stage="complete", stop_state=None,
                  exit_code=LEFT_BEHIND_EXIT if record["left_behind"] else EXITS[record["verdict"]])
    if record["left_behind"]:
        record["next"] = ("A left_behind finding is a recurrence; the owner decides it "
                          "(d-ah-20261010-130955). Run the next round with --owner-continue only on their word.")
    save()


def stop(record, exc):
    exc.stop_state, exc.error, exc.exit_code = F.persist_stop(record, exc.error, exc.event)


def ledger_for(record):
    """A missing ledger is valid only before the first spawn created it."""
    path = record["paths"].get("ledger")
    unspawned = record["stage"] in ("allocated", "spawn_writer") and not record["writer"].get("attempt_id")
    if not path or not Path(path).exists():
        if unspawned and not (Path(record["paths"]["directory"]) / "run-owner.json").exists():
            return None
        refuse("ledger_missing", "the round's ledger is missing", "Preserve the round for inspection.")
    try:
        saved = C.load_ledger(path)
    except (OSError, ValueError) as exc:
        refuse("ledger_invalid", f"round ledger {path}: {exc}", "Preserve the round for inspection.")
    if (not R.is_ledger(saved) or not isinstance(saved["run_id"], str) or not saved["run_id"]
            or any(not isinstance(e, dict) for e in saved["created"])):
        refuse("ledger_invalid", "the round's ledger is corrupt", "Preserve the round for inspection.")
    with R.lock(R.run_dir(path) / "ledger.lock"):
        R.admit_ledger(path, saved)
    return saved


def resume_ready(record):
    question = record["question"]
    directory = Path(record["paths"]["directory"])
    saved = ledger_for(record)
    with R.lock(directory / "state.lock"):
        R.load(directory, saved["run_id"])
    answered = any(a["question_key"] == question["question_key"]
                   and a["question_event"] == question["event_id"]
                   and a["question_kind"] == "needs_decision"
                   for a in R.answers(directory, saved["run_id"]))
    if not answered:
        raise Refusal(record["error"], "needs_decision")


def history(directory):
    """Never replace a missing/corrupt round record with a new allocation."""
    try:
        paths = list(directory.glob("round-*.json"))
        previous = []
        for path in paths:
            try:
                value = R.read_json(path)
                if not isinstance(value, dict) or path.name != f"round-{value['round']}.json":
                    raise ValueError("invalid round record identity")
                previous.append(value)
            except (OSError, ValueError) as exc:
                raise ValueError(f"round record {path}: {exc}") from exc
        previous.sort(key=lambda r: r["round"])
        if [r["round"] for r in previous] != list(range(1, len(previous) + 1)):
            raise ValueError("round records are not contiguous")
        for path in directory.glob("round-*"):
            if path.is_dir() and not (directory / (path.name + ".json")).is_file():
                raise ValueError(f"missing round record for {path.name}")
        stages = {"allocated", "review_summary", "cleanup", "complete"} | {
            f"{step}_{role}" for step in ("spawn", "deliver", "wait") for role in ("writer", "reviewer")}
        for old in previous:
            if not isinstance(old, dict):
                raise ValueError("expected round record object")
            if old["stage"] not in stages or old.get("stop_state") not in STOP_STATES | {None}:
                raise ValueError("invalid round stage or stop_state")
            if old.get("retry_count", 0) not in (0, 1):
                raise ValueError("invalid round retry count")
            if not isinstance(old.get("left_behind", False), bool):
                raise ValueError("invalid round left_behind")
            for key in ("lane", "branch", "base", "unit", "row", "worktree", "writer", "reviewer", "paths", "findings"):
                old[key]
            if not isinstance(old["findings"], list) or not isinstance(old["paths"], dict):
                raise ValueError("invalid round findings or paths")
            for role in ("writer", "reviewer"):
                if not isinstance(old[role], dict) or old[role]["kind"] not in ("codex", "claude"):
                    raise ValueError("invalid round worker")
            for key in ("record", "directory"):
                if not isinstance(old["paths"][key], str):
                    raise ValueError("invalid round path")
            worker_roles = []
            if old["stage"].startswith(("wait_", "deliver_")):
                worker_roles.append(old["stage"].split("_", 1)[1])
            if old["stage"] == "spawn_reviewer":
                worker_roles.append("writer")
            if old["stage"] in ("review_summary", "cleanup", "complete"):
                worker_roles = ["writer", "reviewer"]
            for role in worker_roles:
                if not all(isinstance(old[role][k], str) and old[role][k] for k in ("attempt_id", "pane_id", "report")):
                    raise ValueError("invalid round attempt identity")
            state = old.get("stop_state")
            if state:
                error = old["error"]
                if not isinstance(error, dict) or not all(isinstance(error[k], str) for k in ("code", "message", "next")):
                    raise ValueError("invalid stopped round error")
            if state == "needs_decision":
                question = old["question"]
                if not isinstance(question, dict) or not all(isinstance(question[k], str) for k in ("question_key", "event_id")):
                    raise ValueError("invalid recorded question")
                if old["stage"] not in ("wait_writer", "wait_reviewer"):
                    raise ValueError("needs_decision must be at a worker wait")
            if old["stage"] == "complete" and state is not None:
                raise ValueError("completed round carries a stop state")
        prior_findings(previous)
        return previous
    except (OSError, ValueError, KeyError, TypeError, Refusal) as exc:
        error = exc.error if isinstance(exc, Refusal) else {"code": "round_history", "message": str(exc)}
        failure = {"stop_state": "terminal"}
        refusal = Refusal(error)
        stop(failure, refusal)
        R.atomic_json(directory / "stop.json", failure)
        raise refusal


def drive(args, directory):
    with R.lock(directory / "round.lock", blocking=False):
        failure = R.read_json(directory / "stop.json")
        if failure:
            raise Refusal(failure["error"])
        previous = history(directory)
        identity = dict(lane=args.lane, branch=args.branch, base=args.base, unit=args.unit,
                        row=args.row, worktree=args.worktree)
        for index, old in enumerate(previous):
            if any(old[k] != v for k, v in identity.items()):
                refuse("round_identity", "round directory belongs to a different assignment", "Use its original assignment or a new round directory.")
            if old["stage"] != "complete" and index != len(previous) - 1:
                refuse("round_incomplete", "a prior round is unfinished", "Inspect the round directory.")
        record = previous[-1] if previous and previous[-1]["stage"] != "complete" else None
        recurrence = not record and bool(previous) and previous[-1].get("left_behind") is True
        owner_continue = getattr(args, "owner_continue", False)  # drive() callers may omit the flag
        if recurrence and not owner_continue:
            refuse("round_left_behind", f"round {previous[-1]['round']} found a left_behind recurrence",
                   "The owner decides it; pass --owner-continue only on their word.")
        if owner_continue and not recurrence:
            refuse("round_owner_continue", "there is no left_behind round to continue past",
                   "Omit --owner-continue.")
        if record:
            path = directory / f"round-{record['round']}.json"
            def save():
                R.atomic_json(path, record)
            if record.get("stop_state") in ("terminal", "exhausted"):
                raise Refusal(record["error"], record["stop_state"])
            try:
                ledger_for(record)
                # Holding the lock proves the previous controller is gone. A
                # missing exit is never an answer wait, even after a retry.
                if "exit_code" not in record:
                    stop(record, Refusal({"code": "controller_died", "message": "the controller stopped without recording an outcome"}, F.TRANSIENT_FAILURE))
                    save()
                elif record.get("stop_state") == "died" and record.get("retry_count", 0) >= 1:
                    stop(record, Refusal(record["error"], F.child_event(record["error"])))
                    save()
                elif record.get("stop_state") is None:
                    # Migrate old records once; recovery thereafter uses state.
                    questions = record.get("error", {}).get("questions", [])
                    state = F.NEEDS_DECISION if any(q["kind"] == "needs_decision" for q in questions) else F.TRANSIENT_FAILURE
                    stop(record, Refusal(record.get("error") or {"code": "controller_died", "message": "legacy interrupted round"}, state))
                    save()
            except R.RunIdentityMismatch as exc:
                refusal = Refusal({"code": "run_identity_mismatch", "message": str(exc)})
                stop(record, refusal)
                save()
                raise refusal
            except (OSError, ValueError, KeyError, TypeError) as exc:
                refusal = Refusal({"code": "round_state", "message": str(exc)})
                stop(record, refusal)
                save()
                raise refusal
            except Refusal as exc:
                stop(record, exc)
                save()
                raise
            state = record["stop_state"]
            if state in ("exhausted", "terminal"):
                raise Refusal(record["error"], state)
            code = message = None
            if not (args.resume or args.retry):
                code, message = "round_incomplete", "a prior round is unfinished"
            elif args.resume and state != "needs_decision":
                code, message = "round_resume", "only needs_decision with a recorded answer can resume"
            elif args.retry and state != "died":
                code, message = "round_retry_question", "needs_decision must be answered before --resume"
            if code:
                raise Refusal({"code": code, "message": message, "next": record["error"]["next"]},
                              state, exit_code=2)
            previous.pop()
        else:
            if args.resume or args.retry:
                refuse("round_resume", "there is no unfinished round to recover", "Omit recovery flags to start a new round.")
            number = len(previous) + 1
            path = directory / f"round-{number}.json"
            record = {**identity, "round": number, "stage": "allocated", "stop_state": None, "verdict": None,
                      "retry_count": 0, "retries": [], "checks": None, "diffstat": None, "findings": [], "repeats": 0,
                      "left_behind": False, **({"owner_continued": previous[-1]["round"]} if recurrence else {}),
                      "writer": {"kind": args.writer_kind, "model": None},
                      "reviewer": {"kind": "claude" if args.writer_kind == "codex" else "codex", "model": None},
                      "paths": {"record": str(path), "directory": str(directory / f"round-{number}")}}
            def save():
                R.atomic_json(path, record)
        try:
            if args.retry:
                prepare_retry(args, record, save)
            elif args.resume:
                resume_ready(record)
                role = record["stage"].split("_", 1)[1]
                record[role].pop("deadline", None)
            save()
            run(args, previous, record, save, resume=args.resume or args.retry)
        except Refusal as exc:
            stop(record, exc)
            save()
            exc.error = {**exc.error, "round": record}
            raise
        except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
            refusal = Refusal({"code": "round_error", "message": str(exc)},
                              F.exception_event(exc))
            stop(record, refusal)
            save()
            refusal.error = {**refusal.error, "round": record}
            raise refusal
        return record


def main(argv=None):
    parser = RoundParser(description=__doc__)
    for flag in ("lane", "worktree", "branch", "base", "unit", "row", "round-dir"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--writer-kind", choices=("codex", "claude"), default="codex")
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--resume", action="store_true", help="resume needs_decision after its keyed answer was recorded")
    recovery.add_argument("--retry", action="store_true", help="retry a died round once, preserving its number and commits")
    recovery.add_argument("--owner-continue", action="store_true",
                          help="start the round after a left_behind round, on the owner's decision")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS, help="deadline per writer/reviewer (default 3600000)")
    args = parser.parse_args(argv)
    if args.timeout_ms <= 0:
        parser.error("--timeout-ms must be positive")
    try:
        if os.environ.get("HERDR_ENV") != "1":
            refuse("not_in_herdr", "HERDR_ENV is not 1", "Run inside a herdr pane.")
        args.worktree = str(Path(args.worktree).expanduser().resolve())
        if W.branch_of(Path(args.worktree)) != args.branch:
            refuse("branch_mismatch", "worktree is not on the given branch", "Pass the lane's checked-out branch.")
        args.base = W.git(args.worktree, "rev-parse", "--verify", args.base + "^{commit}").stdout.strip()
        if W.git(args.worktree, "merge-base", "--is-ancestor", args.base, "HEAD", check=False).returncode:
            refuse("base_mismatch", "base is not an ancestor of the lane", "Pass the lane's base commit.")
        assignment(args)
        directory = Path(args.round_dir).expanduser().resolve()
        directory.mkdir(parents=True, exist_ok=True)
        C.set_trace_path(str(directory / "round.json"))
        C.begin()
        record = drive(args, directory)
        print(C.output_line({"id": "herdr-ops:round", "result": record}, VERB), end="")
        raise SystemExit(record["exit_code"])
    except R.LockBusy:
        C.emit_error(VERB, "round_busy", "another command holds the round lock", exit_code=2,
                     extra={"next": "Keep the running round; inspect its record."})
    except Refusal as exc:
        error = exc.error
        C.emit_error(VERB, error["code"], error["message"], exit_code=exc.exit_code,
                     extra={**error, "stop_state": exc.stop_state})
    except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
        C.emit_error(VERB, "round_error", str(exc), exit_code=2,
                     extra={"next": "Inspect the round record and ledger.", "stop_state": "terminal"})


if __name__ == "__main__":
    main()
