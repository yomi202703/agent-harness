"""The states of an investigation (docs/specs/auto-adopt.md item 2, rows T1-T42,
which carries out docs/specs/spec-form.md; docs/specs/keep-investigate.md for the
lane) and its kept messages (docs/specs/notice-route.md items 2 to 4, rows T1-T14
there).

`status.json` holds the state as `agent_state`: escalation, checking, adopting,
adopted or ended. Its `state` field is, as before, the state of the review
process. `investigate.py state` is an event of the table; the review
(`investigate.py bare`), the watcher (`investigate.py watch`, which the
Supervisor runs) and the farm make the other events happen. Every change is
made under the investigation's lock.

An investigation whose review finds nothing is adopted by itself: the review's
end, or `checking` in `escalation` for a Spec the last completed review found
nothing in, hands the Supervisor the adoption request. The state `escalation`
holds it back, as news the agent has not acted on, a linked Spec that lands
first or a Spec that breaks the form do.

A *kept message* is one the Supervisor sends to the agent for the investigation:
the result of a review, a refused adoption, that the lane is open, what the idea
row has gained (docs/specs/idea-flex.md item 2), and, of docs/specs/spec-link.md,
that the investigation is linked with another and that a linked Spec has landed.
Each has a file of its own in the investigation's directory and a record in
`status.json` under `messages`, whose `state` is waiting, sending or ended; the
watcher sends it. The main session is told only of one that did not arrive, and
where its file is.

A review reads the Spec, the adopted Specs, the drafts of the other
investigations and the web, and no code (scripts/investigation_review.py,
docs/specs/bare-specs.md).

An investigation is started by `investigate.py start` or, split off from another
on the owner's word in that one's tab, by `spin-off`. Its main session is the one
`origin` gives: the session that ran `start`, and for a split-off one the main
session of the investigation it came from. What is told of it goes there.
"""
from __future__ import annotations

from collections import Counter
import copy
from datetime import datetime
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
# What each state means (docs/specs/auto-adopt.md item 1): (state, what it
# means, who acts, what ends it). The start brief, README.md and what a state
# command prints for the state it leaves the investigation in hold this.
STATE_MEANINGS = (
    ("escalation",
     "The Spec is being worked on in the tab, and nothing is adopted. An investigation starts here, and it is here "
     "while a question to the owner is open, while the owner adds something, while the agent settles what a review "
     "found and while something else stands in the way of adopting a clean Spec, such as a linked one that lands "
     "first.",
     "the agent and the owner",
     "the agent sets `checking` once the Spec holds every change decided and no question to the owner is open, "
     "which starts a review or, for a clean Spec, the adoption, or prints what still stands in the way"),
    ("checking",
     "A review reads the Spec. When it finds nothing in the Spec as it stands, the adoption starts by itself, unless "
     "something else stands in its way, such as a linked Spec that lands first; a message then tells the agent what "
     "it is.",
     "the review",
     "the review ends, a question or an addition of the owner comes up, or news comes for the agent"),
    ("adopting",
     "The Supervisor admits the Spec and opens its lane.",
     "the Supervisor",
     "the lane opens, or the adoption is refused"),
    ("adopted",
     "The lane is open. The Spec changes only through `amend`, and the agent is the lane's kept agent.",
     "the lane",
     "the lane closes"),
    ("ended",
     "The lane has closed, or, in one of the states before `adopted`, the investigation was given up or its idea row "
     "dropped.",
     "nobody",
     "nothing; a new investigation starts with the owner's `/investigate`"),
)
APPROVED_REFUSAL = ("`approved` is no state any more. `checking`, run in `escalation`, adopts a Spec in which a review "
                    "found nothing; the owner's words are not asked for")
# What the agent does while a review runs, for what `checking` prints in T4 and T11.
REVIEW_GOES_ON = ("A review reads the Spec. When it finds nothing in the Spec as it stands, the adoption starts by "
                  "itself, unless something else stands in its way, and a message then tells you what it is. If you "
                  "have a question for the owner, or the owner says in the tab that something is to be added or to "
                  "wait, run `{escalation}` before anything else.")


def state_meaning(state: str) -> str:
    """What the state means, who acts and what ends it, in one line."""
    for each, means, acts, ends in STATE_MEANINGS:
        if each == state:
            return f"`{each}`: {means} Who acts: {acts}. What ends it: {ends}."
    return ""


def states_explanation() -> str:
    """The five states and what each means, whole."""
    return "\n".join(f"- {state_meaning(each[0])}" for each in STATE_MEANINGS)


def state_command(name: str) -> str:
    return f"python3 {SCRIPT} state --name {name}"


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
    text = content.decode("utf-8")
    breaks = todo_v3.spec_form_breaks(text, name) + hand_written_follow_ups(name, status, text)
    return breaks + missing_references(I.run_path(root, name), text)


