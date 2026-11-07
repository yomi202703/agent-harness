#!/usr/bin/env python3
"""Run one round of the writer-once, fixing-reviewer loop on an existing lane.

d-ah-20261010-161500 (R1 to R8) as amended by d-ah-20261013-124703. The loop
round is --round-offset plus the directory's round number. Loop round 1
spawns a writer on the row; every round then spawns a fixing reviewer as a
writer in the lane worktree, only after the previous pane is closed, handed
the previous round's open items. No round after the first spawns a writer.
The read-only outside check (outside_check.py: bare Opus in odd loop rounds,
a shell-less Codex in even ones) then judges the reviewer's last commit; a check
with no findings is repeated there by the other family. The row's
acceptance runs on that same commit. A round's open items are the outside
findings, each failing acceptance test with its output, and every finding the
reviewer reported unfixed; they go to the next round's reviewer. Done (exit 0)
only when, on one commit with a clean worktree, both families' outside checks
completed with no findings, acceptance passed and no item is open. An outside check
that did not complete or cannot be read stops the round with stop_state died,
or infrastructure_hold when it overlaps a recorded outage or sleep, and spends
no round: --retry resumes at the outside check on the same record.

After exit 0, --rejoin-main COMMIT starts another fixing-reviewer round in
the same directory. Its generated task asks the reviewer to merge that main
commit, resolve conflicts and pass earlier overlapping rows' acceptance.
The rejoin requirement persists through later rounds until the commit is an
ancestor of the judged head; its acceptance entries join the usual checks.

Required: --lane --worktree --branch --base --row --round-dir.
V3 dispatch uses the Spec brief and acceptance adapter, validates the bound
lane, and queues a LANDING request on main after a clean completed review.
--unit and the row admission gate apply only to legacy/v2 rows.
--writer-kind defaults to codex; the reviewer is always the other family.
Round numbers are allocated under a lock from contiguous round-<N>.json records.
The open row in the worktree's docs/TODO.jsonl supplies both workers' assignment.
Spec rows name the Spec as the sole implementation instruction. Legacy/v2
briefs name the queue and units. Both include unclosed earlier findings and
recorded needs_decision answers. A legacy row carrying `quote` puts its file and
text in both briefs, with the reviewer's duty to raise every change whose
basis is not in it and every citation too vague to decide that
(d-ah-20261007-111159). Caller-written task files are not accepted.
Findings retain review_summary's text in `finding`; `prior` lists R:I references
(1-based indices) at the exact same path and line. Reviewers append the optional
`same_theme_as: R:I <label>` suffix; the validator admits only earlier ids and
the labels left_behind, introduced and moved. `repeats` counts marked findings.
A failing acceptance test that was handed to this round is labelled
left_behind by the script. Ids are <loop round>:<index> over the open items.
An item is followed to its root through left_behind and moved marks. Each left_behind on a root goes to the orchestrator (exit 14): the next round
is refused until the session passes --approach-brief FILE, a JSON array of
handed item ids and verbatim quotations from any file tracked at the lane's base,
or the owner's own words as {item_id, owner_words} (owner, 2026-10-29)
(d-ah-20261017-022706, superseded by d-ah-20261017-183604; a split or a proposed decision change happens outside
this script and starts no writer). Repeated left_behind on the same root uses
the same session approach-brief requirement. The owner decides Spec changes, undelegated
acts and landing. An introduced or moved repeat is an ordinary open item.

Exit codes: 0 done; 10 open items; 11 open items with a blocking one;
12 needs_decision or blocked; 14 left_behind for the orchestrator; 2 died,
infrastructure_hold, exhausted or terminal, with code/message/next. Persisted
stop_state controls recovery: only an answered needs_decision or an externally
resolved blocked worker resumes; only died and infrastructure_hold retry, and an
infrastructure_hold retry spends no counted retry.
Output is one JSON envelope capped at 1024 bytes, overflow at detail_path.
Records are published atomically at allocation and every stage, including errors.
Questions preserve tabs for the caller; only recorded answers are replayed.
Use --resume after the caller records the question's answer with
--resolve-key. Use --retry once for a died round, keeping its number and commits, and for an
infrastructure_hold round without spending that retry; a failed retry is
exhausted and the session handles it. Use --resume for a blocked worker once its
input or approval was given outside this script. Terminal refusals permit
neither recovery flag; after resolving the cause, a plain call closes the stopped
round's tabs and starts the next round in the same directory. Each worker has a 60-minute deadline.
Completed reviews clean up only that round's ledger tabs, never the worktree.
Nothing lands a branch.

Example (reuse the round directory for subsequent rounds):
  python3 round.py --lane LANE --worktree WORKTREE --branch BRANCH --base BASE_COMMIT --row ROW --round-dir RUN
For parallel assignments or recovery outside a completed round, use
spawn.py / deliver.py / wait_any.py / cleanup.py; see reference/ops/multiwait.md.
wait_report.py is diagnostic only. On restart, inspect pending.py first and
read reference/ops/mid-task-restart.md before choosing recovery.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
import uuid

import _common as C
import _run_state as R
import _reports as P
import _worker_failure as F
import _worktree as W
import _spec as S
import wait_any as A

VERB = "round"
SCRIPTS = Path(__file__).resolve().parent
EXITS = {"ok": 0, "changes-needed": 10, "blocking": 11}
ORCHESTRATOR_EXIT = 14
STOP_STATES = set(F.NEXT)
DEFAULT_TIMEOUT_MS = 60 * 60 * 1000
ACCEPTANCE_TIMEOUT_MS = 10 * 60 * 1000
OUTSIDE_TIMEOUT_MS = 30 * 60 * 1000
LEGACY_ROLES = ["writer", "reviewer"]
# Stages after the workers; resuming at one spawns nobody.
AFTER_WORKERS = ("review_summary", "outside_check", "acceptance_run", "cleanup")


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
    since = time.time()
    returncode, stdout = run_child(script, args)
    try:
        out = json.loads(stdout)
        pointer = out.get("detail_path") or out.get("result", {}).get("detail_path")
        if pointer:
            out = R.read_json(pointer)
        if returncode or "error" in out:
            error = out.get("error") or {"code": "child_failed", "message": script,
                                          "next": "Inspect the round record and ledger."}
            event = F.child_event(error, returncode, script)
            # An answer the child received and judged unusable is its own
            # failure even when an outage or sleep fell elsewhere in its run.
            if (event in (F.WORKER_GONE, F.TRANSIENT_FAILURE) and not error.get("answered")
                    and F.held(since, settle=True)):
                error = {**error, "observed_failure": event, "since": since,
                         "observed_at": time.time(), **F.fields(F.INFRASTRUCTURE_HELD)}
                event = F.INFRASTRUCTURE_HELD
            raise Refusal(error, event)
        return out["result"]
    except (ValueError, KeyError, TypeError) as exc:
        refuse("child_output", f"{script}: invalid JSON envelope: {exc}",
               "Inspect the round record and child trace before retrying.",
               F.child_event({}, returncode, script))


def located(finding):
    match = (re.fullmatch(r"- \[(?:blocking|minor)\] (\S+):([1-9][0-9]*) \S.*", finding)
             if isinstance(finding, str) else None)
    return match.groups() if match else None


def location(finding):
    where = located(finding)
    if where is None:
        refuse("round_history", "a saved finding has an invalid location",
               "Repair the round record's finding shape before continuing.")
    return where


def loop_round(record):
    return record.get("loop_round", record["round"])


def roles(record):
    return record.get("roles", LEGACY_ROLES)


def items_of(record):
    """A round's open items; a record before the outside check has its findings."""
    return record["open_items"] if isinstance(record.get("open_items"), list) else record["findings"]


ITEM_KEYS = ("source", "test", "output", "same_theme_as", "label")
UNLOCATED = ("acceptance", "worktree", "verdict", "rejoin")


def prior_findings(previous, include_closed=False):
    """Earlier items with stable ids, excluding explicitly closed defects.

    History stays intact on disk for ancestry and recurrence accounting.
    Closing a repeated/moved item also retires its earlier occurrences from
    briefs and registries (d-ah-20261016-190818).
    """
    rows = []
    for record in previous:
        for index, old in enumerate(items_of(record), 1):
            item = {"finding": old} if isinstance(old, str) else old
            text = item.get("finding")
            if item.get("source") in UNLOCATED:
                if not isinstance(text, str) or not text.strip():
                    refuse("round_history", "a saved open item has no text",
                           "Repair the round record's item shape before continuing.")
            else:
                location(text)  # refuse malformed history even when the new review has no findings
            row = {"id": f"{loop_round(record)}:{index}", "finding": text}
            row.update({key: item[key] for key in ITEM_KEYS if key in item})
            rows.append(row)
    if include_closed:
        return rows
    closed_roots = set()
    for record in previous:
        closed_roots.update(root_of(item["id"], rows) for item in record.get("closed_items", []))
        # A fresh confirmation (including a failing acceptance test) overrides
        # a closure of that defect in the same round or an earlier one.
        closed_roots.difference_update(root_of(f"{loop_round(record)}:{index}", rows)
                                       for index, _ in enumerate(items_of(record), 1))
    return [row for row in rows if root_of(row["id"], rows) not in closed_roots]


