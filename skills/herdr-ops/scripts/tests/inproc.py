"""Run the scripts and the fake herdr inside the test process.

Most of this suite's time used to go to starting Python: every script call,
every fake-herdr call and every child script that round.py starts is a new
interpreter (t-ah-20261010-145705). `route` stands in for `subprocess.run` and
takes three call shapes in process, so that a test body is unchanged:

- `[python, <script>.py, *args]` and `[python, "-c", <launcher>, *args]`: the
  script runs as `__main__` with the import state of a fresh interpreter.
  `sys.modules` holds only what a fresh interpreter starts with, standard
  extension modules, and the pinned standard packages below; everything else
  (every herdr-ops and codex-ops module, every other standard module, test
  and third-party modules) is imported anew from `sys.path` and `sys.meta_path`
  as a fresh interpreter sets them: the script's directory (or "" for -c),
  the run's PYTHONPATH and the interpreter's own entries. The module dicts and
  class dicts of the modules kept shared are restored after the run, so a
  mutation such as a patched `subprocess.run` or a class attribute set on a
  shared type ends with the run, as it would with the process. Environment,
  argv, cwd, `os.getpid` (a distinct pid per run, which detail file names
  carry) and `atexit` hooks (run at the run's end) are set for the run and
  restored after it. stdin, stdout and stderr have the encoding and error
  handler a real interpreter picks under the run's environment
  (PYTHONIOENCODING, PYTHONUTF8, locale variables). `SystemExit` becomes the
  exit code and an uncaught exception a traceback on stderr with exit 1.
- `[<fake herdr>, *args]`: the fake's own source runs in process; a fake
  binary without its execute bit raises `PermissionError`, as exec would.

A caller's timeout ends the run wherever it blocks, as the caller's kill of
the process would: a watchdog thread signals the main thread at the deadline
(and again every 20 ms until the run unwinds), which interrupts sleeps, Event,
Condition, queue and lock waits, select and busy polling alike, and the run
raises `TimeoutExpired`. A call with a timeout from any thread but the main
thread, whose waits a signal cannot interrupt, goes to a real process.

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

import _thread
import atexit
import builtins
import importlib.machinery
import io
import itertools
import json
import logging  # noqa: F401 - pinned: imported once here, see _PINNED
import os
import random  # noqa: F401 - pinned: imported once here, see _PINNED
import runpy
import shutil
import signal
import subprocess
import sys
import sysconfig
import threading
import time
import traceback
import types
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
FAKE_SRC: str | None = None  # set by tests/fake_herdr.py
# Standard packages kept shared rather than imported per run: subprocess
# carries the router, and a fresh import of the others registers fork or exit
# hooks for the whole test process (os.register_at_fork, threading._register_atexit).
_PINNED = ("subprocess", "threading", "random", "logging", "concurrent", "asyncio", "multiprocessing")
_STDLIB = tuple({os.path.realpath(sysconfig.get_paths()[k]) + os.sep for k in ("stdlib", "platstdlib")})
_EXTENSION = tuple(importlib.machinery.EXTENSION_SUFFIXES)
_HEAPTYPE = 1 << 9
# Interpreter settings that decide the encoding and error handler of stdio.
_STDIO_KEYS = ("PYTHONIOENCODING", "PYTHONUTF8", "PYTHONCOERCECLOCALE", "LC_ALL", "LC_CTYPE", "LANG")
_TIMER_SIGNAL = signal.SIGUSR2
_MAIN = threading.main_thread().ident
_pids = itertools.count(900001)
_fake_code = None
_lock = threading.RLock()
_fresh_state: dict | None = None
_stdio: dict = {}
_share_cache: dict = {}
_class_cache: dict = {}
_armed: list = []
_masked = 0
_send_lock = threading.Lock()
_handler_installed = False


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


class _Timeout(BaseException):
    """A caller's timeout, raised wherever the run is: no handler catches it."""

    def __init__(self, deadline):
        super().__init__()
        self.deadline = deadline


class _Deadline:
    """A caller's timeout; a watchdog signals the main thread once it passes."""

    def __init__(self, seconds: float):
        self.at = REAL_MONOTONIC() + seconds
        self.live = True
        self.gate = _thread.allocate_lock()
        self.gate.acquire()
        _thread.start_new_thread(self._watch, ())

    def _watch(self):
        remaining = self.at - REAL_MONOTONIC()
        if remaining > 0 and self.gate.acquire(timeout=min(remaining, threading.TIMEOUT_MAX)):
            return
        while True:
            with _send_lock:
                if not self.live:
                    return
                signal.pthread_kill(_MAIN, _TIMER_SIGNAL)
            if self.gate.acquire(timeout=0.02):
                return

    def disarm(self):
        with _send_lock:
            self.live = False
        self.gate.release()


