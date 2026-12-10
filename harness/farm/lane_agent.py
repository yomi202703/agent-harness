"""What the kept agent of a lane does with it, and what the Supervisor does for
the agent (docs/specs/keep-investigate.md).

`scripts/investigate.py` runs these: `amend`, `accept` and `lane-tests` are the
agent's, or a main session's in its place; `run-tests` is the background run
`lane-tests` starts; `opened` records the message that tells the agent its lane
opened (row T48), which the watcher sends (docs/specs/notice-route.md), and
`item` carries one item for the kept agent (rows T57 to T72), both run by the
Supervisor.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _path in (HERE, ROOT / "scripts", ROOT / "harness/workers/scripts"):
    if str(_path) not in sys.path:
        sys.path.append(str(_path))
import investigate as I  # noqa: E402
import investigation_states as S  # noqa: E402
import kept  # noqa: E402
import lane_tests as T  # noqa: E402
import records  # noqa: E402
import todo_v3 as V  # noqa: E402

# The farm's steps that carry an item or an agent, not the lane.
AGENT_STEPS = ("kept-item", "investigate-watch", "investigate-opened")
ROUND_STEPS = ("round", "deliver", "selected-main")


def lane_of(root: Path, name: str) -> dict:
    """The kept record of this investigation's open lane."""
    found = [data for data in kept.lanes_of(root) if data["investigation"] == name and not data.get("closed")]
    opened = {r["lane"] for r in records.lanes(root) if not r.get("closed_at")}
    data = next((d for d in found if d["lane"] in opened), None)
    if data is None:
        raise I.Refused(f"investigation {name} has no open lane it is kept for")
    return data


def lane_record(root: Path, lane: str) -> dict:
    return next(r for r in records.lanes(root) if r["lane"] == lane)


def worktree_of_lane(root: Path, lane: str) -> Path:
    return Path(lane_record(root, lane)["worktree"]).expanduser()


def pending_items(root: Path, lane: str) -> list[dict]:
    return [item for item in V.input_records(root)
            if item.get("type") == "ESCALATION" and item.get("lane") == lane and item.get("status") == "pending"]


def evidence_of(item: dict) -> dict:
    return item["evidence"] if isinstance(item.get("evidence"), dict) else {}


def lane_now(root: Path, lane: str) -> tuple[str, object]:
    """Where the lane stands: ("round", None) while a round of it runs,
    ("answered", None) from an answer to the start of its round, ("stopped",
    items) while it waits at items whose answer starts or resumes a round,
    ("pr", None) with its PR open, else ("waiting", what it waits for)."""
    requests, steps = S.supervisor_rows()
    here = str(root.resolve())
    steps = [e for _, e in steps if e.get("lane") == lane and str(Path(e["repository"]).resolve()) == here
             and e.get("name") not in AGENT_STEPS]
    pending = pending_items(root, lane)
    identities = {item["id"] for item in pending}
    if any(r.get("kind") == "answer" and r.get("id") in identities for _, r in requests):
        return "answered", None
    running = [e for e in steps if e["name"] in ROUND_STEPS and e["status"] != "escalated"]
    if running:
        # The step that reads main for an answered round counts as answered too.
        if any((e["status"] == "waiting" or e["name"] == "selected-main") and (e.get("ctx") or {}).get("answered")
               for e in running):
            return "answered", None
        return "round", None
    stopped = [item for item in pending if evidence_of(item).get("starts_round")]
    if stopped:
        return "stopped", stopped
    if any(e["name"] in ("read-pr", "follow-main") for e in steps):
        return "pr", None
    waits = "; ".join([f"item {i['id']}: {i.get('decision', '').splitlines()[0]}" for i in pending]
                      or [f"its step {e['name']}" for e in steps] or ["no step of the Supervisor"])
    return "waiting", waits


# ----------------------------------------------------------------- amend


def section_of(text: str, heading: str) -> str:
    return V.sections(text).get(heading, "")


def has_heading(text: str, heading: str) -> bool:
    return any(name == heading for name, _, _ in V.header_positions(text))


