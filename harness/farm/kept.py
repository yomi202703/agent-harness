from __future__ import annotations

import contextlib
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
KEPT = Path("_dev/farm/controller/kept")
EXPLORE = Path("_dev/explore")

LANE_REVIEW = "lane-review"
REPEAT = "lane-repeat"
CORRECTION = "correction"
TESTS = "lane-tests"
LOOK = "lane-look"
QUESTION = "question"
BOARD = "board-up"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def path(main: Path, lane: str) -> Path:
    return Path(main) / KEPT / f"{lane}.json"


def load(main: Path, lane: str) -> dict | None:
    try:
        return json.loads(path(main, lane).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def write(main: Path, data: dict) -> None:
    target = path(main, data["lane"])
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, target)


@contextlib.contextmanager
def locked(main: Path, lane: str):
    target = path(main, lane)
    if not target.exists():
        yield None
        return
    with target.with_suffix(".lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        data = load(main, lane)
        before = json.dumps(data, sort_keys=True)
        yield data
        if data is not None and json.dumps(data, sort_keys=True) != before:
            write(main, data)


def create(main: Path, lane: str, name: str, row: str) -> dict:
    data = load(main, lane)
    if data is None:
        data = dict(lane=lane, investigation=name, row=row, created_at=now(), tests="none", stop="none",
                    hold=None, returned={}, accepted=[], amendments=[], restore=False, testing=None, items={},
                    early=False)
        write(main, data)
    return data


def amendments(main: Path, lane: str) -> list[dict]:
    data = load(main, lane)
    return list(data["amendments"]) if data else []


def lanes_of(main: Path) -> list[dict]:
    found = []
    for file in sorted((Path(main) / KEPT).glob("*.json")):
        try:
            found.append(json.loads(file.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return found


def investigation(main: Path, name: str) -> Path:
    return Path(main) / EXPLORE / name


def status_of(main: Path, name: str) -> dict:
    try:
        return json.loads((investigation(main, name) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def is_earlier(worktree: Path, name: str) -> bool:
    sys.path.insert(0, str(ROOT / "scripts"))
    import todo_v3
    try:
        text = (Path(worktree) / "docs/specs" / f"{name}.md").read_text(encoding="utf-8")
    except OSError:
        return True
    return not todo_v3.has_verification(text)


def lane_is_earlier(main: Path, data: dict) -> bool:
    sys.path.insert(0, str(ROOT / "scripts"))
    import records
    found = next((r for r in records.lanes(main) if r["lane"] == data["lane"]), None)
    return True if found is None else is_earlier(Path(found["worktree"]).expanduser(), data["investigation"])


TESTS_ASK = (
    "every `Test:` item of the Spec's `## Verification` is checked by at least one lane test, where the item says",
    "each lane test has such an item as its ground, quoted, and a Spec with no `Test:` item gets an empty list "
    "with that as its reason",
    "a lane test runs with the mark `AGENT_HARNESS_GIT_GUARD=1` set and the git guard of the lane's worktree as "
    "the first `git` on PATH",
    "a repository a lane test makes for a harness script holds `.agent-harness.json` at the top of its main "
    "worktree, and the git that sets it up runs with the mark removed")
INTO_LINE = (
    "bring the lane tests into line, which means that when the lane has a `tests.json` (an empty list included), or "
    "the item is the request for lane tests, every `Test:` item an amendment adds or changes is checked by a lane "
    "test before the item is answered, a lane test is corrected when its `Test:` item changes and removed when "
    "the item is removed, and while the lane tests are not yet made they are made to the amended Spec")


def tests_form(main: Path, data: dict, earlier: bool) -> list[str]:
    tests = investigation(main, data["investigation"]) / "lane-tests"
    ground = ("a quoted ground, which what the Spec leaves to the owner's eye is not" if earlier
              else "a `Test:` item as its ground")
    return [f"Lane tests: property-based or end-to-end tests of what the owner's words and the Spec ask for, each "
            f"resting on {ground}",
            f"Lane tests: kept in {tests}/ and listed in its tests.json as "
            "{\"tests\": [{\"id\", \"ground\", \"expected\", \"command\"}], \"reason\"}",
            "Lane tests: commands run in the lane worktree, which holds a copy of that directory at "
            "_dev/explore/lane-tests/, and pass with exit status 0",
            "Lane tests: a test has no time limit, an empty list needs a reason, and the Supervisor tells of a test that "
            "runs long, which it may stop on its word",
            "Lane tests: a test gives the same result each run on one commit, leaves the worktree clean, and does "
            "nothing that cannot be undone",
            f"Lane tests: made, run and sorted as {ROOT / 'docs/specs/keep-investigate.md'} items 3 to 5 say",
            *([] if earlier else [f"Lane tests: {each}" for each in TESTS_ASK])]


def tests_now(main: Path, data: dict, earlier: bool) -> str:
    do = f"{ROOT / 'scripts/inv'} {data['investigation']}"
    return ("make the lane tests now from the Spec's `## Verification` without waiting for the request for them, "
            f"and when tests.json holds them all run `{do} lane-tests --made`, which checks tests.json and "
            "marks the tests as made without running any.\n"
            + "\n".join(f"- {each}" for each in tests_form(main, data, earlier)))


def fullauto_tests(main: Path, name: str) -> list[str]:
    try:
        held = json.loads((investigation(main, name) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    fullauto = (held.get("inv") or {}).get("fullauto")
    if not isinstance(fullauto, dict):
        return []
    script = ROOT / "scripts/fullauto.py"
    return [f"Fullauto (docs/specs/score-loop.md): before the lane's PR opens, run `python3 {script} --root . finish` "
            "so that the lane's last commit carries the code of the best commit by the reward and the record files, "
            f"and list as a lane test the command `python3 {script} --root . check`: it fails when a file the reward "
            "or hold-out command reads has a hash other than the one `## Fullauto` records, and it runs the reward "
            "command again on the best commit and checks its value against the recorded one. It is held to no "
            "fixed time limit of its own; the hold-out command runs in no lane"]


def what_to_do(main: Path, data: dict, evidence: dict) -> list[str]:
    name = data["investigation"]
    do = f"{ROOT / 'scripts/inv'} {name}"
    earlier = lane_is_earlier(main, data)
    kind = evidence.get("kind")
    lines = []
    if kind == LANE_REVIEW:
        lines.append(f"Round records: {', '.join(evidence.get('round_dirs', []))}")
    elif kind == TESTS:
        lines.append(f"Lane tests: run with `{do} lane-tests`, results reach you as a message")
        lines += tests_form(main, data, earlier)
        lines += fullauto_tests(main, name)
    elif kind == LOOK:
        lines.append(f"Accepted by the owner: run `{do} accept --words TEXT`, TEXT being the owner's words")
        lines.append("Not accepted: add the lane test that shows what is to change where the Spec already asks for "
                     "it and a test can decide it, else amend the Spec with what the work still lacks in the owner's "
                     "words" if earlier else
                     "Not accepted: what the owner finds missing and a test can decide becomes a lane test where a "
                     "`Test:` item already asks for it, and otherwise an amendment adds the `Test:` item first, in "
                     "the owner's words")
    if evidence.get("starts_round"):
        lines.append(PARK_TEXT.format(do=do))
    if kind not in (CORRECTION, TESTS, LOOK, LANE_REVIEW, REPEAT):
        lines.append("Question: a worker of the lane asks it above, and your answer reaches it")
    lines.append(f"Matter not settled by the owner's words and the Spec: ask the owner in your tab and set `{do} "
                 "discussing` in every turn that ends with a question about this item")
    lines.append(f"Spec proven wrong: put the change to the owner, then run `{do} amend --spec FILE --words TEXT`, "
                 "FILE being the whole changed Spec and TEXT the owner's words")
    lines.append("Amendment: bring the lane tests whose ground changed into line before you answer" if earlier
                 else f"Amendment: {INTO_LINE}")
    return lines


PARK_TEXT = ("Answering this item starts the lane's next round. When the open items of the lane wait only on an act of "
             "the owner, do not answer: run `{do} park --item ID --until TEXT`, TEXT naming that act, so that no round "
             "starts, and answer the item when the owner reports the act")


def message(main: Path, data: dict, item: dict) -> str:
    evidence = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
    head, _, rest = str(item.get("decision", "")).partition("\n")
    given = set(rest.split("\n"))
    return "\n".join([f"[lane] {head}", *([rest] if rest else []),
                      *(f"- {each}" for each in what_to_do(main, data, evidence) if f"- {each}" not in given)])


def kind_of(evidence) -> str | None:
    if not isinstance(evidence, dict):
        return None
    kind = evidence.get("kind")
    if kind in (LANE_REVIEW, REPEAT, CORRECTION, TESTS, LOOK, BOARD):
        return kind
    if kind is None and evidence.get("resume") == 12 and evidence.get("stop_state") == "needs_decision":
        return QUESTION
    return None


def holds_answer(main: Path, item: dict) -> bool:
    data = load(main, item["lane"]) if item.get("lane") else None
    run = (data or {}).get("testing")
    if not run:
        return False
    evidence = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
    if run.get("item") != item["id"] and not evidence.get("starts_round"):
        return False
    try:
        os.kill(run["pid"], 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def stop_test_run(main: Path, lane: str) -> None:
    data = load(main, lane)
    run = data and data.get("testing")
    if not run:
        return
    pid = run.get("pid")
    if pid:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(pid, sig)
            except (ProcessLookupError, PermissionError):
                break
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    os.killpg(pid, 0)
                except (ProcessLookupError, PermissionError):
                    break
                time.sleep(.1)
    with locked(main, lane) as current:
        if current:
            current["testing"] = None


def close_hosted(name: str, herdr: dict) -> str | None:
    sys.path.append(str(ROOT))
    from harness.supervisor import supervisor
    try:
        listed = supervisor.rpc({"op": "agent_list"}, timeout=30)["agents"]
        if any(a["id"] == herdr["host_agent"] and a["status"] != "closed" for a in listed):
            supervisor.rpc({"op": "agent_close", "id": herdr["host_agent"]}, timeout=90)
    except (OSError, ValueError, KeyError) as error:
        return f"investigate agent {name} was not closed: {error}"
    return None


def close_tab(main: Path, name: str) -> str | None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import investigate
    herdr = status_of(main, name).get("herdr") or {}
    if herdr.get("host_agent"):
        return close_hosted(name, herdr)
    ledger = herdr.get("ledger")
    if not ledger or not Path(ledger).is_file():
        return None
    try:
        if herdr.get("attempt_id"):
            investigate.bind_session(ledger, herdr["attempt_id"])
        result = subprocess.run(
            [sys.executable, str(ROOT / "harness/workers/scripts/cleanup.py"), "--created-file", ledger,
             "--discard-unfinished"], cwd=main, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            env={**os.environ, "HERDR_ENV": "1"})
        envelope = json.loads(result.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, RuntimeError, subprocess.SubprocessError) as error:
        return f"the tab of investigate agent {name} was not closed: {error}"
    found = envelope.get("result")
    if result.returncode or not isinstance(found, dict):
        return (f"the tab of investigate agent {name} was left open: "
                f"{str(envelope.get('error') or result.stderr.strip())[-300:]}")
    open_tabs = [*found.get("refused_self", []), *found.get("predates_reboot", []), *found.get("leftover", [])]
    if open_tabs:
        return f"the tab of investigate agent {name} was left open: {', '.join(map(str, open_tabs))}"
    return None


def end_investigation(main: Path, name: str, **changes) -> None:
    sys.path.append(str(ROOT / "scripts"))
    import investigation_states as states
    directory = investigation(main, name)
    with states.I.investigation_lock.locked(directory, missing_ok=True) as held:
        status = status_of(main, name) if held is not None else {}
        if status:
            states.end_messages(status)
            status.update(changes)
            states.I.write_json(directory / "status.json", status)


def end(main: Path, lane: str, *, keep_tests: bool = False) -> str | None:
    data = load(main, lane)
    if data is None or data.get("closed"):
        return None
    stop_test_run(main, lane)
    name = data["investigation"]
    end_investigation(main, name)
    problem = close_tab(main, name)
    if not keep_tests:
        shutil.rmtree(investigation(main, name) / "lane-tests", ignore_errors=True)
    end_investigation(main, name, agent_state="ended")
    with locked(main, lane) as current:
        if current:
            current.update(tests="ended", stop="ended", hold=None)
            current["closed"] = problem is None
            for item in current["items"].values():
                item["state"] = "ended"
    return problem
