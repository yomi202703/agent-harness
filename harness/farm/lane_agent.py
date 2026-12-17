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
import investigate as I
import investigation_states as S
import kept
import lane_tests as T
import records
import todo_v3 as V

AGENT_STEPS = ("kept-item", "investigate-watch", "investigate-opened")
ROUND_STEPS = ("round", "deliver", "selected-main")
SEND_RETRY_SECONDS = 15
SEND_RETRY_LIMIT_SECONDS = 600


def lane_of(root: Path, name: str) -> dict:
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




def section_of(text: str, heading: str) -> str:
    return V.sections(text).get(heading, "")


def has_heading(text: str, heading: str) -> bool:
    return any(name == heading for name, _, _ in V.header_positions(text))


def notes_section(text: str) -> str:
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
    given = V.relativize_own_home(V.without_notes(given) + "\n", worktree)
    text = I.render_spec(given, worktree, path, older=V.started_in_a_worktree(root, name))
    before = V.without_notes(current)
    if section_of(text, "Follow-ups") != section_of(before, "Follow-ups"):
        raise I.Refused("amend does not change ## Follow-ups: its items are idea rows by now")
    narrow = has_heading(before, "Narrow path")
    if (has_heading(text, "Narrow path") != narrow
            or section_of(text, "Narrow path") != section_of(before, "Narrow path")):
        raise I.Refused("amend does not change, add or remove ## Narrow path: its items landed at the adoption")
    if (has_heading(text, "Fullauto") != has_heading(before, "Fullauto")
            or section_of(text, "Fullauto") != section_of(before, "Fullauto")):
        raise I.Refused("amend does not change, add or remove ## Fullauto: the lane contract's forbidden_paths and "
                        "the hashes it records were fixed at the adoption")
    if not V.has_verification(before) and V.has_verification(text):
        raise I.Refused(f"{path} gives this Spec a `## Verification`, so keep its headings")
    if not V.spec_form_breaks(before + "\n", name):
        breaks = I.draft_lines(V.spec_form_breaks(text, name), given, text)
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
    with V.queue_lock(root):
        where, detail = lane_now(root, lane)
        running = kept.load(root, lane).get("testing")
        if running and alive(running.get("pid")):
            raise I.Refused("a run of the lane tests goes on, so run amend again after it")
        merging = bool(T.merge_head(worktree))
        if where == "round" or merging:
            with kept.locked(root, lane) as current:
                if current["stop"] in ("none", "stopped"):
                    current["stop"] = "wanted"
            why = ("a merge of main is in progress in the lane worktree and the lane stops after the round that "
                   "finishes it" if merging else "a round of the lane runs and the lane stops when it ends")
            return {"amended": False, "note": why + ", so run amend again then"}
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
        V.atomic_write(target, with_notes(text, notes_section(file_text)))
        commit = lane_git(worktree, "rev-parse", "HEAD").strip()
        difference = lane_git(worktree, "diff", f"{commit}~1", commit, "--", path)
        with kept.locked(root, lane) as current:
            current["amendments"].append(dict(commit=commit, words=words, at=kept.now(), sha256=digest,
                                              difference=difference[:8000]))
            if current["stop"] == "wanted":
                current["stop"] = "none"
    return {"amended": True, "commit": commit, "decision": relative}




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




def park(args, root: Path) -> dict:
    name = I.component(args.name)
    until = " ".join(args.until.split())
    if not until:
        raise I.Refused("park needs --until TEXT, the act of the owner the lane waits on")
    data = lane_of(root, name)
    lane = data["lane"]
    with V.queue_lock(root):
        queued = next((i for i in pending_items(root, lane) if i["id"] == args.item), None)
        if queued is None:
            raise I.Refused(f"item {args.item} is not a pending item of lane {lane}")
        if not evidence_of(queued).get("starts_round"):
            raise I.Refused(f"item {args.item} does not start a round when answered, so it is answered, not parked")
        with kept.locked(root, lane) as current:
            record = current["items"].get(args.item)
            if record is None or record.get("state") in ("ended", "main"):
                raise I.Refused(f"item {args.item} is not held by the kept agent of lane {lane}")
            record["parked"] = dict(until=until, at=kept.now())
            record.update(redeliver=False, stands=False, silent=False)
    return {"parked": args.item, "until": until}


def alive(pid) -> bool:
    return I.alive(pid)