def notes_section(text: str) -> str:
    """`## Execution notes` as the text holds it, or the empty string."""
    headers = V.header_positions(text)
    for index, (name, start, _) in enumerate(headers):
        if name == "Execution notes":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[start:end]
    return ""


def with_notes(text: str, notes: str) -> str:
    base = V.without_notes(text).rstrip("\n") + "\n"
    return base + ("\n" + notes.rstrip("\n") + "\n" if notes else "")


def amended_text(root: Path, name: str, worktree: Path, path: str, given: str, current: str) -> str:
    """The amended Spec as it is committed, without Execution notes and with
    `## Constraints` put in place as an admission puts it; `Refused` when it
    changes what an amendment may not, or breaks the Spec form."""
    text = V.relativize_own_home(V.without_notes(given) + "\n", worktree)
    text = I.render_spec(text, worktree, path, older=V.started_in_a_worktree(root, name))
    before = V.without_notes(current)
    if section_of(text, "Follow-ups") != section_of(before, "Follow-ups"):
        raise I.Refused("amend does not change ## Follow-ups: its items are idea rows by now")
    # The narrow-path items landed at the adoption (docs/specs/narrow-path.md item 1).
    narrow = has_heading(before, "Narrow path")
    if (has_heading(text, "Narrow path") != narrow
            or section_of(text, "Narrow path") != section_of(before, "Narrow path")):
        raise I.Refused("amend does not change, add or remove ## Narrow path: its items landed at the adoption")
    # An earlier Spec, one without `## Verification`, keeps its headings.
    if not V.has_verification(before) and V.has_verification(text):
        raise I.Refused(f"{path} gives this Spec a `## Verification`, so keep its headings")
    # A Spec adopted in the form of the headings keeps it; one adopted before
    # that form only keeps a `## Scope`.
    if not V.spec_form_breaks(before + "\n", name):
        breaks = V.spec_form_breaks(text, name)
    else:
        breaks = [] if section_of(text, "Scope") else ["## Scope is missing or empty"]
    breaks += S.missing_references(I.run_path(root, name), text)
    if breaks:
        raise I.Refused(f"{path} breaks the Spec form: " + " and ".join(breaks))
    return text


def lane_git(worktree: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, text=True, env=T.environment(),
                          stdin=subprocess.DEVNULL)
    if done.returncode:
        raise I.Refused(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.strip()[-500:]}")
    return done.stdout


def decision_body(path: str, name: str, lane: str, digest: str, words: str) -> str:
    clean = " ".join(words.split())
    return (f"- question: How is the adopted {path} changed while lane {lane} works it?\n"
            f"- choice: Amend {path} on the owner's words 「{clean}」; the amended text has SHA-256 {digest}.\n"
            "- rejected:\n  - UNKNOWN: no rejected alternative was supplied.\n"
            "- unknown-then: UNKNOWN: no further uncertainty was supplied with the owner's agreement.\n"
            "- retrigger: The owner changes the adopted purpose or requirements again.\n"
            "- confirmation: `python3 scripts/todo_v3.py validate`\n"
            f"- provenance: date={datetime.now():%Y-%m-%d}; actor=owner; model=UNKNOWN; "
            f"basis={clean}; note=amendment of investigation {name} during lane {lane}; kind=spec\n")


