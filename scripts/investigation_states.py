"""The states of an investigation (docs/specs/keep-investigate.md items 8, 11,
12 and 14, rows T25-T56) and its kept messages (docs/specs/notice-route.md items
2 to 4, rows T1-T14 there).

`status.json` holds the state as `agent_state`: escalation, checking,
reviewing, fixing, adopting, adopted or ended. Its `state` field is, as
before, the state of the review process. `investigate.py state` is the only
command that is an event of the table; the review (`investigate.py bare`), the
turn watcher (`investigate.py watch`, which the Supervisor runs) and the farm
make the other events happen. Every change is made under the investigation's
lock.

A *kept message* is one the Supervisor sends to the agent for the investigation:
the result of a review without the owner's approval, that of a review that
failed under it, and that the lane is open. Each has a file of its own in the
investigation's directory and a record in `status.json` under `messages`, whose
`state` is waiting, sending or ended; the watcher sends it. The main session is
told only of one that did not arrive, and where its file is.
"""
from __future__ import annotations

import copy
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import investigate as I
import records

SCRIPT = Path(__file__).resolve().with_name("investigate.py")
EVENTS = ("escalation", "checking", "approved", "stopped")
FOUR_STATES = ("`escalation`, when you wait for the owner; `checking`, to have the Spec reviewed before the "
               "owner has said to go ahead; `approved --words TEXT`, when the owner has said to go ahead, TEXT "
               "being the owner's words; `stopped`, when the owner has said to give the investigation up")
UNDER_APPROVAL = (
    "The owner has approved. Settle each by changing the Spec so that a fresh reader does not raise it again, "
    "and ask the owner only where the answer changes what the owner gets; an exclusion the owner decides goes "
    "into `## Non-goals`. To ask the owner, or when the owner says to wait, run `{state} escalation`, which ends "
    "the approval; when the owner has answered and not taken the go-ahead back, run `{state} approved --words "
    "TEXT` again with the same words. When a cause outside the Spec is gone, run that without changing the Spec. "
    "Otherwise just end your turn: the end of a turn that changed the Spec starts the next review, and a review "
    "of the text that finds nothing adopts it. Never set `approved` on your own judgment.")


def state_command(name: str) -> str:
    return f"python3 {SCRIPT} state --name {name}"


def under_approval(name: str) -> str:
    return UNDER_APPROVAL.replace("{state}", state_command(name))


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


# ---------------------------------------------------------------- reading


def spec_file(root: Path, name: str, status: dict) -> Path:
    """The Spec as it stands: the draft in the investigation's directory, or,
    for an investigation started before it, the Spec in its worktree."""
    if status.get("draft"):
        return I.run_path(root, name) / f"{name}.md"
    return I.spec_path(I.worktree_of(status), name)


def spec_bytes(root: Path, name: str, status: dict) -> bytes:
    path = spec_file(root, name, status)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise I.Refused("the investigation Spec must be a regular file")
    return path.read_bytes() if path.exists() else b""


def review_text(root: Path, name: str, status: dict) -> bytes:
    """The Spec as a review reads it and an admission takes it."""
    base = root if status.get("draft") else I.worktree_of(status)
    return I.render_spec(spec_bytes(root, name, status).decode("utf-8"), base, f"docs/specs/{name}.md",
                         older=not status.get("draft")).encode("utf-8")


def form_breaks(root: Path, name: str, status: dict, content: bytes) -> list[str]:
    import todo_v3
    breaks = todo_v3.spec_form_breaks(content.decode("utf-8"))
    return breaks + missing_references(I.run_path(root, name), content.decode("utf-8"))


JUDGED = "Judged by the owner"
REFERENCE = re.compile(r"_dev/explore/references/([^\s`'\")\]>,]+)")


def judged_list(text: str) -> str | None:
    """What stands under `### Judged by the owner` in `## Scope`, or None."""
    import todo_v3
    scope = todo_v3.sections(text).get("Scope", "")
    found = re.search(rf"(?m)^### {JUDGED}[ \t]*$", scope)
    if not found:
        return None
    rest = scope[found.end():]
    following = re.search(r"(?m)^#{1,3} ", rest)
    return (rest[:following.start()] if following else rest).strip()


def missing_references(directory: Path, text: str) -> list[str]:
    """Each reference the list names that has no file (item 15)."""
    breaks = []
    for name in dict.fromkeys(REFERENCE.findall(judged_list(text) or "")):
        name = name.rstrip(".:;")
        target = directory / "references" / name
        if not target.resolve().is_relative_to((directory / "references").resolve()) or not target.exists():
            breaks.append(f"### {JUDGED} names _dev/explore/references/{name}, which has no file in "
                          f"{directory.name}'s references/")
    return breaks


def history(directory: Path) -> list[dict]:
    path = directory / "bare-history.json"
    return I.read_json(path) if path.exists() else []


def last_completed(directory: Path, status: dict) -> tuple[str | None, list] | None:
    """(the text's hash, the findings) of the last completed review."""
    entries = history(directory)
    if not entries:
        return None
    found = entries[-1]
    digest = found.get("spec_sha256")
    record = status.get("bare") or {}
    if digest is None and record.get("state") == "completed":
        digest = record.get("spec_sha256")  # Appended before entries held it.
    return digest, found.get("findings") or []


