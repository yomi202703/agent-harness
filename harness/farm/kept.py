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
CORRECTION = "correction"
TESTS = "lane-tests"
LOOK = "lane-look"
QUESTION = "question"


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
    "Every `Test:` item of the Spec's `## Verification` is checked by at least one lane test, where the item says, "
    "and each lane test has such an item as its ground, quoted; a Spec with no `Test:` item gets an empty list with "
    "that as its reason. A lane test runs in an agent session's environment: the mark `AGENT_HARNESS_GIT_GUARD=1` "
    "is set and the git guard of the lane's worktree is the first `git` on PATH. A repository a lane test makes for "
    "a harness script to work in holds `.agent-harness.json` at the top of its main worktree, and the git that sets "
    "that repository up is run with the mark removed.")
INTO_LINE = (
    "bring the lane tests into line: when the lane has a `tests.json` (an empty list included), or the item is the "
    "request for lane tests, every `Test:` item the amendment adds or changes is checked by a lane test before "
    "the item is answered, a lane test is corrected when the amendment changes its `Test:` item, and removed when "
    "the amendment removes that item; while the lane tests are not yet made, make them to the amended Spec")


def tests_form(main: Path, data: dict, earlier: bool) -> str:
    tests = investigation(main, data["investigation"]) / "lane-tests"
    ground = ("each resting on a quoted ground (what the Spec leaves to the owner's eye is no ground)" if earlier
              else "each resting on a `Test:` item as its ground")
    return (f"Tests are property-based or end-to-end tests of what "
            f"the owner's words and the Spec ask for, {ground}, in {tests}/, listed in "
            "its tests.json as {\"tests\": [{\"id\", \"ground\", \"expected\", \"command\", "
            "\"limit_seconds\"}], \"reason\"}; commands run in the lane worktree, which holds a copy of that "
            "directory at _dev/explore/lane-tests/, and pass with exit status 0; a limit is the CPU seconds, "
            "user and system, that the test's processes may use, summed over all of them and every core, so a "
            "test that runs work in parallel needs a limit of the CPU time it uses in all; a test is also "
            "stopped at 12 times its limit in wall-clock time; a limit is at most 600 seconds "
            "and all together at most 1800; an empty list needs a reason. A test gives the same result each run "
            "on one commit, leaves the worktree clean, and does nothing that cannot be undone.")


def tests_now(main: Path, data: dict, earlier: bool) -> str:
    do = f"{ROOT / 'scripts/inv'} {data['investigation']}"
    return (f"Make the lane tests now, from the Spec's `## Verification`, without waiting for the request for them. "
            f"{tests_form(main, data, earlier)} " + ("" if earlier else TESTS_ASK + " ")
            + f"When tests.json holds them all, run `{do} lane-tests --made`; it checks tests.json and marks the "
            "tests as made, and it runs none of them. Until then you write them while the lane runs; after it you "
            "change them only while the lane is stopped at an item. The round runs them once it is ready. When they "
            "fail on that first run, the lane stops for you with the request for lane tests and the results: sort "
            "each failure, correcting a test that assumed the work wrongly and leaving a real bug to the fixing "
            "reviewer. If the lane stops at an item before you have run `--made`, answer it as it says.")


def what_to_do(main: Path, data: dict, evidence: dict) -> str:
    name = data["investigation"]
    do = f"{ROOT / 'scripts/inv'} {name}"
    common = ("\nDecide whether the owner's words and the Spec settle the matter; otherwise ask the owner in your "
              f"tab before you answer, and set `{do} discussing` in every turn "
              "that ends with a question about this item open to the owner. The lane stays stopped until the item "
              "is answered.")
    earlier = lane_is_earlier(main, data)
    amend = (f"When the Spec proves wrong, put the change to the owner and, after the owner agrees, run "
             f"`{do} amend --spec FILE --words TEXT`, FILE being the whole changed Spec "
             "and TEXT the owner's words; "
             + ("bring the lane tests whose ground changed into line before you answer." if earlier
                else INTO_LINE + "."))
    kind = evidence.get("kind")
    if kind == LANE_REVIEW:
        text = ("This is the lane review: read the round records in " + ", ".join(evidence.get("round_dirs", []))
                + ", look for a loop and record your judgment as the answer. " + amend)
    elif kind == CORRECTION:
        text = (f"The lane stopped for the correction of the Spec you asked for. Run `{do} amend --spec FILE "
                "--words TEXT` again, "
                + ("bring the lane tests into line, then answer." if earlier else INTO_LINE + ", then answer."))
    elif kind == TESTS:
        text = (f"Make the lane tests, or sort their failures. {tests_form(main, data, earlier)} Run them with "
                f"`{do} lane-tests`, whose results reach you as a message, and sort each "
                "failure before you answer: a test whose ground does not ask for what it checks, or that is "
                "miswritten, you correct or remove; behaviour that contradicts the ground is a real bug, so the test "
                "stays and its failure goes to the fixing reviewer; where the ground does not settle it, ask the "
                "owner. Change tests only while the lane is stopped at an item. " + ("" if earlier else TESTS_ASK + " ") + amend)
    elif kind == LOOK:
        text = ("Show the owner the work: run it from the lane worktree, show it in your tab or where the owner can "
                "open it, beside the references, and end what you started before you answer. When the owner accepts "
                f"it, run `{do} accept --words TEXT`, TEXT being the owner's words, then "
                "answer. When the owner does not, work out what is to change and pass it on before you answer: "
                + ("add the lane test that shows it where the Spec already asks for it and a test can decide it, "
                   "else amend the Spec, adding in the owner's words what the work still lacks; what a test can "
                   "decide of an amendment also becomes a lane test. " if earlier else
                   "what the owner finds missing and a test can decide becomes a lane test where a `Test:` item "
                   "already asks for it; otherwise an amendment adds the `Test:` item first, in the owner's words. ")
                + amend)
    else:
        text = "A worker of the lane asks the question above; your answer reaches it. " + amend
    return text + common


def message(main: Path, data: dict, item: dict) -> str:
    evidence = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
    return f"[lane] {item.get('decision', '')}\n\n{what_to_do(main, data, evidence)}"


def kind_of(evidence) -> str | None:
    if not isinstance(evidence, dict):
        return None
    kind = evidence.get("kind")
    if kind in (LANE_REVIEW, CORRECTION, TESTS, LOOK):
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