def _on_timer(signum, frame):
    if _masked:
        return
    now = REAL_MONOTONIC()
    for deadline in _armed:  # the outermost first: its kill takes the inner runs with it
        if deadline.live and now >= deadline.at:
            raise _Timeout(deadline)


class _Masked:
    """Bookkeeping that a timeout must not interrupt; the watchdog signals again."""

    def __enter__(self):
        global _masked
        _masked += 1

    def __exit__(self, *exc):
        global _masked
        _masked -= 1


def _arm(timeout):
    global _handler_installed
    if timeout is None:
        return None
    if not _handler_installed:
        signal.signal(_TIMER_SIGNAL, _on_timer)
        _handler_installed = True
    deadline = _Deadline(timeout)
    _armed.append(deadline)
    return deadline


def _disarm(deadline):
    if deadline is not None:
        with _Masked():
            deadline.disarm()
            _armed.remove(deadline)


def _stdio_config(env) -> list:
    """The (encoding, errors) of stdin, stdout and stderr a real interpreter picks under `env`."""
    key = tuple(env.get(k) for k in _STDIO_KEYS)
    if key not in _stdio:
        probe_env = {k: v for k, v in os.environ.items() if k not in _STDIO_KEYS}
        probe_env.update({k: v for k, v in zip(_STDIO_KEYS, key) if v is not None})
        out = REAL_RUN([sys.executable, "-c", "import sys, json; print(json.dumps("
                        "[[s.encoding, s.errors] for s in (sys.stdin, sys.stdout, sys.stderr)]))"],
                       env=probe_env, stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
        _stdio[key] = json.loads(out)
    return _stdio[key]


class _Stream(io.TextIOWrapper):
    """A pipe-like text stream whose bytes survive closing."""

    def __init__(self, data: bytes = b"", encoding: str = "utf-8", errors: str = "strict"):
        self.raw_bytes = io.BytesIO(data)
        super().__init__(self.raw_bytes, encoding=encoding, errors=errors, write_through=True)

    def close(self):
        self.flush()

    def value(self) -> bytes:
        self.flush()
        return self.raw_bytes.getvalue()


def _streams(env, data: bytes):
    (ie, ir), (oe, orr), (ee, er) = _stdio_config(env)
    return _Stream(data, ie, ir), _Stream(b"", oe, orr), _Stream(b"", ee, er)


def _finder_name(finder) -> str:
    kind = finder if isinstance(finder, type) else type(finder)
    return f"{kind.__module__}.{kind.__qualname__}"


def _fresh() -> dict:
    """What a fresh interpreter of this executable starts with: modules, path, finders."""
    global _fresh_state
    if _fresh_state is None:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONSAFEPATH")}
        out = REAL_RUN([sys.executable, "-c", (
            "import sys\nmodules = sorted(sys.modules)\nimport json\n"
            "name = lambda f: (f if isinstance(f, type) else type(f)).__module__ + '.' + "
            "(f if isinstance(f, type) else type(f)).__qualname__\n"
            "print(json.dumps({'modules': modules, 'path': sys.path[1:], "
            "'meta_path': [name(f) for f in sys.meta_path]}))")],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
        state = json.loads(out)
        state["modules"] = set(state["modules"])
        state["meta_path"] = set(state["meta_path"])
        _fresh_state = state
    return _fresh_state


def _shared(name: str, module) -> bool:
    """Kept across a run: a fresh interpreter's own modules, standard extensions, pinned packages."""
    if name in _fresh()["modules"]:
        return True
    key = (name, getattr(module, "__file__", None))
    hit = _share_cache.get(key)
    if hit is None:
        if key[1] is None:
            hit = name in sys.builtin_module_names
        else:
            real = os.path.realpath(key[1])
            hit = (real.startswith(_STDLIB) and os.sep + "site-packages" + os.sep not in real
                   and (real.endswith(_EXTENSION) or name.split(".")[0] in _PINNED))
        _share_cache[key] = hit
    return hit


def _classes(name: str, module) -> list:
    cached = _class_cache.get(name)
    if cached is None or cached[0] is not module:
        found = [v for v in list(vars(module).values())
                 if isinstance(v, type) and v.__flags__ & _HEAPTYPE and getattr(v, "__module__", None) == name]
        cached = _class_cache[name] = (module, found)
    return cached[1]


def _run_path(argv, env) -> list:
    if argv[1] == "-c":
        first = [] if env.get("PYTHONSAFEPATH") else [""]
    else:
        first = [] if env.get("PYTHONSAFEPATH") else [os.path.dirname(os.path.realpath(argv[1]))]
    extra = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
    return [*first, *extra, *_fresh()["path"]]


def _snapshot():
    shared = [(n, m) for n, m in sys.modules.items() if _shared(n, m)]
    return {
        "environ": dict(os.environ),
        "argv": sys.argv,
        "path": list(sys.path),
        "meta_path": list(sys.meta_path),
        "streams": (sys.stdin, sys.stdout, sys.stderr),
        "cwd": os.getcwd(),
        "modules": dict(sys.modules),
        "shared": [(m, dict(vars(m)), [(c, dict(vars(c))) for c in _classes(n, m)]) for n, m in shared],
    }


def _put_back(target, values: dict, current):
    for key in [k for k in current if k not in values]:
        try:
            delattr(target, key)
        except (AttributeError, TypeError):
            pass
    for key, value in values.items():
        if current.get(key, object()) is not value:
            try:
                setattr(target, key, value)
            except (AttributeError, TypeError):
                pass


def _restore(saved):
    sys.modules.clear()
    sys.modules.update(saved["modules"])
    for module, values, classes in saved["shared"]:
        if vars(module) != values:
            _put_back(module, values, vars(module))
        for cls, cvalues in classes:
            if vars(cls) != cvalues:
                _put_back(cls, cvalues, vars(cls))
    sys.argv = saved["argv"]
    sys.path[:] = saved["path"]
    sys.meta_path[:] = saved["meta_path"]
    sys.stdin, sys.stdout, sys.stderr = saved["streams"]
    os.chdir(saved["cwd"])
    os.environ.clear()
    os.environ.update(saved["environ"])


def _result(argv, code, out, err, kwargs):
    text = kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding") or kwargs.get("errors")
    captured = kwargs.get("capture_output") or kwargs.get("stdout") is subprocess.PIPE
    if text:
        encoding = kwargs.get("encoding") or subprocess._text_encoding()
        errors = kwargs.get("errors") or "strict"
        out, err = (b.decode(encoding, errors).replace("\r\n", "\n").replace("\r", "\n") for b in (out, err))
    if not captured:
        target = sys.stdout
        target.write(out if text else out.decode("utf-8", "replace"))
        out = err = None
    done = subprocess.CompletedProcess(argv, code, out, err)
    if kwargs.get("check") and code:
        raise subprocess.CalledProcessError(code, argv, out, err)
    return done


def _input(kwargs) -> bytes:
    data = kwargs.get("input")
    if isinstance(data, str):
        data = data.encode(kwargs.get("encoding") or subprocess._text_encoding(), kwargs.get("errors") or "strict")
    return data or b""


def _exit_code(exc: SystemExit, stderr) -> int:
    if exc.code is None:
        return 0
    if isinstance(exc.code, int):
        return exc.code
    print(exc.code, file=stderr)
    return 1


def _execute(argv, stderr) -> int:
    """Run the script as `__main__`; the exit code a process would end with."""
    try:
        if argv[1] == "-c":
            sys.argv = ["-c", *argv[3:]]
            main = types.ModuleType("__main__")
            main.__builtins__ = builtins
            sys.modules["__main__"] = main
            exec(compile(argv[2], "<string>", "exec"), vars(main))
        else:
            sys.argv = list(argv[1:])
            runpy.run_path(argv[1], run_name="__main__")
    except SystemExit as exc:
        return _exit_code(exc, stderr)
    except _Timeout:
        raise
    except BaseException:  # noqa: BLE001 - an uncaught exception ends a process with 1
        traceback.print_exc(file=stderr)
        return 1
    return 0


def _run_python(argv, kwargs):
    """`python <script> args` or `python -c <code> args`, as a fresh process would."""
    timeout = kwargs.get("timeout")
    with _lock:
        with _Masked():
            saved = _snapshot()
            env = kwargs["env"] if kwargs.get("env") is not None else dict(os.environ)
            stdin, stdout, stderr = _streams(env, _input(kwargs))
            hooks = []
            real_register = atexit.register
            pid = next(_pids)
            fresh = _fresh()

            def register(func, *a, **kw):
                hooks.append((func, a, kw))
                return func

        code, timed_out, deadline = 0, False, None
        try:
            with _Masked():
                if kwargs.get("env") is not None:
                    os.environ.clear()
                    os.environ.update(kwargs["env"])
                if kwargs.get("cwd"):
                    os.chdir(kwargs["cwd"])
                for name in [n for n, m in sys.modules.items() if not _shared(n, m)]:
                    del sys.modules[name]
                sys.path[:] = _run_path(argv, env)
                sys.meta_path[:] = [f for f in sys.meta_path if _finder_name(f) in fresh["meta_path"]]
                sys.stdin, sys.stdout, sys.stderr = stdin, stdout, stderr
                atexit.register = register
                os.getpid = lambda: pid
                if _Clock.on:
                    time.monotonic, time.sleep = _Clock.monotonic, _Clock.sleep
                deadline = _arm(timeout)
                if deadline is not None and _Clock.on:
                    time.sleep = _bounded(time.sleep, time.monotonic() + timeout, deadline)
            try:
                code = _execute(argv, stderr)
                for func, a, kw in reversed(hooks):
                    try:
                        func(*a, **kw)
                    except Exception:  # noqa: BLE001 - atexit prints and continues
                        traceback.print_exc(file=stderr)
            finally:
                _disarm(deadline)
        except _Timeout as exc:
            if exc.deadline is not deadline:
                raise
            timed_out = True
        finally:
            with _Masked():
                atexit.register = real_register
                os.getpid = REAL_GETPID
                _restore(saved)
        out, err = stdout.value(), stderr.value()
    if timed_out:
        raise subprocess.TimeoutExpired(argv, timeout, out, err)
    return _result(argv, code, out, err, kwargs)


def _bounded(sleep, at, deadline):
    """A virtual sleep that ends the run, as the caller's kill would, once it passes `at`."""
    def bounded(seconds):
        if time.monotonic() + seconds >= at:
            sleep(max(0.0, at - time.monotonic()))
            raise _Timeout(deadline)
        sleep(seconds)
    return bounded


def _fake_source():
    global _fake_code
    if _fake_code is None:
        _fake_code = compile(FAKE_SRC, "<fake herdr>", "exec")
    return _fake_code


def _run_fake(argv, kwargs):
    binary = argv[0]
    if not os.access(binary, os.X_OK):
        raise PermissionError(13, "Permission denied", binary)
    timeout = kwargs.get("timeout")
    with _lock:
        with _Masked():
            saved_env, saved_argv = dict(os.environ), sys.argv
            saved_streams = (sys.stdout, sys.stderr)
            env = kwargs["env"] if kwargs.get("env") is not None else saved_env
            _, stdout, stderr = _streams(env, b"")
        deadline, code, timed_out = None, 0, False
        try:
            with _Masked():
                if kwargs.get("env") is not None:
                    os.environ.clear()
                    os.environ.update(kwargs["env"])
                sys.argv = [binary, *argv[1:]]
                sys.stdout, sys.stderr = stdout, stderr
                deadline = _arm(timeout)
                at = None if timeout is None else time.monotonic() + timeout

            def fake_sleep(seconds):
                if at is not None and time.monotonic() + seconds > at:
                    time.sleep(max(0.0, at - time.monotonic()))
                    raise _Timeout(deadline)
                time.sleep(seconds)

            try:
                try:
                    exec(_fake_source(), {"__name__": "__main__", "_fake_sleep": fake_sleep})
                except SystemExit as exc:
                    code = _exit_code(exc, stderr)
            finally:
                _disarm(deadline)
        except _Timeout as exc:
            if exc.deadline is not deadline:
                raise
            timed_out = True
        finally:
            with _Masked():
                sys.stdout, sys.stderr = saved_streams
                sys.argv = saved_argv
                os.environ.clear()
                os.environ.update(saved_env)
        out, err = stdout.value(), stderr.value()
    if timed_out:
        raise subprocess.TimeoutExpired(argv, timeout)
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
    if kwargs.get("timeout") is not None and threading.get_ident() != _MAIN:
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
