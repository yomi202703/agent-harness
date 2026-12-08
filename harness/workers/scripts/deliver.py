#!/usr/bin/env python3
"""Submit a prompt and confirm delivery, including fresh report/status evidence.

--task-file composes the worker protocol, publication command and role brief.
--writer requires an isolated assigned worktree; --reviewer adds the report
format, with --fixing for a reviewer that fixes and commits within scope.
For a Spec row the supplied Spec is the implementation instruction: the brief
is the attempt line, the task, then the instructions, and send_back.py takes
what the worker sends back (docs/specs/lane-review-text.md).
For parallel assignments wait_any.py handles batches, re-arm and acknowledgement.

--resolve-key records the question revision, per-question sequence, stable
answer id and exact text before sending. Recording failure sends nothing;
repeating accepted text reuses its id. --answer-id replays that record without
changing it. Receipts are evidence, not authority to reopen an answer. Recorded
answers reach replacement briefs. An answer is the caller's nonempty text,
recorded and delivered as written.
The caller decides authority, never by approving permission with key presses.
Codex delivery uses its thread; other agents receive agent prompt. A round's
worker herdr shows blocked right before a text is sent to it is first sent the
one key esc, which declines what its screen asks for, and the text once it is no
longer blocked; one that stays blocked is not sent it. No other key is sent
(docs/specs/worker-alive.md item 5). With --while-waited a text is sent only
while the round still waits for the worker (error wait_ended). With
--only-working it is sent only to a worker herdr shows `working` right before
the sending, and no key is sent (error not_working): a text an investigate
agent sends to a lane's workers (docs/specs/inv-toolkit.md item 8).
Recovery reads sealed reports before replaying unfinished work.

An agent that was `done` has started when it is seen `working` or with a higher
`state_change_seq`, or by fresh report files, within --timeout-ms; its own
`done`, or that `done` become `idle` by a look, ends no wait. An error says
`given`, that the text may have reached the agent (`nothing_sent` is its
opposite, for a round's texts), and when it did not, `held`: `dialog` or `herdr`
when only a dialog or a herdr that does not answer held it back, else null.
"""
from __future__ import annotations

import os
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _run_state as R  # noqa: E402
import _worker_failure as F  # noqa: E402
import wait_any as A  # noqa: E402
import review_summary as V  # noqa: E402
import _reports as P
import _start as S  # noqa: E402
import _spec
import providers

VERB = "deliver"
DEFAULT_TIMEOUT_MS = 15000
DEFAULT_PROMPT_TIMEOUT_MS = 30000
ROUND_WORKERS = ("writer", "reviewer")
# How often a `done` agent is read while it is given time to start.
DONE_POLL_S = 0.1
# Errors of a call that leave open whether the text was given to the agent: no
# answer came, or none that can be read, as when the server closes the
# connection (`EmptyResponse`).
UNTOLD_CODES = {"timeout", "unparseable", "socket_error"}
# Errors that say herdr does not answer or is not running.
NO_ANSWER_CODES = UNTOLD_CODES | {"server_not_running", "server_down", "herdr_missing"}


def may_have_sent(call: dict) -> bool:
    """Whether the prompt of this call may have reached the agent: it succeeded,
    or ended without a refusal that says nothing was sent."""
    code = C.error_code(call)
    return call["exit"] == 0 or code is None or code in UNTOLD_CODES or call.get("untold", False)


def queues_later_prompts(kind) -> bool:
    entry = providers.PROVIDERS.get(kind)
    return entry is not None and entry.later_prompt == "codex-queue"


def send_prompt(target: str, text: str, timeout_ms: int, entry: dict | None = None) -> dict:
    """A later prompt, by the route of the worker's provider: a thread queue
    (Codex, which requires its thread) or herdr's agent prompt (typed keys)."""
    if entry and queues_later_prompts(entry.get("kind")):
        if not entry.get("codex_thread"):
            # Typed Enter can leave Codex's composer unsent even while the
            # worker is working, so its status cannot confirm this prompt.
            raise F.WorkerFailure(
                F.TRANSIENT_FAILURE,
                f"codex worker {target} is undeliverable without its thread id; no prompt sent",
                code="codex_thread_missing",
            )
        call = S.queue(entry["codex_thread"], text, timeout_ms)
        if call["failure_event"] == F.TRANSIENT_FAILURE:
            # A failed queue takes the pane's own verdict, gone or blocked, as
            # herdr would give it of a typed prompt; anything else stays transient.
            observed = C.run_herdr(["agent", "get", target], 30)
            event = F.observation(observed)
            if event in (F.WORKER_GONE, F.WORKER_BLOCKED):
                call["untold"] = C.error_code(call) in UNTOLD_CODES
                call["json"] = {"error": {"code": F.diagnostic_code(event),
                                          "message": f"{call['json']['error']['message']}; agent get: {observed['json']}"}}
                call["failure_event"] = event
        return call
    return C.run_herdr(["agent", "prompt", target, text], timeout_ms / 1000)