def not_clean(directory: Path, status: dict, content: bytes) -> str | None:
    """Why the condition of row T31 does not hold for this text, or None."""
    review = last_completed(directory, status)
    if review is None:
        return "no review of the Spec has completed"
    digest, findings = review
    if digest != sha(content):
        return "the last completed review did not read this text"
    if findings:
        return f"the last completed review found {len(findings)} findings in this text"
    return None


def supervisor_rows():
    sys.path.insert(0, str(I.ROOT))
    from harness.supervisor import store
    try:
        connection = store.Store(store.state_directory(), readonly=True)
    except Exception:
        return [], []
    try:
        return connection.all("requests"), connection.all("steps")
    except Exception:
        return [], []
    finally:
        connection.close()


def held_adoption(root: Path, name: str) -> tuple[int, dict] | None:
    """The adoption request of this investigation the Supervisor holds."""
    for key, request in supervisor_rows()[0]:
        if (request.get("kind") == "adopt" and request.get("investigation") == name
                and Path(request.get("repository", "")).resolve() == root.resolve()):
            return key, request
    return None


def failed_step(root: Path, name: str) -> dict | None:
    """The failed step of this investigation's adoption that waits for an answer."""
    held = held_adoption(root, name)
    if held is None:
        return None
    return next((entry for _, entry in supervisor_rows()[1]
                 if entry.get("request") == held[0] and entry.get("status") == "escalated"
                 and str(entry.get("name", "")).startswith(("adopt-", "open-"))), None)


def current(root: Path, name: str, status: dict) -> str:
    """The investigation's state now. A review whose process is gone without a
    result has ended and failed; an adoption the Supervisor holds is adopting
    and an opened lane is adopted, whatever `status.json` says."""
    recorded = status.get("agent_state")
    if recorded in (None, "settled", "running"):
        recorded = "escalation"
    if recorded in ("adopted", "ended"):
        return recorded
    held = held_adoption(root, name)
    lanes = [lane for lane in records.lanes(root) if lane.get("row_id") == status.get("idea_row")]
    if held is not None:
        opened = held[1].get("lane")
        if opened and any(lane.get("lane") == opened for lane in lanes) and recorded != "adopting":
            return "adopted"
        return "adopting"
    if lanes:
        return "adopted" if any(not lane.get("closed_at") for lane in lanes) else "ended"
    if recorded in ("checking", "reviewing") and not I.bare_running(status):
        return "escalation"
    return recorded


# ---------------------------------------------------------------- telling


def hand_over(request: dict) -> str:
    sys.path.insert(0, str(I.ROOT))
    from harness.supervisor import store
    return store.hand_over(store.state_directory(), request)


def origin(root: Path, status: dict) -> dict:
    """The session that started the investigation: recorded by `start`, or for
    an investigation started before that, the one the Supervisor's registry
    names as having started the agent."""
    if status.get("session"):
        return dict(session=status["session"], runtime=status.get("runtime"))
    attempt = (status.get("herdr") or {}).get("attempt_id")
    sys.path.insert(0, str(I.ROOT))
    from harness.supervisor import store
    try:
        connection = store.Store(store.state_directory(), readonly=True)
        try:
            state = json.loads(connection.read_state() or "{}")
        finally:
            connection.close()
        started = (state.get("work", {}).get(attempt) or {}).get("started_by")
        if started and ":" in started:
            runtime, session = started.split(":", 1)
            return dict(session=session, runtime=runtime)
    except Exception:
        pass
    return {}


def notice(root: Path, status: dict, text: str) -> None:
    """Tell the session that started the investigation."""
    who = origin(root, status)
    if not who:
        print(f"investigation: no session started this one; not told: {text}", file=sys.stderr)
        return
    hand_over(dict(kind="notice", repository=str(root), text=text, **who))


def watch_request(root: Path, name: str) -> dict:
    return dict(kind="watch", repository=str(root), investigation=name)


def hand_over_watch(root: Path, name: str) -> None:
    """Ask the Supervisor for a watcher; `Refused` when the request cannot be
    written."""
    try:
        hand_over(watch_request(root, name))
    except (OSError, ValueError) as error:
        raise I.Refused(str(error)) from error


def enter_fixing(status: dict, message: str) -> None:
    status.update(agent_state="fixing", told=message, told_again=False, outbox=message)
    status.pop("hold_until", None)
    status.pop("lost", None)


# ---------------------------------------------------------- kept messages

# What a message that did not arrive is told as (item 3 of notice-route).
CASES = {"gone": "did not arrive: the agent is gone",
         "unsent": "did not arrive: it could not be sent",
         "unstarted": "was sent, and the agent was not seen to start on it; its tab shows whether it arrived"}
PROCESS_GONE = ("[review] the review failed: its process is gone without a result. "
                "Tell the owner; set approved or checking again on the owner's word.")


