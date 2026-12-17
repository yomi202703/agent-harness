from __future__ import annotations

from collections import Counter
from datetime import datetime
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

import investigate as I
import records

SCRIPT = Path(__file__).resolve().with_name("investigate.py")
STATE_MEANINGS = (
    ("discussing",
     "The Spec is discussed and worked on in the tab, and nothing is adopted. An investigation starts here, and "
     "returns here when the adoption is refused.",
     "the agent and the owner: on the owner's `/inv discussed` a bare check of the Spec starts, by an agent that "
     "has not seen the discussion, and the agent shows the owner the findings its `[review] ` message brings"
     "; in an investigation started by `/main narrow` the agent starts the bare check and the adoption itself, "
     "with `narrow-discussed` and `narrow-adopt`, until it runs `narrow-stop`",
     "the owner's `/inv adopt` starts the adoption, unless something holds it back, which the agent is told; or the "
     "idea row is dropped"),
    ("adopting",
     "The Supervisor first lands the Spec's narrow-path items on main, then admits the Spec and opens its lane.",
     "the Supervisor",
     "the lane opens, or the adoption is refused"),
    ("adopted",
     "The lane is open. The Spec changes only through `amend`, and the agent is the lane's kept agent.",
     "the lane",
     "the lane closes"),
    ("ended",
     "The lane has closed, or, before `adopted`, the investigation's idea row was dropped.",
     "nobody",
     "nothing; a new investigation starts with the owner's `/main inv`"),
)
STATES = tuple(state for state, _, _, _ in STATE_MEANINGS)


def do(name: str) -> str:
    return f"{SCRIPT.with_name('inv')} {name}"


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()




def spec_file(root: Path, name: str, status: dict) -> Path:
    if status.get("draft"):
        return I.run_path(root, name) / f"{name}.md"
    return I.spec_path(I.worktree_of(status), name)


def spec_bytes(root: Path, name: str, status: dict) -> bytes:
    path = spec_file(root, name, status)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise I.Refused("the investigation Spec must be a regular file")
    return path.read_bytes() if path.exists() else b""


def prepared_text(root: Path, name: str, status: dict) -> bytes:
    base = root if status.get("draft") else I.worktree_of(status)
    return I.render_spec(spec_bytes(root, name, status).decode("utf-8"), base, f"docs/specs/{name}.md",
                         older=not status.get("draft")).encode("utf-8")


def form_breaks(root: Path, name: str, status: dict, content: bytes) -> list[str]:
    import todo_v3
    text = content.decode("utf-8")
    breaks = (todo_v3.spec_form_breaks(text, name) + narrow_unasked(name, status, text)
              + fullauto_breaks(root, name, status, text))
    return (I.draft_lines(breaks, spec_bytes(root, name, status).decode("utf-8"), text)
            + missing_references(I.run_path(root, name), text))


def narrow_unasked(name: str, status: dict, text: str) -> list[str]:
    import investigation_tools as tools
    import todo_v3
    if not tools.under(status) or tools.narrow(status) or not status.get("draft"):
        return []
    number = next((number for number, line in todo_v3.heading_lines(text) if line == "## Narrow path"), None)
    if number is None:
        return []
    return [f"## Narrow path stands without the owner's `/inv narrow` (line {number})"]


def fullauto_breaks(root: Path, name: str, status: dict, text: str) -> list[str]:
    import fullauto
    import investigation_tools as tools
    import todo_v3
    number = next((number for number, line in todo_v3.heading_lines(text) if line == "## Fullauto"), None)
    asked = tools.under(status) and tools.fullauto(status) is not None
    if number is None:
        return ([f"the owner's `/inv fullauto` was typed, and the Spec holds no ## Fullauto: fullauto does not "
                 "start"] if asked and status.get("draft") else [])
    if not asked:
        return [f"## Fullauto stands without the owner's `/inv fullauto` (line {number})"]
    import fullauto_round
    gate = [] if fullauto_round.idle_nudge_landed(root) else [fullauto_round.IDLE_NUDGE_BREAK]
    held = tools.fullauto(status).get("section_sha256")
    if held and sha(fullauto_round.section_text(text).encode()) != held:
        gate.append(f"## Fullauto (line {number}) is not as the earlier round left it, and a round does not "
                    "change it")
    return fullauto.form_breaks(text, required=True) + gate


JUDGED = "Judged by the owner"
REFERENCE = re.compile(r"_dev/explore/references/([^\s`'\")\]>,]+)")


