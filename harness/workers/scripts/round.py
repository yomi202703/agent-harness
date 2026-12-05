#!/usr/bin/env python3
"""Run one round of the writer-once, fixing-reviewer loop on an existing lane.

The loop round is --round-offset plus the directory's round number. Loop round 1
spawns a writer on the row; every round then spawns a fixing reviewer as a
writer in the lane worktree, only after the previous pane is closed, handed
the previous round's open items. No later round spawns a writer, except the
round after a stopped round whose writer had not published its report.
Once the reviewer's report is read and its tab closed, the row's acceptance
(the common check) runs on the reviewer's last commit, the judged commit,
until it ends. A round's open items are each finding the reviewer reported
unfixed, a verdict other than ok with no finding, each failing acceptance test
with its output, a main the round's script started to merge and the judged
commit lacks, and a
worktree that is not clean; they go to the next round's reviewer. A finding is
one line `finding: path:line sentence` and carries no severity. Done (exit 0)
only when, on the judged commit, the reviewer's verdict is ok, acceptance
passed, the worktree is clean and no item is open.

A lane with a kept agent (docs/specs/keep-investigate.md) stops a round before
its PR opens for its lane tests, the owner's look or a correction of the Spec:
the record then holds `lane_stop`, and --go-on takes that same round up again
once its item is answered, spawning nobody (lane_stage.py). The lane tests run
on every ready round, and an amendment of the Spec is an open item until a
reviewer that started after it has reported.

--rejoin-main COMMIT gives a new round the selected main. After writing the
round's record and before its first worker starts, the script merges that main
into the lane with a merge commit of two parents, unless the lane holds it
already or the worktree is not clean (docs/specs/automerge.md items 7 to 9).
A merge without a conflict is committed with a subject beginning `farm:`; one
with conflicts stays in progress, the first worker's brief asks to resolve and
commit it, and no later round takes a newer main until it has ended. The
record's `rejoin` holds the main commit with the state `merging`, `conflicted`
or `settled`, or with the reason no merge was started.

Required: --lane --worktree --branch --base --row --round-dir.
V3 dispatch uses the Spec brief and acceptance adapter, validates the bound
lane, and after a clean completed review opens or updates the lane's PR,
which is its landing report; it writes no LANDING item and commits nothing on
main (local-main-pr-only item 3).
The provider, model and effort of the writer and the reviewer are read when a
round is allocated, from harness/config/models.toml as committed on the local
main of this checkout (providers.py), and held in the round record from then
on: `writer` and `reviewer`. An edit to models.toml during the round does not
reach it; the lane's next round reads it again. A round stored before that
holds no choice and is not continued: its next step is refused, naming the
round, and it stops. A start whose choice its provider no longer offers is
refused by spawn.py, and the round stops with that refusal, naming the model;
it does not move to another choice (docs/specs/model-choice.md items 1, 3
and 4).
Round numbers are allocated under a lock from contiguous round-<N>.json records.
The open row in the worktree's state records (docs/rows/) supplies both workers' assignment:
its Spec is the sole implementation instruction. The briefs include unclosed
earlier findings and recorded needs_decision answers, and from --judgments,
the controller's per-lane record, the lane review's judgments, and the main
session's answers to the lane's other escalations not yet given to an earlier round of the directory, each with its
account of the stop. Caller-written task files are not accepted.
Findings retain review_summary's text in `finding`; `prior` lists R:I references
(1-based indices) at the exact same path and line. A finding an earlier round
stored with a `- [blocking]` or `- [minor]` tag is read as the same finding.
Ids are <loop round>:<index>
over the open items. Nothing marks a finding as a repeat of an earlier one;
the lane review reads the history (owner, 2026-11-10). The owner decides Spec changes and undelegated acts;
the farm merges a finished lane's PR.

Exit codes: 0 done (no item open); 10 open items;
12 needs_decision; 2 died,
infrastructure_hold or terminal, with code/message. Persisted
stop_state controls what follows: only an answered needs_decision resumes, with
--resume. A round has no retry: a stopped
round stays stopped, and the lane goes on only with its next round. After any
other stop (died, infrastructure_hold, terminal, or exhausted in a record
stored before docs/specs/escalation.md), a plain call closes the stopped
round's tabs, keeping their screens, and starts the next round in the same
directory; a last round without an outcome is first recorded died
(controller_died). An unfinished last round that crossed a recorded reboot is
first stopped infrastructure_hold with code reboot_recovery. A record stored
with stop_state blocked, before docs/specs/worker-alive.md, is any other stopped
round; --resume on it starts the next round too.
Output is one JSON envelope capped at 1024 bytes, overflow at detail_path.
Records are published atomically at allocation and every stage, including errors.
Questions preserve tabs for the caller; only recorded answers are replayed.
Use --resume after the caller records the question's answer with
--resolve-key. A worker has no deadline: it ends by its report, or as died when
its pane or process is gone (d-ah-20261110-120551, docs/specs/worker-alive.md).
A live worker that rests, whatever herdr shows it doing, keeps the round waiting;
the Supervisor tells the main session and sends its answer to that worker. A
`blocked:` status line is a status line like any other. A deliver.py that fails
on the brief after the launch was submitted, or on a recorded answer or an
amendment told on resume, does not stop the round; the failed texts of one
resume are recorded under the round's failed-texts/ for the Supervisor.
Completed reviews clean up only that round's ledger tabs, never the worktree.
Nothing lands a branch.

For a question, run pending.py to inspect the stopped attempt before --resume.
"""
from __future__ import annotations

import argparse
import datetime as _dt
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
import lane_stage
import lane_tests  # noqa: E402
import providers
import wait_any as A