def hand_written_follow_ups(name: str, status: dict, text: str) -> list[str]:
    """Each item of `## Follow-ups` that does not begin with the id of a row
    `follow-up` recorded for this investigation and a colon
    (docs/specs/stay-in-main.md item 3). The text after the id is not compared."""
    import todo_v3
    recorded = tuple(f"{entry['id']}:" for entry in status.get("follow_ups", []))
    try:
        items = todo_v3.follow_ups(text)
    except todo_v3.V3Error:
        return []  # A repeated heading, which spec_form_breaks names.
    return [f"## Follow-ups holds an item that `follow-up` did not record: `- {item}`. Take it out of the Spec "
            f"and record it with `python3 {SCRIPT} follow-up --name {name} --text TEXT`, which writes the item"
            for item in items if not item.startswith(recorded)]


# The heading an earlier Spec, one without `## Verification`, lists it under.
JUDGED = "Judged by the owner"
REFERENCE = re.compile(r"_dev/explore/references/([^\s`'\")\]>,]+)")


def judged_list(text: str) -> str | None:
    """The text of the `Owner:` items of `## Verification`, or None when there
    is none. For an earlier Spec, one without that section: the text of
    `## Judged by the owner`, or None when it is empty; a Spec without that
    section either holds it under `### Judged by the owner` in `## Scope`."""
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
    """Each reference that what the Spec leaves to the owner's eye names and
    that has no file."""
    breaks = []
    for name in dict.fromkeys(REFERENCE.findall(judged_list(text) or "")):
        name = name.rstrip(".:;")
        target = directory / "references" / name
        if not target.resolve().is_relative_to((directory / "references").resolve()) or not target.exists():
            breaks.append(f"what the Spec leaves to the owner's eye names _dev/explore/references/{name}, "
                          "which has no file in "
                          f"{directory.name}'s references/")
    return breaks


def history(directory: Path) -> list[dict]:
    path = directory / "bare-history.json"
    return I.read_json(path) if path.exists() else []


def last_completed(directory: Path, status: dict) -> tuple[str | None, list, str | None] | None:
    """(the text's hash, the findings, the hash over its prompt and files) of
    the last completed review. A review from before that last hash holds none."""
    entries = history(directory)
    if not entries:
        return None
    found = entries[-1]
    digest = found.get("spec_sha256")
    record = status.get("bare") or {}
    if digest is None and record.get("state") == "completed":
        digest = record.get("spec_sha256")  # Appended before entries held it.
    return digest, found.get("findings") or [], found.get("given_sha256")


def sentences(findings: list) -> list[str]:
    """The sentence of each finding, and nothing else of it."""
    return [" ".join(str(finding.get("finding", "")).split()) for finding in findings]


def unclean_reviews(directory: Path) -> int:
    """The completed reviews after the last one that found nothing, or all of them."""
    count = 0
    for entry in reversed(history(directory)):
        if not entry.get("findings"):
            break
        count += 1
    return count


def not_clean(directory: Path, status: dict, content: bytes) -> str | None:
    """Why this text is not clean, or None: a clean Spec is one whose text the
    last completed review read and found nothing in."""
    review = last_completed(directory, status)
    if review is None:
        return "no review of the Spec has completed"
    digest, findings, _ = review
    if digest != sha(content):
        return "the last completed review did not read this text"
    if findings:
        return f"the last completed review found {len(findings)} findings in this text"
    return None


def given_now(directory: Path, status: dict, content: bytes, digest: str | None) -> bool:
    """Whether a review of this text started now would be given the prompt and
    the files DIGEST is the hash of: the adopted Specs and drafts it would read
    and what it would be asked. False when that cannot be told."""
    if not digest:
        return False
    import investigation_review
    try:
        return investigation_review.given(directory, status["spec"], content).sha256 == digest
    except Exception:
        return False  # The review starts, and its attempts name what failed.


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


def row_lanes(root: Path, row: str | None, started_at: str | None) -> list[dict]:
    """The lanes of a row that count for an investigation started at
    `started_at`: every one but a lane closed before then."""
    def closed_before(lane):
        try:
            return datetime.fromisoformat(lane["closed_at"]) < datetime.fromisoformat(started_at)
        except (KeyError, TypeError, ValueError):
            return False

    return [lane for lane in records.lanes(root) if lane.get("row_id") == row and not closed_before(lane)]


def settled_state(status: dict) -> str | None:
    """The recorded state, with the names from before docs/specs/spec-form.md
    read as the ones that replaced them."""
    return {None: "escalation", "settled": "escalation", "running": "escalation",
            "fixing": "escalation", "reviewing": "checking"}.get(status.get("agent_state"), status.get("agent_state"))


def current(root: Path, name: str, status: dict) -> str:
    """The investigation's state now. A review whose process is gone without a
    result has ended and failed; an adoption the Supervisor holds is adopting
    and an opened lane is adopted, whatever `status.json` says. From the drop of
    its idea row on, one in escalation, checking or adopting has ended, also
    while its material is still there (docs/specs/auto-adopt.md item 2)."""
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
    if recorded == "checking" and not I.bare_running(status):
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


# ---------------------------------------------------------- kept messages

