"""Run the scripts and the fake herdr inside the test process.

Most of this suite's time used to go to starting Python: every script call,
every fake-herdr call and every child script that round.py starts is a new
interpreter (t-ah-20261010-145705). `route` stands in for `subprocess.run` and
takes three call shapes in process, so that a test body is unchanged:

- `[python, <script>.py, *args]` and `[python, "-c", <launcher>, *args]`: the
  script runs as `__main__` in a fresh copy of every herdr-ops and codex-ops
  module, as a new process would import them. Environment, argv, cwd,
  stdin/stdout/stderr, `sys.path`, the attributes of shared standard modules
  that a launcher may patch, `os.getpid` (a distinct pid per run, which detail
  file names carry) and the module's `atexit` hooks (run at the run's end) are
  set for the run and restored after it. `SystemExit` becomes the exit code
  and an uncaught exception a traceback on stderr with exit 1.
- `[<fake herdr>, *args]`: the fake's own source runs in process. A scripted
  `sleep` longer than the caller's timeout becomes `TimeoutExpired`, as the
  caller's kill of the process would; a fake binary without its execute bit
  raises `PermissionError`, as exec would.

Anything else, including a launcher that ends its process with `os._exit` or
signals, and every `Popen`, goes to the real `subprocess.run`. Tests that
must cross a real process boundary are marked `@process_level` and run with
no routing at all, and `HERDR_OPS_TESTS_PROCESS=1` turns routing off for the
whole suite, which restores the previous all-process run.

A test marked `@virtual_time`, whose scripts only ever wait on the fake that
they themselves call, runs them on a virtual monotonic clock: `time.sleep`
advances `time.monotonic` instead of waiting. The wall clock (`time.time`,
file mtimes) stays real, so a test that waits on anything measured by it, or
on another thread or process, is not marked.
"""
from __future__ import annotations

import atexit
import builtins
import fcntl
import io
import itertools
import json
import os
import pathlib
import runpy
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent
SKILLS = SCRIPTS.parent.parent
LOCAL = (str(SCRIPTS) + os.sep, str(SKILLS / "codex-ops" / "scripts") + os.sep)

REAL_RUN = subprocess.run
REAL_GETPID = os.getpid
REAL_MONOTONIC = time.monotonic
REAL_SLEEP = time.sleep
FAKE_BINS: set[str] = set()
# Shared modules a launcher may patch (`W.subprocess.run = fail`,
# `time.monotonic = ...`); a process would have dropped the patch at exit.
SHARED = (os, time, subprocess, fcntl, shutil, json, uuid, socket, builtins, io, threading)
_pids = itertools.count(900001)
_fake_code = None
_lock = threading.RLock()


def process_level(target):
    """Mark a test (or a test class) that must run its scripts as processes."""
    target.process_level = True
    return target


def virtual_time(target):
    """Mark a test (or class) whose scripts' sleeps only pace polls of the fake."""
    target.virtual_time = True
    return target


class _Clock:
    on = False
    offset = 0.0

    @classmethod
    def monotonic(cls):
        return REAL_MONOTONIC() + cls.offset

    @classmethod
    def sleep(cls, seconds):
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        cls.offset += seconds


def enabled() -> bool:
    return os.environ.get("HERDR_OPS_TESTS_PROCESS") != "1"


def _local(module) -> bool:
    path = getattr(module, "__file__", None) or ""
    return path.startswith(LOCAL) and os.sep + "tests" + os.sep not in path[len(str(SKILLS)):]


class _Timeout(BaseException):
    """The caller's timeout, raised where the script next sleeps: no handler catches it."""


class _Stream(io.TextIOWrapper):
    """A pipe-like text stream whose bytes survive closing."""

    def __init__(self, data: bytes = b""):
        self.raw_bytes = io.BytesIO(data)
        super().__init__(self.raw_bytes, encoding="utf-8", errors="strict", write_through=True)

    def close(self):
        self.flush()

    def value(self) -> bytes:
        self.flush()
        return self.raw_bytes.getvalue()