def round_worker(entry: dict | None) -> bool:
    """Whether the entry is a round's writer or reviewer, not an investigation's agent."""
    return bool(entry) and entry.get("role") in ROUND_WORKERS


def agent_status(call: dict) -> str | None:
    return ((call["json"].get("result") or {}).get("agent") or {}).get("agent_status") if call["exit"] == 0 else None


def unblock(observed: dict, target: str, delivery: "Delivery", timeout_ms: int) -> dict:
    """The observation to send on: `observed`, or, for a blocked worker, the
    first one after esc that no longer shows it blocked. Only herdr's status
    decides; no screen is read and no other key is sent."""
    if agent_status(observed) != "blocked":
        return observed
    C.run_herdr(["agent", "send-keys", target, "esc"], 30)
    end = time.monotonic() + timeout_ms / 1000
    while True:
        observed = C.run_herdr(["agent", "get", target], 30)
        if agent_status(observed) != "blocked":
            return observed
        if time.monotonic() >= end:
            delivery.held = "dialog"
            delivery.error("worker_blocked", "herdr still shows the worker blocked after esc; the text was not sent",
                           event=F.WORKER_BLOCKED)
        C.sleep(0.5)


def record_start(created_file: str, attempt_id: str, **fields) -> None:
    """Persist what the deferred start changed on this attempt's ledger entry."""
    with R.lock(R.run_dir(created_file) / "ledger.lock"):
        ledger = C.load_ledger(created_file)
        for entry in ledger.get("created", []):
            if R.attempt(entry) == attempt_id:
                entry.update(fields)
        C.write_ledger(created_file, ledger)


def report_stamp(report: str | None) -> list[int] | None:
    """The report file's own size and mtime, or None: the status file never counts."""
    if not report or not os.path.isfile(report):
        return None
    info = os.stat(report)
    return [info.st_size, info.st_mtime_ns]


def launch_brief(entry: dict, text: str) -> bool:
    """Whether this run's text is the launch's brief: a deferred entry's text
    becomes it; a submitted or running entry's brief is its brief_file."""
    if entry.get("spawn_state") == "deferred":
        return True
    with open(entry["brief_file"], "r", encoding="utf-8", newline="") as fh:
        return fh.read() == text


def launch(args, selected, text, delivery, measure, delivered) -> dict:
    # Serialize the attempt's first delivery without holding ledger.lock across
    # record_start. Concurrent calls cannot overwrite a submitted brief.
    directory = R.run_dir(args.created_file)
    with R.lock(directory / f"launch-{args.attempt_id}.lock"):
        ledger = C.load_ledger(args.created_file)
        current = next(e for e in ledger["created"] if R.attempt(e) == args.attempt_id)
        brief = launch_brief(current, text)
        if current.get("spawn_state") == "running":
            if brief:
                delivered("existing_dispatch", 0)
            return current
        return _launch(args, current, text, delivery, measure, delivered, brief)


