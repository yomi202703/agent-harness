#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import fcntl
import os
from pathlib import Path
import time
import tomllib

SETTINGS = Path(__file__).resolve().parents[1] / "harness/config/load-gate.toml"
DIRECTORY = "~/.local/state/agent-harness/load-gate"
INSIDE_A_RUN = "AGENT_HARNESS_LOAD_PASSED"
LOOK_SECONDS = 1.0


def one_minute_load() -> float:
    return os.getloadavg()[0]


class Place:

    def __init__(self, path: Path):
        self.path = path
        self.held = open(path, "x")
        fcntl.flock(self.held, fcntl.LOCK_EX)

    def leave(self) -> None:
        if not self.held.closed:
            self.path.unlink(missing_ok=True)
            self.held.close()


def abandoned(path: Path) -> bool:
    try:
        with open(path) as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            path.unlink(missing_ok=True)
    except BlockingIOError:
        return False
    except FileNotFoundError:
        pass
    return True


class Gate:

    def __init__(self, directory: Path, threshold: float, spacing: float, *, load=one_minute_load,
                 clock=time.time):
        self.directory = Path(directory)
        self.line = self.directory / "waiting"
        self.last = self.directory / "last-let-go"
        self.threshold, self.spacing = threshold, spacing
        self.load, self.clock = load, clock

    def under(self) -> bool:
        return self.load() < self.threshold

    @contextlib.contextmanager
    def locked(self):
        self.line.mkdir(parents=True, exist_ok=True)
        with open(self.directory / "lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def arrive(self) -> Place | None:
        with self.locked():
            waiting = [path for path in sorted(self.line.iterdir()) if not abandoned(path)]
            if not waiting and self.under():
                return None
            number = max((int(path.name) for path in waiting), default=0) + 1
            return Place(self.line / f"{number:012d}")

    def first(self, place: Place) -> bool:
        earlier = sorted(path for path in self.line.iterdir() if path.name < place.path.name)
        return all(abandoned(path) for path in earlier)

    def too_soon(self, now: float) -> bool:
        try:
            last = float(self.last.read_text())
        except (FileNotFoundError, ValueError):
            return False
        return 0 <= now - last < self.spacing

    def turn(self, place: Place) -> bool:
        with self.locked():
            if not self.under() or not self.first(place):
                return False
            now = self.clock()
            if self.too_soon(now):
                return False
            self.last.write_text(repr(now))
            place.leave()
        return True


def machine_gate() -> Gate:
    settings = tomllib.loads(SETTINGS.read_text(encoding="utf-8"))
    return Gate(Path(DIRECTORY).expanduser(), settings["threshold"]["load"], settings["spacing"]["seconds"])


def wait(gate: Gate | None = None, *, sleep=time.sleep) -> None:
    gate = gate or machine_gate()
    place = gate.arrive()
    if place is None:
        return
    try:
        while not gate.turn(place):
            sleep(LOOK_SECONDS)
    finally:
        place.leave()


def inside_a_run() -> bool:
    pid = os.environ.get(INSIDE_A_RUN, "")
    if not pid.isdigit() or not int(pid):
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def start_run(env=None) -> dict:
    if not inside_a_run():
        wait()
    return {**(os.environ if env is None else env), INSIDE_A_RUN: str(os.getpid())}
