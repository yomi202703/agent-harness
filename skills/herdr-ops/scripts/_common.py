"""Shared plumbing for the herdr-ops scripts.

Every CLI script prints exactly one JSON object on stdout in herdr's own shape:
`{"id": "herdr-ops:<verb>", "result": {...}}` on exit 0, or
`{"id": "herdr-ops:<verb>", "error": {"code": ..., "message": ...}}` on exit 1.
Exit 2 is usage. Nothing here talks to a pane the caller did not name.
"""
from __future__ import annotations

import atexit
from contextlib import contextmanager
import time
import datetime as _dt
import json
import os
import socket
import subprocess
import sys
import uuid
from typing import NoReturn

HERDR_BIN = os.environ.get("HERDR_BIN_PATH") or "herdr"


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


# Trace writes are best-effort and never share stdout with the CLI envelope.
_trace_path = None
_run_started = None
_sleep_count = 0
_sleep_ms = 0.0


def set_trace_path(anchor: str | None = None) -> None:
    """Set the fallback from a --created-file or --report, once per script."""
    global _trace_path
    override = os.environ.get("HERDR_OPS_TRACE")
    _trace_path = override if override is not None else (
        os.path.join(os.path.dirname(os.path.abspath(anchor)), "trace.jsonl") if anchor else None
    )


def trace(event: str, **fields) -> None:
    path = os.environ.get("HERDR_OPS_TRACE", _trace_path)
    if path is None:
        return
    record = {"t": now_iso(), "mono": time.monotonic(), "pid": os.getpid(),
              "script": os.path.splitext(os.path.basename(sys.argv[0]))[0],
              "event": event, **fields}
    try:
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
    except OSError:
        pass


def begin() -> None:
    global _run_started
    _run_started = time.monotonic()
    trace("begin")


@contextmanager
def stage(event: str, **fields):
    started = time.monotonic()
    try:
        yield
    finally:
        trace(event, duration_ms=(time.monotonic() - started) * 1000, **fields)


def sleep(seconds: float) -> None:
    global _sleep_count, _sleep_ms
    started = time.monotonic()
    try:
        time.sleep(seconds)
    finally:
        _sleep_count += 1
        _sleep_ms += (time.monotonic() - started) * 1000


def _sleep_summary() -> None:
    if _sleep_count:
        trace("sleep", count=_sleep_count, duration_ms=_sleep_ms)


atexit.register(_sleep_summary)


def _output_trace(line: str, exit_code: int, code: str | None = None) -> None:
    trace("emit_error" if code is not None else "emit_result",
          stdout_bytes=len(line.encode(sys.stdout.encoding or "utf-8", sys.stdout.errors or "strict")),
          ok=code is None, error_code=code, exit=exit_code)
    if _run_started is not None:
        trace("end", duration_ms=(time.monotonic() - _run_started) * 1000, exit=exit_code)


# ---------------------------------------------------------------- output


def emit_result(verb: str, obj: dict) -> NoReturn:
    line = json.dumps({"id": f"herdr-ops:{verb}", "result": obj}) + "\n"
    sys.stdout.write(line)
    sys.stdout.flush()
    _output_trace(line, 0)
    sys.exit(0)


def emit_error(verb: str, code: str, message: str, exit_code: int = 1, extra: dict | None = None) -> NoReturn:
    error = {"code": code, "message": message, **(extra or {})}
    line = json.dumps({"id": f"herdr-ops:{verb}", "error": error}) + "\n"
    sys.stdout.write(line)
    sys.stdout.flush()
    _output_trace(line, exit_code, code)
    sys.exit(exit_code)


def require_herdr_env() -> None:
    """Stop unless this process runs inside a herdr pane (HERDR_ENV=1).

    The verb in the error envelope is the calling script's basename.
    """
    if os.environ.get("HERDR_ENV") != "1":
        verb = os.path.splitext(os.path.basename(sys.argv[0]))[0]
        emit_error(verb, "not_in_herdr", "HERDR_ENV is not 1; run this from inside a herdr pane")


# ---------------------------------------------------------------- herdr CLI