def judged_list(text: str) -> str | None:
    import todo_v3
    headers = todo_v3.header_positions(text)
    bodies = {}
    for index, (heading, _, body) in enumerate(headers):
        end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
        bodies.setdefault(heading, text[body:end])
    if "Verification" in bodies:
        items, _ = todo_v3.verification_items(bodies["Verification"].splitlines())
        return "\n".join(held for kind, held in items if kind == "Owner") or None
    if JUDGED in bodies:
        return bodies[JUDGED].strip() or None
    scope = bodies.get("Scope", "")
    found = re.search(rf"(?m)^### {JUDGED}[ \t]*$", scope)
    if not found:
        return None
    rest = scope[found.end():]
    following = re.search(r"(?m)^#{1,3} ", rest)
    return (rest[:following.start()] if following else rest).strip()


def missing_references(directory: Path, text: str) -> list[str]:
    breaks = []
    for name in dict.fromkeys(REFERENCE.findall(judged_list(text) or "")):
        name = name.rstrip(".:;")
        target = directory / "references" / name
        if not target.resolve().is_relative_to((directory / "references").resolve()) or not target.exists():
            breaks.append(f"what the Spec leaves to the owner's eye names _dev/explore/references/{name}, "
                          "which has no file in "
                          f"{directory.name}'s references/")
    return breaks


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
    for key, request in supervisor_rows()[0]:
        if (request.get("kind") == "adopt" and request.get("investigation") == name
                and Path(request.get("repository", "")).resolve() == root.resolve()):
            return key, request
    return None


def row_lanes(root: Path, row: str | None, started_at: str | None) -> list[dict]:
    def closed_before(lane):
        try:
            return datetime.fromisoformat(lane["closed_at"]) < datetime.fromisoformat(started_at)
        except (KeyError, TypeError, ValueError):
            return False

    return [lane for lane in records.lanes(root) if lane.get("row_id") == row and not closed_before(lane)]


def settled_state(status: dict) -> str:
    recorded = status.get("agent_state")
    return recorded if recorded in ("adopting", "adopted", "ended") else "discussing"


def current(root: Path, name: str, status: dict) -> str:
    recorded = settled_state(status)
    if recorded in ("adopted", "ended"):
        return recorded
    lanes = row_lanes(root, status.get("idea_row"), status.get("started_at"))
    if not lanes and row_dropped(root, status.get("idea_row"), records_stamp(root)):
        return "ended"
    held = held_adoption(root, name)
    if held is not None:
        opened = held[1].get("lane")
        if opened and any(lane.get("lane") == opened for lane in lanes) and recorded != "adopting":
            return "adopted"
        return "adopting"
    if lanes:
        return "adopted" if any(not lane.get("closed_at") for lane in lanes) else "ended"
    return recorded




def hand_over(request: dict) -> str:
    sys.path.insert(0, str(I.ROOT))
    from harness.supervisor import store
    return store.hand_over(store.state_directory(), request)


def origin(root: Path, status: dict) -> dict:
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
    who = origin(root, status)
    if not who:
        print(f"investigation: no session started this one, so this is not told: {text}", file=sys.stderr)
        return
    hand_over(dict(kind="notice", repository=str(root), text=text, **who))


def watch_request(root: Path, name: str) -> dict:
    return dict(kind="watch", repository=str(root), investigation=name)


def hand_over_watch(root: Path, name: str) -> None:
    try:
        hand_over(watch_request(root, name))
    except (OSError, ValueError) as error:
        raise I.Refused(str(error)) from error



CASES = {"gone": "did not arrive: the agent is gone",
         "unsent": "did not arrive: it could not be sent",
         "moved": "did not arrive: the agent's conversation was moved to a background session",
         "unstarted": "was sent, and the agent was not seen to start on it, as its tab shows whether it arrived"}
BEFORE_ADOPTION = ("refused",)
RETIRED = ("review", "go-ahead")


def message_file(directory: Path, text: str) -> Path:
    number = 1
    while True:
        path = directory / f"message-{number}.md"
        try:
            with path.open("x", encoding="utf-8") as stream:
                stream.write(text.rstrip("\n") + "\n")
            return path
        except FileExistsError:
            number += 1


NEWS = ("row",)


def add_message(directory: Path, status: dict, kind: str, text: str, **fields) -> None:
    made = status.get("messages", [])
    status["messages"] = [*made, dict(id=len(made) + 1, kind=kind, state="waiting",
                                      file=str(message_file(directory, text)), at=I.now(), **fields)]