def amend(args, root: Path) -> dict:
    import new_decision
    name = I.component(args.name)
    words = " ".join(args.words.split())
    if not words:
        raise I.Refused("amend needs --words TEXT, the owner's words")
    given = args.spec.read_text(encoding="utf-8")
    data = lane_of(root, name)
    lane = data["lane"]
    worktree = worktree_of_lane(root, lane)
    path = f"docs/specs/{name}.md"
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    # The lock under which an answer is recorded, from the check to the commit.
    with V.queue_lock(root):
        where, detail = lane_now(root, lane)
        running = kept.load(root, lane).get("testing")
        # A run whose process is gone without a result has ended.
        if running and alive(running.get("pid")):
            raise I.Refused("a run of the lane tests goes on, so run amend again after it")
        # A merge of main in progress in the lane worktree is not committed over.
        merging = bool(T.merge_head(worktree))
        if where == "round" or merging:
            with kept.locked(root, lane) as current:
                if current["stop"] in ("none", "stopped"):
                    current["stop"] = "wanted"
            why = ("a merge of main is in progress in the lane worktree; the lane stops after the round that "
                   "finishes it" if merging else "a round of the lane runs; the lane stops when it ends")
            return {"amended": False, "note": why + ", and amend is to be run again then"}
        if where == "answered":
            raise I.Refused("an answer has been given and its round has not started, so run amend again after that")
        if where == "pr":
            raise I.Refused("the lane's PR is open and no round runs, so give this change a Spec of its own "
                            "under a new name")
        if where == "waiting":
            raise I.Refused(f"the lane waits for {detail}, so run amend again after that")
        target = worktree / path
        head = lane_git(worktree, "show", f"HEAD:{path}")
        file_text = target.read_text(encoding="utf-8")
        text = amended_text(root, name, worktree, path, given, head)
        committed = with_notes(text, notes_section(head))
        if committed.rstrip() == head.rstrip():
            raise I.Refused("FILE does not change the Spec")
        V.scan_admission(worktree, committed, words)
        directory = worktree / "docs/decisions/units"
        directory.mkdir(parents=True, exist_ok=True)
        prefix = new_decision.infer_prefix(directory, "d")
        if prefix is None:
            raise I.Refused("empty decision ledger: record its first unit with new_decision.py --prefix")
        digest = hashlib.sha256(text.encode()).hexdigest()
        unit = new_decision.allocate(directory, prefix, decision_body(path, name, lane, digest, words), "unit",
                                     datetime.now())
        relative = unit.relative_to(worktree).as_posix()
        try:
            V.atomic_write(target, committed)
            lane_git(worktree, "add", "--", relative)
            lane_git(worktree, "commit", "--quiet", "--only", "-m",
                     f"Amend {path} on the owner's words ({lane})", "--", path, relative)
        except BaseException:
            V.atomic_write(target, file_text)
            subprocess.run(["git", "-C", str(worktree), "rm", "--cached", "--quiet", "--ignore-unmatch", "--",
                            relative], capture_output=True, env=T.environment())
            unit.unlink(missing_ok=True)
            raise
        # The worktree's file keeps its own notes, uncommitted ones included.
        V.atomic_write(target, with_notes(text, notes_section(file_text)))
        commit = lane_git(worktree, "rev-parse", "HEAD").strip()
        difference = lane_git(worktree, "diff", f"{commit}~1", commit, "--", path)
        with kept.locked(root, lane) as current:
            current["amendments"].append(dict(commit=commit, words=words, at=kept.now(), sha256=digest,
                                              difference=difference[:8000]))
            if current["stop"] == "wanted":
                current["stop"] = "none"
    return {"amended": True, "commit": commit, "decision": relative}


# ---------------------------------------------------------------- accept


def accept(args, root: Path) -> dict:
    name = I.component(args.name)
    words = " ".join(args.words.split())
    if not words:
        raise I.Refused("accept needs --words TEXT, the owner's words")
    data = lane_of(root, name)
    lane = data["lane"]
    worktree = worktree_of_lane(root, lane)
    with V.queue_lock(root):
        where, detail = lane_now(root, lane)
        if where != "stopped" or not any(evidence_of(i).get("kind") == kept.LOOK for i in detail):
            raise I.Refused("accept runs only while the lane is stopped at the item that asks for the owner's look")
        commit = lane_git(worktree, "rev-parse", "HEAD").strip()
        spec = lane_git(worktree, "show", f"HEAD:docs/specs/{name}.md")
        with kept.locked(root, lane) as current:
            current["accepted"].append(dict(commit=commit, words=words, at=kept.now(),
                                            judged=S.judged_list(spec)))
    return {"accepted": commit}


# ------------------------------------------------------------ lane tests


def alive(pid) -> bool:
    return I.alive(pid)