def message_file(directory: Path, text: str) -> Path:
    """Write TEXT to the next free message file of the investigation."""
    number = 1
    while True:
        path = directory / f"message-{number}.md"
        try:
            with path.open("x", encoding="utf-8") as stream:
                stream.write(text.rstrip("\n") + "\n")
            return path
        except FileExistsError:
            number += 1


def add_message(directory: Path, status: dict, kind: str, text: str, **fields) -> None:
    """Record a kept message, waiting; the caller holds the investigation's lock
    and writes the status."""
    made = status.get("messages", [])
    status["messages"] = [*made, dict(id=len(made) + 1, kind=kind, state="waiting",
                                      file=str(message_file(directory, text)), at=I.now(), **fields)]


def pending_messages(status: dict) -> list[dict]:
    return [each for each in status.get("messages", []) if each["state"] != "ended"]


def review_body(status: dict, record: dict, findings: list) -> str:
    if record["state"] == "failed":
        return "[review] the review failed: " + json.dumps(record["failed"], ensure_ascii=False)
    body = f"[review] {len(findings)} findings."
    if findings:
        body += (f" Line numbers for {status['spec']} refer to the rendered Spec reviewed by the check."
                 " A quoted passage is one place where its finding's concern shows, not the only one"
                 " to change.\n" + json.dumps(findings, ensure_ascii=False, indent=1))
    return body


def keep_review(directory: Path, status: dict, record: dict, findings: list, text: str | None = None) -> None:
    failed = record["state"] == "failed"
    add_message(directory, status, "review", text or review_body(status, record, findings), failed=failed,
                findings=None if failed else len(findings), spec_sha256=record.get("spec_sha256"))


def text_to_send(root: Path, name: str, status: dict, message: dict) -> str:
    """The message's text as it is sent now: a review's says when the Spec has
    changed since the review read it, and its file holds that too."""
    path = Path(message["file"])
    text = path.read_text(encoding="utf-8").rstrip("\n")
    if message.get("spec_sha256"):
        note = f"\nThis review read an earlier version of {status['spec']}; it has changed since."
        text = text.removesuffix(note)
        try:
            changed = sha(review_text(root, name, status)) != message["spec_sha256"]
        except ValueError:
            changed = True  # No longer a file a review could read.
        if changed:
            text += note
        path.write_text(text + "\n", encoding="utf-8")
    return text


def append_output(path: str, output: str) -> None:
    with open(path, "a", encoding="utf-8") as stream:
        stream.write("\n--- deliver.py ---\n" + output.rstrip("\n") + "\n")


def approve(status: dict) -> None:
    """`approved` is taken (rows T29 and T31 to T33): a review's result that
    waits is ended, for the approval goes on from the Spec as it stands (T4)."""
    status["approvals"] = status.get("approvals", 0) + 1
    for each in status.get("messages", []):
        if each["kind"] == "review" and each["state"] == "waiting":
            each.update(state="ended", ended_by="approved")


def records_stamp(root: Path) -> tuple:
    """What changes when a row or lane record is added: each is a new file of
    its directory and none is rewritten."""
    def changed(path):
        try:
            return path.stat().st_mtime_ns
        except FileNotFoundError:
            return None
    return tuple(changed(root / place / directory) for place in ("", records.STORE)
                 for directory in (records.ROWS, records.LANES_OPENED, records.LANES_CLOSED))


@functools.lru_cache(maxsize=16)
def row_over(root: Path, row: str, stamp: tuple) -> bool:
    """Whether the row was dropped or its lane closed, read again only for a new
    `records_stamp`: the watcher asks at each look, for as long as a message
    waits."""
    lanes = [lane for lane in records.lanes(root) if lane.get("row_id") == row]
    if lanes:
        return all(lane.get("closed_at") for lane in lanes)
    return any(each.get("id") == row and each.get("status") == "dropped" for each in records.current_rows(root))


def over(root: Path, name: str, status: dict) -> bool:
    """Whether the investigation has ended: given up, its idea row dropped or
    its lane closed (T6)."""
    if status.get("agent_state") == "ended" or (I.run_path(root, name) / I.investigation_lock.ENDING).exists():
        return True
    row = status.get("idea_row")
    # The stamp is taken before the records are read, so one added meanwhile is
    # read at the next look.
    return bool(row) and row_over(root, row, records_stamp(root))


def end_messages(status: dict) -> None:
    """The investigation has ended: nobody is told of what was not sent (T6)."""
    for each in pending_messages(status):
        each.update(state="ended", ended_by="the investigation ended")


def needs_watch(root: Path, name: str, status: dict) -> bool:
    """Whether a watcher has something to do for this investigation."""
    waits = status.get("agent_state") in ("checking", "reviewing", "fixing") or pending_messages(status)
    return bool(waits) and not over(root, name, status)


def pending_at_start(root: Path, name: str, status: dict) -> bool:
    """Whether a Supervisor that starts runs a watcher for it, whatever it holds
    already of an approval."""
    waits = status.get("agent_state") == "checking" or pending_messages(status)
    return bool(waits) and not over(root, name, status)