def annotate(findings, previous):
    rows = [row for row in prior_findings(previous, include_closed=True) if located(row["finding"])]
    return [{**finding, "prior": [row["id"] for row in rows
             if location(row["finding"]) == location(finding["finding"])]} for finding in findings]


def root_of(item_id, rows):
    """Follow left_behind and moved marks back to the item they repeat."""
    return C.finding_root(item_id, rows)


def row_of(args):
    queue = Path(args.worktree) / "docs/TODO.jsonl"
    rows = [json.loads(line) for line in queue.read_text(encoding="utf-8").splitlines() if line.strip()]
    return next(row for row in rows if isinstance(row, dict) and row.get("id") == args.row)


def main_status(worktree, identity, status, stopped=()):
    """The row's status on main, which owns the queue; the lane copy otherwise.

    A lane that merged main while its landing was pending holds that wait
    in its copy after main withdrew it, so the copy alone would refuse an
    open row. An answered LANDING cannot be withdrawn, so one requested by
    a round of this directory that then stopped terminal (in `stopped`) no
    longer holds the row out of open when no other owner input is pending.
    """
    def lines(name):
        shown = subprocess.run(["git", "-C", str(worktree), "show", f"{S.V3.main_ref(Path(worktree))}:{name}"],
                               capture_output=True, text=True)
        rows = []
        for line in shown.stdout.splitlines() if not shown.returncode else []:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return shown.returncode, rows
    missing, rows = lines("docs/TODO.jsonl")
    if missing:
        return status
    status = next((row.get("status") for row in rows if row.get("id") == identity), status)
    if status == "waiting_owner":
        inputs = [i for i in lines("docs/human-input.jsonl")[1] if identity in i.get("rows", [])
                  and i.get("type") in ("LANDING", "IRREVERSIBLE", "RECURRENCE")]
        if (not any(i.get("status") == "pending" for i in inputs)
                and any(i.get("type") == "LANDING" and i.get("status") == "answered"
                        and i.get("id") in stopped for i in inputs)):
            return "open"
    return status


def landing_stops(round_dir):
    """LANDING ids requested by rounds in round_dir that then stopped terminal."""
    ids = set()
    for path in Path(round_dir).expanduser().glob("round-*.json") if round_dir else []:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("stop_state") == "terminal":
            ids.add((record.get("human_input") or {}).get("id"))
    ids.discard(None)
    return ids


def assignment(args):
    queue = Path(args.worktree) / "docs/TODO.jsonl"
    rows = [json.loads(line) for line in queue.read_text(encoding="utf-8").splitlines() if line.strip()]
    if any(not isinstance(row, dict) for row in rows):
        refuse("round_row", "queue contains a non-object row", "Repair the queue before retrying.")
    matches = [row for row in rows if row.get("id") == args.row]
    if len(matches) != 1:
        refuse("round_row", "row id must identify exactly one TODO row", "Pass an existing row id.")
    row = matches[0]
    if main_status(args.worktree, args.row, row.get("status"), landing_stops(getattr(args, "round_dir", None))) != "open":
        refuse("round_row", "row status must be open", "Work an open row.")
    if "spec" in row:
        S.V3.validate_lane(Path(args.worktree), args.lane, *S.V3.load(Path(args.worktree)))
        return S.V3.worker_brief(Path(args.worktree), args.row)
    if row.get("decision") != args.unit:
        refuse("round_row", "row does not name the supplied unit", "Pass the row's decision unit.")
    if not (queue.parent / "decisions/units" / f"{args.unit}.md").is_file():
        refuse("round_unit", "row decision unit does not exist", "Restore the admitted unit before dispatch.")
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
            if "spec" in row:
                return ("\nReviewer: judge changes against the Spec's Scope and Non-goals, including "
                        "edits to the Spec itself even when Owned paths includes docs/specs/**. "
                        "Workers may update Execution notes, not adopt new requirements.\n")
            quote = row.get("quote")
            if not isinstance(quote, dict):
                return ""
            return (f"\nThis row builds the passage it quotes, verbatim, from {quote.get('file')}:\n"
                    + json.dumps(quote, ensure_ascii=False) + "\n" + REVIEW_QUOTATION)
    return ""


def handed_items(previous, record):
    """The previous loop round's open items, which this round's reviewer is handed."""
    rows = prior_findings(previous)  # includes history injected by a controller
    if not rows:
        return []
    handing = loop_round(record) - 1
    # A round that stopped terminal before its review has no items of its own;
    # the round before it still hands over its open items.
    for old in reversed(previous):
        if loop_round(old) == handing and old.get("stop_state") == "terminal" and not items_of(old):
            handing -= 1
    prefix = f"{handing}:"
    return [row for row in rows if row["id"].startswith(prefix)]


def approach_entries(args, entries, previous, record):
    """d-ah-20261017-022706, superseded by d-ah-20261017-183604: a handed id and one sourced quotation per entry."""
    try:
        if not isinstance(entries, list) or not entries:
            raise ValueError("the approach brief must be a non-empty JSON array")
        handed = {item["id"] for item in handed_items(previous, record)}
        sources = C.quotation_sources(args.worktree, args.base)
        for entry in entries:
            # The owner's own words stand in for a quotation (owner, 2026-10-29: 「GO」).
            if not isinstance(entry, dict) or set(entry) not in ({"item_id", "quote"}, {"item_id", "owner_words"}):
                raise ValueError("each approach entry needs only item_id and quote, or item_id and owner_words")
            if not isinstance(entry["item_id"], str) or entry["item_id"] not in handed:
                raise ValueError("item_id must name an item handed to this reviewer")
            if "owner_words" in entry:
                if not isinstance(entry["owner_words"], str) or not entry["owner_words"].strip():
                    raise ValueError("owner_words must be the owner's non-empty words")
                continue
            quote = entry["quote"]
            if (not isinstance(quote, dict) or set(quote) != {"file", "text"}
                    or not isinstance(quote["file"], str)):
                raise ValueError("quote needs only file and text")
            C.require_quotation(quote["text"], sources, quote["file"])
        return entries
    except (OSError, ValueError, TypeError) as exc:
        refuse("round_approach_brief", str(exc),
               "Use a JSON array of {item_id, quote: {file, text}} from files tracked at the lane's base commit; "
               "if no quotation answers the item, ask the owner and pass {item_id, owner_words}.")


