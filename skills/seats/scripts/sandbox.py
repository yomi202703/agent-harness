#!/usr/bin/env python3
"""The runner's own boundary around a replayed process (d-ah-20261006-110728).

A replay has no model in it, so the runner can put the process directly under
a Seatbelt profile it generates: the network denied, every write denied
outside the copy and the scratch, every read denied outside the copy, the
scratch and the system directories the toolchain needs. The profile is an
allow list, not a deny list, because a deny list is only as complete as the
author's imagination.

`/usr/bin/sandbox-exec` is deprecated by Apple and still what both launchers
use on this machine (rs5 entry 1; d-ah-20261006-110728 unknown-then). The day
it stops working `available()` says so and every replay is `blocked:sandbox`,
never run unsandboxed.

The observation `run()` returns is the runner's and only the runner's: the
exit status of the process it started, wall time on its own clock, whether it
had to kill the process, and the bytes the process wrote, capped. What those
mean is verify.py's business.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
PROFILE_VERSION = "seatbelt-v1"

# What a Python or git process needs to read on this macOS to start at all:
# the dyld shared cache under Cryptexes, the frameworks and libraries, the
# toolchains, /dev and the few /private/var databases the loader consults.
SYSTEM_READ = (
    "/usr", "/bin", "/sbin", "/System", "/Library", "/private/etc", "/dev",
    "/opt/homebrew", "/Applications/Xcode.app", "/private/var/db", "/private/var/select",
    "/System/Volumes/Preboot/Cryptexes",
)


def available() -> bool:
    return os.access(SANDBOX_EXEC, os.X_OK)


def _lit(path) -> str:
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def profile_text(copy, scratch, *, read_dirs=SYSTEM_READ) -> str:
    """A Seatbelt profile allowing the copy and the scratch and nothing else writable."""
    copy, scratch = Path(copy).resolve(), Path(scratch).resolve()
    reads = " ".join(f"(subpath {_lit(d)})" for d in read_dirs)
    return "\n".join([
        "(version 1)",
        "(deny default)",
        "(allow process*)",
        "(allow sysctl-read)",
        "(allow mach-lookup)",
        "(allow signal)",
        "(allow ipc-posix-shm)",
        "(allow file-read-metadata)",
        f"(allow file-read* (literal \"/\") {reads} (subpath {_lit(copy)}) (subpath {_lit(scratch)}))",
        f"(allow file-write* (subpath {_lit(copy)}) (subpath {_lit(scratch)})"
        " (literal \"/dev/null\") (regex #\"^/dev/tty\"))",
        "(deny network*)",
        "",
    ])


def write_profile(copy, scratch) -> Path:
    d = Path(scratch).resolve() / ".sandbox"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "profile.sb"
    p.write_text(profile_text(copy, scratch), encoding="utf-8")
    return p


def run(argv, *, cwd, env, copy, scratch, timeout_s, max_output_bytes, stdin_bytes=None) -> dict:
    """Start argv under the profile and return the runner's observation.

    Keys: exit (int, or None when killed), signal (int or None), wall_s,
    timed_out, stdout_b64, stderr_b64 (each capped at max_output_bytes),
    truncated, sandboxed (always True here; a caller without sandbox-exec
    never reaches this function).
    """
    import base64
    if not available():
        raise RuntimeError("sandbox-exec is not available; the replay is blocked:sandbox")
    profile = write_profile(copy, scratch)
    cmd = [SANDBOX_EXEC, "-f", str(profile), *argv]
    started = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    timed_out = False
    try:
        out, err = proc.communicate(stdin_bytes if stdin_bytes is not None else b"", timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = proc.communicate()
    wall = time.monotonic() - started
    code = proc.returncode
    exit_status = code if code is not None and code >= 0 else None
    sig = -code if code is not None and code < 0 else None
    truncated = len(out) > max_output_bytes or len(err) > max_output_bytes
    return {
        "exit": None if timed_out else exit_status,
        "signal": sig,
        "wall_s": round(wall, 3),
        "timed_out": timed_out,
        "stdout_b64": base64.b64encode(out[:max_output_bytes]).decode(),
        "stderr_b64": base64.b64encode(err[:max_output_bytes]).decode(),
        "truncated": truncated,
        "sandboxed": True,
        "profile": PROFILE_VERSION,
    }


def discard(path) -> None:
    """Remove a copy or a scratch. Never follows symlinks out of it."""
    p = Path(path)
    if p.is_symlink() or not p.exists():
        return
    shutil.rmtree(p, ignore_errors=True)