# What a message that did not arrive is told as (item 3 of notice-route).
CASES = {"gone": "did not arrive: the agent is gone",
         "unsent": "did not arrive: it could not be sent",
         "unstarted": "was sent, and the agent was not seen to start on it; its tab shows whether it arrived"}
# A message of these kinds says what is to be done before the adoption, so an
# adoption that starts ends it (docs/specs/auto-adopt.md item 3).
BEFORE_ADOPTION = ("review", "refused", "go-ahead")
OLDER_BRIEF = "This message goes before what your start brief says."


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


# The kept messages that are news (docs/specs/auto-adopt.md Scope): a link, the
# landing of a linked Spec and what the idea row has gained.
NEWS = ("link", "landing", "row")


def add_message(directory: Path, status: dict, kind: str, text: str, **fields) -> None:
    """Record a kept message, waiting; the caller holds the investigation's lock
    and writes the status. News, recorded while a review reads the Spec, puts the
    investigation in escalation and lets the review go on (T19)."""
    made = status.get("messages", [])
    status["messages"] = [*made, dict(id=len(made) + 1, kind=kind, state="waiting",
                                      file=str(message_file(directory, text)), at=I.now(), **fields)]
    if kind in NEWS and status.get("agent_state") in ("checking", "reviewing"):
        status["agent_state"] = "escalation"


def pending_messages(status: dict) -> list[dict]:
    return [each for each in status.get("messages", []) if each["state"] != "ended"]


def findings_steps(name: str, reviews: int) -> str:
    """What the agent does about a review's findings; `reviews` counts the
    completed reviews since the last one that found nothing. Every message that
    asks for it carries it, so an agent whose start brief is older can act."""
    command = state_command(name)
    steps = ("Settle each by changing the Spec so that a fresh reader does not raise it again, rereading the "
             "whole Spec and changing every passage it touches. Ask the owner only where the answer changes what "
             "the owner gets; put an exclusion the owner decides into `## Non-goals`. Tell the owner briefly what "
             f"was found and changed, and run `{command} checking` again without asking whether to. With a question "
             "for the owner, ask it, and run `checking` once it is answered and the Spec holds every change the "
             "answer asks for, which can be none.\n"
             "Two kinds of finding are settled otherwise.\n"
             "- A contradiction between your Spec and a draft (`drafts/`): unless the owner has already said which "
             "of the two Specs changes, tell the owner of it, ask which, and change nothing for it before the "
             "answer. When yours is to change, change it. When the draft is to change, the owner takes that to the "
             "other investigation's tab, and you run `checking` once the draft has changed. When the two "
             f"investigations are not linked (`python3 {SCRIPT} links --name {name}` shows it) and the owner has "
             "not already said whether to link them, also ask that and, if so, which lands first. "
             f"`python3 {SCRIPT} link --name {name} --with OTHER [--first WHO]` links them, OTHER being the other "
             "investigation and WHO the one of the two that lands first; run it only on the owner's word.\n"
             "- A doubt about a premise (`Doubt:`) is settled when the owner has said, before or after the review, "
             "that the premise holds; the Spec then needs no change for it. Ask the owner about a doubt that "
             "nothing the owner has said settles.")
    if reviews and not reviews % 10:
        return (f"{reviews} reviews have completed since the last one that found nothing, or since the "
                "investigation began. Change nothing yet: tell the owner how many reviews there were and what "
                "keeps coming up. When the owner says so, go on as follows.\n"
                + steps)
    return steps


def review_message(root: Path, name: str, spec: str, message: dict, earlier: bool, status: dict | None = None) -> str:
    """The `[review] ` message of a review that completed or failed, for the Spec
    and the investigation as they are when it is sent (docs/specs/auto-adopt.md
    item 4). `earlier` says that the Spec has changed since the review read it;
    `status` is the investigation's, read from its file when not given."""
    command = state_command(name)
    if message["failed"]:
        return (f"[review] The review failed. {OLDER_BRIEF}\n"
                + "".join(f"- {reason}\n" for reason in message["reasons"])
                + f"\nTell the owner the reason of each attempt, and run `{command} checking` only when the owner "
                "says that the cause is dealt with.")
    changed = f"\nThis review read an earlier version of {spec}; it has changed since." if earlier else ""
    if message["sentences"]:
        return (f"[review] The review found {len(message['sentences'])} findings. {OLDER_BRIEF}\n"
                + "".join(f"- {sentence}\n" for sentence in message["sentences"]) + changed
                + "\n" + findings_steps(name, message["reviews"]))
    if earlier:
        return (f"[review] The review found nothing. {OLDER_BRIEF}{changed}\nRun `{command} checking` again once "
                "the Spec holds every change decided and no question to the owner is open.")
    found = f"[review] The review found nothing in the Spec as it stands. {OLDER_BRIEF}\n"
    import investigation_links
    try:
        status = status if status is not None else I.read_json(I.run_path(root, name) / "status.json")
        breaks = form_breaks(root, name, status, review_text(root, name, status))
    except (OSError, ValueError, KeyError) as error:
        breaks = [f"the Spec cannot be read as a review reads it: {error}"]
    if breaks:
        return (found + "The Spec breaks the form, so it is not adopted:\n" + "".join(f"- {each}\n" for each in breaks)
                + f"\nRun `{command} checking` once they are settled.")
    try:
        waited = investigation_links.waited_for(root, name)
    except (OSError, ValueError, KeyError) as error:
        return (found + f"{error}\nThe Spec is not adopted while the links cannot be read. Tell the owner that "
                f"nothing was found and that they cannot be read, and run `{command} checking` once they can be.")
    if waited:
        specs = ", ".join(f"docs/specs/{other}.md" for other in waited)
        return (found + f"Linked and landing first, and not landed: {specs}. The Spec is not adopted while it is "
                "waited for. Tell the owner that nothing was found and that the Spec waits. The wait ends when it "
                "has landed, which a `[link] ` message tells you, when the owner says that it has been given up, "
                "and when the owner takes the order of the two back or turns it round, which `links` shows. Run "
                f"`{command} checking` when it has ended.")
    if message.get("blocked"):
        return (found + f"The adoption did not start: {message['blocked']}\nTell the owner, and run `{command} "
                "checking` once the cause is gone.")
    first = ("Act first on the message of news that comes with this one. " if message.get("news") else "")
    return (found + first + f"Run `{command} checking` once no question to the owner is open and the Spec holds every "
            "change decided. That adopts the Spec without another review when its text is unchanged.")