VERB = "round"
SCRIPTS = Path(__file__).resolve().parent
# The harness checkout whose scripts start the roles: models.toml is read as
# committed on its local main (docs/specs/model-choice.md item 1).
ROOT = Path(__file__).resolve().parents[3]
EXITS = {"ok": 0, "changes-needed": 10}
STOP_STATES = set(F.STOP_STATES)
WRITER_ROLES = ["writer", "reviewer"]
# Stages after the workers; resuming at one spawns nobody. No round enters
# outside_check any more; a stored round may have stopped there.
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


def refuse(code, message, stop_state="terminal"):
    raise Refusal({"code": code, "message": message}, stop_state)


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
            error = out.get("error") or {"code": "child_failed", "message": script}
            event = F.child_event(error, returncode, script)
            if event in (F.WORKER_GONE, F.TRANSIENT_FAILURE) and F.held(since, settle=True):
                error = {**error, "observed_failure": event, "since": since,
                         "observed_at": time.time(), **F.fields(F.INFRASTRUCTURE_HELD)}
                event = F.INFRASTRUCTURE_HELD
            raise Refusal(error, event)
        return out["result"]
    except (ValueError, KeyError, TypeError) as exc:
        refuse("child_output", f"{script}: invalid JSON envelope: {exc}",
               F.child_event({}, returncode, script))


def finding_form(finding):
    """A finding in its form, `finding: path:line sentence`; one an earlier
    round stored with its tag (`- [blocking] ...`, `- [minor] ...`) is the
    same finding (docs/specs/escalation.md item 4)."""
    if isinstance(finding, str):
        tagged = re.fullmatch(r"- \[(?:blocking|minor)\] (.*)", finding, re.S)
        if tagged:
            return "finding: " + tagged[1]
    return finding


def located(finding):
    finding = finding_form(finding)
    match = (re.fullmatch(r"finding: (\S+):([1-9][0-9]*) \S.*", finding)
             if isinstance(finding, str) else None)
    return match.groups() if match else None


def location(finding):
    where = located(finding)
    if where is None:
        refuse("round_history", "a saved finding has an invalid location")
    return where


def loop_round(record):
    return record["loop_round"]


def roles(record):
    return record["roles"]


def items_of(record):
    """A round's open items; a record that holds none has its findings."""
    return record["open_items"] if isinstance(record.get("open_items"), list) else record["findings"]


ITEM_KEYS = ("source", "test", "output", "amendment")
UNLOCATED = ("acceptance", "worktree", "verdict", "rejoin", "lane-test", "amendment")


def prior_findings(previous, include_closed=False):
    """Earlier items with stable ids, excluding explicitly closed defects.

    History stays intact on disk; a closed item leaves briefs and registries
    (d-ah-20261016-190818).
    """
    rows = []
    for record in previous:
        for index, old in enumerate(items_of(record), 1):
            item = {"finding": old} if isinstance(old, str) else old
            text = finding_form(item.get("finding"))
            if item.get("source") in UNLOCATED:
                if not isinstance(text, str) or not text.strip():
                    refuse("round_history", "a saved open item has no text")
            else:
                location(text)  # refuse malformed history even when the new review has no findings
            row = {"id": f"{loop_round(record)}:{index}", "finding": text}
            row.update({key: item[key] for key in ITEM_KEYS if key in item})
            rows.append(row)
    if include_closed:
        return rows
    closed = {item["id"] for record in previous for item in record.get("closed_items", [])}
    return [row for row in rows if row["id"] not in closed]


def annotate(findings, previous):
    rows = [row for row in prior_findings(previous, include_closed=True) if located(row["finding"])]
    return [{**finding, "prior": [row["id"] for row in rows
             if location(row["finding"]) == location(finding["finding"])]} for finding in findings]


def queue_rows(worktree):
    """Every row of the worktree's state records, each as its latest record holds it."""
    try:
        return S.V3.record_rows(Path(worktree))
    except S.V3.V3Error as error:
        refuse("round_row", str(error))


def main_status(worktree, identity, status):
    """The row's status in the main checkout, which owns the queue (a branch
    lane's own branch until it lands); the lane copy otherwise.

    The main checkout's state records, committed or not, hold a drop at once
    (local-main-pr-only items 5 and 6).
    """
    home = S.V3.records.main_checkout(Path(worktree))
    if not (home / S.V3.records.ROWS).is_dir():
        return status
    # A branch lane's row is its branch's until the lane lands
    # (docs/specs/branch-lanes.md item 5).
    rows = S.V3.record_rows(S.V3.row_tree(home, identity))
    return next((row.get("status") for row in rows if row.get("id") == identity), status)


def assignment(args):
    rows = queue_rows(args.worktree)
    matches = [row for row in rows if row.get("id") == args.row]
    if len(matches) != 1:
        refuse("round_row", "row id must identify exactly one TODO row")
    if main_status(args.worktree, args.row, matches[0].get("status")) != "open":
        refuse("round_row", "row status must be open")
    S.V3.validate_lane(Path(args.worktree), args.lane, *S.V3.load(Path(args.worktree)))
    return S.V3.worker_brief(Path(args.worktree), args.row)


QUOTATION = ("\nReviewer: judge changes against the Spec's Scope and Non-goals, including "
             "edits to the Spec itself; its `## Follow-ups` items are later work, not this lane's, "
             "and do not judge it. Workers may update Execution notes, not adopt new requirements.\n")