def _launch(args, selected: dict, text: str, delivery: "Delivery", measure: dict, delivered,
            brief: bool) -> dict:
    """Launch a deferred worker by a script run in its pane's shell, or observe
    one already submitted (d-ah-20261009-190153, `_start.py`). Emits, except
    for a text other than the launch's brief once the launch is confirmed:
    then it returns the running entry, and that text is still to be sent."""
    error = delivery.error
    kind, pane = selected["kind"], args.target
    own_report = args.report or selected.get("report")
    if selected.get("spawn_state") == "deferred":
        # herdr refuses a multi-line agent argument (f-ah-20261009-161132): the
        # brief goes to a file and the command line carries one line naming it.
        brief_path = S.brief_file(args.created_file, args.attempt_id, selected.get("report"))
        line = S.bootstrap(brief_path)
        script = S.script_file(brief_path, args.attempt_id)
        if not (S.argv_safe(line) and S.argv_safe(S.launch_command(script))):
            error("agent_start_failed", f"brief path {brief_path!r} cannot go on a command line; nothing sent",
                  exit_code=2, extra=measure)
        os.makedirs(os.path.dirname(brief_path), exist_ok=True)
        with open(brief_path + ".tmp", "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(brief_path + ".tmp", brief_path)
        measure["brief_file"] = brief_path
        with C.stage("launch_idle_check"):
            idle, info = S.shell_idle(pane, kind)
        if not idle:
            busy = [p.get("argv0") or p.get("name") for p in info.get("foreground_processes") or []]
            error("occupied", f"pane {pane}'s shell is not idle (foreground {busy}); nothing sent, "
                  "the entry stays deferred, so deliver can be rerun", event=F.TRANSIENT_FAILURE, extra=measure)
        try:
            S.write_script(script, [providers.get(kind).executable, *selected.get("agent_argv", []), line])
        except FileExistsError:
            error("launch_script_exists", f"{script} already exists for a deferred entry; nothing sent",
                  exit_code=2, extra=measure)
        except ValueError as exc:
            error("agent_start_failed", f"{exc}; nothing sent", exit_code=2, extra=measure)
        # The intent precedes any terminal input: from here on a rerun only observes.
        intent = {"spawn_state": "submitted", "launch_script": script, "launch_line": line,
                  "brief_file": brief_path, "submitted_at": C.now_iso(), "submitted_epoch": time.time() - 2,
                  "report_at_submit": report_stamp(own_report)}
        record_start(args.created_file, args.attempt_id, **intent)
        selected.update(intent)
        measure["launch_script"] = script
        with C.stage("launch_submit"):
            sent = time.monotonic()
            call = S.submit(pane, script)
            measure["prompt_s"] = round(time.monotonic() - sent, 3)
        delivery.given = may_have_sent(call)
        if call["exit"] != 0:
            event = F.observation(call) or F.TRANSIENT_FAILURE
            record_start(args.created_file, args.attempt_id, launch_state="launch_unconfirmed")
            error(F.delivery_code(call, event, "agent_start_failed" if event == F.TERMINAL_REFUSAL
                                  else "launch_unconfirmed"),
                  f"pane run of the launch failed: {call['json']}; the entry stays submitted and is never "
                  "submitted again", event=event, exit_code=2 if event == F.TERMINAL_REFUSAL else 1,
                  extra={**measure, "launch_state": "launch_unconfirmed"})
        delivery.sent = True
        delivery.evidence()
        prompts = 1
    else:
        line, script, brief_path = selected["launch_line"], selected["launch_script"], selected["brief_file"]
        measure.update(brief_file=brief_path, launch_script=script, resubmitted=False)
        prompts = 0

    def report_written():
        # Only the report itself, written since the launch was submitted.
        stamp = report_stamp(own_report)
        return P.prepared(selected) and stamp != selected.get("report_at_submit")

    with C.stage("launch_observe"):
        seen = S.observe(pane, kind, selected["name"], line, report_written)
    if seen["state"] == "blocked" and not brief and round_worker(selected):
        # A launched worker stopped at a question is sent this text as any other is.
        delivery.still_waited()
        unblock(seen["call"], pane, delivery, args.timeout_ms)
        with C.stage("launch_observe"):
            seen = S.observe(pane, kind, selected["name"], line, report_written)
    measure["launch_state"] = seen["state"]
    if "start_pid" in seen:
        measure["start_pid"] = seen["start_pid"]
    if seen["state"] == "confirmed":
        fields = {"spawn_state": "running", "started": True, "launch_state": "confirmed",
                  "confirmed_by": seen["confirmed_by"],
                  **({"start_pid": seen["start_pid"]} if "start_pid" in seen else {})}
        # Recorded before the thread lookup, so an interrupted or failed lookup
        # still leaves a started entry: wait_any watches it and no rerun launches it again.
        record_start(args.created_file, args.attempt_id, **fields)
        selected.update(fields)
        if queues_later_prompts(kind) and seen["confirmed_by"] == "process_argv":
            # Only a launch tied to its process names the pane's thread.
            with C.stage("codex_thread"):
                thread = S.find_codex_thread(brief_path, selected["submitted_epoch"])
            record_start(args.created_file, args.attempt_id, codex_thread=thread)
            selected["codex_thread"] = thread
            measure["codex_thread"] = thread
        if not brief:
            return selected
        delivered(seen["confirmed_by"], prompts)
    record_start(args.created_file, args.attempt_id, launch_state=seen["state"],
                 **({"launch_reason": seen["reason"]} if "reason" in seen else {}))
    if seen["state"] in ("blocked", "gone"):
        delivery.check(seen["call"], f"the launched worker is {seen['state']}; the launch is not re-sent",
                       extra=measure)
    if seen["state"] == "launched_unregistered":
        error("launched_unregistered", f"the worker's process holds this launch, but {seen['reason']}; "
              "the launch is not re-sent, and its report can still complete it",
              event=F.TRANSIENT_FAILURE, extra=measure)
    error("launch_unconfirmed", f"no {kind} process holding this launch's line appeared in {pane} within "
          f"{S.LAUNCH_OBSERVE_S:g} s and no fresh report exists; the launch is not re-sent",
          event=F.TRANSIENT_FAILURE, extra=measure)


def wait_working(target: str, timeout_ms: int) -> dict:
    return C.run_herdr(["agent", "wait", target, "--until", "working", "--until", "done", "--timeout", str(timeout_ms)], timeout_ms / 1000 + 30)


class Delivery:
    """Answer acceptance is write-ahead; receipts are best-effort evidence."""
    def __init__(self):
        self.sent = False
        # `given`: the text may have reached the agent. `held`: why, when it
        # did not, the send can simply wait.
        self.given = False
        self.held = None
        self.waited = None  # (run directory, attempt) of a text sent only while waited for
        self.resolution = {}
        self.receipt = None

    def error(self, code, message, *, event=F.TERMINAL_REFUSAL, exit_code=1, extra=None):
        C.emit_error(VERB, code, message, exit_code=exit_code,
                     extra={**(extra or {}), **self.resolution,
                            "prompt_sent": self.sent, "given": self.given, "nothing_sent": not self.given,
                            "held": None if self.given else self.held, **F.fields(event)})

    def still_waited(self):
        """Refuse a text the round's wait for the worker no longer takes."""
        if self.waited:
            reason = R.wait_ended(*self.waited)
            if reason:
                self.error("wait_ended", f"{reason}; nothing sent")

    def check(self, call, context, *, bound=True, fallback="error", allow=(), extra=None):
        event = F.observation(call, bound=bound)
        if event is not None and event not in allow:
            self.held = ("dialog" if event == F.WORKER_BLOCKED
                         else "herdr" if C.error_code(call) in NO_ANSWER_CODES else None)
            self.error(F.delivery_code(call, event, fallback),
                       f"{context}: {call['json']}", event=event,
                       exit_code=2 if event == F.TERMINAL_REFUSAL else 1, extra=extra)
        return event

    def recorded(self, directory, value):
        self.receipt = directory / f"delivery-{uuid.uuid4().hex}.json"
        self.resolution = {"answer_id": value["answer_id"],
                           "answer_record": str(directory / f"answer-{value['answer_id']}.json"),
                           "resolved_key": value["question_key"], "receipt": str(self.receipt)}

    def evidence(self, confirmed=False):
        if self.receipt is not None:
            try:
                R.atomic_json(self.receipt, {**self.resolution, "prompt_sent": self.sent,
                    "delivery_confirmed": confirmed, "recorded_at": C.now_iso()})
            except OSError:
                pass  # Evidence cannot revoke or prevent an accepted answer.

    def confirm(self):
        self.evidence(confirmed=True)
        return self.resolution


def main(argv: list[str] | None = None) -> None:
    delivery = Delivery()
    try:
        deliver(argv, delivery)
    except R.RunIdentityMismatch as exc:
        delivery.error("run_identity_mismatch", str(exc), exit_code=2)
    except F.WorkerFailure as exc:
        # A deferred launch's idle-shell check reads the pane (_start.shell_idle).
        delivery.error(exc.error["code"], str(exc), event=exc.failure_event)
    except C.HerdrCallError as exc:
        delivery.held = "herdr"
        delivery.error("error", str(exc), event=F.exception_event(exc))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        delivery.error("local_state_failed", str(exc), exit_code=2)


SPEC_END = "\n</spec>\n"


def with_prior_reports(task: str, paths) -> str:
    """The task with the reports of earlier attempts named. In a task that opens
    with the Spec in its tags they follow the Spec, the quotation and the linked
    Specs, before the round's other texts (docs/specs/lane-review-text.md item
    5); any other task they open."""
    block = ("## Prior attempt reports\n"
             "Read these reports before choosing an approach; they record what earlier "
             "attempts tried and reverted.\n" + "\n".join(f"- {path}" for path in paths) + "\n\n")
    end = task.find(SPEC_END)
    if not task.startswith("<spec ") or end < 0:
        return block + task
    at = end + len(SPEC_END)
    # The quotation, then the linked Specs when there are any: each one
    # paragraph that opens with an empty line.
    for opening in ("\n", "\nLinked Specs"):
        if not task.startswith(opening, at):
            break
        following = task.find("\n\n", at + 1)
        at = len(task) if following < 0 else following + 1
    return task[:at] + block + task[at:]


def deliver(argv: list[str] | None = None, delivery=None) -> None:
    delivery = delivery or Delivery()
    error = delivery.error
    parser = C.ArgumentParser(prog="deliver.py", add_help=False)
    parser.add_argument("--target", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--text")
    group.add_argument("--text-file")
    group.add_argument("--task-file")
    group.add_argument("--answer-id")
    parser.add_argument("--report")
    parser.add_argument("--created-file")
    parser.add_argument("--attempt-id")
    parser.add_argument("--resolve-key")
    parser.add_argument("--while-waited", action="store_true")
    parser.add_argument("--only-working", action="store_true")
    role = parser.add_mutually_exclusive_group()
    role.add_argument("--writer", action="store_true")
    role.add_argument("--reviewer", action="store_true")
    parser.add_argument("--prior-report", action="append", default=[], metavar="PATH")
    parser.add_argument("--prior-findings")
    parser.add_argument("--fixing", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--branch")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    parser.add_argument("--prompt-timeout-ms", type=int, default=DEFAULT_PROMPT_TIMEOUT_MS)
    args = parser.parse_args(argv)
    replaying = bool(args.answer_id)
    if args.prior_report and not (args.writer and args.task_file):
        parser.error("--prior-report requires --writer and --task-file")
    if args.prompt_timeout_ms <= 0:
        parser.error("--prompt-timeout-ms must be positive")
    if (args.resolve_key or args.answer_id) and not args.created_file:
        parser.error("--resolve-key and --answer-id require --created-file")
    if args.while_waited and not args.created_file:
        parser.error("--while-waited requires --created-file")
    if args.resolve_key and args.answer_id:
        parser.error("--resolve-key and --answer-id are mutually exclusive")
    if args.resolve_key and args.task_file:
        parser.error("--resolve-key takes --text or --text-file, not --task-file")
    ledger = C.load_ledger(args.created_file) if args.created_file else None
    selected = None
    if ledger is not None and (not R.is_ledger(ledger)
            or not isinstance(ledger["run_id"], str) or not ledger["run_id"]
            or any(not isinstance(e, dict) for e in ledger["created"])):
        error("ledger_invalid", "expected ledger with run_id and created list", exit_code=2)
    if ledger:
        with R.lock(R.run_dir(args.created_file) / "ledger.lock"):
            R.admit_ledger(args.created_file, ledger)
        entries = [e for e in ledger.get("created", [])
                   if args.target in (e.get("name"), e.get("pane_id"))
                   and (not args.report or os.path.realpath(e.get("report", "")) == os.path.realpath(args.report))
                   and (not args.attempt_id or R.attempt(e) == args.attempt_id)]
        if len(entries) != 1:
            error("question_not_found", "target/report must identify one ledger attempt", exit_code=2)
        selected = entries[0]
        # A durable seal survives the boot change; its delivery sends nothing below.
        if P.predates_reboot(selected) and not P.complete(selected):
            error("reboot_recovery", "the worker predates a reboot; recover its round before delivery; nothing sent",
                  event=F.INFRASTRUCTURE_HELD, exit_code=2)
        args.attempt_id = R.attempt(selected)
        if args.task_file and not args.report:
            args.report = selected.get("report")
    elif args.created_file:
        error("question_not_found", "ledger not found", exit_code=2)
    elif args.task_file:
        # Spawn binds the report to an attempt only its ledger names; a brief composed
        # without it would carry no id publish_report.py accepts (G7).
        error("report_identity_missing", "--task-file needs --created-file, whose ledger binds the report",
              exit_code=2)
    if args.reviewer and not all((args.base, args.branch, args.task_file, args.report)):
        parser.error("--reviewer requires --base, --branch, --task-file and --report")
    if not args.reviewer and (args.base is not None or args.branch is not None):
        parser.error("--base and --branch require --reviewer")
    if args.fixing and not args.reviewer:
        parser.error("--fixing requires --reviewer")
    if args.prior_findings and not args.reviewer:
        parser.error("--prior-findings requires --reviewer")
    try:
        prior_findings = V.load_prior(args.prior_findings) if args.prior_findings else None
    except (OSError, ValueError, TypeError):
        error("review_malformed", "invalid prior findings registry", exit_code=2)
    C.set_trace_path(args.report if args.report and os.path.isabs(args.report) else None)
    C.begin()
    if os.environ.get("HERDR_ENV") != "1":
        error("not_in_herdr", "HERDR_ENV is not 1")

    if args.task_file is not None and (not args.report or not os.path.isabs(args.report)):
        error("report_not_absolute", "--task-file requires --report ABS_PATH", exit_code=2)
    if args.task_file is None and (args.report is not None or args.writer or args.reviewer):
        parser.error("--report, --writer and --reviewer require --task-file")
    if args.task_file is not None:
        with open(args.task_file, "r", encoding="utf-8") as fh:
            task = fh.read()
            if args.prior_report:
                task = with_prior_reports(task, args.prior_report)
            spec_task = bool(selected.get("cwd") and selected.get("task_id")
                             and _spec.row(selected["cwd"], selected["task_id"]))
            text = (C.compose_reviewer_brief(args.report, task, args.base, args.branch, args.attempt_id, prior_findings,
                                             args.fixing, spec_task=spec_task)
                    if args.reviewer else C.compose_brief(args.report, task, args.writer, args.attempt_id,
                                                         spec_task=spec_task))
        directory = os.path.dirname(args.report)
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, "brief.txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
    elif args.text_file is not None:
        with open(args.text_file, "r", encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = args.text

    if args.resolve_key or args.answer_id:
        directory = R.run_dir(args.created_file)
        if args.resolve_key and not text.strip():
            error("answer_empty", "an answer must be non-empty", exit_code=2)
        try:
            with R.lock(directory / "state.lock"):
                state, _ = R.load(directory, ledger["run_id"])
                state, events = A.scan(ledger, state, 0, observe_panes=False)
                R.commit(directory, state, events)
                recorded = R.answers(directory, ledger["run_id"])
                if args.answer_id:
                    matches = [a for a in recorded if a["answer_id"] == args.answer_id]
                    if len(matches) != 1:
                        error("answer_not_found", "answer id must identify one recorded answer", exit_code=2)
                    value = matches[0]
                else:
                    eligible = {R.attempt(selected)}
                    matches = [q for q in state["open_questions"].values()
                               if q["attempt_id"] in eligible
                               and args.resolve_key in (q["key"], q["question_key"])]
                    if len(matches) == 1:
                        value = R.record_answer(directory, ledger["run_id"], matches[0], text)
                    else:
                        # Repeating the same keyed answer reuses its identity;
                        # changing an accepted answer is never a resend.
                        replaying = True
                        matches = [a for a in recorded if a["attempt_id"] in eligible
                                   and args.resolve_key in (a["question_key"], a["question_key"].split(":", 1)[-1])]
                        if not matches:
                            error("question_not_found", "key must identify a question for this target", exit_code=2)
                        value = max(matches, key=lambda a: a["sequence"])
                        if value["answer"] != text:
                            # A different answer supersedes the recorded one: a
                            # new record with the next sequence, never an edit of
                            # the old one, so replays carry it (f-ah-20261025-182101).
                            replaying = False
                            value = R.record_answer(directory, ledger["run_id"], {
                                "question_key": value["question_key"], "event_id": value["question_event"],
                                "attempt_id": value["attempt_id"], "kind": value["question_kind"]}, text)
            delivery.recorded(directory, value)
            text = R.answer_prompt(value)
        except R.RunIdentityMismatch as exc:
            error("run_identity_mismatch", str(exc), exit_code=2)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            error("answer_record_failed", str(exc), exit_code=2)

    # A ledger binds the attempt to its pane even if a later worker reuses a name.
    if selected:
        args.target = selected.get("pane_id") or args.target
    def restored(observed):
        # A restored pane is this attempt's only while it holds the restored
        # session; another agent there never receives the round's prompt.
        agent = ((observed.get("json") or {}).get("result") or {}).get("agent")
        if selected and selected.get("restored_session") and not P.matches_agent(selected, agent):
            error("reboot_recovery", "the restored pane no longer holds this worker's session; no further prompt sent",
                  event=F.INFRASTRUCTURE_HELD, exit_code=2)
    def completed_replay(prompts=0):
        # A report published after the question means the worker finished; the
        # wait stage seals it, so replay sends nothing even before the seal.
        if replaying and selected and P.prepared(selected):
            C.emit_result(VERB, {"prompts": prompts, **delivery.resolution, "confirmed_by":
                                 "worker_report" if P.complete(selected) else "published_report"})

    completed_replay()
    if args.while_waited:
        delivery.waited = (R.run_dir(args.created_file), args.attempt_id)
        delivery.still_waited()
        if P.complete(selected):
            error("wait_ended", "the worker's report is final; nothing sent")
    if selected and P.complete(selected):
        C.emit_result(VERB, {"prompts": 0, "confirmed_by": "worker_report", **delivery.resolution})
    # A deferred entry is launched here; a submitted one was, by an earlier
    # run, and its launch is only observed again, never submitted twice
    # (d-ah-20261009-190153). A run whose text is not the launch's brief then
    # sends that text as a later prompt once the launch is confirmed.
    lifecycle = selected.get("spawn_state") if selected else None
    deferred = lifecycle in ("deferred", "submitted")
    prior_seq = None
    prior_status = "idle" if lifecycle == "deferred" else lifecycle
    prompts = 0
    # How close the brief came to its bound: bytes sent and the slowest prompt call.
    measure = {"brief_bytes": len(text.encode("utf-8")), "prompt_s": 0.0,
               "prompt_timeout_ms": args.prompt_timeout_ms}
    t0 = time.monotonic()
    def unconfirmed(message):
        error("delivery_unconfirmed", message,
              event=F.TRANSIENT_FAILURE)

    def delivered(confirmed_by=None, count=None):
        result = {"prompt_exit": 0, "wait_s": round(time.monotonic() - t0, 3),
                  "prompts": prompts if count is None else count,
                  "prior_status": prior_status, **measure, **delivery.confirm()}
        if confirmed_by:
            result["confirmed_by"] = confirmed_by
        C.emit_result(VERB, result)

    if deferred:
        # Returns only for a text other than the launch's brief, its launch confirmed.
        selected.update(launch(args, selected, text, delivery, measure, delivered))
    prior = C.run_herdr(["agent", "get", args.target], 30)
    completed_replay()  # The worker may finish during a slow pane observation.
    if args.only_working:
        restored(prior)
        delivery.still_waited()
        if agent_status(prior) != "working":
            error("not_working", f"herdr shows the worker {agent_status(prior) or 'unknown'}, not working; "
                  "nothing sent", exit_code=1)
    elif round_worker(selected):
        restored(prior)  # another agent in a restored pane is sent no key either
        delivery.still_waited()
        prior = unblock(prior, args.target, delivery, args.timeout_ms)
    prior_status = (((prior["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
    delivery.check(prior, "cannot establish prior agent status; no prompt sent",
                   bound=selected is not None, fallback="delivery_unconfirmed")
    if prior_status is None:
        error("delivery_unconfirmed", "cannot establish prior agent status; no prompt sent",
              event=F.TRANSIENT_FAILURE)
    if prior_status != "working":
        prior_seq = (prior["json"]["result"].get("agent") or {}).get("state_change_seq")
    restored(prior)

    def moved(observation):
        """The agent changed state after the prompt: it took the input, even
        when a fast turn was over before any observation."""
        seq = (((observation.get("json") or {}).get("result") or {}).get("agent") or {}).get("state_change_seq")
        return isinstance(prior_seq, int) and isinstance(seq, int) and seq > prior_seq

    # A completed pane can stay done throughout a fast new attempt. Snapshot
    # disk evidence before sending, so old report/status files cannot confirm it.
    def evidence():
        if not args.report:
            return None
        return (C.read_status(args.report),
                os.stat(args.report).st_mtime_ns if os.path.isfile(args.report) else None)

    before = evidence()
    def fresh_evidence():
        after = evidence()
        return after is not None and after != before and (after[0] or after[1] is not None)

    if (selected and queues_later_prompts(selected.get("kind")) and not selected.get("codex_thread")
            and selected.get("brief_file") and selected.get("submitted_epoch") is not None):
        # A launch confirmed by its report, or one whose lookup ran out, still
        # names its thread by the brief path; one probe, its rollout is written by now.
        with C.stage("codex_thread"):
            thread = S.find_codex_thread(selected["brief_file"], selected["submitted_epoch"], 0)
        if thread:
            record_start(args.created_file, args.attempt_id, codex_thread=thread)
            selected["codex_thread"] = thread
            measure["codex_thread"] = thread

    for round_no in (1, 2):
        completed_replay(prompts)
        if delivery.waited:
            if not delivery.sent:
                delivery.still_waited()
            elif R.wait_ended(*delivery.waited):
                delivered("wait_ended")  # sent once already; not sent again
        with C.stage("reprompt" if round_no > 1 else "prompt_send", round=round_no):
            sent = time.monotonic()
            given = delivery.given
            delivery.given = True  # Until the call says nothing was sent.
            try:
                prompt = send_prompt(args.target, text, args.prompt_timeout_ms, selected)
            except (F.WorkerFailure, C.HerdrCallError):
                delivery.given = given  # Raised before anything was sent.
                raise
            delivery.given = given or may_have_sent(prompt)
            if prompt["exit"] == 0:
                delivery.sent = True
                delivery.evidence()
            measure["prompt_s"] = max(measure["prompt_s"], round(time.monotonic() - sent, 3))
        prompts += 1
        completed_replay(prompts)
        delivery.check(prompt, f"agent prompt {round_no} failed", extra=measure)
        if prior_status == "done":
            # herdr's `agent wait` would return at once on the `done` the agent
            # showed before it could start, so it is read until it has, and the
            # task is never sent a second time.
            with C.stage("wait_started", round=round_no):
                deadline = time.monotonic() + args.timeout_ms / 1000
                while True:
                    completed_replay(prompts)
                    observed = C.run_herdr(["agent", "get", args.target], 30)
                    if fresh_evidence():
                        delivered("attempt_files")
                    if observed["exit"] == 0:
                        agent = (observed["json"].get("result") or {}).get("agent") or {}
                        if agent.get("agent_status") == "working":
                            delivered("agent_get")
                        if moved(observed):
                            delivered("state_change")
                    gone = F.observation(observed, bound=selected is not None) == F.WORKER_GONE
                    if gone or time.monotonic() >= deadline:
                        break
                    C.sleep(DONE_POLL_S)
            delivery.check(observed, "delivery observation failed", fallback="delivery_unconfirmed")
            unconfirmed(f"the done agent was not seen to start within {args.timeout_ms} ms; no re-prompt sent")
        with C.stage("wait_working", round=round_no):
            waited = wait_working(args.target, args.timeout_ms)
        completed_replay(prompts)
        if not fresh_evidence():
            delivery.check(waited, "delivery wait failed",
                           allow=(F.TRANSIENT_FAILURE,))
        if waited["exit"] == 0 and "result" in waited["json"]:
            status = ((waited["json"]["result"].get("agent") or {}).get("agent_status"))
            if status in ("working", "done"):
                delivered()
            if moved(waited):
                delivered("state_change")
        if fresh_evidence():
            delivered("attempt_files")
        # A timeout may miss a fast working -> done transition. Never repeat a
        # task unless a fresh observation says the worker can accept input.
        observed = C.run_herdr(["agent", "get", args.target], 30)
        completed_replay(prompts)
        status = (((observed["json"].get("result") or {}).get("agent") or {}).get("agent_status"))
        delivery.check(observed, "delivery observation failed",
                       fallback="delivery_unconfirmed")
        if observed["exit"] == 0:
            if status in ("working", "done"):
                delivered("agent_get")
            if moved(observed):
                delivered("state_change")
            if status in ("idle", "ready"):
                if args.only_working:
                    # No text goes to a screen herdr shows idle (docs/specs/inv-toolkit.md item 8).
                    unconfirmed(f"agent get observed {status!r} after the prompt; not sent again")
                if round_no == 1:
                    restored(observed)
                    continue
            else:
                unconfirmed(f"agent get observed {status!r}; no re-prompt sent")
        if round_no == 2:
            error(
                "agent_prompt_stalled",
                f"no working state within {args.timeout_ms} ms after {prompts} prompts: code={C.error_code(waited)}",
                event=F.TRANSIENT_FAILURE,
            )


if __name__ == "__main__":
    main()
