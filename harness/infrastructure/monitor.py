#!/usr/bin/env python3
"""Observe network reachability, macOS sleep and boot changes; never act on them.

The default store is ~/.local/state/agent-harness/infrastructure. See
harness/config/infrastructure-monitor.md; the resident Supervisor runs `once` every 60 seconds.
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
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402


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
        raise ValueError("real clock observations require macOS, so supply clock overrides")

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
        raise ValueError("real boot observations require macOS, so supply --boot-id")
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
        # Split confirmed outages at sleep and reboot boundaries so an
        # unobserved gap is never labelled as network failure. A failed wake
        # probe can resume a previously confirmed outage at wake.
        streak = not events
        confirmed_before_sleep = bool(outage and events and events[0]["kind"] == "sleep")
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
            # A confirmed outage on both sides of sleep resumes at wake,
            # without labelling the unobserved sleep itself a network outage.
            failed = (previous.get("failed_probes", 0) if streak else
                      2 if confirmed_before_sleep else 0) + 1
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
    return dict(state, reboots=reboots(directory))


def reboots(directory: Path) -> list[dict]:
    """Recorded boot changes, oldest first; damaged lines hide no later event."""
    try:
        lines = (directory / "history.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    events = []
    for line in lines:
        try:
            event = json.loads(line)
            if (event["kind"] == "reboot" and timestamp(event["at"])
                    and all(isinstance(event.get(k), str) and event[k]
                            for k in ("previous_boot_id", "boot_id"))):
                events.append(event)
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return sorted(events, key=lambda event: timestamp(event["at"]))


def state_directory() -> Path:
    """Shared store; an override isolates one-off checks and harness instances."""
    return Path(os.environ.get("AGENT_HARNESS_INFRA_STATE_DIR", DEFAULT_STATE_DIR))


def intervals(directory: Path, since: dt.datetime, until: dt.datetime) -> list[tuple]:
    """Read recorded work exclusions only; no probes or cause inference."""
    if until < since:
        raise ValueError("until must not precede since")
    try:
        lines = (directory / "history.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    # An open outage is recorded only while observations continue; a stopped
    # monitor must not extend it, and every deadline, without bound.
    try:
        open_end = timestamp(read_state(directory)["checked_at"]) + dt.timedelta(seconds=STALE_SECONDS)
    except (ValueError, TypeError, KeyError, AttributeError):
        open_end = since  # no readable observation holds an open outage
    spans = []
    for line in lines:
        try:
            event = json.loads(line)
            if event["kind"] not in ("network", "sleep"):
                continue
            start = max(since, timestamp(event["start"]))
            end = min(until, timestamp(event["end"]) if event.get("end") else open_end)
            if end > start:
                spans.append((start, end))
        except (ValueError, TypeError, KeyError, AttributeError):
            continue  # damaged history lines do not hide subsequent observations
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def excluded(directory: Path, since: dt.datetime, until: dt.datetime, kind="work") -> dict:
    if until < since:
        raise ValueError("until must not precede since")
    spans = intervals(directory, since, until) if kind == "work" else []
    return {"excluded_seconds": sum((end - start).total_seconds() for start, end in spans)}


def work_excluded(since: float, until: float) -> float:
    return excluded(state_directory(), dt.datetime.fromtimestamp(since, dt.timezone.utc),
                    dt.datetime.fromtimestamp(until, dt.timezone.utc))["excluded_seconds"]


def active(now: float) -> bool:
    # A closed sleep interval is historical; only a recorded open outage holds
    # recovery now. A missing monitor is not evidence of an outage.
    instant = dt.datetime.fromtimestamp(now, dt.timezone.utc)
    return bool(intervals(state_directory(), instant, instant + dt.timedelta(microseconds=1)))


def confirming(now: float) -> bool:
    """Whether fresh failed probes may yet confirm an outage with a backdated start."""
    state = status(state_directory(), dt.datetime.fromtimestamp(now, dt.timezone.utc))
    return state["network"] != "UNKNOWN" and state.get("outage") is None and state.get("failed_probes", 0) > 0


def observed_since(at: float) -> bool | None:
    """Whether an observation exists at or after `at`; None if no monitor runs.

    A store whose last observation is more than STALE_SECONDS of awake time
    old, or from an earlier boot, has no running monitor; sleep since then
    does not count, so a machine just woken still waits for its observation.
    """
    state = read_state(state_directory())
    checked = state.get("checked_at")
    if checked is None:
        return None
    if timestamp(checked).timestamp() >= at:
        return True
    try:
        if state.get("boot_id") != boot_identifier():
            return None
    except subprocess.SubprocessError as exc:
        raise ValueError(f"boot identifier unavailable: {exc}") from exc
    awake = mac_clocks()[1] - float(state.get("awake", 0))
    return None if awake < 0 or awake > STALE_SECONDS else False


def main() -> int:
    parser = OneLineParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("once", "status"):
        subparser = commands.add_parser(command)
        subparser.add_argument("--state-dir", type=Path, default=state_directory())
        subparser.add_argument("--now", type=timestamp, help="timezone-qualified ISO8601 time")
        if command == "once":
            subparser.add_argument("--probe", choices=("ok", "fail"))
            subparser.add_argument("--continuous", type=seconds)
            subparser.add_argument("--awake", type=seconds)
            subparser.add_argument("--boot-id")
    subparser = commands.add_parser("excluded")
    subparser.add_argument("--state-dir", type=Path, default=state_directory())
    subparser.add_argument("--since", type=timestamp, required=True)
    subparser.add_argument("--until", type=timestamp, required=True)
    subparser.add_argument("--kind", choices=("work", "local"), required=True)
    args = parser.parse_args()
    try:
        if args.command == "excluded":
            result = excluded(args.state_dir, args.since, args.until, args.kind)
        else:
            result = (observe(args.state_dir, args) if args.command == "once" else
                      status(args.state_dir, args.now or dt.datetime.now(dt.timezone.utc)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f"monitor: {error}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