def handed_items(previous, record):
    """The previous loop round's open items, which this round's reviewer is handed."""
    rows = prior_findings(previous)  # includes history injected by a controller
    if not rows:
        return []
    handing = loop_round(record) - 1
    # A round that stopped before its review has no items of its own; the
    # round before it still hands over its open items.
    for old in reversed(previous):
        if loop_round(old) == handing and old.get("stop_state") and not items_of(old):
            handing -= 1
    prefix = f"{handing}:"
    return [row for row in rows if row["id"].startswith(prefix)]


def linked_specs(args):
    """The Specs linked with the lane's investigation, for the task of its writer
    and reviewer (docs/specs/spec-link.md item 5); "" when there is none. The
    investigation has the name of the row's Spec."""
    spec = next((row.get("spec") for row in queue_rows(args.worktree) if row.get("id") == args.row), None)
    if not spec:
        return ""
    import investigation_links
    home = S.V3.records.main_checkout(Path(args.worktree)).resolve()
    return investigation_links.worker_text(home, Path(spec).stem)


def task_text(args, previous, record):
    text = assignment(args) + QUOTATION + linked_specs(args)
    findings = prior_findings(previous)
    if findings:
        text += "\nUnclosed previous round findings (verify on the current branch):\n" + json.dumps(findings, ensure_ascii=False) + "\n"
    handed = handed_items(previous, record)
    if handed:
        text += ("\nOpen items handed to this round's reviewer (failing acceptance tests with their output, "
                 "findings reported unfixed). Verify each on the current branch. "
                 "Close it as fixed, already resolved, wrong or out of scope with a one-line reason "
                 "(`closed: <id> <disposition>: <reason>`):\n"
                 + json.dumps(handed, ensure_ascii=False) + "\n")
    # Durable answers, the main session's answers to the lane's escalations
    # and the lane review's judgments (below) are the only caller-authored
    # additions to an assignment.
    # Answers sit directly in each round's run directory; a worker's own
    # files of the same name further down are not answers.
    answers = [R.read_json(path) for path in Path(args.round_dir).expanduser().resolve().glob("round-*/answer-*.json")]
    answers.sort(key=lambda a: (a["question_key"], a["sequence"]))
    # Recorded answers go into the brief as written, without a quotation check.
    record["answers"] = [answer for answer in answers if answer.get("question_kind") == "needs_decision"]
    if record["answers"]:
        text += "\nRecorded answers to needs_decision:\n" + "\n\n".join(R.answer_prompt(a) for a in record["answers"]) + "\n"
    # Beside them, the main session's answers to the lane's escalations: each
    # reaches the first round started after it, never a later one
    # (docs/specs/escalation.md item 6).
    # The round record keeps each answer it was given, with its account.
    given = {a.get("item") for old in previous for a in old.get("escalation_answers", [])}
    escalations = [a for a in R.lane_answers(getattr(args, "judgments", "")) if a.get("item") not in given]
    record["escalation_answers"] = escalations
    if escalations:
        text += "\n" + R.escalation_answers_text(escalations)
    # The other addition: the lane review's judgments, from the controller's
    # per-lane record outside any round directory.
    judgments = R.lane_judgments(getattr(args, "judgments", ""))
    record["judgments"] = [j.get("item") for j in judgments]
    if judgments:
        text += "\n" + R.judgments_text(judgments)
    amended = lane_stage.told(args)
    if amended:
        text += "\n" + amended
    record["amendments_told"] = lane_stage.amendment_count(args)
    return text


def merge_ask(main, files):
    """What is asked of a worker while the script's merge of main is in progress."""
    named = ("Conflicted files: " + ", ".join(files)) if files else "No file is left conflicted"
    return (f"The round's script has started the merge of main commit {main} into this lane worktree and it is "
            f"in progress. {named}. Resolve the conflicts within the row's requirements, stage the files and finish "
            "the merge with a `git commit` that names no path.")


def merge_brief(args):
    """The part of a brief about a merge of main in progress, or ""."""
    being = lane_tests.merge_head(args.worktree)
    if not being:
        return ""
    return ("\nMerge of main in progress. " + merge_ask(being, lane_tests.unmerged(args.worktree))
            + " Finish it before committing anything else. This task authorizes that commit despite the generic "
            "worker no-merge wording. Run no other merge, and do not rebase or discard work. Ask, as you ask any "
            "question, about what the Spec does not settle.\n")


def tell(failed, text, *options):
    """Send a launched worker a recorded answer or what was amended. A failure
    ends no live worker: it is kept in `failed`, and the round goes on waiting
    (docs/specs/worker-alive.md item 8)."""
    try:
        call("deliver.py", *options)
    except Refusal as exc:
        failed.append({"text": text, "reason": f"{exc.error.get('code')}: {exc.error.get('message')}",
                       "nothing_sent": exc.error.get("nothing_sent") is True})


def keep_failed(record, role, failed):
    """The texts that failed at one resume, for the Supervisor's one ESCALATION."""
    if failed:
        R.atomic_json(Path(record["paths"]["directory"]) / "failed-texts" / f"{uuid.uuid4().hex}.json",
                      {"attempt_id": record[role]["attempt_id"], "role": role, "texts": failed})