def tell_undelivered(root: Path, name: str, directory: Path, identity: int, case: str) -> None:
    """Tell the main session of a message that did not arrive (item 4), then end
    it. A notice that cannot be written leaves the message as it is."""
    with I.accepting_bare(directory):
        status = I.read_json(directory / "status.json")
        message = next((each for each in pending_messages(status) if each["id"] == identity), None)
        if message is None:
            return
        if over(root, name, status):  # T6, since the agent was looked at.
            end_messages(status)
            I.write_json(directory / "status.json", status)
            return
        if message["kind"] == "opened":
            what = (f"that the lane is open (row {message['row']} is admitted and its lane {message['lane']} "
                    "is open)")
        elif message.get("failed"):
            what = "the result of a review, which failed"
        else:
            what = f"the result of a review, with {message['findings']} findings"
        try:
            notice(root, status, f"A message for the agent of investigation {name}, {what}, {CASES[case]}. "
                                 f"The message is in {message['file']}.")
        except (OSError, ValueError) as error:
            print(f"investigation: the notice of {message['file']} was not handed over: {error}", file=sys.stderr)
            return
        message.update(state="ended", ended_by=case)
        I.write_json(directory / "status.json", status)


def send_kept(T, root: Path, name: str, directory: Path) -> None:
    """One look for the earliest kept message that has not ended."""
    with T.sending(root, name) as lock:
        # The lock is had, so no sending of an earlier watcher goes on.
        with I.accepting_bare(directory):
            status = I.read_json(directory / "status.json")
            waiting = pending_messages(status)
        if not waiting:
            return
        message, herdr = waiting[0], status.get("herdr") or {}
        identity = message["id"]
        if message["state"] == "sending":
            # T11 whose notice is still to be written, or T12: the one that sent
            # is gone without the sending's end.
            return tell_undelivered(root, name, directory, identity, message.get("outcome") or "unstarted")
        agent, _ = T.observe(herdr)
        if agent in (T.GONE, T.UNSHOWN):  # T1
            return tell_undelivered(root, name, directory, identity, "gone" if agent == T.GONE else "unsent")
        if agent not in T.FREE:
            return  # T3
        with I.accepting_bare(directory):
            status = I.read_json(directory / "status.json")
            message = next((each for each in pending_messages(status) if each["id"] == identity), None)
            if message is None or over(root, name, status):
                return
            text = text_to_send(root, name, status, message)
            message.update(state="sending", approvals_at_send=status.get("approvals", 0))
            message.pop("outcome", None)
            I.write_json(directory / "status.json", status)
        outcome, output = T.send(root, name, herdr, text, lock)  # T2
        with I.accepting_bare(directory):
            status = I.read_json(directory / "status.json")
            message = next((each for each in pending_messages(status) if each["id"] == identity), None)
            if message is None:
                return
            if over(root, name, status):
                end_messages(status)
            elif outcome == "started":  # T8
                message.update(state="ended", ended_by="delivered")
            elif outcome == "held":
                if message["kind"] == "review" and status.get("approvals", 0) != message["approvals_at_send"]:
                    message.update(state="ended", ended_by="approved")  # T9
                else:
                    message["state"] = "waiting"  # T10
            else:  # T11
                if outcome == "unsent" and T.observe(herdr)[0] == T.GONE:
                    outcome = "gone"
                message["outcome"] = outcome
                append_output(message["file"], output)
            I.write_json(directory / "status.json", status)
        if message["state"] == "sending":
            tell_undelivered(root, name, directory, identity, message["outcome"])


def adoption_request(root: Path, name: str, status: dict) -> dict:
    sys.path.insert(0, str(I.ROOT))
    from harness.supervisor.supervisor import ancestors, process_table
    caller = [dict(pid=p["pid"], start=p["start"]) for p in ancestors(os.getpid(), process_table())]
    worktree = status.get("worktree") or str(root.parent / f"investigate-{name}")
    return dict(kind="adopt", repository=str(root), investigation=name, row=status["idea_row"],
                words=status.get("words"), worktree=worktree, caller=caller,
                **origin(root, status))


def enter_adopting(root: Path, name: str, status: dict, content: bytes) -> dict:
    """Mark the investigation adopting; the caller writes the status, then
    hands the returned request over."""
    status.update(agent_state="adopting", adopting_sha256=sha(content))
    status["refused"] = [d for d in status.get("refused", []) if d != sha(content)]
    status.pop("outbox", None)
    return adoption_request(root, name, status)


def start_review(root: Path, directory: Path, name: str, status: dict) -> None:
    command = [sys.executable, str(SCRIPT), "bare", "--name", name]
    with open(directory / "bare.log", "ab") as log:
        process = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True)
    status.update(state="checking", idle_at=I.now(), bare_pid=process.pid, bare_group=process.pid)


# ---------------------------------------------------------------- `state`


