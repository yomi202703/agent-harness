#!/usr/bin/env python3
from __future__ import annotations

import ctypes
import subprocess
import time
from typing import NamedTuple

WALL_FACTOR = 12
READ_SECONDS = 1.0
RUSAGE_INFO_V2 = 2


class Usage(NamedTuple):
    own: float
    reaped: float
    ended: bool


class Ended(NamedTuple):
    code: int | None
    passed: str
    cpu_seconds: float
    wall_seconds: float


class RusageInfo(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size",
        "resident_size", "phys_footprint", "proc_start_abstime", "proc_exit_abstime", "child_user_time",
        "child_system_time", "child_pkg_idle_wkups", "child_interrupt_wkups", "child_pageins",
        "child_elapsed_abstime", "diskio_bytesread", "diskio_byteswritten")]


class MachineProcesses:

    def __init__(self):
        self.library = ctypes.CDLL("/usr/lib/libproc.dylib")
        timebase = (ctypes.c_uint32 * 2)()
        ctypes.CDLL("/usr/lib/libSystem.dylib").mach_timebase_info(timebase)
        self.unit = timebase[0] / timebase[1] / 1e9

    def children(self, pid: int) -> list[int]:
        room = 64
        while True:
            found = (ctypes.c_int * room)()
            count = self.library.proc_listchildpids(pid, found, ctypes.sizeof(found))
            if count < room:
                return found[:max(count, 0)]
            room *= 4

    def usage(self, pid: int) -> Usage | None:
        info = RusageInfo()
        if self.library.proc_pid_rusage(pid, RUSAGE_INFO_V2, ctypes.byref(info)):
            return None
        return Usage((info.user_time + info.system_time) * self.unit,
                     (info.child_user_time + info.child_system_time) * self.unit,
                     bool(info.proc_exit_abstime))


def tree_cpu_seconds(root: int, processes) -> float:
    total, pending = 0.0, [root]
    while pending:
        pid = pending.pop()
        usage = processes.usage(pid)
        if usage and not usage.ended:
            total += usage.own + usage.reaped
        pending.extend(processes.children(pid))
    return total


def wait(process, limit_seconds: int, *, processes=None, clock=time.monotonic) -> Ended:
    processes = processes or MachineProcesses()
    wall_limit = WALL_FACTOR * limit_seconds
    began, used = clock(), 0.0
    while True:
        try:
            code = process.wait(timeout=max(0.0, min(READ_SECONDS, began + wall_limit - clock())))
            return Ended(code, "", used, clock() - began)
        except subprocess.TimeoutExpired:
            pass
        used = max(used, tree_cpu_seconds(process.pid, processes))
        elapsed = clock() - began
        if used > limit_seconds:
            return Ended(None, f"its CPU-time limit of {limit_seconds} seconds", used, elapsed)
        if elapsed >= wall_limit:
            return Ended(None, f"its wall-clock limit of {wall_limit} seconds ({WALL_FACTOR} times its "
                               "CPU-time limit)", used, elapsed)