def wait(entry, ledger, cutoff=0, checkpoint=lambda seq: None):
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
            batch = call("wait_any.py", "--created-file", ledger, "--after-seq", cutoff)
        checkpoint(batch["last_seq"])
        # Questions survive concurrent report publication and never get answered.
        questions = batch.get("open_questions", [])
        if questions:
            question = questions[0]
            raise Refusal({"code": question["kind"], "message": question["line"],
                           "questions": questions, "ledger": str(ledger)}, F.NEEDS_DECISION)
        for event in batch.get("events", []):
            if event["attempt_id"] != entry["attempt_id"]:
                continue
            kind = event["kind"]
            # Every other kind, a closed question's, a status line's or a rest's,
            # ends no wait (docs/specs/worker-alive.md item 1).
            if kind == "infrastructure_hold":
                if event["payload"].get("code") == "reboot_recovery":
                    raise Refusal({"code": "reboot_recovery", "message": "worker identity requires reboot recovery"}, F.INFRASTRUCTURE_HELD)
                # The attempt stays live: wait_any rechecks its report and pane,
                # and ends it as a held `died` only if it is still gone after recovery.
                continue
            if kind in ("died", "failed"):
                raise Refusal({"code": kind, "message": str(event["payload"])},
                              event["payload"].get("failure_event") or F.normalize(condition=kind))
        if any(e["kind"] == "result" and e["attempt_id"] == entry["attempt_id"]
               for e in batch.get("events", [])):
            return batch["last_seq"]
        cutoff = batch["last_seq"]
        if batch.get("kind") == "run_complete":
            refuse("missing_result", "run completed without this attempt's result", F.TRANSIENT_FAILURE)


def ledger_entry(ledger, entry):
    saved = C.load_ledger(str(ledger)) or {}
    matches = [e for e in saved.get("created", []) if e.get("attempt_id") == entry.get("attempt_id")]
    return matches[0] if len(matches) == 1 else None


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


# A round has no retry, so a worker's dispatch name has one key; the suffix
# keeps the name records stored before docs/specs/escalation.md used.
DISPATCH_NAME = "dispatch_name_0"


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


def tab_label(args, record, role, name):
    """The tab carries the Spec's name, as the investigation that wrote it did
    (docs/specs/NAME.md), so the owner sees which work a lane tab is; the
    lane id stands in when the contract names no Spec."""
    lane = getattr(args, "lane", None)
    if not lane:
        return name
    try:
        import tomllib
        spec = tomllib.loads((Path(args.worktree) / "contracts" / f"{lane}.toml").read_text()).get("spec", "")
    except (OSError, ValueError):
        spec = ""
    return f"{Path(spec).stem if spec else lane} · {role} r{record['round']}"


def choice_of(record, key):
    """The provider, model and effort the round holds for `key` (`writer` or
    `reviewer`). A round stored before docs/specs/model-choice.md
    holds none and is not continued: the refusal names the round and the round
    stops as for a withdrawn choice (item 3)."""
    try:
        return providers.require_choice(key, record.get(key))
    except providers.ChoiceRefused as exc:
        refuse("round_no_choice", f"round {record['round']} of lane {record.get('lane')} is not continued: {exc}; "
               "it was stored before roles took their provider, model and effort from models.toml, "
               "and the lane's work goes on in a round allocated after that")


def spawn_worker(args, record, role, name, ledger):
    """The round's metadata travels through spawn into its durable run ledger."""
    choice = choice_of(record, role)
    return call("spawn.py", "--name", name, "--label", tab_label(args, record, role, name),
                "--kind", choice["provider"], "--model", choice["model"], "--effort", choice["effort"],
                "--cwd", args.worktree,
                "--created-file", ledger, "--write", "--worktree", args.worktree,
                "--role", role, "--round", record['round'], "--loop-round", loop_round(record),
                "--task-id", args.row)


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
    told = record.get("amendments_told", 0)
    brief = task_text(args, previous, record)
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
        failed = []  # texts that did not reach the worker at this resume
        if not resume or role != first_role or record["stage"] in ("allocated", "spawn_" + role):
            record["stage"] = "spawn_" + role
            save()
            lane = re.sub(r"[^a-z0-9_-]", "-", args.lane.lower())[:8]
            name = record[role].setdefault(DISPATCH_NAME,
                f"{role[0]}-{lane}-r{record['round']}-{uuid.uuid4().hex[:12]}")
            save()  # persist the dispatch identity before entering spawn
            lane_stage.place_references(args)
            if role == "reviewer":
                record[role]["amendments"] = lane_stage.amendment_count(args)
            # Both workers write: the reviewer fixes what it finds in the lane worktree.
            entry = spawn_worker(args, record, role, name, ledger)
            record[role].update({key: entry.get(key) for key in
                                 ("model", "attempt_id", "dispatch_id", "report", "status_file", "pane_id")})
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
                    state = worker_evidence(ledger, record[role])
                    if published_report(ledger, record[role]) or state["open_questions"]:
                        break
                    tell(failed, R.answer_prompt(answer), "--target", record[role]["pane_id"], "--created-file", ledger,
                         "--answer-id", answer["answer_id"])
        if (resume and role == first_role and record["stage"] == "wait_" + role
                and lane_stage.amendment_count(args) > told and not published_report(ledger, record[role])):
            # A worker resumed after an amendment is told what was amended.
            amended = lane_stage.told(args)
            tell(failed, amended, "--target", record[role]["pane_id"], "--created-file", ledger,
                 "--attempt-id", record[role]["attempt_id"], "--text", amended)
        keep_failed(record, role, failed)
        if record["stage"] == "deliver_" + role:
            # Delivery follows its spawn; an answered needs_decision always
            # resumes at the wait stage.
            entry = record[role]
            options = ["--writer"] if role == "writer" else ["--reviewer", "--fixing", "--base",
                judged_base(args.worktree, args.base), "--branch", args.branch]
            if role == "reviewer" and (record["round"] > 1 or prior_findings(previous)):
                options += ["--prior-findings", registry]
            # The merge is read at each delivery: it may have ended since the
            # round's first worker.
            task.write_text(brief + merge_brief(args), encoding="utf-8")
            try:
                call("deliver.py", "--target", entry["pane_id"], "--created-file", ledger,
                     "--attempt-id", entry["attempt_id"], "--task-file", task, *options)
            except Refusal:
                # A brief that failed after the launch was submitted to the pane
                # ends no worker: the round waits for it, and its report, its
                # going or its rest tells what became of it (worker-alive item 8).
                if (ledger_entry(ledger, entry) or {}).get("spawn_state") not in ("submitted", "running"):
                    raise
        record["stage"] = "wait_" + role
        save()
        def checkpoint(seq):
            record["wait_seq"] = seq
            save()
        # The reviewer starts after the writer's last durable batch, not at zero.
        cutoff = record.get("wait_seq", record["writer"].get("last_seq", 0))
        record[role]["last_seq"] = wait(record[role], ledger, cutoff, checkpoint)
        save()
    if record["stage"] not in ("acceptance_run", "cleanup"):
        record["stage"] = "review_summary"
        save()
        summary = call("review_summary.py", "--report", record["reviewer"]["report"], "--prior-findings", registry)
        record.update(review_verdict=summary["verdict"], checks=summary["checks"], diffstat=summary["diffstat"],
                      findings=annotate(summary["findings"], previous), closed_items=summary.get("closed_items", []),
                      rejected_closures=summary.get("rejected_closures", []))
        lane_stage.note_returned(args, record, prior_findings(previous))
        if "closed" not in record["reviewer"] and record["reviewer"].get("attempt_id"):
            # The reviewer's report is sealed and validated; its tab does not stay
            # open through acceptance (f-ah-20261023-023714).
            record["reviewer"]["closed"] = call("cleanup.py", "--created-file", ledger,
                                                "--attempt-id", record["reviewer"]["attempt_id"])
        record["stage"] = "acceptance_run"
        save()
    if record["stage"] == "acceptance_run":
        acceptance(args, record, save)
        judge(args, previous, record)
        lane_stage.end_of_round(args, record)
        record["stage"] = "cleanup"
        save()
    record["verdict"] = round_verdict(record)
    open_pr(args, record, save)
    record["cleanup"] = call("cleanup.py", "--created-file", ledger)
    record.update(stage="complete", stop_state=None, exit_code=EXITS[record["verdict"]])
    save()