def pending_news(status: dict) -> bool:
    """Whether a kept message of news has not ended."""
    return any(each["kind"] in NEWS for each in pending_messages(status))


def keep_review(directory: Path, name: str, status: dict, record: dict, findings: list,
                blocked: str | None = None) -> None:
    """A review's result becomes a kept message. Its text is made again when it
    is sent, for the Spec as it stands then. `blocked` is why the adoption of the
    Spec a review found nothing in did not start (T22, T25)."""
    failed = record["state"] == "failed"
    fields = dict(failed=failed, reasons=record["failed"] if failed else [],
                  findings=None if failed else len(findings), sentences=sentences(findings),
                  reviews=unclean_reviews(directory), spec_sha256=record.get("spec_sha256"),
                  news=pending_news(status), blocked=blocked)
    # An investigation's directory is `_dev/explore/NAME` of the main checkout.
    text = review_message(directory.parents[2], name, status["spec"], fields, False, status)
    add_message(directory, status, "review", text, **fields)


def text_to_send(root: Path, name: str, status: dict, message: dict) -> str:
    """The message's text as it is sent now; its file holds that too. A result
    kept before docs/specs/spec-form.md goes as its file holds it."""
    path = Path(message["file"])
    if message["kind"] != "review" or "sentences" not in message:
        return path.read_text(encoding="utf-8").rstrip("\n")
    try:
        earlier = sha(review_text(root, name, status)) != message["spec_sha256"]
    except ValueError:
        earlier = True  # No longer a file a review could read.
    text = review_message(root, name, status["spec"], message, earlier, status)
    path.write_text(text + "\n", encoding="utf-8")
    return text


def append_output(path: str, output: str) -> None:
    with open(path, "a", encoding="utf-8") as stream:
        stream.write("\n--- deliver.py ---\n" + output.rstrip("\n") + "\n")


def begin_adoption(status: dict) -> None:
    """The adoption starts (T7, T26): what waited of the time before it ends, for
    the adoption goes on from the Spec as it stands. The caller writes the
    status. `approvals` counts the adoptions started; a message that was being
    sent when one started is ended by it."""
    status["approvals"] = status.get("approvals", 0) + 1
    status["agent_state"] = "adopting"
    for each in status.get("messages", []):
        if each["kind"] in BEFORE_ADOPTION and each["state"] == "waiting":
            each.update(state="ended", ended_by="adopting")


# ------------------------------------------------------- what the row gained


def row_gain(root: Path, status: dict) -> tuple[str, str, list[str]] | None:
    """What the idea row's newest state has beyond the state the investigation's
    agent knows: (the newest state's record, the added text, the added failure
    ids), or None when it has neither."""
    import todo_v3
    row = status.get("idea_row")
    every = records.row_states(root)
    states = every.get(row)
    if not states:
        return None
    latest = {identity: found[-1][1] for identity, found in every.items()}
    known = dict(states).get(status.get("row_state"))
    if known is None:
        # An investigation that records no state knows the row's newest at its start.
        try:
            started = datetime.fromisoformat(status["started_at"]).astimezone().strftime("%Y%m%d-%H%M%S")
        except (KeyError, TypeError, ValueError):
            return None
        earlier = [record for identity, record in states if identity[:15] <= started]
        known = earlier[-1] if earlier else states[0][1]

    def read(record):
        record = records.as_read(record, latest)
        text = todo_v3.idea_text(record)[1] if "summary" in record or "owner_words" in record else ""
        return todo_v3.paragraphs(text), record.get("failures", [])

    (had, named), (now_has, now_named) = read(known), read(states[-1][1])
    left = Counter(todo_v3.undated(each) for each in had)
    added = []
    for paragraph in now_has:
        if left[todo_v3.undated(paragraph)]:
            left[todo_v3.undated(paragraph)] -= 1
        else:
            added.append(paragraph)
    failures = [each for each in now_named if each not in named]
    if not added and not failures:
        return None
    return states[-1][0], "\n\n".join(added), failures