def tests_made(root: Path, lane: str) -> dict:
    with kept.locked(root, lane) as current:
        if current["tests"] != "none":
            return {"state": current["tests"], "note": "the state of the lane tests is not `none`, so it stays"}
        current["tests"], current["early"] = "made", True
    return {"state": "made", "early": True, "note": "the round runs the lane tests once it is ready"}


def lane_tests(args, root: Path) -> dict:
    name = I.component(args.name)
    data = lane_of(root, name)
    lane = data["lane"]
    _, _, problems = T.load(root, name)
    if problems:
        raise I.Refused("tests.json breaks the form: " + ", ".join(problems))
    if args.made:
        return tests_made(root, lane)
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
    return {"state": "testing", "item": item["id"], "note": "the results reach the lane's kept investigate "
                                                            "agent when the run ends"}


def run_tests(args, root: Path) -> dict:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    lane = args.lane
    data = kept.load(root, lane)
    for _ in range(100):
        if (data.get("testing") or {}).get("pid") == os.getpid():
            break
        time.sleep(.1)
        data = kept.load(root, lane)
    try:
        with kept.locked(root, lane) as current:
            current["restore"] = True
        results = T.run(root, data["investigation"], worktree_of_lane(root, lane), role="kept", lane=lane)
        text = T.summary(results)
        with kept.locked(root, lane) as current:
            current["restore"] = False
    except Exception as error:
        text = f"Lane test run failed: {type(error).__name__}: {error}"
    with kept.locked(root, lane) as current:
        current["testing"] = None
        current["items"].setdefault(args.id, {"state": "delivered"}).setdefault("results", []).append(text)
    return {"item": args.id, "result": text}




def opened(args, root: Path) -> dict:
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
            text = (f"[lane] Your investigation is adopted and its lane {lane} is open in {worktree}, so you are the "
                    "lane's kept agent whose tab stays until the lane closes, change nothing in that worktree but the "
                    f"Spec through `{ROOT / 'scripts/inv'} {name} amend --spec FILE --words TEXT` and what running "
                    "the work to show it writes there, expect the lane's items as messages that begin with "
                    "`[lane] `, and " + kept.tests_now(root, data, kept.is_earlier(worktree, name)))
            if difference:
                text += (f"\nDraft {directory / (name + '.md')} changed after the adoption copied it, to be brought "
                         "into the Spec with `amend` when the lane stops, differing as follows:\n"
                         + difference[:8000])
            S.add_message(directory, status, "opened", text, lane=lane, row=data["row"])
            recorded = True
        I.write_json(directory / "status.json", status)
    if recorded:
        S.hand_over(S.watch_request(root, name))
    return {"opened": lane, "message": recorded}




def item(args, root: Path) -> dict:
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))
    carrier = Carrier(root, args.lane, args.id)
    while not stopping and carrier.step():
        time.sleep(carrier.turns.poll_seconds())
    data = kept.load(root, args.lane) or {}
    return {"item": args.id, "state": (data.get("items", {}).get(args.id) or {}).get("state")}