def open_pr(args, record, save):
    """Open or update the lane's PR for a ready round that does not stop."""
    if S.row(args.worktree, args.row) and record["verdict"] == "ok" and not record.get("lane_stop"):
        try:
            record["human_input"] = S.landing_input(args.worktree, args.lane, record["judged_commit"], record)
        except (OSError, ValueError) as exc:
            # The review is already judged; the round stops died, and the
            # next round judges and opens or updates the PR again.
            refuse("landing_input", str(exc),
                   F.TRANSIENT_FAILURE)
        save()


def go_on(args, record, path):
    """Take up the round that stopped for its lane's kept agent. A failure
    leaves the record as it was, so the lane's next round judges again."""
    if not record or record["stage"] != "complete" or not record.get("lane_stop"):
        refuse("round_go_on", "the last round did not stop for its lane's kept agent")
    def save():
        R.atomic_json(path, record)
    try:
        lane_stage.go_on(args, record)
        record["verdict"] = round_verdict(record)
        record["exit_code"] = EXITS[record["verdict"]]
        open_pr(args, record, lambda: None)
    except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
        refuse("round_go_on", str(exc), F.TRANSIENT_FAILURE)
    save()
    return record


def head_of(worktree):
    return W.git(worktree, "rev-parse", "HEAD").stdout.strip()


def worktree_clean(worktree):
    """No change in the lane worktree except the farm's records under
    _dev/farm/, which the controller writes there untracked by design
    (close_lane.py, f-ah-20261107-222005)."""
    return not W.git(worktree, "status", "--porcelain", "--", ".", ":(exclude)_dev/farm/").stdout.strip()


def judged_base(worktree, base):
    """Where the lane last joined main, when at or after its base, else the base.

    Main merged into the lane is main's change, not the lane's; integrate.py
    and todo_v3.py judge landing the same way. Quotations keep the base.
    """
    joined = W.git(worktree, "merge-base", "HEAD", S.V3.selected_main_ref(Path(worktree)), check=False)
    if joined.returncode:
        return base
    joined = joined.stdout.strip()
    if W.git(worktree, "merge-base", "--is-ancestor", base, joined, check=False).returncode:
        return base
    return joined


def run_acceptance(command, worktree):
    """The row's acceptance on the judged commit, run until it ends: (exit code, combined output)."""
    proc = subprocess.run(command, shell=True, cwd=worktree, capture_output=True, text=True, check=False)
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


def joined_main(worktree, main, head):
    return W.git(worktree, "merge-base", "--is-ancestor", main, head, check=False).returncode == 0


def planned_rejoin(worktree, given):
    """The `rejoin` of a new round of a lane with no merge in progress (rows T33
    and T34), {} when the round is given no main."""
    if not given:
        return {}
    main = W.git(worktree, "rev-parse", "--verify", given + "^{commit}").stdout.strip()
    if joined_main(worktree, main, "HEAD"):
        reason = "the lane has it already"
    elif not worktree_clean(worktree):
        reason = "the worktree was not clean"
    else:
        return {"main": main, "state": "merging", "conflicts": []}
    return {"main": main, "state": "settled", "conflicts": [], "reason": reason}