def row_message(root: Path, name: str, row: str, text: str, failures: list[str]) -> str:
    """The `[row] ` message: what the idea row has gained."""
    import todo_v3
    try:
        on_main = {each["id"]: each for each in todo_v3.main_failures(root)} if failures else {}
    except todo_v3.V3Error:
        on_main = {}
    unread = dict(premise="not read from main", broke="not read from main")
    parts = [f"[row] The idea row {row} has gained what follows. {OLDER_BRIEF}"]
    if text:
        parts.append(text)
    if failures:
        named = [{**unread, **on_main.get(each, {}), "id": each} for each in failures]
        parts.append("The failure records it now also names:" + I.failures_text(named).rstrip("\n"))
    parts.append("The Spec is to take these into account where they bear on it. Run "
                 f"`{state_command(name)} checking` once it does, also when the Spec stays as it is.")
    return "\n\n".join(parts)


def add_row_message(root: Path, name: str, directory: Path, status: dict) -> bool:
    """Keep a message of what the idea row has gained, and record in the same
    status the state of the row it was made from; the caller holds the
    investigation's lock and writes the status. False when the agent is not
    behind."""
    gain = row_gain(root, status)
    if gain is None:
        return False
    newest, text, failures = gain
    add_message(directory, status, "row", row_message(root, name, status["idea_row"], text, failures))
    status["row_state"] = newest
    return True


def keep_row(root: Path, name: str, directory: Path, status: dict) -> bool:
    """`add_row_message`, written. The caller holds the investigation's lock."""
    if not add_row_message(root, name, directory, status):
        return False
    I.write_json(directory / "status.json", status)
    return True


def record_news(root: Path, name: str, directory: Path, status: dict,
                found: list | None) -> bool:
    """Record the news that is untold (what the idea row has gained, and the
    landing of each linked Spec the investigation holds no message of) as kept
    messages; the caller holds the investigation's lock and writes the status.
    `found` is the one reading of the links the caller judged from, None while
    they cannot be read, when no landing is untold. True when anything was
    recorded."""
    import investigation_links
    added = add_row_message(root, name, directory, status)
    for other in investigation_links.untold_in(found or [], status):
        merge = investigation_links.landing_merge(root, other)
        add_message(directory, status, "landing", investigation_links.landing_message(root, name, other, merge),
                    spec=f"docs/specs/{other}.md", lane=None, merge=merge)
        added = True
    return added


def read_links(root: Path, name: str) -> tuple[list | None, str | None]:
    """(one reading of the links, None) or (None, why the links cannot be read)."""
    import investigation_links
    try:
        return investigation_links.reading(root, name), None
    except (OSError, ValueError, KeyError) as error:
        return None, str(error)


def ask_to_send(root: Path, name: str) -> str | None:
    """Hand the request to send the investigation's messages to the Supervisor,
    saying so when it cannot be written; returns the reason then."""
    try:
        hand_over_watch(root, name)
    except I.Refused as error:
        reason = (f"the request to send the message to the agent of {name} was not handed over: {error}. The "
                  "message waits for the next such request of the investigation, the start of a Supervisor, or "
                  "the same run again.")
        print(f"investigation: {reason}", file=sys.stderr)
        return reason
    return None


def row_waits(status: dict) -> bool:
    return any(each["kind"] == "row" for each in pending_messages(status))


def tell_row(root: Path, name: str, directory: Path, *, again: bool) -> None:
    """After an addition to the idea row: give the agent what the row has
    gained. With `again`, a run that added nothing, the request to send a
    message still waiting is handed over once more. The caller holds the
    investigation's lock."""
    status = I.read_json(directory / "status.json")
    if over(root, name, status):
        return
    if keep_row(root, name, directory, status) or (again and row_waits(status)):
        ask_to_send(root, name)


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
def row_over(root: Path, row: str, stamp: tuple, started_at: str | None = None) -> bool:
    """Whether the row was dropped or its lane closed, read again only for a new
    `records_stamp`: the watcher asks at each look, for as long as a message
    waits."""
    lanes = row_lanes(root, row, started_at)
    if lanes:
        return all(lane.get("closed_at") for lane in lanes)
    return row_dropped(root, row, stamp)


@functools.lru_cache(maxsize=16)
def row_dropped(root: Path, row: str | None, stamp: tuple) -> bool:
    """Whether the idea row was dropped, read again only for a new `records_stamp`."""
    return bool(row) and any(each.get("id") == row and each.get("status") == "dropped"
                             for each in records.current_rows(root))