def refusal(state: str, event: str, name: str) -> str:
    """What row T56 says: why, and what comes next."""
    why = {
        "escalation": "the investigation waits for the owner",
        "checking": "a review is running; wait for its `[review] ` message",
        "reviewing": "the owner's approval holds and a review is running; wait for its `[review] ` message",
        "fixing": "the owner's approval holds; settle what the last message names and end your turn",
        "adopting": "the adoption is under way; wait until its lane opens or the refusal reaches you",
        "adopted": "the investigation is adopted and its lane is open; what changes now is the lane's, "
                   "through `amend`",
        "ended": "the investigation has ended; a new one starts with the owner's /investigate",
    }[state]
    return f"`{event}` is not taken in {state}: {why}"


def state(args, root: Path) -> dict:
    """One `state` command of the agent or of a main session."""
    name = I.component(args.name)
    directory = I.run_path(root, name)
    event = args.state
    if event == "settled":
        raise I.Refused(f"`settled` is no state any more. The states are {FOUR_STATES}.")
    words = getattr(args, "words", None)
    if event == "approved" and not (words or "").strip():
        raise I.Refused("approved needs --words TEXT, the owner's words")
    requests = []
    with I.accepting_bare(directory):
        before = I.read_json(directory / "status.json")
        status = copy.deepcopy(before)
        now = current(root, name, status)

        def recorded(result, **changes):
            status.update(changes)
            I.write_json(directory / "status.json", status)
            return result

        if event == "escalation":
            if now in ("adopting", "ended"):
                raise I.Refused(refusal(now, event, name))
            status["escalations"] = status.get("escalations", 0) + 1
            # T43 the review goes on; T44, T49, T50.
            after = {"reviewing": "checking", "fixing": "escalation"}.get(now, now)
            status.pop("outbox", None)
            status.pop("lost", None)
            return recorded({"state": "escalation"}, agent_state=after)
        if event == "stopped":
            if now == "adopting":
                step = failed_step(root, name)
                if step is None:
                    raise I.Refused("`stopped` is refused: the adoption is under way")
            elif now not in ("escalation", "checking", "reviewing", "fixing"):
                raise I.Refused(refusal(now, event, name))
            request = dict(kind="stop-investigation", repository=str(root), investigation=name,
                           row=status.get("idea_row"), summary=getattr(args, "summary", None),
                           **origin(root, status))
            status.pop("outbox", None)
            result = recorded({"state": "ended"}, agent_state="ended", stopping=True)
            requests.append(request)
        elif event == "checking":
            if now != "escalation":
                raise I.Refused(refusal(now, event, name))
            content = review_text(root, name, status)
            breaks = form_breaks(root, name, status, content)
            review = last_completed(directory, status)
            if breaks:
                return recorded({"state": "form", "breaks": breaks})
            if review is not None and review[0] == sha(content):
                return recorded({"state": "unchanged", "note": "this text is reviewed"})
            if I.bare_running(status):
                # A review's process is still ending.
                return recorded({"state": "running"})
            # Before the review starts, so that nothing its process does after
            # recording the result can hold the result back.
            hand_over_watch(root, name)
            start_review(root, directory, name, status)
            return recorded({"state": "checking"}, agent_state="checking")
        else:  # approved
            status["words"] = words
            if now == "checking":
                approve(status)
                result = recorded({"state": "reviewing"}, agent_state="reviewing")
                requests.append(watch_request(root, name))
            elif now == "escalation":
                content = review_text(root, name, status)
                breaks = form_breaks(root, name, status, content)
                if breaks:
                    return {"state": "form", "breaks": breaks}
                review = last_completed(directory, status)
                if not_clean(directory, status, content) is None:
                    approve(status)
                    requests.append(enter_adopting(root, name, status, content))
                    result = recorded({"state": "adopting"})
                elif review is not None and review[0] == sha(content):
                    approve(status)
                    enter_fixing(status, findings_message(name, review[1]))
                    result = recorded({"state": "fixing", "note": "the findings reach the agent as a message"})
                    requests.append(watch_request(root, name))
                else:
                    if I.bare_running(status):
                        raise I.Refused("a review's process is still ending; run `approved` again")
                    hand_over_watch(root, name)
                    approve(status)
                    start_review(root, directory, name, status)
                    result = recorded({"state": "reviewing"}, agent_state="reviewing")
            elif now == "fixing":
                content = review_text(root, name, status)
                if not_clean(directory, status, content) is None:
                    requests.append(enter_adopting(root, name, status, content))
                    result = recorded({"state": "adopting"})
                else:
                    result = recorded({"state": "fixing", "note": "the next review starts at the end of a turn "
                                                                  "that has changed the Spec"})
                    requests.append(watch_request(root, name))
            else:
                raise I.Refused(refusal(now, event, name))
        # Under the lock, so that nobody acts on a state that is taken back, and
        # after the write, as the Supervisor may act on a request at once.
        try:
            for request in requests:
                hand_over(request)
        except (OSError, ValueError) as error:
            I.write_json(directory / "status.json", before)
            raise I.Refused(str(error)) from error
    return result


def findings_message(name: str, findings: list) -> str:
    return (f"[review] The last completed review read this text and found {len(findings)} findings.\n"
            + json.dumps(findings, ensure_ascii=False, indent=1) + "\n\n" + under_approval(name))


# ---------------------------------------------------------- a review ended