def new_rejoin(worktree, last, given):
    """The `rejoin` a new round's record is first written with: the state is the
    last round's record read together with the worktree (item 7)."""
    before = (last or {}).get("rejoin") or {}
    if before.get("state") == "merging":
        return {"main": before["main"], "state": "merging", "conflicts": []}  # rows T44 and T45
    being = lane_tests.merge_head(worktree)
    if being:  # row T41: no newer main is taken in
        return {"main": being, "state": "conflicted", "conflicts": lane_tests.unmerged(worktree)}
    return planned_rejoin(worktree, given)


def merge_git(worktree, *args):
    return subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, env=lane_tests.environment())


def take_main(args, record, save, left_merging):
    """Merge the record's main into the lane before the round's first worker
    (rows T34 to T39, T44 and T45). A git failure raises with git's message."""
    worktree = Path(args.worktree)
    if left_merging:
        # The last round ended or was killed in `merging`. When the worktree
        # cannot be put back this raises and the state stays `merging`.
        lane_tests.restore(worktree)
        planned = planned_rejoin(args.worktree, args.rejoin_main)
        if planned:
            record["rejoin"] = planned
        else:
            record.pop("rejoin", None)
        save()
    rejoin = record.get("rejoin")
    if not rejoin or rejoin["state"] != "merging":
        return
    main = rejoin["main"]
    named = f"{main[:12]} into {args.branch}"
    # Not committed by `git merge` itself: the message it leaves for a
    # conflicted merge must not begin with `farm:` (item 10).
    command = ["merge", "--no-ff", "--no-commit", "-m", f"Merge main {named}", main]
    done = merge_git(worktree, *command)
    if done.returncode == 0:
        command = ["commit", "--quiet", "-m", f"farm: merge main {named}"]
        done = merge_git(worktree, *command)
        if done.returncode == 0:
            rejoin["state"] = "settled"
            return save()
    elif done.returncode == 1 and command[0] == "merge" and lane_tests.merge_head(worktree):
        rejoin.update(state="conflicted", conflicts=lane_tests.unmerged(worktree))
        return save()
    message = f"git {' '.join(command)} exited {done.returncode}: {(done.stderr or done.stdout).strip()[-500:]}"
    try:
        lane_tests.restore(worktree)
    except ValueError as exc:
        raise ValueError(f"{message}; the worktree could not be put back: {exc}") from exc
    rejoin["state"] = "settled"
    save()
    raise ValueError(message)


def judge_rejoin(args, record, items):
    """The state of the round's merge as the worktree shows it (rows T40 and
    T42), and the open item of a judged commit that lacks the main being merged."""
    rejoin = record.get("rejoin")
    if not rejoin or rejoin.get("reason"):
        return
    being = lane_tests.merge_head(args.worktree)
    if "state" not in rejoin:
        # Stored before docs/specs/automerge.md: settled, or conflicted when a
        # merge is in progress.
        if not being:
            return
        rejoin.update(main=being, conflicts=lane_tests.unmerged(args.worktree))
    rejoin["state"] = "conflicted" if being else "settled"
    if joined_main(args.worktree, rejoin["main"], record["judged_commit"]):
        return
    if being:
        finding = merge_ask(rejoin["main"], lane_tests.unmerged(args.worktree))
    else:
        finding = (f"The merge of main {rejoin['main']} was ended without a commit. The round's script takes in "
                   "main at the start of the next round; this item asks nothing of a worker.")
    items.append({"source": "rejoin", "finding": finding})


def acceptance(args, record, save):
    # The agent-harness checkout's adapter, run in the lane's worktree, which it
    # reads the row, the Spec and `.agent-harness-check` from
    # (docs/specs/farm-any-repo.md items 1, 5).
    command = shlex.join([sys.executable, str(SCRIPTS.parents[2] / "scripts/todo_v3.py"),
                          "acceptance", "--row", args.row])
    # The reviewer's last commit is judged, and the worktree as it was left.
    commit = record["judged_commit"] = head_of(args.worktree)
    record["clean_before_check"] = worktree_clean(args.worktree)
    save()
    code, output = run_acceptance(command, args.worktree)
    if head_of(args.worktree) != commit:
        refuse("round_commit_moved", "the lane moved while acceptance judged it", F.TRANSIENT_FAILURE)
    path = Path(record["paths"]["directory"]) / "acceptance.txt"
    path.write_text(output, encoding="utf-8")
    failed = [] if code == 0 else (failing_tests(output) or [command])
    record["acceptance"] = {"command": command, "commit": commit, "passed": code == 0, "exit": code,
                            "output": str(path), "failed": failed}
    record["clean"] = record["clean_before_check"] and worktree_clean(args.worktree)
    save()


def judge(args, previous, record):
    """Open items, their labels and ids, R5's escalation and R6's done."""
    items = [{"source": "reviewer", **{k: v for k, v in f.items() if k != "prior"}} for f in record["findings"]]
    if record["review_verdict"] != "ok" and not record["findings"]:
        items.append({"source": "verdict", "finding": f"the reviewer's verdict is {record['review_verdict']} "
                      "with no finding reported unfixed"})
    judge_rejoin(args, record, items)
    output = Path(record["acceptance"]["output"]).read_text(encoding="utf-8") if record["acceptance"].get("output") else ""
    for test in record["acceptance"]["failed"]:
        item = {"source": "acceptance", "test": test,
                "finding": f"acceptance test {test} fails on {record['judged_commit'][:12]}",
                "output": failure_output(test, output)}
        items.append(item)
    if not record.get("clean", False):
        items.append({"source": "worktree", "finding": "the worktree is not clean at the judged commit; "
                      "commit or remove the changes"})
    lane_stage.judge_amendments(args, record, items, prior_findings(previous))
    number = loop_round(record)
    for index, item in enumerate(items, 1):
        item["id"] = f"{number}:{index}"
    record["open_items"] = items
    # A finding carries no severity: the round is done only when no item is
    # open (docs/specs/escalation.md item 4).
    record["done"] = (not items and record["acceptance"]["passed"] and record.get("clean", False)
                      and record["acceptance"]["commit"] == record["judged_commit"])
    record["verdict"] = round_verdict(record)


