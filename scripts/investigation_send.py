"""`scripts/inv NAME send --to TARGET --text TEXT` (docs/specs/inv-toolkit.md item 8).

On the owner's `/inv send TARGET` in the agent's tab, the agent of NAME sends
one message, prefixed `[investigation NAME] `, to TARGET, which the Supervisor
delivers: to another investigation's agent as a kept message of that
investigation, which the Supervisor's watcher sends; to the main session as a
notice; and to the workers of an open lane by its own step
(`investigate.py lane-send`), with deliver.py, to each worker of a run listed
for the lane whose round still waits for it and that herdr shows `working`
right before the sending. No key is sent, and no text goes to a screen herdr
shows `idle`, which may be a dialog it does not know. A lane with no such
worker is refused and its allowance stays.
"""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys

import investigate as I
import investigation_states as states
import investigation_tools as T

ROUND_WORKERS = ("writer", "reviewer")


def prefixed(name: str, text: str) -> str:
    return f"[investigation {name}] {text}"


def herdr():
    if str(I.HERDR_OPS) not in sys.path:
        sys.path.append(str(I.HERDR_OPS))
    import _common
    import _run_state
    import scratch
    return _common, _run_state, scratch


def waited_workers(root: Path, lane: str) -> list[tuple[str, dict]]:
    """(ledger, entry) of each round worker of a run listed for the lane whose
    round still waits for it."""
    C, R, S = herdr()
    found = []
    for ledger_path in S.lane_ledgers(root, lane):
        try:
            ledger = C.load_ledger(ledger_path) or {}
        except (OSError, ValueError):
            continue
        for entry in ledger.get("created", []):
            if (not isinstance(entry, dict) or entry.get("role") not in ROUND_WORKERS or not entry.get("pane_id")
                    or not entry.get("attempt_id")):
                continue
            tied = entry.get("lane")
            if isinstance(tied, dict) and tied.get("name") not in (None, lane):
                continue
            try:
                if R.wait_ended(R.run_dir(ledger_path), R.attempt(entry)):
                    continue
            except (OSError, ValueError, KeyError, TypeError):
                continue
            found.append((ledger_path, entry))
    return found


def shown(entry: dict) -> str | None:
    """What herdr shows the worker as now: `working`, `idle`, `blocked`, ..."""
    C, _, _ = herdr()
    try:
        call = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
    except C.HerdrCallError:
        return None
    if call.get("exit") != 0:
        return None
    return ((call.get("json", {}).get("result") or {}).get("agent") or {}).get("agent_status")


def working_workers(root: Path, lane: str) -> list[tuple[str, dict]]:
    return [(ledger, entry) for ledger, entry in waited_workers(root, lane) if shown(entry) == "working"]


def given(output: str) -> bool:
    """Whether deliver.py's error says the text may have reached the worker."""
    try:
        error = json.loads(output.strip().splitlines()[-1]).get("error") or {}
    except (IndexError, ValueError, AttributeError):
        return False
    return error.get("given") is True


def send_file(directory: Path, text: str) -> Path:
    number = 1
    while True:
        path = directory / f"send-{number}.md"
        try:
            with path.open("x", encoding="utf-8") as stream:
                stream.write(text)
            return path
        except FileExistsError:
            number += 1


def send(args, root: Path) -> dict:
    name = I.component(args.name)
    target = T.target_of(args.to)
    text = (args.text or "").strip()
    if not text:
        raise T.Refused("send needs --text TEXT")
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        raise T.Refused(f"no investigation {name!r} is open here")
    T.valid_target(root, name, target)
    typed = prefixed(name, text)
    other = None if target == "main" or target.startswith("lane ") else target
    # Both investigations' locks, taken in the order of their names.
    with ExitStack() as held:
        for each in sorted({name, *([other] if other else [])}):
            held.enter_context(I.accepting_bare(I.run_path(root, each)))
        status = I.read_json(directory / "status.json")
        if states.current(root, name, status) == "ended":
            raise T.Refused(f"investigation {name} has ended")
        T.gate(name, status, "send", target)
        result = {"name": name, "to": target}
        if other is not None:
            other_dir = I.run_path(root, other)
            other_status = I.read_json(other_dir / "status.json")
            states.add_message(other_dir, other_status, "investigation", typed, **{"from": name})
            # Asked for first, so a refused request leaves nothing written.
            states.hand_over_watch(root, other)
            I.write_json(other_dir / "status.json", other_status)
            result["note"] = (f"kept as a message of investigation {other}; the Supervisor sends it to its agent")
        elif target == "main":
            who = states.origin(root, status)
            if not who:
                raise T.Refused(f"investigation {name} has no main session to tell")
            states.hand_over(dict(kind="notice", repository=str(root), text=typed, **who))
            result["note"] = "handed to the Supervisor, which tells the main session"
        else:
            lane = target.split()[1]
            reached = working_workers(root, lane)
            if not reached:
                raise T.Refused(f"lane {lane} has no worker whose round waits for it and that herdr shows working "
                                "now, so nothing is sent and the owner's allowance stays")
            path = send_file(directory, typed)
            states.hand_over(dict(kind="inv-send", repository=str(root), investigation=name, lane=lane,
                                  file=str(path)))
            result["note"] = ("handed to the Supervisor, which sends it to each worker of the lane that herdr shows "
                              "working right before the sending; a message tells you if it reached none")
        T.take(status, "send", target)
        I.write_json(directory / "status.json", status)
    return result


def lane_send(args, root: Path) -> dict:
    """The Supervisor's step: send the file's text to each worker of the lane
    whose round waits for it and that herdr shows `working` right before the
    sending; when it reaches none, the allowance is given back and the agent of
    NAME is told."""
    name, lane = I.component(args.name), args.lane
    path = Path(args.text_file)
    text = path.read_text(encoding="utf-8")
    sent, missed = [], []
    for ledger, entry in waited_workers(root, lane):
        label = f"{entry.get('name') or entry['pane_id']} ({entry.get('role')})"
        if shown(entry) != "working":
            missed.append(f"{label}: herdr does not show it working")
            continue
        done = subprocess.run(
            [sys.executable, str(I.HERDR_OPS / "deliver.py"), "--target", entry["pane_id"], "--created-file", ledger,
             "--attempt-id", entry["attempt_id"], "--while-waited", "--only-working", "--text", text],
            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env={**os.environ, "HERDR_ENV": "1"})
        if done.returncode == 0:
            sent.append(label)
        elif given(done.stdout):
            # Typed while herdr showed it working, but not seen to start: the
            # text may be there, so it is not given back to be sent again.
            sent.append(f"{label}, not seen to take it")
        else:
            missed.append(f"{label}: deliver.py exited {done.returncode}: {done.stdout.strip()[-300:]}")
    directory = I.run_path(root, name)
    if not sent and (directory / "status.json").is_file():
        with I.accepting_bare(directory):
            status = I.read_json(directory / "status.json")
            if T.under(status):
                T.add(status, "send", f"lane {lane}")
            reasons = "".join(f"- {each}\n" for each in missed) or "- the lane has no worker its round waits for\n"
            states.add_message(directory, status, "send", (
                f"[send] Your message to lane {lane} reached no worker, and the owner's `/inv send lane {lane}` "
                f"still allows it:\n{reasons}The message is in {path}."))
            states.hand_over_watch(root, name)
            I.write_json(directory / "status.json", status)
    return {"name": name, "lane": lane, "sent": sent, "missed": missed}