def results_of(record: dict) -> list[str]:
    return ([record["result"]] if record.get("result") else []) + record.get("results", [])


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

    def set(self, sent_result: str | None = None, **changes) -> None:
        with kept.locked(self.root, self.lane) as data:
            if not data or data["items"].get(self.id, {}).get("state") == "ended":
                return
            record = data["items"].setdefault(self.id, {})
            record.update(changes)
            if sent_result is None:
                return
            if record.get("result") == sent_result:
                del record["result"]
            else:
                record["results"].remove(sent_result)

    def watch(self) -> dict:
        return {"seq": self.turn.base, "started": self.turn.started}

    def deliver(self, text: str, changes: dict, result: str | None = None) -> bool:
        with self.turns.sending(self.root, self.name) as lock:
            record = self.record()
            if time.time() < record.get("retry_at", 0):
                return False
            status = self.status()
            herdr = status.get("herdr") or {}
            agent = self.agent(herdr)
            if agent in (self.turns.GONE, self.turns.UNSHOWN):
                self.unreachable(self.unreached(herdr, agent))
                return False
            if agent not in self.turns.FREE:
                return False
            counted = record.get("escalations", 0)
            self.set(escalations=status.get("escalations", 0))
            sent = time.time()
            outcome, output = self.turns.send(self.root, self.name, herdr, text, lock)
            if outcome != "started":
                self.set(escalations=counted)
                if outcome != "held":
                    print(f"item {self.id}: {output}", file=sys.stderr)
                    self.not_sent(herdr, outcome, record.get("failures", 0) + 1)
                return False
            self.turn = self.turns.Turn(herdr, delivered=True)
            self.set(result, since=sent, background=None, watch=self.watch(), stopped=None, silent=False,
                     blocked=None, failures=0, retry_at=0, **changes)
        return True

    def not_sent(self, herdr: dict, outcome: str, failures: int) -> None:
        if outcome == "unsent":
            if self.agent(herdr) == self.turns.GONE:
                outcome = "gone"
            elif self.turns.moved(herdr):
                outcome = "moved"
        if outcome in ("gone", "moved"):
            return self.unreachable(outcome)
        wait = min(SEND_RETRY_SECONDS * 2 ** min(failures - 1, 10), SEND_RETRY_LIMIT_SECONDS)
        self.set(blocked=outcome, failures=failures, retry_at=time.time() + wait)

    def unreachable(self, why: str) -> None:
        if why not in ("gone", "moved"):
            self.set(blocked=why)
            return
        record = self.record()
        if record.get("state") in ("main", "ended"):
            return
        self.set(state="main", blocked=why)
        self.hand_to_main()

    def hand_to_main(self) -> None:
        sys.path.insert(0, str(ROOT))
        from harness.supervisor import supervisor
        try:
            supervisor.submit(dict(op="deliver_main", repository=str(self.root), id=self.id,
                                   event_id=f"deliver-main:{self.root}:{self.id}"), timeout=15)
        except (OSError, ValueError) as error:
            print(f"item {self.id}: the Supervisor was not told that it goes to the main session: {error}",
                  file=sys.stderr)

    def agent(self, herdr: dict) -> str:
        known = herdr.get("ledger") or herdr.get("host_agent")
        return self.turns.observe(herdr)[0] if known else self.turns.GONE

    def unreached(self, herdr: dict, agent: str) -> str:
        if agent == self.turns.GONE:
            return "gone"
        return "moved" if self.turns.moved(herdr) else "unshown"

    def step(self) -> bool:
        data = kept.load(self.root, self.lane)
        queued = self.queue_item()
        closed = not data or data.get("closed") or lane_record(self.root, self.lane).get("closed_at")
        if closed or queued is None or queued.get("status") != "pending":
            self.set(state="ended")
            return False
        record = self.record()
        state = record.get("state")
        if state in ("ended", "main"):
            return False
        if record.get("parked"):
            return True
        if state == "held":
            self.set(state="delivered", stopped="error")
            return True
        run = data.get("testing")
        if run and run.get("item") == self.id and not alive(run.get("pid")):
            with kept.locked(self.root, self.lane) as current:
                if (current.get("testing") or {}).get("pid") == run.get("pid"):
                    current["testing"] = None
                    current["items"].setdefault(self.id, {}).setdefault("results", []).append(
                        "The run of the lane tests ended without a result: its process is gone.")
            return True
        testing = bool(run and run.get("item") == self.id)
        if state == "new":
            self.deliver(kept.message(self.root, data, queued), dict(state="delivered", redelivered=False))
            return True
        if self.turn is None:
            self.turn = self.taken_over(record, state)
        if record.get("redeliver"):
            self.again(data, queued, record, testing)
            return True
        found = self.turn.poll()
        if record.get("watch") != self.watch():
            self.set(watch=self.watch())
        if found == "ended":
            if not self.left_running():
                self.turn_ended(data, queued, state, testing)
            return True
        if self.turn.status in (self.turns.GONE, self.turns.UNSHOWN):
            self.unreachable(self.unreached(self.status().get("herdr") or {}, self.turn.status))
            return self.record().get("state") != "main"
        if record.get("blocked") in ("gone", "moved", "unshown"):
            self.set(blocked=None)
        if self.turn.status not in self.turns.FREE:
            return True
        self.give_result(queued)
        return True

    def taken_over(self, record: dict, state: str):
        herdr = self.status().get("herdr") or {}
        waiting = record.get("background")
        watch = record.get("watch")
        if watch is None:
            watch = ({"seq": waiting.get("seq"), "started": waiting.get("underway")} if waiting
                     else {"seq": None, "started": state in ("delivered", "again")})
        seq, started = watch.get("seq"), bool(watch.get("started"))
        now = self.turns.observe(herdr)[1] if isinstance(seq, int) else None
        if isinstance(now, int) and now < seq:
            seq, started = (seq, True) if waiting else (None, started)
        turn = self.turns.Turn(herdr, delivered=True)
        turn.started, turn.base = started, seq
        return turn

    def left_running(self) -> bool:
        status = self.status()
        herdr = status.get("herdr") or {}
        running, reported = self.turns.background_work(herdr, self.record().get("since", 0))
        since = reported or time.time()
        if not running or self.turns.turn_failure(herdr, status.get("provider")):
            self.set(since=since, background=None)
            return False
        self.pass_over(status, since, seq=self.turn.seq)
        return True

    def pass_over(self, status: dict, since: float, *, seq: int | None = None, underway: bool = False) -> None:
        self.turn = self.turns.Turn(status.get("herdr") or {}, delivered=underway, base=seq)
        self.set(since=since, background={"seq": self.turn.base, "underway": underway}, watch=self.watch(),
                 escalations=status.get("escalations", 0))

    def turn_ended(self, data: dict, queued: dict, state: str, testing: bool) -> None:
        if (self.queue_item() or {}).get("status") != "pending":
            return
        status = self.status()
        herdr = status.get("herdr") or {}
        counted = status.get("escalations", 0)
        record = self.record()
        asked = counted > record.get("escalations", 0)
        self.turn = self.turns.Turn(herdr, delivered=False)
        failure = self.turns.turn_failure(herdr, status.get("provider"))
        stopped = None if not failure else "interrupted" if failure == "interrupted" else "error"
        judged = dict(escalations=counted, watch=self.watch(), stopped=stopped, blocked=None, silent=False,
                      failures=0, retry_at=0)
        if asked:
            judged.update(state="asked")
        elif testing:
            if state in ("delivered", "asked", "again"):
                judged.update(state="testing")
        elif stopped is None and state in ("delivered", "asked", "again"):
            if record.get("redelivered") or state == "again":
                judged.update(silent=True)
            else:
                judged.update(redeliver=True, busy=self.turns.observe(herdr)[1],
                              stands=record.get("stopped") == "error")
        self.set(**judged)
        if not judged.get("redeliver"):
            return
        if results_of(record):
            self.give_result(queued)
        elif not self.send_again(data, queued):
            self.set(busy=self.turns.observe(herdr)[1])

    def send_again(self, data: dict, queued: dict) -> bool:
        return self.deliver(kept.message(self.root, data, queued),
                            dict(state="again", redeliver=False, stands=False, redelivered=True))

    def again(self, data: dict, queued: dict, record: dict, testing: bool) -> None:
        if time.time() < record.get("retry_at", 0):
            return
        status = self.status()
        herdr = status.get("herdr") or {}
        agent = self.agent(herdr)
        free = agent in self.turns.FREE
        running, reported = self.turns.background_work(herdr, record.get("since", 0), wait=free)
        if running and not free and self.turns.observe(herdr)[1] == record.get("busy"):
            return
        failure = free and self.turns.turn_failure(herdr, status.get("provider"))
        settled = dict(redeliver=False, stands=False)
        if running and not failure:
            self.pass_over(status, reported or time.time(), underway=not free)
            self.set(**settled)
        elif free and status.get("escalations", 0) > record.get("escalations", 0):
            self.turn = self.turns.Turn(herdr, delivered=False)
            self.set(state="asked", escalations=status.get("escalations", 0), watch=self.watch(), **settled)
        elif testing:
            self.set(state="testing", **settled)
        elif not free:
            if agent in (self.turns.GONE, self.turns.UNSHOWN):
                self.unreachable(self.unreached(herdr, agent))
        elif failure:
            self.turn = self.turns.Turn(herdr, delivered=False)
            self.set(stopped="interrupted" if failure == "interrupted" else "error", watch=self.watch(), **settled)
        elif results_of(record):
            self.give_result(queued)
        else:
            self.send_again(data, queued)

    def give_result(self, queued: dict) -> None:
        record = self.record()
        results = results_of(record)
        if not results or record.get("stopped") == "error":
            return
        state = record.get("state")
        stands = bool(record.get("redeliver") and record.get("stands"))
        if stands:
            state = "again"
        elif state in ("testing", "again"):
            state = "delivered"
        self.deliver(f"[lane] Sort each failure of the lane test results below before you answer the item.\n"
                     f"{results[0]}\nItem: {queued.get('decision', '')}",
                     dict(state=state, redeliver=False, stands=False, redelivered=stands), result=results[0])