def pending_messages(status: dict) -> list[dict]:
    return [each for each in status.get("messages", [])
            if each["state"] != "ended" and each.get("kind") not in RETIRED]


def pending_news(status: dict) -> bool:
    return any(each["kind"] in NEWS for each in pending_messages(status))


def text_to_send(root: Path, name: str, status: dict, message: dict) -> str:
    return Path(message["file"]).read_text(encoding="utf-8").rstrip("\n")


def append_output(path: str, output: str) -> None:
    with open(path, "a", encoding="utf-8") as stream:
        stream.write("\n--- deliver.py ---\n" + output.rstrip("\n") + "\n")


def begin_adoption(status: dict) -> None:
    import investigation_bare as bare
    status.pop(bare.RECORD, None)
    status["approvals"] = status.get("approvals", 0) + 1
    status["agent_state"] = "adopting"
    for each in status.get("messages", []):
        if each["kind"] in BEFORE_ADOPTION and each["state"] == "waiting":
            each.update(state="ended", ended_by="adopting")




def row_gain(root: Path, status: dict) -> tuple[str, str, list[str], bool] | None:
    import todo_v3
    row = status.get("idea_row")
    every = records.row_states(root)
    states = every.get(row)
    if not states:
        return None
    latest = {identity: found[-1][1] for identity, found in every.items()}
    known = known_state(states, status)
    if known is None:
        return None
    text, failures = gain_between(known, states[-1][1], latest)
    seen = next(index for index, (_, record) in enumerate(states) if record is known)
    rewritten = any(record.get("note") == todo_v3.REWRITTEN_NOTE for _, record in states[seen + 1:])
    if rewritten:
        text = text_of(states[-1][1], latest)
    if not text and not failures:
        return None
    return states[-1][0], text, failures, rewritten


def known_state(states: list, status: dict) -> dict | None:
    known = dict(states).get(status.get("row_state"))
    if known is None:
        try:
            started = datetime.fromisoformat(status["started_at"]).astimezone().strftime("%Y%m%d-%H%M%S")
        except (KeyError, TypeError, ValueError):
            return None
        earlier = [record for identity, record in states if identity[:15] <= started]
        known = earlier[-1] if earlier else states[0][1]
    return known


def text_of(record: dict, latest: dict) -> str:
    import todo_v3
    record = records.as_read(record, latest)
    return todo_v3.idea_text(record)[1] if "summary" in record or "owner_words" in record else ""


def gain_between(known: dict, newest: dict, latest: dict) -> tuple[str, list[str]]:
    import todo_v3

    def read(record):
        return todo_v3.paragraphs(text_of(record, latest)), record.get("failures", [])

    (had, named), (now_has, now_named) = read(known), read(newest)
    left = Counter(todo_v3.undated(each) for each in had)
    added = []
    for paragraph in now_has:
        if left[todo_v3.undated(paragraph)]:
            left[todo_v3.undated(paragraph)] -= 1
        else:
            added.append(paragraph)
    return "\n\n".join(added), [each for each in now_named if each not in named]


def row_message(root: Path, name: str, row: str, text: str, failures: list[str], rewritten: bool = False) -> str:
    import todo_v3
    try:
        on_main = {each["id"]: each for each in todo_v3.main_failures(root)} if failures else {}
    except todo_v3.V3Error:
        on_main = {}
    unread = dict(premise="not read from main", broke="not read from main")
    parts = [f"[row] The text of the idea row {row} was rewritten and now reads as follows."
             if rewritten else f"[row] The idea row {row} gained what follows."]
    if text:
        parts.append(text)
    if failures:
        named = [{**unread, **on_main.get(each, {}), "id": each} for each in failures]
        parts.append("The failure records it now also names:" + I.failures_text(named).rstrip("\n"))
    return "\n\n".join(parts)


def add_row_message(root: Path, name: str, directory: Path, status: dict) -> bool:
    gain = row_gain(root, status)
    if gain is None:
        return False
    newest, text, failures, rewritten = gain
    add_message(directory, status, "row", row_message(root, name, status["idea_row"], text, failures, rewritten))
    status["row_state"] = newest
    return True


def keep_row(root: Path, name: str, directory: Path, status: dict) -> bool:
    if not add_row_message(root, name, directory, status):
        return False
    I.write_json(directory / "status.json", status)
    return True