def after_review(root: Path, directory: Path, name: str, content: bytes, record: dict,
                 findings: list) -> tuple[str, list]:
    """Rows T28 and T34 to T37: record the result of the review of `content` and,
    in the same write, the state its end leads to and the kept message it
    becomes. Returns what the review process does next: "report" (its result
    waits to be sent to the agent), "again" (another review), "failed" (each
    attempt's reason waits to be sent) or "done"; and the requests to hand
    over."""
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        status.update(bare=record, state="completed" if record["state"] == "completed" else "idle")
        state_now = status.get("agent_state")
        if state_now != "reviewing":
            # An investigation approved, adopting or ended while it ran takes
            # nothing from it.
            report = state_now in ("checking", "escalation", "settled", None)
            if state_now in ("checking", "settled", None):
                status["agent_state"] = "escalation"
            if report:
                keep_review(directory, status, record, findings)  # T28
            I.write_json(directory / "status.json", status)
            return ("report" if report else "done"), []
        if record.get("state") != "completed":
            status["agent_state"] = "escalation"
            keep_review(directory, status, record, findings)  # T35
            I.write_json(directory / "status.json", status)
            return "failed", []
        text = review_text(root, name, status)
        if not findings and sha(text) == sha(content):
            requests = [enter_adopting(root, name, status, text)]
            I.write_json(directory / "status.json", status)
            return "done", requests
        breaks = form_breaks(root, name, status, text)
        if not findings and not breaks:
            status["state"] = "checking"  # The same process reviews once more.
            I.write_json(directory / "status.json", status)
            return "again", []
        parts = [f"[review] The review found {len(findings)} findings."]
        if findings:
            parts.append(f"Line numbers for {status['spec']} refer to the rendered Spec reviewed by the check. A "
                         "quoted passage is one place where its finding's concern shows, not the only one to change.\n"
                         + json.dumps(findings, ensure_ascii=False, indent=1))
        if breaks:
            parts.append("The Spec breaks the Spec form: " + "; ".join(breaks))
        if sha(text) != sha(content):
            parts.append(f"This review read an earlier version of {status['spec']}; it has changed since.")
        enter_fixing(status, "\n".join(parts) + "\n\n" + under_approval(name))
        I.write_json(directory / "status.json", status)
        return "done", [watch_request(root, name)]


# ------------------------------------------------------------ the watcher


def stopped_agent(root: Path, name: str, status: dict, why: str, file: str | None = None) -> None:
    """Rows T41 and T42. The notice is written first, so a state that says the
    agent stopped has been told."""
    notice(root, status, f"The investigate agent of {name} stopped under the owner's approval: {why}. The "
                         "investigation is back in escalation; talk to the agent in its tab, or set "
                         f"`{state_command(name)} approved --words TEXT` on the owner's word."
                         + (f"\n\nThe message is in {file}." if file else ""))
    status["agent_state"] = "escalation"
    status.pop("outbox", None)
    status.pop("lost", None)


LOST = {"gone": "a message did not arrive, as the agent is gone",
        "unsent": "a message did not arrive, as it could not be sent",
        "unstarted": "a message was sent, and the agent was not seen to start on it; its tab shows whether it "
                     "arrived"}


def tell_lost(root: Path, name: str, directory: Path) -> None:
    """Tell of the message under the approval that did not arrive; kept to try
    again when the notice cannot be written."""
    with I.accepting_bare(directory):
        status = I.read_json(directory / "status.json")
        lost = status.get("lost")
        if status.get("agent_state") != "fixing" or not lost:
            return
        try:
            stopped_agent(root, name, status, LOST[lost["case"]], lost["file"])
        except (OSError, ValueError) as error:
            print(f"investigation: the notice of {lost['file']} was not handed over: {error}", file=sys.stderr)
            return
        I.write_json(directory / "status.json", status)


def send_approval_message(T, root: Path, name: str, directory: Path) -> bool:
    """Send the message of the approval (rows T32, T37, T40 and T47) to a free
    agent. True once the agent has started on it."""
    with T.sending(root, name) as lock:
        with I.accepting_bare(directory):
            status = I.read_json(directory / "status.json")
        pending, herdr = status.get("outbox"), status.get("herdr") or {}
        if status.get("agent_state") != "fixing" or not pending:
            return False
        agent, _ = T.observe(herdr)
        output = None
        if agent in (T.GONE, T.UNSHOWN):
            outcome = "gone" if agent == T.GONE else "unsent"
        elif agent in T.FREE:
            outcome, output = T.send(root, name, herdr, pending, lock)
            if outcome == "unsent" and T.observe(herdr)[0] == T.GONE:
                outcome = "gone"
        else:
            return False
        if outcome == "held":
            return False
        with I.accepting_bare(directory):
            status = I.read_json(directory / "status.json")
            if status.get("agent_state") != "fixing" or status.get("outbox") != pending:
                return False
            status.pop("outbox")
            status.pop("hold_until", None)
            if outcome != "started":
                file = message_file(directory, pending)
                if output:
                    append_output(str(file), output)
                status["lost"] = dict(case=outcome, file=str(file))
            I.write_json(directory / "status.json", status)
    if outcome == "started":
        return True
    tell_lost(root, name, directory)
    return False