def round_verdict(record):
    """ok only when done, else changes-needed."""
    return "ok" if record["done"] else "changes-needed"


def stop(record, exc):
    exc.stop_state, exc.error, exc.exit_code = F.persist_stop(record, exc.error, exc.event)


def ledger_for(record):
    """A missing ledger is valid only before the first spawn created it."""
    path = record["paths"].get("ledger")
    first = roles(record)[0]
    unspawned = record["stage"] in ("allocated", "spawn_" + first) and not record[first].get("attempt_id")
    if not path or not Path(path).exists():
        if unspawned and not (Path(record["paths"]["directory"]) / "run-owner.json").exists():
            return None
        refuse("ledger_missing", "the round's ledger is missing")
    try:
        saved = C.load_ledger(path)
    except (OSError, ValueError) as exc:
        refuse("ledger_invalid", f"round ledger {path}: {exc}")
    if (not R.is_ledger(saved) or not isinstance(saved["run_id"], str) or not saved["run_id"]
            or any(not isinstance(e, dict) for e in saved["created"])):
        refuse("ledger_invalid", "the round's ledger is corrupt")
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
        for index, old in enumerate(previous):
            if not isinstance(old, dict):
                raise ValueError("expected round record object")
            if old["stage"] not in stages or old.get("stop_state") not in STOP_STATES | {None}:
                raise ValueError("invalid round stage or stop_state")
            if old.get("retry_count", 0) not in (0, 1):
                raise ValueError("invalid round retry count")
            for key in ("lane", "branch", "base", "row", "worktree", "writer", "reviewer", "paths", "findings",
                        "roles", "loop_round"):
                old[key]
            if not isinstance(old["findings"], list) or not isinstance(old["paths"], dict):
                raise ValueError("invalid round findings or paths")
            for role in ("writer", "reviewer"):
                # A record stored before docs/specs/model-choice.md names its
                # provider as `kind`; a later one holds its choice.
                if not isinstance(old[role], dict) or (
                        old[role].get("kind") not in ("codex", "claude") and not (
                            old[role].get("provider") in providers.PROVIDERS
                            and isinstance(old[role].get("model"), str) and isinstance(old[role].get("effort"), str))):
                    raise ValueError("invalid round worker")
            for key in ("record", "directory"):
                if not isinstance(old["paths"][key], str):
                    raise ValueError("invalid round path")
            # A writer works loop round 1, and the round after a stopped round
            # whose writer had not published its report (writer_again).
            again = index > 0 and bool(previous[index - 1].get("stop_state")) and "writer" in roles(previous[index - 1])
            if roles(old) not in (WRITER_ROLES, ["reviewer"]) or (
                    type(old["loop_round"]) is not int or old["loop_round"] < old["round"]
                    or old["loop_round"] == 1 and roles(old) != WRITER_ROLES
                    or old["loop_round"] != 1 and roles(old) == WRITER_ROLES and not again):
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
                if not isinstance(error, dict) or not all(isinstance(error[k], str) for k in ("code", "message")):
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


ARG_DEFAULTS = {"rejoin_main": None, "round_offset": 0, "go_on": False}


def writer_again(last):
    """The round after a stopped round whose writer had not published its
    report has the writer again (docs/specs/escalation.md item 5; this
    narrows d-ah-20261013-124703, a writer works loop round 1 only, which
    d-ah-20261203-135445, partly
    superseded by d-ah-20261203-224914, leaves standing)."""
    if not last or not last.get("stop_state") or "writer" not in roles(last):
        return False
    ledger = last["paths"].get("ledger")
    return not (ledger and Path(ledger).exists() and last["writer"].get("attempt_id")
                and published_report(ledger, last["writer"]))