def ask_to_send(root: Path, name: str) -> str | None:
    try:
        hand_over_watch(root, name)
    except I.Refused as error:
        reason = (f"the request to send the message to the agent of {name} was not handed over: {error}, so the "
                  "message waits for the next such request of the investigation, the start of a Supervisor, or "
                  "the same run again")
        print(f"investigation: {reason}", file=sys.stderr)
        return reason
    return None


def row_waits(status: dict) -> bool:
    return any(each["kind"] == "row" for each in pending_messages(status))


def tell_row(root: Path, name: str, directory: Path, *, again: bool) -> None:
    status = I.read_json(directory / "status.json")
    if over(root, name, status):
        return
    if keep_row(root, name, directory, status) or (again and row_waits(status)):
        ask_to_send(root, name)


def records_stamp(root: Path) -> tuple:
    def changed(path):
        try:
            return path.stat().st_mtime_ns
        except FileNotFoundError:
            return None
    return tuple(changed(root / place / directory) for place in ("", records.STORE)
                 for directory in (records.ROWS, records.LANES_OPENED, records.LANES_CLOSED))


@functools.lru_cache(maxsize=16)
def row_over(root: Path, row: str, stamp: tuple, started_at: str | None = None) -> bool:
    lanes = row_lanes(root, row, started_at)
    if lanes:
        return all(lane.get("closed_at") for lane in lanes)
    return row_dropped(root, row, stamp)


@functools.lru_cache(maxsize=16)
def row_dropped(root: Path, row: str | None, stamp: tuple) -> bool:
    return bool(row) and any(each.get("id") == row and each.get("status") == "dropped"
                             for each in records.current_rows(root))


def over(root: Path, name: str, status: dict) -> bool:
    if status.get("agent_state") == "ended" or (I.run_path(root, name) / I.investigation_lock.ENDING).exists():
        return True
    row = status.get("idea_row")
    return bool(row) and row_over(root, row, records_stamp(root), status.get("started_at"))


def end_messages(status: dict) -> None:
    for each in pending_messages(status):
        each.update(state="ended", ended_by="the investigation ended")


def auto_round(status: dict) -> bool:
    import investigation_tools as tools
    held = tools.fullauto(status)
    return bool(held and held.get("auto")) and settled_state(status) == "discussing"


def watched_for(status: dict) -> bool:
    import investigation_bare as bare
    return bool(pending_messages(status) or status.get(bare.RECORD) or auto_round(status))


NUDGE_PAUSE_SECONDS = 30
NUDGE_LIMIT = 40
NUDGE = ("[nudge] Nothing is pending for you: no message waits and no background work of yours still runs, and the "
         "round is not adopted yet. Go on with the round with no person: write the Spec, start its bare check with "
         "`fullauto-discussed`, answer each `[review] ` message yourself, and start the adoption with "
         "`fullauto-adopt` when a check finds nothing or the five checks are spent.")


def nudge_wanted(T, root: Path, name: str, status: dict) -> bool:
    import investigation_bare as bare
    if not auto_round(status) or pending_messages(status) or status.get(bare.RECORD):
        return False
    if current(root, name, status) != "discussing":
        return False
    nudged = status.get("nudges", {})
    if nudged.get("count", 0) >= NUDGE_LIMIT or time.time() - nudged.get("at", 0) < NUDGE_PAUSE_SECONDS:
        return False
    herdr = status.get("herdr") or {}
    if T.observe(herdr)[0] not in T.FREE:
        return False
    return not T.background_work(herdr, nudged.get("at", 0), wait=False)[0]


def needs_watch(root: Path, name: str, status: dict) -> bool:
    return watched_for(status) and not over(root, name, status)


def tell_undelivered(T, root: Path, name: str, directory: Path, identity: int, case: str) -> None:
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        message = next((each for each in pending_messages(status) if each["id"] == identity), None)
        if message is None:
            return
        if over(root, name, status):
            end_messages(status)
            I.write_json(directory / "status.json", status)
            return
        if message["kind"] == "opened":
            what = (f"that the lane is open (row {message['row']} is admitted and its lane {message['lane']} "
                    "is open)")
        elif message["kind"] == "refused":
            what = "that its adoption was refused"
        elif message["kind"] == "row":
            what = "what changed in the idea row"
        elif message["kind"] == "merge":
            what = "the report of a merge of investigations"
        elif message["kind"] == "board":
            what = "a notice that texts wait for it on the board"
        else:
            what = f"a message of the kind {message['kind']}"
        said = "moved" if case == "unsent" and T.moved(status.get("herdr") or {}) else case
        if message["kind"] == "board" and said == "moved":
            message.update(state="ended", ended_by=case)
            I.write_json(directory / "status.json", status)
            touch_board(message)
            return
        try:
            notice(root, status, f"A message for the agent of investigation {name}, {what}, {CASES[said]}, and "
                                 f"the message is in {message['file']}.")
        except (OSError, ValueError) as error:
            print(f"investigation: the notice of {message['file']} was not handed over: {error}", file=sys.stderr)
            return
        message.update(state="ended", ended_by=case)
        I.write_json(directory / "status.json", status)
    touch_board(message)