def lane_tests(args, root: Path) -> dict:
    name = I.component(args.name)
    data = lane_of(root, name)
    lane = data["lane"]
    _, _, problems = T.load(root, name)
    if problems:
        raise I.Refused("tests.json breaks the form: " + ", ".join(problems))
    with V.queue_lock(root):
        running = kept.load(root, lane).get("testing")
        if running and alive(running.get("pid")):
            raise I.Refused("a run of the lane tests goes on already")
        where, detail = lane_now(root, lane)
        item = next((i for i in detail if evidence_of(i).get("kind") in (kept.TESTS, kept.LOOK)),
                    None) if where == "stopped" else None
        if item is None:
            raise I.Refused("the lane tests run only while the lane is stopped at an item that asks for them "
                            "or for the owner's look")
        log = I.run_path(root, name) / "lane-tests.log"
        with kept.locked(root, lane) as current:
            with open(log, "ab") as stream:
                process = subprocess.Popen(
                    [sys.executable, str(ROOT / "scripts/investigate.py"), "run-tests", "--lane", lane,
                     "--id", item["id"]], cwd=root, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                    start_new_session=True)
            current["testing"] = dict(item=item["id"], pid=process.pid, started_at=kept.now())
    return {"state": "testing", "item": item["id"], "note": "the results reach whoever holds the item when "
                                                            "the run ends"}