def drive(args, directory):
    with R.lock(directory / "round.lock", blocking=False):
        failure = R.read_json(directory / "stop.json")
        if failure:
            raise Refusal(failure["error"])
        for name, default in ARG_DEFAULTS.items():  # drive() callers may omit the newer flags
            if not hasattr(args, name):
                setattr(args, name, default)
        previous = history(directory)
        lane_stage.restore_if_marked(args)
        identity = dict(lane=args.lane, branch=args.branch, base=args.base,
                        row=args.row, worktree=args.worktree)
        # Stopped rounds stay recorded as stopped; a plain invocation after a
        # stop allocates the next round, never a recovery of the stopped one.
        for index, old in enumerate(previous):
            if any(old[k] != v for k, v in identity.items()):
                refuse("round_identity", "round directory belongs to a different assignment")
            if old["stage"] != "complete" and not old.get("stop_state") and index != len(previous) - 1:
                refuse("round_incomplete", "a prior round is unfinished")
            if loop_round(old) != args.round_offset + old["round"]:
                refuse("round_identity", "--round-offset differs from the directory's loop rounds")
        last = previous[-1] if previous else None
        if args.go_on:
            return go_on(args, last, directory / f"round-{last['round']}.json" if last else None)
        record = last if last and last["stage"] != "complete" and last.get("stop_state") != "terminal" else None
        if args.rejoin_main and (args.resume or not previous):
            refuse("round_rejoin", "--rejoin-main requires a round on record, without --resume")
        if record and record.get("stop_state") not in (None, "needs_decision"):
            # died, infrastructure_hold, or, in a record stored before
            # docs/specs/escalation.md or worker-alive.md, exhausted or
            # blocked: the next round follows, and the stopped record is kept
            # as it is.
            if args.resume:
                if record["stop_state"] != "blocked":
                    raise Refusal({"code": "round_resume", "message": "only an answered needs_decision can resume"},
                                  record["stop_state"], exit_code=2)
                # A Supervisor with the old code resumes the answered stop of a
                # blocked worker so: the next round follows too.
                args.resume = False
            record = None
        if record:
            path = directory / f"round-{record['round']}.json"
            def save():
                R.atomic_json(path, record)
            try:
                saved = ledger_for(record)
                events = reboot_events(record, saved)
                if events:
                    # Kept as a stop: the round is never recovered in place;
                    # the lane goes on with its next round.
                    record["reboot_recovery"] = {"events": events}
                    stop(record, Refusal({"code": "reboot_recovery", "message": "unfinished round crossed a recorded reboot"}, F.INFRASTRUCTURE_HELD))
                    save()
                # Holding the lock proves the previous controller is gone. A
                # missing exit is never an answer wait.
                if "exit_code" not in record:
                    stop(record, Refusal({"code": "controller_died", "message": "the controller stopped without recording an outcome"}, F.TRANSIENT_FAILURE))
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
            if args.resume:
                if state != "needs_decision":
                    raise Refusal({"code": "round_resume", "message": "only an answered needs_decision can resume"},
                                  state, exit_code=2)
                previous.pop()
            elif state == "needs_decision":
                raise Refusal({"code": "round_incomplete", "message": "a prior round is unfinished"},
                              state, exit_code=2)
            else:
                # died, infrastructure_hold, or exhausted in a record stored
                # before docs/specs/escalation.md: the next round follows.
                record = None
        fresh = record is None
        left_merging = False
        if record is None:
            if args.resume:
                refuse("round_resume", "there is no unfinished round to recover")
            again = writer_again(last)
            stopped = last["paths"].get("ledger") if last and last.get("stop_state") else None
            if stopped and Path(stopped).exists():
                # A stopped round leaves its tabs open; close them, keeping
                # their screens, so the next round has the lane's only writer.
                call("cleanup.py", "--created-file", stopped, "--discard-unfinished")
            number = len(previous) + 1
            path = directory / f"round-{number}.json"
            number_in_loop = args.round_offset + number
            left_merging = ((last or {}).get("rejoin") or {}).get("state") == "merging"
            rejoin = new_rejoin(args.worktree, last, args.rejoin_main)
            # The choice is read now, from models.toml as committed on this
            # checkout's local main, and held by the record from here on.
            try:
                chosen = providers.committed_choices(("writer", "reviewer"), ROOT)
            except providers.ChoiceRefused as exc:
                refuse(exc.code, str(exc))
            record = {**identity, "round": number, "loop_round": number_in_loop,
                      "boot_id": P.current_boot_id(), "boot_observed_at": C.now_iso(),
                      "roles": WRITER_ROLES if number_in_loop == 1 or again else ["reviewer"],
                      "stage": "allocated", "stop_state": None, "verdict": None,
                      "checks": None, "diffstat": None, "findings": [],
                      **({"rejoin": rejoin} if rejoin else {}),
                      "writer": dict(chosen["writer"]),
                      "reviewer": dict(chosen["reviewer"]),
                      "paths": {"record": str(path), "directory": str(directory / f"round-{number}")}}
            def save():
                R.atomic_json(path, record)
        try:
            # Starting or resuming a worker uses a recorded choice; a round
            # without one stops here, naming the round, its question answered
            # or not.
            for role in roles(record):
                choice_of(record, role)
            if args.resume and record.get("stop_state") == "needs_decision":
                resume_ready(record)
            save()
            if fresh:
                take_main(args, record, save, left_merging)
            run(args, previous, record, save, resume=args.resume)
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
    parser = RoundParser(prog="round.py", add_help=False)
    for flag in ("lane", "worktree", "branch", "base", "row", "round-dir"):
        parser.add_argument("--" + flag, required=True)
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--resume", action="store_true")
    recovery.add_argument("--rejoin-main", metavar="COMMIT")
    recovery.add_argument("--go-on", action="store_true")
    parser.add_argument("--round-offset", type=int, default=0)
    parser.add_argument("--judgments", default="",
                        help="the controller's per-lane record; its judgments and answers join the workers' briefs")
    args = parser.parse_args(argv)
    if args.round_offset < 0:
        parser.error("--round-offset must not be negative")
    try:
        if os.environ.get("HERDR_ENV") != "1":
            refuse("not_in_herdr", "HERDR_ENV is not 1")
        args.worktree = str(Path(args.worktree).expanduser().resolve())
        if W.branch_of(Path(args.worktree)) != args.branch:
            refuse("branch_mismatch", "worktree is not on the given branch")
        args.base = W.git(args.worktree, "rev-parse", "--verify", args.base + "^{commit}").stdout.strip()
        if W.git(args.worktree, "merge-base", "--is-ancestor", args.base, "HEAD", check=False).returncode:
            refuse("base_mismatch", "base is not an ancestor of the lane")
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
        C.emit_error(VERB, "round_busy", "another command holds the round lock", exit_code=2)
    except Refusal as exc:
        error = exc.error
        C.emit_error(VERB, error["code"], error["message"], exit_code=exc.exit_code,
                     extra={**error, "stop_state": exc.stop_state})
    except (OSError, ValueError, KeyError, TypeError, W.WorktreeError) as exc:
        C.emit_error(VERB, "round_error", str(exc), exit_code=2,
                     extra={"stop_state": "terminal"})


if __name__ == "__main__":
    main()
