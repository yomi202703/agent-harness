#!/usr/bin/env python3
"""Observe network reachability, macOS sleep and boot changes; never act on them.

The default store is ~/.local/state/agent-harness/infrastructure. See
harness/config/infrastructure-monitor.md for the optional launchd schedule.
History contains one record per interval: an OFFLINE transition creates an
open network interval (end=null), and recovery fills its end atomically.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import fcntl
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile


DEFAULT_STATE_DIR = Path.home() / ".local/state/agent-harness/infrastructure"
STALE_SECONDS = 300
# Separately sampled Mach clocks can differ slightly in call latency. Ignore
# sub-10ms differences instead of recording sampling jitter as machine sleep.
SLEEP_TOLERANCE = 0.01


def timestamp(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(dt.timezone.utc)


def iso(value: dt.datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def seconds(value: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise argparse.ArgumentTypeError("clock seconds must be finite and nonnegative")
    return result


def mac_clocks() -> tuple[float, float]:
    """Return sleep-inclusive and awake-only seconds from the Mach timebase."""
    if sys.platform != "darwin":
        raise ValueError("real clock observations require macOS; supply clock overrides")

    class Timebase(ctypes.Structure):
        _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]

    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.mach_timebase_info.argtypes = [ctypes.POINTER(Timebase)]
    lib.mach_timebase_info.restype = ctypes.c_int
    info = Timebase()
    if lib.mach_timebase_info(ctypes.byref(info)) or not info.denom:
        raise ValueError("cannot read Mach timebase")
    for name in ("mach_continuous_time", "mach_absolute_time"):
        function = getattr(lib, name)
        function.argtypes = []
        function.restype = ctypes.c_uint64
    continuous = lib.mach_continuous_time()
    awake = lib.mach_absolute_time()
    scale = info.numer / info.denom / 1_000_000_000
    return continuous * scale, awake * scale


def boot_identifier() -> str:
    if sys.platform != "darwin":
        raise ValueError("real boot observations require macOS; supply --boot-id")
    result = subprocess.run(
        ["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"],
        check=True, capture_output=True, text=True, timeout=5,
    ).stdout.strip()
    if not result:
        raise ValueError("empty boot identifier")
    return result


def probe() -> bool:
    """One bounded TCP connection to Cloudflare's public resolver, without DNS."""
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=3):
            return True
    except OSError:
        return False


def read_state(directory: Path) -> dict:
    try:
        return json.loads((directory / "state.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"network": "UNKNOWN", "checked_at": None, "boot_id": None}


def atomic_write(path: Path, content: str) -> None:
    """Use a same-directory temporary and fsync before and after replacement."""
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def record_history(directory: Path, events: list[dict]) -> None:
    path = directory / "history.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    # Stable event ids make replay safe if a process stops after writing history
    # but before replacing state. The same interval is updated, never duplicated.
    # A line that is not an event with an id is kept verbatim and never matched,
    # so one damaged line cannot stop later observations from being recorded.
    by_id = {}
    for index, line in enumerate(lines):
        try:
            by_id[json.loads(line)["id"]] = index
        except (ValueError, TypeError, KeyError):
            pass
    changed = not path.exists()
    for event in events:
        line = json.dumps(event, sort_keys=True)
        index = by_id.get(event["id"])
        if index is None:
            by_id[event["id"]] = len(lines)
            lines.append(line)
            changed = True
        elif lines[index] != line:
            lines[index] = line
            changed = True
    if changed:
        atomic_write(path, "".join(line + "\n" for line in lines))


def finish_pending(directory: Path) -> None:
    """Replay a journaled observation if a previous process stopped mid-commit."""
    pending = directory / "pending.json"
    try:
        transaction = json.loads(pending.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    record_history(directory, transaction["events"])
    atomic_write(directory / "state.json", json.dumps(transaction["state"], sort_keys=True) + "\n")
    pending.unlink()


def observe(directory: Path, args: argparse.Namespace) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    # Serialize both manual and scheduled observers, including sampling order.
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        finish_pending(directory)
        previous = read_state(directory)
        online = args.probe == "ok" if args.probe is not None else probe()
        continuous, awake = args.continuous, args.awake
        if continuous is None or awake is None:
            real_continuous, real_awake = mac_clocks()
            continuous = real_continuous if continuous is None else continuous
            awake = real_awake if awake is None else awake
        boot_id = args.boot_id if args.boot_id is not None else boot_identifier()
        now = args.now or dt.datetime.now(dt.timezone.utc)
        checked_at = iso(now)
        state = dict(previous, checked_at=checked_at, boot_id=boot_id,
                     continuous=continuous, awake=awake)
        events = []
        if previous["boot_id"] is not None and previous["boot_id"] != boot_id:
            events.append({"kind": "reboot", "at": checked_at,
                           "id": f"reboot:{boot_id}:{checked_at}",
                           "previous_boot_id": previous["boot_id"], "boot_id": boot_id})
        elif previous["boot_id"] == boot_id:
            continuous_delta = continuous - previous["continuous"]
            awake_delta = awake - previous["awake"]
            sleep = continuous_delta - awake_delta
            if continuous_delta >= 0 and awake_delta >= 0 and sleep > SLEEP_TOLERANCE:
                events.append({"kind": "sleep", "id": f"sleep:{boot_id}:{checked_at}",
                               "boot_id": boot_id, "start": iso(now - dt.timedelta(seconds=sleep)),
                               "end": checked_at})

        outage = previous.get("outage")
        # Neither a failure streak nor a confirmed outage continues across sleep
        # or a reboot, so the unobserved gap never becomes part of an outage. An
        # open outage ends where the gap starts: the sleep start, or the last
        # observation of the previous boot.
        streak = not events
        if events and outage is not None:
            gap_start = events[0].get("start", previous["checked_at"])
            end = max(timestamp(gap_start), timestamp(outage["start"]))
            events.append(dict(outage, end=iso(end)))
            outage = None
            state.update(network="UNKNOWN", outage=None)
        if online:
            if outage is not None:
                events.append(dict(outage, end=checked_at))
            state.update(network="ONLINE", failed_probes=0, first_failure=None, outage=None)
        else:
            failed = (previous.get("failed_probes", 0) if streak else 0) + 1
            first_failure = (previous.get("first_failure") if streak else None) or checked_at
            state.update(failed_probes=failed, first_failure=first_failure)
            if failed >= 3:
                state["network"] = "OFFLINE"
                if outage is None:
                    outage = {"kind": "network", "id": f"network:{boot_id}:{first_failure}",
                              "start": first_failure, "end": None}
                    state["outage"] = outage
                    events.append(outage)

        atomic_write(directory / "pending.json", json.dumps({"state": state, "events": events}) + "\n")
        finish_pending(directory)
        return state


def status(directory: Path, now: dt.datetime) -> dict:
    state = read_state(directory)
    if state["checked_at"] is None or (now - timestamp(state["checked_at"])).total_seconds() > STALE_SECONDS:
        state["network"] = "UNKNOWN"
    return state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("once", "status"):
        subparser = commands.add_parser(command)
        subparser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
        subparser.add_argument("--now", type=timestamp, help="timezone-qualified ISO8601 time")
        if command == "once":
            subparser.add_argument("--probe", choices=("ok", "fail"))
            subparser.add_argument("--continuous", type=seconds)
            subparser.add_argument("--awake", type=seconds)
            subparser.add_argument("--boot-id")
    args = parser.parse_args()
    try:
        result = (observe(args.state_dir, args) if args.command == "once" else
                  status(args.state_dir, args.now or dt.datetime.now(dt.timezone.utc)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f"monitor: {error}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