def touch_board(message: dict) -> None:
    if message.get("kind") == "board" and message.get("recipient"):
        import board_store
        board_store.Notices(message.get("board")).touch(message["recipient"])


def send_kept(T, root: Path, name: str, directory: Path) -> None:
    with T.sending(root, name) as lock:
        with I.accepting(directory):
            status = I.read_json(directory / "status.json")
            waiting = pending_messages(status)
        if not waiting:
            return
        message, herdr = waiting[0], status.get("herdr") or {}
        identity = message["id"]
        if message["state"] == "sending":
            return tell_undelivered(T, root, name, directory, identity, message.get("outcome") or "unstarted")
        agent, _ = T.observe(herdr)
        if agent in (T.GONE, T.UNSHOWN):
            return tell_undelivered(T, root, name, directory, identity, "gone" if agent == T.GONE else "unsent")
        if agent not in T.FREE:
            return
        with I.accepting(directory):
            status = I.read_json(directory / "status.json")
            message = next((each for each in pending_messages(status) if each["id"] == identity), None)
            if message is None or over(root, name, status):
                return
            text = text_to_send(root, name, status, message)
            message.update(state="sending", approvals_at_send=status.get("approvals", 0))
            message.pop("outcome", None)
            I.write_json(directory / "status.json", status)
        outcome, output = T.send(root, name, herdr, text, lock)
        typed = None
        with I.accepting(directory):
            status = I.read_json(directory / "status.json")
            message = next((each for each in pending_messages(status) if each["id"] == identity), None)
            if message is None:
                return
            if over(root, name, status):
                end_messages(status)
            elif outcome == "started":
                message.update(state="ended", ended_by="delivered", delivered_at=time.time())
                typed = message
            elif outcome == "held":
                if message["kind"] in BEFORE_ADOPTION and status.get("approvals", 0) != message["approvals_at_send"]:
                    message.update(state="ended", ended_by="adopting")
                else:
                    message["state"] = "waiting"
            else:
                if outcome == "unsent" and T.observe(herdr)[0] == T.GONE:
                    outcome = "gone"
                message["outcome"] = outcome
                append_output(message["file"], output)
            I.write_json(directory / "status.json", status)
        if typed:
            touch_board(typed)
        if message["state"] == "sending":
            tell_undelivered(T, root, name, directory, identity, message["outcome"])


def adoption_request(root: Path, name: str, status: dict) -> dict:
    sys.path.insert(0, str(I.ROOT))
    from harness.supervisor.supervisor import ancestors, process_table
    caller = [dict(pid=p["pid"], start=p["start"]) for p in ancestors(os.getpid(), process_table())]
    worktree = status.get("worktree") or str(root.parent / f"investigate-{name}")
    return dict(kind="adopt", repository=str(root), investigation=name, row=status["idea_row"],
                worktree=worktree, caller=caller, **origin(root, status))




def adopt(root: Path, name: str) -> dict:
    name = I.component(name)
    directory = I.run_path(root, name)
    if not (directory / "status.json").exists():
        raise I.Refused(f"no investigation {name!r} is open here, as it has ended or was never started")
    with I.accepting(directory):
        first = current(root, name, I.read_json(directory / "status.json"))
    if first == "discussing":
        import todo_v3
        try:
            todo_v3.complete_note(root)
        except todo_v3.V3Error as error:
            return {"state": "discussing", "held": str(error).rstrip().rstrip(".")}
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        now = current(root, name, status)
        if now != "discussing":
            return {"state": now, "held": f"investigation {name} is {now}, and an adoption starts only in discussing"}
        content = prepared_text(root, name, status)
        breaks = form_breaks(root, name, status, content)
        if breaks:
            return {"state": "discussing", "held": "the Spec breaks the form in these places\n" + "\n".join(
                f"- {each}" for each in breaks)}
        untold = row_gain(root, status) is not None
        if untold or any(each["kind"] in NEWS for each in pending_messages(status)):
            if untold:
                add_row_message(root, name, directory, status)
                I.write_json(directory / "status.json", status)
            reason = ask_to_send(root, name)
            return {"state": "discussing", "held": "news comes to you first in a message"
                    + (f" ({reason})" if reason else "")}
        try:
            hand_over(adoption_request(root, name, status))
        except (OSError, ValueError) as reason:
            return {"state": "discussing", "held": f"the adoption request could not be handed over to the Supervisor: {reason}"}
        begin_adoption(status)
        I.write_json(directory / "status.json", status)
        return {"state": "adopting"}