def turn_ended(root: Path, directory: Path, name: str, failure) -> list:
    """Rows T38 to T41, at the end of a turn of the agent in `fixing`."""
    status = I.read_json(directory / "status.json")
    content = review_text(root, name, status)
    if not_clean(directory, status, content) is None and sha(content) not in status.get("refused", []):
        requests = [enter_adopting(root, name, status, content)]
        I.write_json(directory / "status.json", status)
        return requests
    breaks = form_breaks(root, name, status, content)
    reviewed = (status.get("bare") or {}).get("spec_sha256")
    if failure is None and sha(content) != reviewed and not breaks:
        start_review(root, directory, name, status)
        status["agent_state"] = "reviewing"
    elif not status.get("told_again"):
        status["told_again"] = True
        again = status.get("told", "")
        if breaks:
            again += "\n\nThe Spec breaks the Spec form: " + "; ".join(breaks)
        status["outbox"] = again
        if failure and failure[0] == "limit" and failure[1]:
            status["hold_until"] = failure[1]
    else:
        stopped_agent(root, name, status, "two turns ended without a change that starts the next review")
    I.write_json(directory / "status.json", status)
    return []


def reap(pid) -> None:
    """End the zombie of a review this watcher started (T39), which would count
    as a running one."""
    try:
        os.waitpid(pid, os.WNOHANG)
    except (ChildProcessError, TypeError):
        pass  # `state` started it, or none is recorded.


def watch(args, root: Path) -> dict:
    """Wait for a review, send the investigation's messages to its agent and,
    under approval, take each end of its turns. The Supervisor runs this, and
    runs it again after a restart."""
    sys.path.insert(0, str(I.HERDR_OPS))
    import _turn as T
    name = I.component(args.name)
    directory = I.run_path(root, name)
    if not directory.is_dir():
        return {"watched": name, "state": "gone"}
    with (directory / "watch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        turn = None
        while directory.is_dir():
            requests = []
            try:
                with I.accepting_bare(directory):
                    status = I.read_json(directory / "status.json")
                    reap(status.get("bare_pid"))
                    if status.get("agent_state") in ("checking", "reviewing") and not I.bare_running(status):
                        # Its process is gone without a result (T28 and T35).
                        record = {"state": "failed", "failed": ["the review's process is gone without a result"]}
                        status.update(bare=record, state="idle", agent_state="escalation")
                        keep_review(directory, status, record, [], PROCESS_GONE)
                        I.write_json(directory / "status.json", status)
                    if over(root, name, status):
                        if pending_messages(status):
                            end_messages(status)
                            I.write_json(directory / "status.json", status)
                        break
                    state_now = status.get("agent_state")
                    waiting = pending_messages(status)
                    # A review run by hand goes on in any state.
                    if (state_now not in ("checking", "reviewing", "fixing") and not waiting
                            and not I.bare_running(status)):
                        break
                herdr = status.get("herdr") or {}
                if waiting:
                    send_kept(T, root, name, directory)
                if state_now == "fixing":
                    pending = status.get("outbox")
                    hold = status.get("hold_until")
                    if status.get("lost"):
                        tell_lost(root, name, directory)
                    elif pending:
                        if not hold or time.time() >= hold:
                            if send_approval_message(T, root, name, directory):
                                turn = T.Turn(herdr, delivered=True)
                    else:
                        # A watcher started anew finds the last message delivered.
                        turn = turn or T.Turn(herdr, delivered=True)
                        found = turn.poll()
                        if found:
                            turn = None
                            with I.accepting_bare(directory):
                                status = I.read_json(directory / "status.json")
                                if (status.get("agent_state") == "fixing" and not status.get("outbox")
                                        and not status.get("lost")):
                                    if found == T.GONE:
                                        stopped_agent(root, name, status, "its session has ended")
                                        I.write_json(directory / "status.json", status)
                                    else:
                                        requests = turn_ended(root, directory, name,
                                                              T.turn_failure(herdr, status.get("provider")))
                            if not requests:
                                turn = T.Turn(herdr, delivered=False)
            except I.InvestigationEnding:
                break
            except FileNotFoundError:
                if directory.is_dir():
                    raise
                break
            for request in requests:
                hand_over(request)
            time.sleep(T.poll_seconds())
    status = I.read_json(directory / "status.json") if directory.is_dir() else {}
    return {"watched": name, "state": status.get("agent_state")}


# ------------------------------------------------------------ the farm


def refused(root: Path, name: str, reason: str) -> bool:
    """Row T47: the refusal reaches the agent whole. False when there is no
    investigation to take it, so the origin session is told instead."""
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return False
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        if status.get("agent_state") == "ended" or not (status.get("herdr") or {}).get("ledger"):
            return False
        status["refused"] = [*status.get("refused", []), status.get("adopting_sha256")]
        enter_fixing(status, f"[review] The adoption was refused:\n{reason}\n\n{under_approval(name)}")
        I.write_json(directory / "status.json", status)
    return True


# ------------------------------------------------------------ follow-ups


def follow_up_items(text: str, identity: str) -> tuple[int, int] | None:
    """(start, end) of the top-level item of `## Follow-ups` that begins with
    this row id, its continuation lines included."""
    import todo_v3
    headers = todo_v3.header_positions(text)
    for index, (heading, _, body) in enumerate(headers):
        if heading != "Follow-ups":
            continue
        end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
        offset, start = body, None
        for line in text[body:end].splitlines(keepends=True):
            if start is not None and (line.startswith("- ") or not line.strip()):
                return start, offset
            if line.startswith(f"- {identity}:"):
                start = offset
            offset += len(line)
        return (start, offset) if start is not None else None
    return None


def write_item(text: str, identity: str, words: str, old: str | None) -> str:
    """The Spec with the item `- ID: TEXT`, in place of the item of `old`."""
    if follow_up_items(text, identity):
        return text
    item = f"- {identity}: {words}\n"
    if old and (span := follow_up_items(text, old)):
        return text[:span[0]] + item + text[span[1]:]
    import todo_v3
    headers = todo_v3.header_positions(text)
    for index, (heading, _, _) in enumerate(headers):
        if heading == "Follow-ups":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:end].rstrip("\n") + "\n" + item + ("\n" + text[end:] if end < len(text) else "")
    return text.rstrip("\n") + "\n\n## Follow-ups\n\n" + item