def run_tests(args, root: Path) -> dict:
    """The run itself, in a process group of its own. Ended by `kept.stop_test_run`,
    it unwinds, so the test it runs, in a group of its own too, ends with it."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    lane = args.lane
    data = kept.load(root, lane)
    # The record names this process before a test starts.
    for _ in range(100):
        if (data.get("testing") or {}).get("pid") == os.getpid():
            break
        time.sleep(.1)
        data = kept.load(root, lane)
    try:
        with kept.locked(root, lane) as current:
            current["restore"] = True
        results = T.run(root, data["investigation"], worktree_of_lane(root, lane))
        text = f"The lane tests ran.\n{T.summary(results)}"
        with kept.locked(root, lane) as current:
            current["restore"] = False
    except Exception as error:
        text = f"The run of the lane tests failed: {type(error).__name__}: {error}"
    with kept.locked(root, lane) as current:
        current["testing"] = None
        current["items"].setdefault(args.id, {"state": "delivered"})["result"] = text
    return {"item": args.id, "result": text}


# ---------------------------------------------------------------- opened


def opened(args, root: Path) -> dict:
    """Row T48: the lane's Spec takes the draft's place, and the message that
    tells the agent it is the lane's kept agent is recorded and handed to the
    Supervisor to send. A run again hands over the message already recorded."""
    import difflib
    name = I.component(args.name)
    lane = args.lane
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return {"opened": lane, "message": False}
    worktree = worktree_of_lane(root, lane)
    data = kept.load(root, lane)
    difference = ""
    with I.investigation_lock.locked(directory):
        status = I.read_json(directory / "status.json")
        status.update(agent_state="adopted", lane=lane)
        draft = directory / f"{name}.md"
        if status.get("draft") and draft.is_file():
            content = draft.read_bytes()
            if status.get("copied_sha256") == hashlib.sha256(content).hexdigest():
                draft.unlink()
            else:
                lane_spec = (worktree / f"docs/specs/{name}.md").read_text(encoding="utf-8")
                difference = "".join(difflib.unified_diff(
                    V.without_notes(lane_spec).splitlines(keepends=True),
                    content.decode("utf-8", "replace").splitlines(keepends=True), "the lane's Spec", str(draft)))
        recorded = any(m["kind"] == "opened" and m["lane"] == lane for m in status.get("messages", []))
        if data is not None and not recorded:
            text = (f"[lane] Your investigation is adopted and its lane {lane} is open in {worktree}. You are the "
                    "lane's kept agent: your tab stays until the lane closes. Change nothing in that worktree but "
                    f"the Spec, through `{ROOT / 'scripts/inv'} {name} amend --spec FILE --words TEXT`, and what running the work to show it writes there. The lane's items for you "
                    "arrive as messages that begin with `[lane] ` and say what to do. The owner can go on talking to "
                    "you here. This message needs no answer.")
            if difference:
                text += (f"\n\nThe draft {directory / (name + '.md')} changed after the adoption copied it, so it "
                         "is kept. Bring the difference into the Spec with `amend` when the lane stops:\n"
                         + difference[:8000])
            S.add_message(directory, status, "opened", text, lane=lane, row=data["row"])
            recorded = True
        I.write_json(directory / "status.json", status)
    if recorded:
        S.hand_over(S.watch_request(root, name))
    return {"opened": lane, "message": recorded}


# ------------------------------------------------- an item for the agent


def item(args, root: Path) -> dict:
    """Carry one item for the kept agent until it is answered (rows T57-T72)."""
    carrier = Carrier(root, args.lane, args.id)
    while carrier.step():
        time.sleep(carrier.turns.poll_seconds())
    data = kept.load(root, args.lane) or {}
    return {"item": args.id, "state": (data.get("items", {}).get(args.id) or {}).get("state")}


class Carrier:
    def __init__(self, root: Path, lane: str, identity: str):
        import _turn
        self.turns = _turn
        self.root, self.lane, self.id = root, lane, identity
        self.turn = None
        data = kept.load(root, lane)
        self.name = data["investigation"]

    def status(self) -> dict:
        return kept.status_of(self.root, self.name)

    def queue_item(self) -> dict | None:
        return next((i for i in V.input_records(self.root) if i.get("id") == self.id), None)

    def record(self) -> dict:
        return (kept.load(self.root, self.lane) or {}).get("items", {}).get(self.id) or {"state": "ended"}

    def set(self, **changes) -> None:
        with kept.locked(self.root, self.lane) as data:
            if data and data["items"].get(self.id, {}).get("state") != "ended":
                data["items"].setdefault(self.id, {}).update(changes)

    def deliver(self, text: str, then: str | None, result: bool = False) -> bool:
        """Send into the tab of a free agent. A delivery that fails in a case of
        item 3 of docs/specs/notice-route.md is the main session's (rows T57 and
        T68). `then` is the state after one the agent started on. False when it
        waits: the agent is not free, or the sending was held back."""
        with self.turns.sending(self.root, self.name) as lock:
            status = self.status()
            herdr = status.get("herdr") or {}
            agent = self.agent(herdr)
            if agent in (self.turns.GONE, self.turns.UNSHOWN):
                self.to_main("gone" if agent == self.turns.GONE else "unsent", result)
                return True
            if agent not in self.turns.FREE:
                return False
            # The `escalation` commands counted before the turn this starts,
            # kept with the item so a carrier that takes over within the turn
            # sees one set in it (row T58).
            counted = self.record().get("escalations")
            self.set(escalations=status.get("escalations", 0))
            outcome, output = self.turns.send(self.root, self.name, herdr, text, lock)
            if outcome == "unsent" and self.agent(herdr) == self.turns.GONE:
                outcome = "gone"
        if outcome == "held":
            self.set(escalations=counted or 0)
            return False
        if outcome != "started":
            print(f"item {self.id}: {output}", file=sys.stderr)
            self.to_main(outcome, result)
            return True
        self.turn = self.turns.Turn(herdr, delivered=True)
        if then:
            self.set(state=then)
        return True

    def to_main(self, case: str, result: bool = False) -> None:
        """Rows T67 and T68: it goes to the main session, whose notice says why,
        by `case` (AGENT_CASES of harness/supervisor/supervisor.py), and that it
        answers in the agent's place. `result` says that what did not arrive was
        a result of the lane tests."""
        if case == "unsent" and self.turns.moved(self.status().get("herdr") or {}):
            case = "moved"  # docs/specs/session-carry.md item 5
        self.set(state="main", case=case, undelivered_result=result, redeliver=False)
        self.turn = None
        S.hand_over(dict(kind="kept-main", repository=str(self.root), id=self.id))

    def agent(self, herdr: dict) -> str:
        known = herdr.get("ledger") or herdr.get("host_agent")
        return self.turns.observe(herdr)[0] if known else self.turns.GONE

    def step(self) -> bool:
        data = kept.load(self.root, self.lane)
        queued = self.queue_item()
        closed = not data or data.get("closed") or lane_record(self.root, self.lane).get("closed_at")
        if closed or queued is None or queued.get("status") != "pending":
            self.set(state="ended")
            return False
        record = self.record()
        state = record.get("state")
        if state == "ended":
            return False
        run = data.get("testing")
        if run and run.get("item") == self.id and not alive(run.get("pid")):
            # A run whose process is gone without a result has ended.
            with kept.locked(self.root, self.lane) as current:
                if (current.get("testing") or {}).get("pid") == run.get("pid"):
                    current["testing"] = None
                    current["items"].setdefault(self.id, {}).setdefault(
                        "result", "The run of the lane tests ended without a result: its process is gone.")
            return True
        testing = bool(run and run.get("item") == self.id)
        if record.get("result"):
            return self.give_result(queued, state, record["result"])
        if state == "main":
            return True
        if state == "new":
            self.deliver(kept.message(self.root, data, queued), "delivered")
            return True
        if record.get("redeliver"):
            self.again(data, queued, record, testing)  # T61, which had to wait
            return True
        if self.turn is None:
            # Taken over: the last delivery has been taken in.
            herdr = self.status().get("herdr") or {}
            self.turn = self.turns.Turn(herdr, delivered=state in ("delivered", "again"))
        if state == "held" and time.time() >= (record.get("reset") or 0):
            if self.deliver(kept.message(self.root, data, queued), "again"):  # T66
                return True
        found = self.turn.poll()
        if found == self.turns.GONE:
            self.to_main("gone")
        elif found == "ended":
            self.turn_ended(data, queued, state, testing)
        return True

    def turn_ended(self, data: dict, queued: dict, state: str, testing: bool) -> None:
        if (self.queue_item() or {}).get("status") != "pending":
            return
        status = self.status()
        herdr = status.get("herdr") or {}
        counted = status.get("escalations", 0)
        asked = counted > self.record().get("escalations", 0)
        self.turn = self.turns.Turn(herdr, delivered=False)
        self.set(escalations=counted)
        if asked:
            self.set(state="asked")  # T58
        elif testing:
            if state in ("delivered", "asked", "again"):
                self.set(state="testing")  # T59; T62 and T63 leave the state
        elif state in ("delivered", "asked"):
            failure = self.turns.turn_failure(herdr, status.get("provider"))
            if failure and failure[0] == "limit":
                self.set(state="held", reset=failure[1])  # T60
            elif not self.deliver(kept.message(self.root, data, queued), "again"):  # T61
                self.set(redeliver=True)
            else:
                self.set(redeliver=False)
        elif state == "again":
            self.to_main("silent")  # T67

    def again(self, data: dict, queued: dict, record: dict, testing: bool) -> None:
        """Send the item once more, unless meanwhile the agent asked the owner
        or a run of the lane tests began."""
        status = self.status()
        if status.get("escalations", 0) > record.get("escalations", 0):
            self.set(state="asked", redeliver=False, escalations=status.get("escalations", 0))
        elif testing:
            self.set(state="testing", redeliver=False)
        elif self.deliver(kept.message(self.root, data, queued), "again"):
            self.set(redeliver=False)

    def give_result(self, queued: dict, state: str, result: str) -> bool:
        """Rows T64 and T65. The result is dropped only once it has reached the
        agent or the main session."""
        if state == "main":
            S.hand_over(dict(kind="notice", repository=str(self.root), session=queued.get("session"),
                             runtime=queued.get("runtime"),
                             text=f"For item {self.id}: {result}"))
        else:
            hint = queued.get("decision", "")
            if not self.deliver(f"[lane] {result}\n\nSort each failure before you answer the item.\n{hint}",
                                "delivered" if state == "testing" else None, result=True):
                return True
            if self.record().get("state") == "main":
                return True  # It follows the item there, in the next step.
        with kept.locked(self.root, self.lane) as current:
            current["items"].get(self.id, {}).pop("result", None)
        return True