def cause_sentence(cause: str, step: str) -> str:
    head, _, items = str(cause).strip().partition("\n")
    head = head.rstrip().rstrip(".:")
    return step.replace("{cause}", head) + (f"\n{items}" if items else "")


def held_text(name: str, reason: str) -> str:
    return cause_sentence(reason, f"The owner's `/inv adopt` is held and investigation {name} stays in discussing "
                                  "because {cause}, so tell the owner once that cause is gone.")


def discussing(args, root: Path) -> dict:
    name = I.component(args.name)
    directory = I.run_path(root, name)
    if not (directory / "status.json").exists():
        raise I.Refused(f"no investigation {name!r} is open here, as it has ended or was never started")
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        now = current(root, name, status)
        if now != "adopted":
            raise I.Refused(f"`discussing` is taken only in adopted, where it marks a turn that ends with a question "
                            f"to the owner about a lane item, and investigation {name} is {now}")
        status.update(agent_state="adopted", escalations=status.get("escalations", 0) + 1)
        I.write_json(directory / "status.json", status)
    return {"state": "adopted", "escalations": status["escalations"]}




def watch(args, root: Path) -> dict:
    sys.path.insert(0, str(I.HERDR_OPS))
    import _turn as T
    import investigation_bare as bare
    name = I.component(args.name)
    directory = I.run_path(root, name)
    if not directory.is_dir():
        return {"watched": name, "state": "gone"}
    with (directory / "watch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        while directory.is_dir():
            try:
                with I.accepting(directory):
                    status = I.read_json(directory / "status.json")
                    if over(root, name, status):
                        if pending_messages(status):
                            end_messages(status)
                            I.write_json(directory / "status.json", status)
                        break
                    if bare.settle(root, name, directory, status):
                        I.write_json(directory / "status.json", status)
                    if nudge_wanted(T, root, name, status):
                        add_message(directory, status, "nudge", NUDGE)
                        count = status.get("nudges", {}).get("count", 0) + 1
                        status["nudges"] = {"count": count, "at": time.time()}
                        I.write_json(directory / "status.json", status)
                    if not watched_for(status):
                        break
                send_kept(T, root, name, directory)
            except I.InvestigationEnding:
                break
            except FileNotFoundError:
                if directory.is_dir():
                    raise
                break
            time.sleep(T.poll_seconds())
    status = I.read_json(directory / "status.json") if directory.is_dir() else {}
    return {"watched": name, "state": status.get("agent_state")}




def refused(root: Path, name: str, reason: str) -> bool:
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return False
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        herdr = status.get("herdr") or {}
        if status.get("agent_state") == "ended" or not (herdr.get("ledger") or herdr.get("host_agent")):
            return False
        status["agent_state"] = "discussing"
        add_message(directory, status, "refused", cause_sentence(
            reason, "[adoption] The adoption was refused because {cause}, so tell the owner once that cause is gone."))
        I.write_json(directory / "status.json", status)
    return True




def follow_up_items(text: str, identity: str) -> tuple[int, int] | None:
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


def write_item(text: str, identity: str, words: str) -> str:
    if follow_up_items(text, identity):
        return text
    item = f"- {identity}: {words}\n"
    import todo_v3
    headers = todo_v3.header_positions(text)
    for index, (heading, _, _) in enumerate(headers):
        if heading == "Follow-ups":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            gap = "\n" if text[headers[index][2]:end].strip() else "\n\n"
            return text[:end].rstrip("\n") + gap + item + ("\n" + text[end:] if end < len(text) else "")
    return text.rstrip("\n") + "\n\n## Follow-ups\n\n" + item


def recorded_follow_ups(root: Path, name: str | None) -> list[str]:
    if not name:
        return []
    try:
        status = I.read_json(I.run_path(root, name) / "status.json")
    except (OSError, ValueError):
        return []
    return [entry["id"] for entry in status.get("follow_ups", [])]