def over(root: Path, name: str, status: dict) -> bool:
    """Whether the investigation has ended: given up, its idea row dropped or
    its lane closed (T6)."""
    if status.get("agent_state") == "ended" or (I.run_path(root, name) / I.investigation_lock.ENDING).exists():
        return True
    row = status.get("idea_row")
    # The stamp is taken before the records are read, so one added meanwhile is
    # read at the next look.
    return bool(row) and row_over(root, row, records_stamp(root), status.get("started_at"))


def end_messages(status: dict) -> None:
    """The investigation has ended: nobody is told of what was not sent (T6)."""
    for each in pending_messages(status):
        each.update(state="ended", ended_by="the investigation ended")


def needs_watch(root: Path, name: str, status: dict) -> bool:
    """Whether a watcher has something to do for this investigation: a review
    that has not recorded its result (running, or gone without one), in
    `escalation` as in `checking`, or a message. `reviewing` and `fixing` are states from before
    docs/specs/spec-form.md (its item 13)."""
    waits = (status.get("agent_state") in ("checking", "reviewing", "fixing") or pending_messages(status)
             or status.get("state") == "checking")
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
        elif message["kind"] == "refused":
            what = "that its adoption was refused"
        elif message["kind"] == "go-ahead":
            what = "that its state `fixing` is gone"
        elif message["kind"] == "row":
            what = "what the idea row has gained"
        elif message["kind"] == "link":
            what = f"the message of a link with investigation {message['with']}"
        elif message["kind"] == "landing":
            what = f"the message of the landing of {message['spec']}"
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
                if message["kind"] in BEFORE_ADOPTION and status.get("approvals", 0) != message["approvals_at_send"]:
                    message.update(state="ended", ended_by="adopting")  # T9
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
                worktree=worktree, caller=caller, **origin(root, status))


def start_review(root: Path, directory: Path, name: str, status: dict) -> None:
    command = [sys.executable, str(SCRIPT), "bare", "--name", name]
    with open(directory / "bare.log", "ab") as log:
        process = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True)
    status.update(state="checking", idle_at=I.now(), bare_pid=process.pid, bare_group=process.pid)


# ---------------------------------------------------------------- `state`


def refusal(state: str, event: str, name: str) -> str:
    """Why an event is refused in this state, and what comes next."""
    why = {
        "checking": "a review is running; wait for its `[review] ` message",
        "adopting": "the adoption is under way; wait until its lane opens or the refusal reaches you",
        "adopted": "the investigation is adopted and its lane is open; changes now go through `amend`, which is "
                   "the lane's",
        "ended": "the investigation has ended; a new one starts with the owner's /investigate",
    }[state]
    return f"`{event}` is not taken in {state}: {why}"


def answer(root: Path, name: str, result: dict) -> dict:
    """A state command that is not refused prints what the state it leaves the
    investigation in means (docs/specs/auto-adopt.md item 1)."""
    try:
        left = current(root, name, I.read_json(I.run_path(root, name) / "status.json"))
    except (OSError, ValueError):
        return result
    return {**result, "meaning": state_meaning(left)}


def state(args, root: Path) -> dict:
    """One `state` command of the agent or of a main session (rows T1-T14, T17,
    T18, T27, T28, T31, T34-T36, T38 and T40-T42 of docs/specs/auto-adopt.md). A
    refused command changes nothing."""
    name = I.component(args.name)
    directory = I.run_path(root, name)
    event = args.state
    # Before the investigation's state is looked at.
    if event == "settled":
        raise I.Refused("`settled` is no state any more. The states are `escalation`, `checking`, `adopting`, "
                        "`adopted` and `ended`; the commands are `escalation`, `checking` and `stopped`.")
    if event == "approved":
        raise I.Refused(APPROVED_REFUSAL)
    if not (directory / "status.json").exists():
        # The material of an ended investigation is removed.
        raise I.Refused(f"no investigation {name!r} is open here: it has ended or was never started; "
                        "a new one starts with the owner's /investigate")
    if event == "checking":
        # Before the investigation's lock: the queue lock comes first (T1).
        with I.accepting_bare(directory):
            first = current(root, name, I.read_json(directory / "status.json"))
        if first == "escalation":
            import todo_v3
            try:
                todo_v3.complete_note(root)
            except todo_v3.V3Error as error:
                raise I.Refused(str(error)) from error
    with I.accepting_bare(directory):
        status = I.read_json(directory / "status.json")
        now = current(root, name, status)
        before = copy.deepcopy(status)

        def recorded(result, **changes):
            status.update(changes)
            I.write_json(directory / "status.json", status)
            return result

        def handed(request, result, **changes):
            # Written before the Supervisor can act on the request, and under
            # the lock, so a refusal restores what no one else has changed.
            recorded(result, **changes)
            try:
                hand_over(request)
            except (OSError, ValueError) as error:
                I.write_json(directory / "status.json", before)
                raise I.Refused(str(error)) from error
            return result

        if event == "escalation":
            if now in ("adopting", "ended"):
                raise I.Refused(refusal(now, event, name))
            if now == "checking":
                # T18: the review goes on.
                return answer(root, name, recorded({"state": "escalation", "note": "the review goes on"},
                                                   agent_state="escalation",
                                                   escalations=status.get("escalations", 0) + 1))
            # A review whose process is gone without a result is left to the
            # watcher, which records that it failed (T14).
            gone = now == "escalation" and status.get("agent_state") in ("checking", "reviewing")
            return answer(root, name, recorded({"state": "escalation"}, agent_state="checking" if gone else now,
                                               escalations=status.get("escalations", 0) + 1))
        if event == "stopped":
            if now == "adopting":
                if failed_step(root, name) is None:
                    raise I.Refused("`stopped` is refused: the adoption is under way")
            elif now not in ("escalation", "checking"):
                raise I.Refused(refusal(now, event, name))
            request = dict(kind="stop-investigation", repository=str(root), investigation=name,
                           row=status.get("idea_row"), summary=getattr(args, "summary", None),
                           **origin(root, status))
            return answer(root, name, handed(request, {"state": "ended"}, agent_state="ended", stopping=True))
        if now != "escalation":
            raise I.Refused(refusal(now, event, name))
        return answer(root, name, check_in_escalation(root, name, directory, status, recorded))