def remove_item(text: str, identity: str) -> str:
    """The Spec without the item, and without a `## Follow-ups` it leaves empty."""
    span = follow_up_items(text, identity)
    if not span:
        return text
    text = text[:span[0]] + text[span[1]:]
    import todo_v3
    headers = todo_v3.header_positions(text)
    for index, (heading, start, body) in enumerate(headers):
        if heading == "Follow-ups":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            if not text[body:end].strip():
                return (text[:start] + text[end:]).rstrip("\n") + "\n"
    return text


def land_idea(root: Path, summary: str) -> dict:
    """Record an idea row, landed on main as `todo_v3.py idea` lands one."""
    import todo_v3
    with todo_v3.record_checkout(root) as tree:
        row = todo_v3.idea(tree, summary)
        print(json.dumps(todo_v3.land_row(root, tree), ensure_ascii=False), file=sys.stderr)
    return row


def follow_up(args, root: Path) -> dict:
    import todo_v3
    name = I.component(args.name)
    directory = I.run_path(root, name)
    with I.accepting_bare(directory):
        status = I.read_json(directory / "status.json")
        now = current(root, name, status)
    if now == "ended":
        raise I.Refused(refusal(now, "follow-up", name))
    in_spec = now not in ("adopting", "adopted")
    made = status.get("follow_ups", [])
    rows = {row["id"]: row for row in todo_v3.record_rows(root)}

    def edit(change):
        if not in_spec:
            return
        path = spec_file(root, name, status)
        text = path.read_text(encoding="utf-8")
        changed = change(text)
        if changed != text:
            path.write_text(changed, encoding="utf-8")

    if args.remove:
        identity = args.remove
        if not any(entry["id"] == identity for entry in made):
            raise I.Refused(f"{identity} is no follow-up row this investigation recorded")
        edit(lambda text: remove_item(text, identity))
        row = rows.get(identity, {})
        taken = todo_v3.investigations_by_row(root).get(identity)
        if row.get("status") == todo_v3.IDEA and not taken:
            todo_v3.drop(root, identity, f"Taken back by investigation {name}")
            return {"id": identity, "removed": True, "row": "dropped"}
        became = (f"investigation {', '.join(taken)} has taken it up" if taken else
                  f"it is {row.get('status', 'not a row of the main checkout')}: {row.get('reason', '')}".rstrip(": "))
        return {"id": identity, "removed": True, "row": "left", "became": became}
    words = " ".join((args.text or "").split())
    if not words:
        raise I.Refused("follow-up needs --text TEXT or --remove ID")
    summary = f"From docs/specs/{name}.md: {words}"
    earlier = next((entry for entry in reversed(made) if entry["text"] == words), None)
    old = None
    if earlier and rows.get(earlier["id"], {}).get("status") != "dropped":
        identity = earlier["id"]
    else:
        old = earlier["id"] if earlier else None
        identity = land_idea(root, summary)["id"]
        with I.accepting_bare(directory):
            latest = I.read_json(directory / "status.json")
            latest["follow_ups"] = [*latest.get("follow_ups", []), dict(id=identity, text=words)]
            I.write_json(directory / "status.json", latest)
    edit(lambda text: write_item(text, identity, words, old))
    return {"id": identity, "item": f"- {identity}: {words}" if in_spec else None}


def recorded_follow_ups(root: Path, name: str | None) -> list[str]:
    """The ids of the rows `follow-up` recorded for this investigation."""
    if not name:
        return []
    try:
        status = I.read_json(I.run_path(root, name) / "status.json")
    except (OSError, ValueError):
        return []
    return [entry["id"] for entry in status.get("follow_ups", [])]