def _snapshot():
    return {
        "environ": dict(os.environ),
        "argv": sys.argv,
        "path": list(sys.path),
        "streams": (sys.stdin, sys.stdout, sys.stderr),
        "cwd": os.getcwd(),
        "shared": [(m, dict(vars(m))) for m in SHARED],
        "path_cls": dict(vars(pathlib.Path)),
        "modules": {k: v for k, v in sys.modules.items() if _local(v)},
    }


def _restore(saved):
    for name, module in list(sys.modules.items()):
        if _local(module) and saved["modules"].get(name) is not module:
            del sys.modules[name]
    sys.modules.update(saved["modules"])
    for module, values in saved["shared"]:
        current = vars(module)
        for key in [k for k in current if k not in values]:
            delattr(module, key)
        for key, value in values.items():
            if current.get(key, object()) is not value:
                try:
                    setattr(module, key, value)
                except (AttributeError, TypeError):
                    pass
    for key, value in saved["path_cls"].items():
        if vars(pathlib.Path).get(key, object()) is not value:
            setattr(pathlib.Path, key, value)
    sys.argv = saved["argv"]
    sys.path[:] = saved["path"]
    sys.stdin, sys.stdout, sys.stderr = saved["streams"]
    os.chdir(saved["cwd"])
    os.environ.clear()
    os.environ.update(saved["environ"])


def _result(argv, code, out, err, kwargs):
    text = kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding")
    captured = kwargs.get("capture_output") or kwargs.get("stdout") is subprocess.PIPE
    if text:
        out, err = (b.decode("utf-8").replace("\r\n", "\n") for b in (out, err))
    if not captured:
        target = sys.stdout
        target.write(out if text else out.decode("utf-8", "replace"))
        out = err = None
    done = subprocess.CompletedProcess(argv, code, out, err)
    if kwargs.get("check") and code:
        raise subprocess.CalledProcessError(code, argv, out, err)
    return done


def _exit_code(exc: SystemExit, stderr) -> int:
    if exc.code is None:
        return 0
    if isinstance(exc.code, int):
        return exc.code
    print(exc.code, file=stderr)
    return 1


def _run_python(argv, kwargs):
    """`python <script> args` or `python -c <code> args`, as a fresh process would."""
    data = kwargs.get("input")
    if isinstance(data, str):
        data = data.encode("utf-8")
    with _lock:
        saved = _snapshot()
        stdin, stdout, stderr = _Stream(data or b""), _Stream(), _Stream()
        hooks = []
        real_register = atexit.register
        pid = next(_pids)

        def register(func, *a, **kw):
            if _local(sys.modules.get(getattr(func, "__module__", ""), None)):
                hooks.append((func, a, kw))
            else:
                real_register(func, *a, **kw)
            return func

        try:
            if kwargs.get("env") is not None:
                os.environ.clear()
                os.environ.update(kwargs["env"])
            if kwargs.get("cwd"):
                os.chdir(kwargs["cwd"])
            for name in [n for n, m in sys.modules.items() if _local(m)]:
                del sys.modules[name]
            sys.stdin, sys.stdout, sys.stderr = stdin, stdout, stderr
            atexit.register = register
            os.getpid = lambda: pid
            if _Clock.on:
                time.monotonic, time.sleep = _Clock.monotonic, _Clock.sleep
            if kwargs.get("timeout") is not None:
                time.sleep = _bounded(time.sleep, time.monotonic() + kwargs["timeout"])
            code, timed_out = 0, False
            try:
                if argv[1] == "-c":
                    sys.argv = ["-c", *argv[3:]]
                    sys.path.insert(0, "")
                    exec(compile(argv[2], "<string>", "exec"), {"__name__": "__main__", "__builtins__": builtins})
                else:
                    sys.argv = list(argv[1:])
                    sys.path.insert(0, os.path.dirname(os.path.abspath(argv[1])))
                    runpy.run_path(argv[1], run_name="__main__")
            except SystemExit as exc:
                code = _exit_code(exc, stderr)
            except _Timeout:
                timed_out = True
            except BaseException:  # noqa: BLE001 - an uncaught exception ends a process with 1
                traceback.print_exc(file=stderr)
                code = 1
            for func, a, kw in [] if timed_out else reversed(hooks):
                try:
                    func(*a, **kw)
                except Exception:  # noqa: BLE001 - atexit prints and continues
                    traceback.print_exc(file=stderr)
            out, err = stdout.value(), stderr.value()
        finally:
            atexit.register = real_register
            os.getpid = REAL_GETPID
            _restore(saved)
    if timed_out:
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"], out, err)
    return _result(argv, code, out, err, kwargs)