def _run_herdr(argv: list[str], timeout_s: float) -> dict:
    """Run the herdr CLI and parse one JSON object from stdout, else stderr.

    Returns {"exit", "json", "stdout", "stderr"}. `json` is always a dict:
    a parse failure on both streams becomes {"error": {"code": "unparseable"}}
    and a subprocess timeout becomes {"error": {"code": "timeout"}} with exit None.
    stdout is read whole; it is never piped through a pager or `head`.
    """
    try:
        proc = subprocess.run(
            [HERDR_BIN, *argv], capture_output=True, text=True, timeout=timeout_s, check=False
        )
    except subprocess.TimeoutExpired:
        return {
            "exit": None,
            "json": {"error": {"code": "timeout", "message": f"herdr {' '.join(argv)} exceeded {timeout_s}s"}},
            "stdout": "",
            "stderr": "",
        }
    except FileNotFoundError as exc:
        return {
            "exit": None,
            "json": {"error": {"code": "herdr_missing", "message": str(exc)}},
            "stdout": "",
            "stderr": "",
        }
    parsed = None
    for stream in (proc.stdout, proc.stderr):
        text = (stream or "").strip()
        if not text:
            continue
        try:
            candidate = json.loads(text)
        except ValueError:
            continue
        if isinstance(candidate, dict):
            parsed = candidate
            break
    if parsed is None:
        parsed = {"error": {"code": "unparseable", "message": ((proc.stdout or "") + (proc.stderr or ""))[:500]}}
    return {"exit": proc.returncode, "json": parsed, "stdout": proc.stdout, "stderr": proc.stderr}


def run_herdr(argv: list[str], timeout_s: float) -> dict:
    started = time.monotonic()
    try:
        call = _run_herdr(argv, timeout_s)
    except OSError:
        trace("herdr", verb=" ".join(argv[:2]), duration_ms=(time.monotonic() - started) * 1000,
              exit=None, error_code="oserror")
        raise
    trace("herdr", verb=" ".join(argv[:2]), duration_ms=(time.monotonic() - started) * 1000,
          exit=call["exit"], error_code=error_code(call))
    return call


def error_code(call: dict) -> str | None:
    err = call["json"].get("error")
    if isinstance(err, dict):
        return str(err.get("code"))
    return None


# ---------------------------------------------------------------- socket

_socket_seq = 0


def socket_call(method: str, params: dict | None, timeout_s: float) -> dict:
    """One request on the herdr Unix socket. `params` is always sent, `{}` at least."""
    global _socket_seq
    _socket_seq += 1
    path = os.environ.get("HERDR_SOCKET_PATH")
    if not path:
        raise OSError("HERDR_SOCKET_PATH is not set")
    payload = {"id": f"herdr-ops:{_socket_seq}", "method": method, "params": params if params is not None else {}}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout_s)
        sock.connect(path)
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
    line = buf.decode("utf-8").strip()
    return json.loads(line) if line else {}


# ---------------------------------------------------------------- run ledger
#
# Runs live under one known root so a delegating agent that restarted or was
# compacted can find the workers it left running (pending.py). A run directory
# anywhere else still works; pending.py just cannot find it without
# `--created-file`. `cleaned_at` is set by cleanup.py and ends a run's listing.


def runs_root() -> str:
    env = os.environ.get("HERDR_OPS_RUNS_ROOT")
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".local", "state", "herdr-ops", "runs")


def new_ledger(workspace: str | None) -> dict:
    return {
        "run_id": uuid.uuid4().hex[:8],
        "started_at": now_iso(),
        "orchestrator_pane": os.environ.get("HERDR_PANE_ID"),
        "orchestrator_tab": os.environ.get("HERDR_TAB_ID"),
        "workspace": workspace,
        "created": [],
    }


def load_ledger(path: str) -> dict | None:
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_ledger(path: str, ledger: dict) -> None:
    """tmp-then-rename in the same directory, so a reader never sees a torn file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp = os.path.join(directory, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(ledger, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)


def write_ledger(path: str, ledger: dict) -> None:
    with stage("ledger_write"):
        _write_ledger(path, ledger)


# ---------------------------------------------------------------- worker status file
#
# A worker appends one `<kind>: <text>` line per event to `<report>.status`,
# beside the report. Two kinds are the delegating agent's turn and end a wait:
# `needs-decision` (the worker asked and ended its turn) and `blocked` (it
# cannot continue). Every other line, `paused:` included, is kept as record and
# wakes nobody. Lines are counted, so a wait resumed with the count it was
# handed never wakes twice on the same question.

WAKE_KINDS = ("needs-decision", "blocked")


def status_path(report: str) -> str:
    return report + ".status"


def read_status(report: str) -> list[str]:
    path = status_path(report)
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [line.rstrip("\n") for line in fh if line.strip()]


def status_kind(line: str) -> str:
    return line.split(":", 1)[0].strip().lower()


def first_wake(lines: list[str], start: int) -> tuple[int, str] | None:
    for index in range(start, len(lines)):
        if status_kind(lines[index]) in WAKE_KINDS:
            return index, lines[index]
    return None


def ledger_entry(ledger: dict, name: str) -> dict | None:
    for entry in ledger.get("created", []):
        if entry.get("name") == name:
            return entry
    return None