def check_in_escalation(root: Path, name: str, directory: Path, status: dict, recorded) -> dict:
    """`checking` in `escalation` (T2-T11); the caller holds the investigation's
    lock and has completed a cut-off row change (T1)."""
    content = review_text(root, name, status)
    breaks = form_breaks(root, name, status, content)
    if breaks:
        return {"state": "form", "breaks": breaks}  # T2
    # One reading of where each linked Spec stands, for what is untold and what
    # is waited for alike.
    found, error = read_links(root, name)
    import investigation_links
    untold = row_gain(root, status) is not None or bool(investigation_links.untold_in(found or [], status))
    if pending_news(status) or untold:
        # T3
        if untold:
            record_news(root, name, directory, status, found)
            I.write_json(directory / "status.json", status)
        reason = ask_to_send(root, name)
        note = "You are first given news in a message; run `checking` again after you have acted on it."
        return {"state": "news", "note": note + (f" {reason} `checking` run again asks anew." if reason else "")}
    if I.bare_running(status) and status.get("state") == "checking":
        # T4: a review that has not recorded its result goes on.
        return recorded({"state": "checking", "note": "the review goes on. "
                         + REVIEW_GOES_ON.format(escalation=f"{state_command(name)} escalation")},
                        agent_state="checking")
    if not_clean(directory, status, content) is None:
        if error:  # T5
            return {"state": "escalation", "links": error,
                    "note": "the links cannot be read, so the Spec is not adopted. Run `checking` once they can be."}
        waited = investigation_links.waited_in(found)
        if waited:  # T5
            return {"state": "escalation", "waited_for": waited,
                    "note": "the Spec is not adopted while a linked Spec that lands first is waited for. The wait "
                            "ends when it has landed, when the owner says it has been given up, or when the order of "
                            "the two is taken back or turned round, which `links` shows. Run `checking` when it "
                            "has ended."}
        # T6, T7: handed over first, so that a process killed before it leaves
        # the investigation in the state it was in, and one killed after it
        # leaves it adopting, which `current` reads from the request.
        try:
            hand_over(adoption_request(root, name, status))
        except (OSError, ValueError) as reason:
            raise I.Refused(str(reason)) from reason
        begin_adoption(status)
        return recorded({"state": "adopting"})
    review = last_completed(directory, status)
    # A clean Spec has been taken by T5 to T7, so this review found something.
    if review is not None and review[0] == sha(content) and given_now(directory, status, content, review[2]):
        return {"state": "unchanged", "note": "the last completed review read this text",
                "findings": sentences(review[1])}  # T8
    if I.bare_running(status):
        # T9: a review's process is still ending.
        return {"state": "running", "note": "run `checking` again"}
    # T10: before the review starts, so that nothing its process does after
    # recording the result can hold the result back.
    hand_over_watch(root, name)
    start_review(root, directory, name, status)  # T11
    return recorded({"state": "checking", "note": REVIEW_GOES_ON.format(escalation=f"{state_command(name)} escalation")},
                    agent_state="checking")


# ---------------------------------------------------------- a review ended