def _bounded(sleep, deadline):
    """A sleep that ends the run, as the caller's kill would, once it passes `deadline`."""
    def bounded(seconds):
        if time.monotonic() + seconds >= deadline:
            sleep(max(0.0, deadline - time.monotonic()))
            raise _Timeout()
        sleep(seconds)
    return bounded


def _fake_source():
    global _fake_code
    if _fake_code is None:
        from tests import fake_herdr
        _fake_code = compile(fake_herdr.FAKE_SRC, "<fake herdr>", "exec")
    return _fake_code


def _run_fake(argv, kwargs):
    binary = argv[0]
    if not os.access(binary, os.X_OK):
        raise PermissionError(13, "Permission denied", binary)
    timeout = kwargs.get("timeout")
    deadline = None if timeout is None else time.monotonic() + timeout

    def fake_sleep(seconds):
        if deadline is not None and time.monotonic() + seconds > deadline:
            time.sleep(max(0.0, deadline - time.monotonic()))
            raise _Timeout()
        time.sleep(seconds)

    with _lock:
        saved_env, saved_argv = dict(os.environ), sys.argv
        saved_streams = (sys.stdout, sys.stderr)
        stdout, stderr = _Stream(), _Stream()
        try:
            if kwargs.get("env") is not None:
                os.environ.clear()
                os.environ.update(kwargs["env"])
            sys.argv = [binary, *argv[1:]]
            sys.stdout, sys.stderr = stdout, stderr
            code = 0
            try:
                exec(_fake_source(), {"__name__": "__main__", "_fake_sleep": fake_sleep})
            except SystemExit as exc:
                code = _exit_code(exc, stderr)
            except _Timeout:
                raise subprocess.TimeoutExpired(argv, timeout) from None
            out, err = stdout.value(), stderr.value()
        finally:
            sys.stdout, sys.stderr = saved_streams
            sys.argv = saved_argv
            os.environ.clear()
            os.environ.update(saved_env)
    return _result(argv, code, out, err, kwargs)


def _fake_binary(head, env) -> str | None:
    if not isinstance(head, (str, os.PathLike)):
        return None
    head = os.fspath(head)
    if os.sep not in head:
        found = shutil.which(head, path=(env if env is not None else os.environ).get("PATH"))
        head = found or head
    return head if head in FAKE_BINS else None


def route(args, *rest, **kwargs):
    if rest or kwargs.get("shell") or not isinstance(args, (list, tuple)) or not args:
        return REAL_RUN(args, *rest, **kwargs)
    argv = [os.fspath(a) if isinstance(a, os.PathLike) else a for a in args]
    fake = _fake_binary(argv[0], kwargs.get("env"))
    if fake is not None:
        return _run_fake([fake, *argv[1:]], kwargs)
    if argv[0] == sys.executable and len(argv) >= 2:
        if argv[1] == "-c" and len(argv) >= 3 and "os._exit" not in argv[2] and "signal" not in argv[2]:
            return _run_python(argv, kwargs)
        if isinstance(argv[1], str) and argv[1].endswith(".py") and argv[1].startswith(LOCAL):
            return _run_python(argv, kwargs)
    return REAL_RUN(args, *rest, **kwargs)
