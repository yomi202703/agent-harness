#!/usr/bin/env python3
"""The one interface through which another process's start time and environment are read
(docs/specs/test-leftover.md Scope 1). What depends on the operating system is psutil's."""
from __future__ import annotations

import glob
import os
from pathlib import Path
import sys
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]


class Process(NamedTuple):
    pid: int
    start: float | None
    mark: str | None
    readable: bool
    zombie: bool = False
    command: tuple = ()
    cwd: str = ""
    parent: int | None = None
    group: int | None = None


def _psutil():
    """psutil, from the harness's environment when the running Python does not hold it: its wheel is
    built against the stable ABI, so one build serves every CPython of this machine."""
    try:
        import psutil
    except ImportError:
        if str(ROOT) not in sys.path:
            sys.path.append(str(ROOT))
        from harness.agent_host import environment
        python = environment.ensure(ROOT / "harness/requirements.txt")
        sys.path.extend(glob.glob(str(python.parent.parent / "lib/python*/site-packages")))
        import psutil
    return psutil


class Processes:

    def __init__(self, variable: str):
        self.variable = variable
        self.library = _psutil()

    def read(self, pid: int) -> Process | None:
        """The process with PID now, or None when there is none."""
        library = self.library
        unreadable = (library.Error, OSError, SystemError)

        def ask(function, otherwise):
            try:
                return function()
            except unreadable:
                return otherwise

        try:
            process = library.Process(pid)
        except library.NoSuchProcess:
            return None
        except unreadable:
            return Process(pid, None, None, False)
        # One look at what the start, the state and the parent are read from, for all three.
        with process.oneshot():
            start = ask(process.create_time, None)
            zombie = ask(process.status, None) == library.STATUS_ZOMBIE
            # A system that hides an environment may answer with an empty one instead of refusing.
            environment = {} if zombie else ask(process.environ, {})
            return Process(pid, start, environment.get(self.variable), bool(environment), zombie,
                           tuple(ask(process.cmdline, ())), ask(process.cwd, "") or "",
                           ask(process.ppid, None), ask(lambda: os.getpgid(pid), None))

    def all(self) -> list[Process]:
        found = (self.read(pid) for pid in self.library.pids() if pid > 0)
        return [process for process in found if process is not None]