def after_review(root: Path, directory: Path, name: str, record: dict, findings: list) -> None:
    """A review that completes or fails (T15, T20-T26 of docs/specs/auto-adopt.md).
    One that ended in `checking` for a Spec in which it found nothing starts the
    adoption (T26) and gives no message; every other puts the investigation in
    escalation and in the same write its result becomes a kept message. An
    investigation adopting, adopted or ended while it ran takes nothing from it."""
    completed = record["state"] == "completed"
    cut_off = None
    if completed and settled_state(I.read_json(directory / "status.json")) == "checking":
        # Before the investigation's lock, as `checking` does (T22).
        import todo_v3
        try:
            todo_v3.complete_note(root)
        except todo_v3.V3Error as error:
            cut_off = str(error)
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        status.update(bare=record, state="completed" if completed else "idle")
        if current(root, name, status) not in ("escalation", "checking"):
            I.write_json(directory / "status.json", status)
            return
        reading_the_review = settled_state(status) == "checking"
        status["agent_state"] = "escalation"
        blocked = None
        if completed and reading_the_review and not findings:
            try:
                content = review_text(root, name, status)
                clean = not_clean(directory, status, content) is None and not form_breaks(root, name, status, content)
            except (OSError, ValueError):
                clean = False  # No longer a file a review could read (T21).
            if clean:
                if cut_off:  # T22
                    blocked = cut_off
                else:
                    found, error = read_links(root, name)
                    import investigation_links
                    if investigation_links.untold_in(found or [], status) or row_gain(root, status) is not None:
                        # T23
                        record_news(root, name, directory, status, found)
                        ask_to_send(root, name)
                    elif error or investigation_links.waited_in(found):
                        pass  # T24
                    else:
                        try:
                            hand_over(adoption_request(root, name, status))
                        except (OSError, ValueError) as reason:
                            blocked = str(reason)  # T25
                        else:
                            begin_adoption(status)  # T26
                            I.write_json(directory / "status.json", status)
                            return
        keep_review(directory, name, status, record, findings, blocked)
        I.write_json(directory / "status.json", status)


# ------------------------------------------------------------ the watcher


def end_go_ahead(directory: Path, name: str, status: dict) -> None:
    """An investigation recorded in `fixing`, a state from before
    docs/specs/spec-form.md (its item 13), goes back to escalation with a
    message that says what the last review found; the caller writes the
    status."""
    status["agent_state"] = "escalation"
    review = last_completed(directory, status)
    if review is None:
        found = "No review has completed."
    elif not review[1]:
        found = "The last completed review found nothing."
    else:
        found = "The last completed review found:\n" + "".join(f"- {s}\n" for s in sentences(review[1]))
    add_message(directory, status, "go-ahead", (
        f"[review] The state `fixing` is gone and no review starts by itself any more. {OLDER_BRIEF}\n\n"
        f"{found.rstrip()}\n\n" + findings_steps(name, unclean_reviews(directory))))


def watch(args, root: Path) -> dict:
    """Wait for a review and send the investigation's messages to its agent. The
    Supervisor runs this, and runs it again after a restart."""
    sys.path.insert(0, str(I.HERDR_OPS))
    import _turn as T
    name = I.component(args.name)
    directory = I.run_path(root, name)
    if not directory.is_dir():
        return {"watched": name, "state": "gone"}
    with (directory / "watch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        while directory.is_dir():
            try:
                with I.accepting_bare(directory):
                    status = I.read_json(directory / "status.json")
                    if over(root, name, status):
                        if pending_messages(status):
                            end_messages(status)
                            I.write_json(directory / "status.json", status)
                        break
                    running = I.bare_running(status)
                    unrecorded = (status.get("agent_state") in ("checking", "reviewing")
                                  or (status.get("agent_state") in ("escalation", None)
                                      and status.get("state") == "checking"))
                    if unrecorded and not running and held_adoption(root, name) is None:
                        # T15, T20: its process is gone without a result.
                        record = {"state": "failed", "failed": ["the review's process is gone without a result"]}
                        status.update(bare=record, state="idle", agent_state="escalation")
                        keep_review(directory, name, status, record, [])
                        I.write_json(directory / "status.json", status)
                    elif status.get("agent_state") == "fixing":
                        end_go_ahead(directory, name, status)
                        I.write_json(directory / "status.json", status)
                    waiting = pending_messages(status)
                    # A review run by hand goes on in any state.
                    if not waiting and not running:
                        break
                if waiting:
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


# ------------------------------------------------------------ the farm


def refused(root: Path, name: str, reason: str) -> bool:
    """A refused adoption (T32): the investigation goes back to escalation, and in the
    same write the refusal, whole, becomes a kept message. False when there is
    no investigation to take it, so the origin session is told instead."""
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return False
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        if status.get("agent_state") == "ended" or not (status.get("herdr") or {}).get("ledger"):
            return False
        status["agent_state"] = "escalation"
        command = state_command(name)
        add_message(directory, status, "refused", (
            f"[review] The adoption was refused:\n{reason}\n\n{OLDER_BRIEF} When the cause lies in the Spec, "
            f"change it and run `{command} checking`. Otherwise tell the owner, and run `{command} checking` once "
            "the cause is gone."))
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
            # The first item of an empty section stands apart from its heading.
            gap = "\n" if text[headers[index][2]:end].strip() else "\n\n"
            return text[:end].rstrip("\n") + gap + item + ("\n" + text[end:] if end < len(text) else "")
    return text.rstrip("\n") + "\n\n## Follow-ups\n\n" + item


def remove_item(text: str, identity: str) -> str:
    """The Spec without the item; `## Follow-ups` stays when it is left empty."""
    span = follow_up_items(text, identity)
    if not span:
        return text
    return (text[:span[0]] + text[span[1]:]).rstrip("\n") + "\n"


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