def task_text(args, previous, record):
    text = assignment(args) + quotation(args)
    rejoin = latest_rejoin(previous, record)
    if rejoin and not joined_main(args.worktree, rejoin["main"], head_of(args.worktree)):
        text += ("\nRejoin main in this lane worktree: merge commit " + rejoin["main"]
                 + ", resolve any conflict, make the named earlier acceptance entries pass "
                 "within the row's requirements, and commit. Then run the usual review and checks. "
                 "This task authorizes that merge into the lane despite the generic worker no-merge wording; "
                 "landing on main remains the owner's act. "
                 "Do not rebase, discard work or change another row's contract.\n"
                 + json.dumps(rejoin, ensure_ascii=False) + "\n")
    findings = prior_findings(previous)
    if findings:
        text += "\nUnclosed previous round findings (verify on the current branch):\n" + json.dumps(findings, ensure_ascii=False) + "\n"
    handed = handed_items(previous, record)
    if handed:
        text += ("\nOpen items handed to this round's reviewer (outside findings, failing acceptance tests "
                 "with their output, findings reported unfixed). Verify each on the current branch. "
                 "Close it as fixed, already resolved, wrong or out of scope with a one-line reason "
                 "(`closed: <id> <disposition>: <reason>`). Use `same_theme_as: <id> left_behind` "
                 "only when you confirm the defect is still there:\n"
                 + json.dumps(handed, ensure_ascii=False) + "\n")
    change = record.get("approach_change")
    if change:
        entries = approach_entries(args, change.get("entries"), previous, record)
        text += (f"\nThe orchestrator changed the approach after loop round {change['after_round']}'s "
                 "left_behind. Quotations, or the owner's own words, for the handed items:\n"
                 + json.dumps(entries, ensure_ascii=False) + "\n")
    # Durable answers are the only caller-authored addition to an assignment.
    answers = [R.read_json(path) for path in Path(args.round_dir).expanduser().resolve().rglob("answer-*.json")]
    answers.sort(key=lambda a: (a["question_key"], a["sequence"]))
    record["answers"] = [answer for answer in answers if answer.get("question_kind") == "needs_decision"]
    for answer in record["answers"]:
        if not answer["answer"].startswith(C.OWNER_WORDS):
            try:
                C.bounded_answer(answer["answer"], {"cwd": args.worktree, "task_id": args.row,
                                                     "quotation_base": args.base})
            except (OSError, ValueError, TypeError) as exc:
                refuse("answer_not_quoted", str(exc), C.NEXT["answer_not_quoted"])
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
                now = time.time()
                since = entry.get("work_started_at", now)
                remaining = int((deadline + F.excluded(since, now) - now) * 1000)
                if remaining <= 0:
                    # A sleep is recorded only at the first observation after
                    # wake, and an outage only when confirmed with a backdated
                    # start; either may still extend this deadline.
                    F.held(since, now, settle=True)
                    now = time.time()
                    remaining = int((deadline + F.excluded(since, now) - now) * 1000)
                    if remaining <= 0 and F.confirming(now):
                        remaining = 30000
                if remaining <= 0:
                    refuse("timeout", "worker did not report before its deadline", "Retry this round once with --retry; after that the session handles the exhausted row.", F.INFRASTRUCTURE_HELD if F.active(now) else F.TRANSIENT_FAILURE)
                options = ["--timeout-ms", min(remaining, 30000)]
            batch = call("wait_any.py", "--created-file", ledger, "--after-seq", cutoff, *options)
        checkpoint(batch["last_seq"])
        # Questions survive concurrent report publication and never get answered.
        questions = batch.get("open_questions", [])
        if questions:
            question = next((q for q in questions if q["kind"] == "needs_decision"), questions[0])
            # A worker's own `blocked:` status line keeps the died policy; only a
            # herdr `blocked` agent stops as blocked for external input or approval.
            raise Refusal({"code": question["kind"], "message": question["line"],
                           "questions": questions, "ledger": str(ledger)},
                          F.NEEDS_DECISION if question["kind"] == "needs_decision" else F.TRANSIENT_FAILURE)
        for event in batch.get("events", []):
            if event["attempt_id"] != entry["attempt_id"]:
                continue
            kind = event["kind"]
            # Closed status questions are historical evidence, not new questions.
            if kind in ("needs_decision", "worker_blocked"):
                continue
            if kind == "infrastructure_hold":
                if event["payload"].get("code") == "reboot_recovery":
                    raise Refusal({"code": "reboot_recovery", "message": "worker identity requires reboot recovery"}, F.INFRASTRUCTURE_HELD)
                # The attempt stays live: wait_any rechecks its report and pane,
                # and ends it as a held `died` only if it is still gone after recovery.
                continue
            if kind == "blocked":
                raise Refusal({"code": "worker_blocked", "message": str(event["payload"]),
                               "next": "Resolve the worker's input or approval externally, then --resume.",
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
    # The retry replaces these workers, so their unfinished state is dropped on purpose.
    record["retry_cleanup"] = call("cleanup.py", "--created-file", retired, "--discard-unfinished")
    with R.lock(R.run_dir(ledger) / "state.lock"):
        state, _ = R.load(R.run_dir(ledger), saved["run_id"])
        attempts = {R.attempt(entry) for entry in saved["created"]}
        for aid in attempts:
            state["workers"].setdefault(aid, {})["terminal"] = "retired"
        state["open_questions"] = {k: q for k, q in state["open_questions"].items()
                                   if q["attempt_id"] not in attempts}
        R.commit(R.run_dir(ledger), state, [])


def ledger_entry(ledger, entry):
    saved = C.load_ledger(str(ledger)) or {}
    matches = [e for e in saved.get("created", []) if e.get("attempt_id") == entry.get("attempt_id")]
    return matches[0] if len(matches) == 1 else None


def stale_pane(ledger, entry):
    """A pane id recorded before a reboot may now name another worker."""
    bound = ledger_entry(ledger, entry)
    return bool(bound) and P.predates_reboot(bound)


def completed_report(ledger, entry, observed=None):
    bound = ledger_entry(ledger, entry)
    return bool(bound) and P.complete(bound, observed)


def published_report(ledger, entry):
    """A report the worker has published, sealed or not: its work is finished.

    Resume never re-sends answers to it; the wait stage seals it on its live
    bound agent or on its gone worker (G7).
    """
    bound = ledger_entry(ledger, entry)
    return bool(bound) and P.prepared(bound)


def sealable_report(ledger, entry, observed):
    """A published report whose bound agent is still there, holding a finished response.

    Sealing needs the controller's observation of that response, which a dead
    controller never made; the wait stage seals it instead of respawning. A
    report whose worker has gone is sealed by complete() on that observation.
    """
    bound = ledger_entry(ledger, entry)
    if not bound or not P.prepared(bound) or not observed or observed.get("exit") != 0:
        return False
    result = (observed.get("json") or {}).get("result")
    agent = result.get("agent") if isinstance(result, dict) else None
    return (isinstance(agent, dict) and agent.get("agent_status") in ("done", "idle")
            and P.matches_agent(bound, agent))


def worker_evidence(ledger, entry, observed=None):
    """Reconcile the worker's report/status before any recovery pane action."""
    saved = C.load_ledger(str(ledger))
    directory = R.run_dir(ledger)
    with R.lock(directory / "state.lock"):
        state, _ = R.load(directory, saved["run_id"])
        worker = state["workers"].get(entry.get("attempt_id"), {})
        # A sealed report, or one its live bound agent can still seal, outlasts
        # an earlier death observation.
        if ((completed_report(ledger, entry) or sealable_report(ledger, entry, observed))
                and worker.get("terminal") != "result"):
            worker.pop("terminal", None)
        state, events = A.scan(saved, state, 0, observe_panes=False)
        R.commit(directory, state, events)
        state, _ = R.load(directory, saved["run_id"])
    return state


def worker_role(stage):
    """The worker a spawn, deliver or wait stage names; None for any other stage."""
    step, _, role = stage.partition("_")
    return role if step in ("spawn", "deliver", "wait") and role in ("writer", "reviewer") else None


def dispatch_name_key(record):
    return f"dispatch_name_{record.get('retry_count', 0)}"


# Process and launch evidence that names one boot's processes.
BOOT_LOCAL_KEYS = ("start_pid", "shell_pid", "launch_line", "launch_script", "agent_argv")


def reboot_events(record, saved):
    events = P.recorded_reboots()
    if record.get("boot_id"):
        # Follow identifiers as well as timestamps: wall clocks can step at boot.
        boot = record["boot_id"]
        crossed = []
        for event in events:
            if event["previous_boot_id"] == boot:
                crossed.append(event)
                boot = event["boot_id"]
        current = P.current_boot_id()
        if current and current != boot:
            # The monitor is optional: a boot change it did not record is still a reboot.
            crossed.append({"at": C.now_iso(), "previous_boot_id": boot, "boot_id": current,
                            "source": "boot_id"})
        return crossed
    began = record.get("boot_observed_at") or (saved or {}).get("started_at")
    if not began:
        began = _dt.datetime.fromtimestamp(Path(record["paths"]["record"]).stat().st_mtime,
                                          _dt.timezone.utc).isoformat()
    monitor = F.infrastructure()
    return [event for event in events if monitor.timestamp(event["at"]) >= monitor.timestamp(began)]


def reboot_hold(record, save, message):
    refusal = Refusal({"code": "reboot_recovery", "message": message,
                       "observed_at": _dt.datetime.now(_dt.timezone.utc).isoformat()}, F.INFRASTRUCTURE_HELD)
    stop(record, refusal)
    save()
    raise refusal


def release_resting(record, save, boot):
    """A round that had already stopped before the reboot keeps its own stop and retry."""
    resting = record["reboot_recovery"].pop("resting")
    record.update(stop_state=resting["stop_state"], error=resting["error"],
                  boot_id=boot, boot_observed_at=C.now_iso())
    record["reboot_recovery"].update(pending=False, recovered_at=C.now_iso())
    save()
    return False


def recover_reboot(record, save):
    """Read-only herdr recovery: never spawn, deliver, replay an answer or rerun a tool.

    Returns False when the round instead continues its own normal retry."""
    recovery = record["reboot_recovery"]
    boot = recovery["events"][-1]["boot_id"]
    path = record["paths"].get("ledger")
    if not path or not Path(path).exists():
        if recovery.get("resting"):
            return release_resting(record, save, boot)
        reboot_hold(record, save, "reboot interrupted allocation; the round needs recovery")
    inventory = C.run_herdr(["agent", "list"], 30)
    agents = (inventory.get("json", {}).get("result") or {}).get("agents")
    if inventory.get("exit") != 0 or not isinstance(agents, list):
        reboot_hold(record, save, "restored session inventory is unavailable; no work resent")
    with R.lock(R.run_dir(path) / "ledger.lock"):
        saved = C.load_ledger(path)
        restored_workspaces = []
        for entry in saved["created"]:
            if not P.predates_reboot(entry) and not entry.get("restored_session"):
                continue
            # Keep obsolete evidence for inspection, but remove it from every
            # active process/launch consumer, including cleanup and report checks.
            old = {key: entry.pop(key) for key in BOOT_LOCAL_KEYS if key in entry}
            entry.setdefault("pre_reboot_process", old)
            entry["recovery_required"] = True
            Path(entry["report"] + ".settled.json").unlink(missing_ok=True)
            session = P.saved_session(entry)
            matches = [agent for agent in agents if session and P.session_identity(agent) == session
                       and agent.get("pane_id") and agent.get("tab_id")
                       and agent.get("agent_status") not in F.DEAD_STATUSES]
            owners = [e for e in saved["created"] if session and P.saved_session(e) == session]
            if len(matches) == len(owners) == 1:
                agent = matches[0]
                entry.update(pane_id=agent["pane_id"], tab_id=agent["tab_id"], boot_id=boot,
                             agent_session=session, restored_session=session, recovery_required=False,
                             spawn_state="running", started=True)
                entry["workspace_id"] = agent.get("workspace_id")
                restored_workspaces.append(agent.get("workspace_id"))
                entry.pop("reboot_detached", None)
            elif P.complete(entry):
                # A sealed result needs no restored process. Its old pane may
                # now belong to somebody else, so cleanup must not close it.
                entry["reboot_detached"] = True
        if restored_workspaces:
            saved["workspace"] = (restored_workspaces[0] if restored_workspaces[0]
                                  and len(set(restored_workspaces)) == 1 else None)
        C.write_ledger(path, saved)
    for role in roles(record):
        current = record[role]
        entries = [e for e in saved["created"] if e.get("attempt_id") == current.get("attempt_id")]
        if len(entries) == 1:
            for key in BOOT_LOCAL_KEYS:
                current.pop(key, None)
            for key in ("pane_id", "tab_id", "agent_session", "restored_session", "boot_id"):
                if key in entries[0]:
                    current[key] = entries[0][key]
    save()
    role = worker_role(record["stage"])
    if record["stage"] == "pane_close":
        role = "writer"
    entry = ledger_entry(path, record.get(role) or {}) if role else None
    unrestored = not entry or (not P.complete(entry) and (entry.get("recovery_required") or not entry.get("restored_session")))
    resting = recovery.get("resting")
    if resting and (role is None or unrestored and resting["stop_state"] == "died"):
        # No worker to rebind, or one the controller had already given up on
        # before the reboot: the round's own retry replaces it. Its pre-reboot
        # tabs may now belong to other workers, so cleanup leaves them open.
        with R.lock(R.run_dir(path) / "ledger.lock"):
            saved = C.load_ledger(path)
            for stale in saved["created"]:
                if stale.get("recovery_required"):
                    stale["reboot_detached"] = True
            C.write_ledger(path, saved)
        if resting["stop_state"] == "died":
            # The shutdown itself may have killed that worker: its replacement
            # spends no normal retry (Scope item 5).
            recovery["unspent_retry"] = True
        return release_resting(record, save, boot)
    if unrestored:
        reboot_hold(record, save, "round needs recovery: no unique restored session, or an interrupted tool stage; no work resent")
    if not P.complete(entry):
        matches = [agent for agent in agents if P.matches_agent(entry, agent)]
        with R.lock(R.run_dir(path) / "state.lock"):
            state, _ = R.snapshot(R.run_dir(path), saved["run_id"])
        # A worker that ended its turn on an unanswered question was not interrupted:
        # its wait stage reports the question again and the answer takes its normal path.
        # A question written before any post-reboot scan is still unread; peek
        # with a copied cursor so the wait stage ingests it as usual.
        cursor = state["workers"].get(entry["attempt_id"], {}).get("cursor", {"epoch": 0, "offset": 0})
        unread = R.status_lines(entry.get("status_file") or C.status_path(entry["report"]), {"cursor": dict(cursor)})
        asking = (any(q["attempt_id"] == entry["attempt_id"] and q["kind"] == "needs_decision"
                      for q in state["open_questions"].values())
                  or any(C.status_kind(line) == "needs-decision" for _, line in unread))
        if len(matches) != 1 or (matches[0].get("agent_status") != "working"
                                 and not P.prepared(entry) and not asking):
            reboot_hold(record, save, "restored worker is unfinished and needs recovery; no brief or interrupted work resent")
    with R.lock(R.run_dir(path) / "state.lock"):
        state, _ = R.load(R.run_dir(path), saved["run_id"])
        worker = state["workers"].setdefault(entry["attempt_id"], {})
        if worker.get("terminal") != "result":
            for key in ("terminal", "error", "reboot_held", "failed_since", "failure_seen_at", "settled_since"):
                worker.pop(key, None)
        record["wait_seq"] = state["last_seq"]
        R.commit(R.run_dir(path), state, [])
    # Resume observation with a fresh work deadline, never an interrupted send.
    record[role].pop("deadline", None)
    record[role].pop("work_started_at", None)
    if record["stage"] != "pane_close":
        record["stage"] = "wait_" + role
    # The restored worker replaces any stop saved before the reboot.
    recovery.pop("resting", None)
    recovery.update(pending=False, recovered_at=C.now_iso())
    record.update(boot_id=boot, boot_observed_at=C.now_iso(), stop_state=None)
    record.pop("exit_code", None)
    save()
    return True


def prepare_retry(args, record, save):
    if record.get("error", {}).get("code") == "reboot_recovery":
        if not record.get("reboot_recovery", {}).get("events"):
            reboot_hold(record, save, "waiting for the monitor's reboot record; no work resent")
        record["reboot_recovery"]["pending"] = True
    if record.get("reboot_recovery", {}).get("pending") and recover_reboot(record, save):
        return
    infrastructure_retry = record.get("stop_state") == "infrastructure_hold"
    if infrastructure_retry and F.active():
        # A fresh observation time makes this a new outcome the driver can see.
        raise Refusal({**record["error"], "observed_at": C.now_iso()}, F.INFRASTRUCTURE_HELD)
    if not infrastructure_retry and record.get("retry_count", 0) >= 1:
        refuse("round_retry_exhausted", "this round has already been retried once",
               "The session handles the exhausted row; keep this round record and its commits.", F.TRANSIENT_FAILURE)
    ledger = record["paths"].get("ledger")
    retry_observed = None
    if ledger and Path(ledger).exists():
        saved = C.load_ledger(ledger)
        role = worker_role(record["stage"])
        state = worker_evidence(ledger, record.get(role) or {})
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
        entry = record.get(role) or {}
        if entry.get("pane_id") and not stale_pane(ledger, entry) and not completed_report(ledger, entry):
            since = time.time()
            retry_observed = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
            failure = F.observation(retry_observed)
            if failure == F.WORKER_BLOCKED:
                raise Refusal({"code": "worker_blocked", "message": "worker needs input or permission approval"}, failure)
            if failure in (F.WORKER_GONE, F.TRANSIENT_FAILURE) and F.held(since, settle=True):
                raise Refusal({"code": "infrastructure_hold", "message": "recovery observation overlaps an outage or sleep"}, F.INFRASTRUCTURE_HELD)
    record.setdefault("retries", []).append({"stage": record["stage"], "error": record.get("error"),
        "writer": dict(record["writer"]), "reviewer": dict(record["reviewer"]), "at": C.now_iso()})
    unspent = record.get("reboot_recovery", {}).pop("unspent_retry", None)
    if not infrastructure_retry and not unspent:
        record["retry_count"] = 1
    record["stop_state"] = None
    record.pop("exit_code", None)
    save()  # spend the single retry durably before any external action
    if record["stage"] == "allocated":
        record["stage"] = "spawn_" + roles(record)[0]
    role = worker_role(record["stage"])
    entry = record.get(role) or {}
    if (role and record["stage"] == "spawn_" + role
            and all(entry.get(k) for k in ("attempt_id", "pane_id", "report"))):
        record["stage"] = "wait_" + role
    if record["stage"] in ("spawn_writer", "spawn_reviewer") and ledger and Path(ledger).exists():
        role = worker_role(record["stage"])
        name = record[role].get(dispatch_name_key(record))
        # A held spawn whose response was lost may have launched its worker:
        # respawning the same dispatch returns that entry instead of a second one.
        live = infrastructure_retry and name and next((
            e for e in C.load_ledger(ledger).get("created", [])
            if e.get("name") == name and e.get("spawn_state") in ("deferred", "running")), None)
        if live:
            # The reused attempt keeps the budget it started with.
            record[role].setdefault("work_started_at",
                                    _dt.datetime.fromisoformat(live["created_at"].replace("Z", "+00:00")).timestamp())
        else:
            cleanup_retry(record, ledger)
            if infrastructure_retry or unspent:
                # The held or pre-reboot dispatch stays recorded and the retry
                # count is unchanged, so only a new name avoids its refusal.
                record[role].pop(dispatch_name_key(record), None)
    if record["stage"].startswith(("wait_", "deliver_")):
        role = record["stage"].split("_", 1)[1]
        entry = record[role]
        if completed_report(ledger, entry):
            record["stage"] = "wait_" + role
        elif stale_pane(ledger, entry):
            cleanup_retry(record, ledger)
            record[role] = {"kind": entry["kind"], "model": None}
            record["stage"] = "spawn_" + role
        else:
            # If only the controller died, a still-working attempt can finish
            # its own commits, and a published report on its live bound agent
            # is sealed by the wait stage. Otherwise replace the failed/missing reporter.
            observed = retry_observed or C.run_herdr(["agent", "get", entry["pane_id"]], 30)
            status = (((observed["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
            failure = F.observation(observed)
            sealed = completed_report(ledger, entry, observed)
            bound = ledger_entry(ledger, entry)
            if (not sealed and failure == F.WORKER_GONE and published_report(ledger, entry)
                    and P.launch_held(bound)):
                # A launch herdr never registered can publish and then sit at its
                # prompt, never exiting on its own. Closing its own tab ends it,
                # and that exit seals the published report a respawn would discard.
                record["retry_close"] = call("cleanup.py", "--created-file", ledger,
                                             "--attempt-id", entry["attempt_id"])
                observed = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
                failure = F.observation(observed)
                sealed = completed_report(ledger, entry, observed)
            worker_evidence(ledger, entry, observed)
            answered = any(a["attempt_id"] == entry["attempt_id"]
                           for a in R.answers(R.run_dir(ledger), saved["run_id"]))
            if sealed or sealable_report(ledger, entry, observed):
                record["stage"] = "wait_" + role
            elif infrastructure_retry and (
                    # An undelivered brief on an idle worker is replaced below.
                    failure is None and (record["stage"] == "wait_" + role or status == "working")
                    or failure == F.WORKER_GONE and bound and P.launch_held(bound)):
                record["stage"] = "wait_" + role
            elif failure == F.WORKER_BLOCKED:
                raise Refusal({"code": "worker_blocked", "message": "worker needs input or permission approval"}, failure)
            elif failure == F.TERMINAL_REFUSAL:
                raise Refusal({"code": "retry_observation", "message": str(observed["json"])}, failure)
            elif (failure is not None or (status != "working" and not (status and answered))
                  or (not infrastructure_retry and record.get("error", {}).get("code") == "timeout")):
                cleanup_retry(record, ledger)
                record[role] = {"kind": entry["kind"], "model": None}
                record["stage"] = "spawn_" + role
            else:
                record["stage"] = "wait_" + role
        # A kept attempt keeps its deadline: wait() extends it by the recorded
        # outage or sleep, which a held timeout's closed interval now covers.
        if not infrastructure_retry:
            record[role].pop("deadline", None)
            record[role].pop("work_started_at", None)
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
    first_role = (worker_role(record["stage"]) or ("reviewer" if record["stage"] == "pane_close"
                  else record["stage"])) if resume else roles(record)[0]
    if record["stage"] == "allocated":
        first_role = roles(record)[0]
    for role in roles(record):
        if resume and first_role in AFTER_WORKERS:
            continue
        if role == "writer" and first_role == "reviewer":
            continue
        if (role == "reviewer" and "writer" in roles(record) and "closed" not in record["writer"]
                and record["stage"] in ("wait_writer", "pane_close")):
            # R1: the reviewer starts only after the writer's pane is closed.
            record["stage"] = "pane_close"
            save()
            record["writer"]["closed"] = call("cleanup.py", "--created-file", ledger,
                                              "--attempt-id", record["writer"]["attempt_id"])
            record["stage"] = "spawn_reviewer"
            save()
        if not resume or role != first_role or record["stage"] in ("allocated", "spawn_" + role):
            record["stage"] = "spawn_" + role
            save()
            kind = record[role]["kind"]
            lane = re.sub(r"[^a-z0-9_-]", "-", args.lane.lower())[:8]
            name = record[role].setdefault(dispatch_name_key(record),
                f"{role[0]}-{lane}-r{record['round']}-{uuid.uuid4().hex[:12]}")
            save()  # persist the dispatch identity before entering spawn
            # Both workers write: the reviewer fixes what it finds in the lane worktree.
            entry = call("spawn.py", "--name", name, "--kind", kind, "--cwd", args.worktree,
                         "--created-file", ledger, "--write", "--worktree", args.worktree,
                         "--task-id", args.row, "--attempt-number", record.get("retry_count", 0) + 1)
            record[role].update({key: entry.get(key) for key in
                                 ("model", "attempt_id", "dispatch_id", "report", "status_file", "pane_id")})
            if not (entry.get("reused") and "work_started_at" in record[role]):
                record[role]["work_started_at"] = time.time()
            record[role]["deadline"] = record[role]["work_started_at"] + args.timeout_ms / 1000
            record["stage"] = "deliver_" + role
            save()
        elif record["stage"] in ("deliver_" + role, "wait_" + role):
            state = worker_evidence(ledger, record[role])
            if published_report(ledger, record[role]) or state["open_questions"]:
                record["stage"] = "wait_" + role
            elif record["stage"] == "wait_" + role:
                saved = C.load_ledger(str(ledger))
                latest = {a["question_key"]: a for a in R.answers(directory, saved["run_id"])
                          if a["attempt_id"] == record[role]["attempt_id"]}
                for answer in latest.values():
                    if answer["answer_id"] in record.get("reboot_recovery", {}).get("no_replay_answer_ids", []):
                        continue
                    state = worker_evidence(ledger, record[role])
                    if published_report(ledger, record[role]) or state["open_questions"]:
                        break
                    call("deliver.py", "--target", record[role]["pane_id"], "--created-file", ledger,
                         "--answer-id", answer["answer_id"])
        if record["stage"] == "deliver_" + role:
            # Only a counted retry can re-enter delivery after a failed send.
            # An answered needs_decision always resumes at the wait stage.
            entry = record[role]
            options = ["--writer"] if role == "writer" else ["--reviewer", "--fixing", "--base",
                judged_base(args.worktree, args.base), "--branch", args.branch]
            if role == "reviewer" and (record["round"] > 1 or prior_findings(previous)):
                options += ["--prior-findings", registry]
            try:
                call("deliver.py", "--target", entry["pane_id"], "--created-file", ledger,
                     "--attempt-id", entry["attempt_id"], "--task-file", task,
                     "--quotation-base", args.base, *options)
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
        record[role].setdefault("work_started_at", record[role].get("deadline", time.time() + args.timeout_ms / 1000) - args.timeout_ms / 1000)
        record[role].setdefault("deadline", record[role]["work_started_at"] + args.timeout_ms / 1000)
        record[role]["last_seq"] = wait(record[role], ledger, cutoff, checkpoint, record[role]["deadline"])
        save()
    if record["stage"] == "cleanup" and "open_items" not in record:
        record["stage"] = "review_summary"  # a record from before the outside check was judged
    if record["stage"] not in ("outside_check", "acceptance_run", "cleanup"):
        record["stage"] = "review_summary"
        save()
        summary = call("review_summary.py", "--report", record["reviewer"]["report"], "--prior-findings", registry)
        record.update(review_verdict=summary["verdict"], checks=summary["checks"], diffstat=summary["diffstat"],
                      findings=annotate(summary["findings"], previous), closed_items=summary.get("closed_items", []),
                      rejected_closures=summary.get("rejected_closures", []))
        record["repeats"] = sum("same_theme_as" in finding for finding in record["findings"])
        if "closed" not in record["reviewer"] and record["reviewer"].get("attempt_id"):
            # The reviewer's report is sealed and validated; its tab does not stay
            # open through the outside check and acceptance (f-ah-20261023-023714).
            record["reviewer"]["closed"] = call("cleanup.py", "--created-file", ledger,
                                                "--attempt-id", record["reviewer"]["attempt_id"])
        record["stage"] = "outside_check"
        save()
    if record["stage"] == "outside_check":
        outside_check(args, record, save)
        record["stage"] = "acceptance_run"
        save()
    if record["stage"] == "acceptance_run":
        acceptance(args, record, save)
        judge(args, previous, record)
        record["stage"] = "cleanup"
        save()
    record["verdict"] = round_verdict(record)
    if S.row(args.worktree, args.row) and record["verdict"] == "ok":
        try:
            record["human_input"] = S.landing_input(args.worktree, args.row, args.lane,
                record["judged_commit"], [record["paths"]["record"], record["acceptance"]["output"]], record=record,
                check_body=body_check(args, record, save))
        except (OSError, ValueError) as exc:
            # The review is already judged; registering the request is
            # idempotent, so a --retry resumes here rather than ending the row.
            refuse("landing_input", str(exc),
                   "Fix the cause, then --retry this round once; it resumes at the LANDING request.",
                   F.TRANSIENT_FAILURE)
        save()
    record["cleanup"] = call("cleanup.py", "--created-file", ledger)
    escalation = escalation_of(record)
    record.update(stage="complete", stop_state=None, exit_code=(
        ORCHESTRATOR_EXIT if escalation == "orchestrator" else EXITS[record["verdict"]]))
    if escalation == "orchestrator":
        record["next"] = ("A left_behind goes to the session: change the approach within the "
                          "row's requirements and acceptance with a structured quotation brief passed as "
                          "--approach-brief FILE. Spec changes, undelegated acts and landing remain the "
                          "owner's. Never start a writer again.")
    save()


def head_of(worktree):
    return W.git(worktree, "rev-parse", "HEAD").stdout.strip()


def judged_base(worktree, base):
    """Where the lane last joined main, when at or after its base, else the base.

    Main merged into the lane is main's change, not the lane's; integrate.py
    and todo_v3.py judge landing the same way. Quotations keep the base.
    """
    joined = W.git(worktree, "merge-base", "HEAD", S.V3.main_ref(Path(worktree)), check=False)
    if joined.returncode:
        return base
    joined = joined.stdout.strip()
    if W.git(worktree, "merge-base", "--is-ancestor", base, joined, check=False).returncode:
        return base
    return joined


RECEIPT_ROOT = "_dev/farm/receipts/"


def is_clean(worktree):
    """No uncommitted change but the lane's receipts, which landing writes untracked by design.

    integrate.py and close_lane.py exempt `_dev/farm/receipts/<lane>/` the same
    way; untracked files are listed one by one so a stray file beside the
    receipts still counts.
    """
    lines = W.git(worktree, "status", "--porcelain", "--untracked-files=all").stdout.splitlines()
    return not [line for line in lines if line.strip() and not line[3:].strip('"').startswith(RECEIPT_ROOT)]


def outside_check(args, record, save):
    """R2 on the reviewer's last commit; a machinery error stops without spending a round.

    A check with no findings is repeated on the same commit by the other
    family, the client of the next loop round, so a round is done only when
    both families found nothing there (d-ah-20261028-211649). record["outside"]
    holds the last check with every check's findings; record["outside_checks"]
    keeps each one so a --retry resumes at the check that is missing.
    """
    commit = head_of(args.worktree)
    record["judged_commit"] = commit
    record["clean_before_check"] = is_clean(args.worktree)
    save()
    checks = [c for c in record.get("outside_checks", []) if c.get("complete") and c.get("commit") == commit]
    previous = record.get("outside") or {}
    if not checks and previous.get("complete") and previous.get("commit") == commit:
        checks = [previous]  # judged before the confirming check existed
    if not checks:
        checks.append(one_outside_check(args, record, commit, loop_round(record)))
        record["outside_checks"] = checks
        save()
    if not checks[0]["findings"] and len(checks) < 2:
        checks.append(one_outside_check(args, record, commit, loop_round(record) + 1))
        record["outside_checks"] = checks
        save()
    record["outside"] = dict(checks[-1], findings=[f for check in checks for f in check["findings"]],
                             clients=[check.get("client") for check in checks])


def one_outside_check(args, record, commit, client_round):
    """One complete outside check on commit by client_round's client, else a refusal."""
    out_dir = Path(record["paths"]["directory"]) / f"outside-{len(record.get('outside_attempts', [])) + 1}"
    record.setdefault("outside_attempts", []).append(str(out_dir))
    try:
        result = call("outside_check.py", "--worktree", args.worktree, "--base",
                      judged_base(args.worktree, args.base),
                      "--commit", commit, "--row", args.row, "--unit", args.unit or "",
                      "--round", client_round, "--out-dir", out_dir,
                      "--timeout-ms", args.outside_timeout_ms)
    except Refusal as exc:
        # A machinery error, never no findings: the round stops died and is not
        # spent; its one --retry resumes here on the same record.
        record["outside"] = {key: exc.error.get(key) for key in ("client", "commit", "code", "message")}
        record["outside"]["complete"] = False
        raise
    if not result.get("complete") or not isinstance(result.get("findings"), list) or result.get("commit") != commit:
        record["outside"] = {"client": result.get("client"), "commit": commit, "complete": False}
        refuse("outside_unreadable", "the outside check's result is not a complete answer on the judged commit",
               "Fix the cause, then --retry this round once; it resumes at the outside check.",
               F.TRANSIENT_FAILURE)
    return result


def body_check(args, record, save):
    """Design L2: the read-only reviewer checks the PR body against the diff and records.

    A machinery error stops the round like the outside check; findings mean
    the body is not ready and nothing is published.
    """
    def check(body):
        commit = record["judged_commit"]
        out_dir = Path(record["paths"]["directory"]) / f"pr-body-{len(record.get('pr_body_checks', [])) + 1}"
        out_dir.mkdir(parents=True, exist_ok=True)
        record.setdefault("pr_body_checks", []).append(str(out_dir))
        (out_dir / "PR_BODY.md").write_text(body, encoding="utf-8")
        keys = ("verdict", "review_verdict", "findings", "checks", "diffstat", "acceptance", "judged_commit")
        (out_dir / "records.json").write_text(json.dumps({k: record.get(k) for k in keys}, ensure_ascii=False,
                                                         indent=1), encoding="utf-8")
        save()
        result = call("round.py", BODY_CHECK, "--worktree", args.worktree, "--base",
                      judged_base(args.worktree, args.base), "--commit", commit, "--row", args.row,
                      "--unit", args.unit or "", "--round", loop_round(record), "--out-dir", out_dir,
                      "--timeout-ms", args.outside_timeout_ms, "--pr-body", out_dir / "PR_BODY.md",
                      "--pr-records", out_dir / "records.json")
        record["pr_body_check"] = result
        save()
        if not result.get("complete") or not isinstance(result.get("findings"), list) or result.get("commit") != commit:
            raise ValueError("the PR body check's result is not a complete answer on the judged commit")
        if result["findings"]:
            raise ValueError("the read-only reviewer found the PR body unsupported: " + "; ".join(result["findings"]))
    return check


BODY_CHECK = "--pr-body-check"
BODY_TASK = ("You are the read-only reviewer of one pull request body before its lane is declared ready. "
             "Use the material in this conversation and only read; you cannot change anything. Do not "
             "review the code itself. Check the PR BODY against the diff, the row, the authority and the "
             "RECORDS it was assembled from: report as a finding each statement in the body that they "
             "contradict or do not support, each of the sections Why, Change, Verification, Limitations "
             "and Depends on that is missing, and each section without a source that does not say so. "
             "Use path PR_BODY.md and the body's line number in each finding. ")


def body_check_main(argv):
    """Child process of body_check: outside_check.py's machinery with the PR-body task.

    The commit check's own task is replaced; its access note, answer format
    and material stay, and the body and its records join the material.
    """
    import outside_check as O
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--pr-body", required=True)
    parser.add_argument("--pr-records", required=True)
    known, rest = parser.parse_known_args(argv)
    body = Path(known.pr_body).read_text(encoding="utf-8")
    records = Path(known.pr_records).read_text(encoding="utf-8")
    numbered = "\n".join(f"{n}: {line}" for n, line in enumerate(body.splitlines(), 1))
    commit_prompt, commit_material = O.prompt, O.material_sections

    def prompt(text, reads=False):
        whole = commit_prompt(text, reads)
        access = whole.find(O.READS_NOTE if reads else "There is no repository access")
        if access < 0:
            raise ValueError("outside_check.py's prompt no longer has the access note the PR-body task follows")
        return BODY_TASK + whole[access:]

    def material_sections(*a, **k):
        # Passed as extra so every whole-file fit check counts them.
        return commit_material(*a, extra=["RECORDS (JSON):\n" + records,
                                          "PR BODY (PR_BODY.md, numbered lines):\n" + numbered], **k)

    O.prompt, O.material_sections = prompt, material_sections
    O.main(rest)


def run_acceptance(command, worktree, timeout_s):
    """The row's acceptance on the judged commit: (exit code, combined output)."""
    proc = subprocess.run(command, shell=True, cwd=worktree, capture_output=True, text=True,
                          timeout=timeout_s, check=False)
    return proc.returncode, proc.stdout + proc.stderr


def failing_tests(output):
    """Test ids pytest's or unittest's summary names as failed or errored."""
    tests = re.findall(r"^(?:FAILED|ERROR) (?!\()(\S+)", output, re.M)
    tests += [f"{m[0]} ({m[1]})" for m in re.findall(r"^(?:FAIL|ERROR): (\S+) \(([^)]+)\)", output, re.M)]
    return list(dict.fromkeys(tests))



def failure_output(test, output):
    """Keep a test's complete pytest/unittest failure sections and summary.

    Unknown or ambiguous formats retain the whole command output rather than
    losing evidence. The complete command log is also saved as acceptance.txt.
    """
    lines = output.splitlines(keepends=True)
    pytest_label = ".".join(test.split("::")[1:])
    unittest_label = test
    starts = []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"_+ (.+?) _+\s*", line)
        if match:
            label = re.sub(r"^ERROR at (?:setup|teardown) of ", "", match[1])
            starts.append((index, label))
        else:
            match = re.match(r"^(?:FAIL|ERROR): (\S+) \(([^)]+)\)", line)
            if match:
                starts.append((index, f"{match[1]} ({match[2]})"))
    selected = []
    for number, (start, label) in enumerate(starts):
        if label not in (pytest_label, unittest_label):
            continue
        end = starts[number + 1][0] if number + 1 < len(starts) else len(lines)
        for index in range(start + 1, end):
            if re.match(r"^=+ short test summary info =+", lines[index]) or re.match(r"^Ran \d+ tests?", lines[index]):
                end = index
                break
        selected.append("".join(lines[start:end]))
    if not selected:
        return output
    summary = [line for line in lines if re.match(r"^(?:FAILED|ERROR) " + re.escape(test) + r"(?:\s|$)", line)]
    return "".join(selected + summary)


def integration_module():
    """Use integration's single earlier-row selector, from this installation."""
    path = SCRIPTS.parents[2] / "harness/farm/integrate.py"
    spec = importlib.util.spec_from_file_location("herdr_integrate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rejoin_conflicts(worktree, main):
    result = W.git(worktree, "merge-tree", "--write-tree", "--name-only", "-z",
                   main, "HEAD", check=False)
    if result.returncode not in (0, 1):
        raise ValueError(f"merge-tree failed: {result.stderr}")
    # -z writes tree, conflicted paths, an empty field, then messages.
    fields = result.stdout.split("\0")
    paths = []
    for field in fields[1:]:
        if not field:
            break
        paths.append(field)
    return sorted(set(paths)) if result.returncode else []


def rejoin_acceptance(lane, worktree, main):
    integrate = integration_module()
    root = S.controller_root(worktree)
    changed = integrate.changed_paths(Path(worktree), f"{main}...HEAD")
    return [{"name": a.name, "argv": list(a.command)}
            for a in integrate.earlier_acceptance(root, lane, main, changed)]


def joined_main(worktree, main, head):
    return W.git(worktree, "merge-base", "--is-ancestor", main, head, check=False).returncode == 0


def latest_rejoin(previous, record):
    return next((r["rejoin"] for r in reversed([*previous, record]) if r.get("rejoin")), None)


def acceptance(args, record, save, previous=None):
    row = row_of(args)
    command = (shlex.join([sys.executable, "scripts/todo_v3.py", "acceptance", "--row", args.row])
               if "spec" in row else row.get("acceptance"))
    commit = record["judged_commit"]
    rejoin = latest_rejoin(previous or [], record)
    failed_rejoin = []
    try:
        code, output = (run_acceptance(command, args.worktree, args.acceptance_timeout_ms / 1000)
                        if command else (0, ""))
        for entry in (rejoin or {}).get("acceptance", []):
            try:
                result = subprocess.run(entry["argv"], cwd=args.worktree, capture_output=True,
                                        text=True, timeout=args.acceptance_timeout_ms / 1000)
                entry_code, entry_output = result.returncode, result.stdout + result.stderr
            except OSError as exc:
                entry_code, entry_output = 127, str(exc)
            output += f"\nEarlier acceptance {entry['name']} exit {entry_code}:\n{entry_output}"
            if entry_code:
                failed_rejoin.append(entry["name"])
    except subprocess.TimeoutExpired:
        refuse("acceptance_timeout", "acceptance did not finish before its deadline",
               "Retry this round once with --retry; it resumes at acceptance.", F.TRANSIENT_FAILURE)
    if head_of(args.worktree) != commit:
        refuse("round_commit_moved", "the lane moved while the outside check and acceptance judged it",
               "Keep one writer on the lane, then --retry this round once.", F.TRANSIENT_FAILURE)
    path = Path(record["paths"]["directory"]) / "acceptance.txt"
    path.write_text(output, encoding="utf-8")
    failed = ([] if code == 0 else (failing_tests(output) or [command])) + failed_rejoin
    if failed_rejoin and code == 0:
        code = 1
    record["acceptance"] = {"command": command, "commit": commit, "passed": code == 0, "exit": code,
                            "output": str(path), "failed": failed}
    record["clean"] = record["clean_before_check"] and is_clean(args.worktree)
    save()


def judge(args, previous, record):
    """Open items, their labels and ids, R5's escalation and R6's done."""
    items = [{"source": "reviewer", **{k: v for k, v in f.items() if k != "prior"}} for f in record["findings"]]
    if record["review_verdict"] != "ok" and not record["findings"]:
        items.append({"source": "verdict", "finding": f"the reviewer's verdict is {record['review_verdict']} "
                      "with no finding reported unfixed"})
    items += [{"source": "outside", "finding": text} for text in record["outside"]["findings"]]
    rejoin = latest_rejoin(previous, record)
    if rejoin and not joined_main(args.worktree, rejoin["main"], record["judged_commit"]):
        items.append({"source": "rejoin", "finding": f"merge main {rejoin['main']} into the lane and resolve conflicts"})
    rows = prior_findings(previous, include_closed=True)
    handed = {row["test"]: row["id"] for row in handed_items(previous, record) if row.get("test")}
    output = Path(record["acceptance"]["output"]).read_text(encoding="utf-8") if record["acceptance"].get("output") else ""
    for test in record["acceptance"]["failed"]:
        item = {"source": "acceptance", "test": test,
                "finding": f"acceptance test {test} fails on {record['judged_commit'][:12]}",
                "output": failure_output(test, output)}
        if test in handed:
            # R4: the same test still failing after a round that was handed it.
            item.update(same_theme_as=handed[test], label="left_behind")
        items.append(item)
    if not record.get("clean", False):
        items.append({"source": "worktree", "finding": "the worktree is not clean at the judged commit; "
                      "commit or remove the changes"})
    number = loop_round(record)
    for index, item in enumerate(items, 1):
        item["id"] = f"{number}:{index}"
    record["open_items"] = items
    behind = [item for item in items if item.get("label") == "left_behind"]
    record["left_behind"] = bool(behind)
    record["left_behind_items"] = [{"id": item["id"], "same_theme_as": item["same_theme_as"],
                                    "root": root_of(item["same_theme_as"], rows)} for item in behind]
    roots = sorted({item["root"] for item in record["left_behind_items"]})
    if roots:
        record["escalation"] = {"to": "orchestrator", "roots": roots}
    record["done"] = (not items and record["outside"].get("complete") is True and not record["outside"]["findings"]
                      and record["acceptance"]["passed"] and record.get("clean", False)
                      and record["outside"]["commit"] == record["acceptance"]["commit"] == record["judged_commit"])
    record["verdict"] = round_verdict(record)


def round_verdict(record):
    """ok only when done; blocking when an open item blocks; else changes-needed."""
    blocking = any(item["finding"].startswith("- [blocking]") or item["source"] == "acceptance"
                   for item in record["open_items"])
    return "ok" if record["done"] else "blocking" if blocking else "changes-needed"


def stop(record, exc):
    exc.stop_state, exc.error, exc.exit_code = F.persist_stop(record, exc.error, exc.event)
    if exc.error.get("code") == "reboot_recovery":
        if record.get("reboot_recovery"):
            record["reboot_recovery"]["pending"] = True
        exc.error["next"] = ("Restore herdr sessions with herdr --resume, then use --retry to recheck identity. "
                             "Unmatched sessions and interrupted dispatch/tool stages need manual recovery; "
                             "no work or tool call is resent and no normal retry is spent.")


def ledger_for(record):
    """A missing ledger is valid only before the first spawn created it."""
    path = record["paths"].get("ledger")
    first = roles(record)[0]
    unspawned = record["stage"] in ("allocated", "spawn_" + first) and not record[first].get("attempt_id")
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
        state, events = R.load(directory, saved["run_id"])
        # A worker can repeat its explicit key at another status-file offset
        # while the round is stopped. Delivery answers that current revision.
        # R.load closes only the exact answered revision; an older answer must
        # never unlock a newer, still-open question with the same key.
        latest_event = next((e["event_id"] for e in reversed(events)
                             if e["kind"] == "needs_decision" and e["attempt_id"] == question["attempt_id"]
                             and e["payload"].get("question_key") == question["question_key"]), question["event_id"])
        answered = (question["question_key"] not in state["open_questions"]
                    and any(a["question_key"] == question["question_key"]
                            and a["question_event"] == latest_event
                            and a["attempt_id"] == question["attempt_id"]
                            and a["question_kind"] == "needs_decision"
                            for a in R.answers(directory, saved["run_id"])))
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
        stages = {"allocated", "pane_close", "complete", *AFTER_WORKERS} | {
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
            if roles(old) not in (LEGACY_ROLES, ["reviewer"]) or (
                    "loop_round" in old and (type(old["loop_round"]) is not int or old["loop_round"] < old["round"]
                                             or (roles(old) == LEGACY_ROLES) is not (old["loop_round"] == 1))):
                raise ValueError("invalid round roles or loop round")
            if "open_items" in old and not isinstance(old["open_items"], list):
                raise ValueError("invalid round open items")
            worker_roles = []
            if old["stage"].startswith(("wait_", "deliver_")):
                worker_roles.append(old["stage"].split("_", 1)[1])
            if old["stage"] in ("spawn_reviewer", "pane_close") and "writer" in roles(old):
                worker_roles.append("writer")
            if old["stage"] in (*AFTER_WORKERS, "complete"):
                worker_roles = list(roles(old))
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


ARG_DEFAULTS = {"approach_brief": None, "rejoin_main": None, "round_offset": 0,
                "acceptance_timeout_ms": ACCEPTANCE_TIMEOUT_MS, "outside_timeout_ms": OUTSIDE_TIMEOUT_MS}


def escalation_of(record):
    """Pending session hand-off, including records made under the old owner stop."""
    if record.get("escalation") or (record.get("left_behind") is True and "open_items" not in record):
        return "orchestrator"
    return None


def drive(args, directory):
    with R.lock(directory / "round.lock", blocking=False):
        failure = R.read_json(directory / "stop.json")
        if failure:
            raise Refusal(failure["error"])
        for name, default in ARG_DEFAULTS.items():  # drive() callers may omit the newer flags
            if not hasattr(args, name):
                setattr(args, name, default)
        previous = history(directory)
        identity = dict(lane=args.lane, branch=args.branch, base=args.base, unit=args.unit,
                        row=args.row, worktree=args.worktree)
        # Terminal rounds stay recorded as stopped, but a plain invocation
        # after the cause is resolved allocates the next round, not a recovery.
        for index, old in enumerate(previous):
            if any(old[k] != v for k, v in identity.items()):
                refuse("round_identity", "round directory belongs to a different assignment", "Use its original assignment or a new round directory.")
            if old["stage"] != "complete" and old.get("stop_state") != "terminal" and index != len(previous) - 1:
                refuse("round_incomplete", "a prior round is unfinished", "Inspect the round directory.")
            if loop_round(old) != (args.round_offset + old["round"] if "loop_round" in old else old["round"]):
                refuse("round_identity", "--round-offset differs from the directory's loop rounds",
                       "Pass the round offset the directory was started with.")
        record = (previous[-1] if previous and previous[-1]["stage"] != "complete"
                  and previous[-1].get("stop_state") != "terminal" else None)
        if args.rejoin_main and (args.resume or args.retry or args.approach_brief
                                 or record or not previous or previous[-1].get("exit_code") != 0):
            refuse("round_rejoin", "--rejoin-main requires the last round to have exited 0, without recovery flags",
                   "Finish the existing round before sending it back to rejoin main.")
        pending = escalation_of(previous[-1]) if not record and previous else None
        if pending == "orchestrator" and not args.approach_brief:
            refuse("round_left_behind_orchestrator",
                   f"round {previous[-1]['round']} found a left_behind; the orchestrator changes the approach",
                   "Pass a structured quotation brief as --approach-brief FILE; propose a Spec change "
                   "to the owner only if needed. Never start a writer again.")
        if args.approach_brief and pending != "orchestrator":
            refuse("round_approach_brief", "there is no left_behind awaiting the orchestrator",
                   "Omit --approach-brief.")
        if record:
            path = directory / f"round-{record['round']}.json"
            def save():
                R.atomic_json(path, record)
            if record.get("stop_state") in ("terminal", "exhausted"):
                raise Refusal(record["error"], record["stop_state"])
            try:
                saved = ledger_for(record)
                events = reboot_events(record, saved)
                if events:
                    prior = record.get("reboot_recovery", {})
                    suppressed = set(prior.get("no_replay_answer_ids", []))
                    crossing = [(e["previous_boot_id"], e["boot_id"]) for e in events]
                    # Only answers recorded before this reboot are interrupted work;
                    # a later drive of the same crossing keeps its first list.
                    if saved and crossing != [(e["previous_boot_id"], e["boot_id"])
                                              for e in prior.get("events", [])]:
                        suppressed.update(answer["answer_id"] for answer in
                                          R.answers(R.run_dir(record["paths"]["ledger"]), saved["run_id"]))
                    resting = prior.get("resting")
                    if (not resting and "exit_code" in record and record.get("stop_state") in ("died", "infrastructure_hold")
                            and record.get("error", {}).get("code") != "reboot_recovery"):
                        # The controller had already stopped this round with its own outcome.
                        resting = {"stop_state": record["stop_state"], "error": record["error"]}
                    record["reboot_recovery"] = {"pending": True, "events": events,
                                                 "no_replay_answer_ids": sorted(suppressed)}
                    if resting:
                        record["reboot_recovery"]["resting"] = resting
                    stop(record, Refusal({"code": "reboot_recovery", "message": "unfinished round crossed a recorded reboot"}, F.INFRASTRUCTURE_HELD))
                    save()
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
            elif args.resume and state not in ("needs_decision", "blocked"):
                code, message = "round_resume", "only an answered needs_decision or externally resolved blocked worker can resume"
            elif args.retry and state not in ("died", "infrastructure_hold"):
                code, message = "round_retry_question", "use --resume for input or approval; --retry requires died or infrastructure_hold"
            if code:
                raise Refusal({"code": code, "message": message, "next": record["error"]["next"]},
                              state, exit_code=2)
            previous.pop()
        else:
            if args.resume or args.retry:
                refuse("round_resume", "there is no unfinished round to recover", "Omit recovery flags to start a new round.")
            stopped = previous[-1]["paths"].get("ledger") if previous and previous[-1].get("stop_state") == "terminal" else None
            if stopped and Path(stopped).exists():
                # A terminal stop leaves its tabs open; close them, keeping
                # their screens, so the next round has the lane's only writer.
                call("cleanup.py", "--created-file", stopped, "--discard-unfinished")
            number = len(previous) + 1
            path = directory / f"round-{number}.json"
            change = None
            if args.approach_brief:
                try:
                    entries = json.loads(Path(args.approach_brief).read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    refuse("round_approach_brief", str(exc),
                           "Pass a JSON array of {item_id, quote: {file, text}} or {item_id, owner_words}; other free text is refused.")
                entries = approach_entries(args, entries, previous,
                                           {"round": number, "loop_round": args.round_offset + number})
                change = {"kind": "reviewer_brief", "after_round": loop_round(previous[-1]),
                          "roots": (previous[-1].get("escalation") or {}).get("roots", []), "path": str(args.approach_brief),
                          "entries": entries}
            number_in_loop = args.round_offset + number
            rejoin = latest_rejoin(previous, {})
            if args.rejoin_main:
                main = W.git(args.worktree, "rev-parse", "--verify", args.rejoin_main + "^{commit}").stdout.strip()
                rejoin = {"main": main, "conflicts": rejoin_conflicts(args.worktree, main),
                          "acceptance": rejoin_acceptance(args.lane, args.worktree, main)}
            record = {**identity, "round": number, "loop_round": number_in_loop,
                      "boot_id": P.current_boot_id(), "boot_observed_at": C.now_iso(),
                      # d-ah-20261013-124703: a writer works loop round 1 only.
                      "roles": LEGACY_ROLES if number_in_loop == 1 else ["reviewer"],
                      "stage": "allocated", "stop_state": None, "verdict": None,
                      "retry_count": 0, "retries": [], "checks": None, "diffstat": None, "findings": [], "repeats": 0,
                      "left_behind": False,
                      **({"approach_change": change} if change else {}),
                      **({"rejoin": rejoin} if rejoin else {}),
                      "writer": {"kind": args.writer_kind, "model": None},
                      "reviewer": {"kind": "claude" if args.writer_kind == "codex" else "codex", "model": None},
                      "paths": {"record": str(path), "directory": str(directory / f"round-{number}")}}
            def save():
                R.atomic_json(path, record)
        try:
            if args.retry:
                prepare_retry(args, record, save)
            elif args.resume:
                if record.get("stop_state") == "needs_decision":
                    resume_ready(record)
                role = worker_role(record["stage"])
                record[role].pop("deadline", None)
                record[role].pop("work_started_at", None)
                if record.get("stop_state") == "blocked" and record[role].get("attempt_id"):
                    ledger = record["paths"]["ledger"]
                    with R.lock(R.run_dir(ledger) / "state.lock"):
                        state, _ = R.load(R.run_dir(ledger), C.load_ledger(ledger)["run_id"])
                        state["workers"].setdefault(record[role]["attempt_id"], {}).pop("error", None)
                        R.commit(R.run_dir(ledger), state, [])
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
    parser = RoundParser(prog="round.py", description=__doc__,
                         formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag in ("lane", "worktree", "branch", "base", "row", "round-dir"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--unit", default="", help="legacy/v2 decision unit; unused for Spec rows")
    parser.add_argument("--writer-kind", choices=("codex", "claude"), default="codex")
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--resume", action="store_true", help="resume needs_decision after its keyed answer was recorded, or blocked after its input or approval was given")
    recovery.add_argument("--retry", action="store_true", help="retry a died round once, or an infrastructure_hold round without spending that retry, preserving its number and commits")
    recovery.add_argument("--approach-brief", metavar="FILE",
                          help="JSON array of {item_id, quote: {file, text}} or {item_id, owner_words} after a left_behind (exit 14)")
    recovery.add_argument("--rejoin-main", metavar="COMMIT",
                          help="after exit 0, merge main and fix conflicts or earlier-row acceptance in the next round")
    parser.add_argument("--round-offset", type=int, default=0,
                        help="loop rounds before this directory's first; 0 by default")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS, help="deadline per writer/reviewer (default 3600000)")
    parser.add_argument("--acceptance-timeout-ms", type=int, default=ACCEPTANCE_TIMEOUT_MS,
                        help="deadline for the row's acceptance (default 600000)")
    parser.add_argument("--outside-timeout-ms", type=int, default=OUTSIDE_TIMEOUT_MS,
                        help="deadline for the outside check (default 1800000)")
    args = parser.parse_args(argv)
    if min(args.timeout_ms, args.acceptance_timeout_ms, args.outside_timeout_ms) <= 0:
        parser.error("--timeout-ms, --acceptance-timeout-ms and --outside-timeout-ms must be positive")
    if args.round_offset < 0:
        parser.error("--round-offset must not be negative")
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
        if record.get("error"):
            C.error_diagnostic(VERB, record["error"])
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
    if sys.argv[1:2] == [BODY_CHECK]:
        body_check_main(sys.argv[2:])
    main()
