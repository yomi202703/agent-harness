#!/usr/bin/env python3
"""Which processes a test run or a runner left behind, and ending them
(docs/specs/test-leftover.md Scope 1 and 4).

An owner is a pytest run or a runner. It puts into the environment of what it starts one variable, MARK,
whose values name the owners as `pid:start:identifier`. A process belongs to an owner only when its
environment holds that owner's value among them; a command line, a working directory or a path never
ends a process and only helps name one in a report."""
from __future__ import annotations

import contextlib
import fcntl
import os
from pathlib import Path
import pwd
import signal
import sys
import time
from typing import NamedTuple
import uuid

sys.path.append(str(Path(__file__).resolve().parent))
import process_reader

ROOT = Path(__file__).resolve().parents[1]
MARK = "AGENT_HARNESS_RUN_OWNERS"
SEPARATOR = ";"
TERM_SECONDS = 5.0
KILL_SECONDS = 5.0
KILL_ROUNDS = 3
LOCK_SECONDS = 60.0
LOOK_SECONDS = 0.05
COMMAND_SHOWN = 300


class Outcome(NamedTuple):
    ended: list
    stuck: list
    unread: list


def processes() -> process_reader.Processes:
    return process_reader.Processes(MARK)


def values(mark: str | None) -> list[str]:
    return [value for value in (mark or "").split(SEPARATOR) if value]


def added(mark: str | None, value: str) -> str:
    return SEPARATOR.join([*values(mark), value])


def new_value(reader=None, pid: int | None = None) -> str:
    reader = reader or processes()
    pid = os.getpid() if pid is None else pid
    return f"{pid}:{reader.read(pid).start!r}:{uuid.uuid4().hex}"


def owner_of(value: str) -> tuple[int, float] | None:
    parts = value.split(":")
    if len(parts) != 3 or not parts[2]:
        return None
    try:
        return int(parts[0]), float(parts[1])
    except ValueError:
        return None


def over(value: str, read) -> bool:
    """No process has the owner's pid with the owner's start time. A value that names no owner, and an
    owner whose pid is held by a process whose start cannot be read, are not over."""
    owner = owner_of(value)
    if owner is None:
        return False
    holder = read(owner[0])
    if holder is None:
        return True
    return holder.start is not None and holder.start != owner[1]


def of_owner(value: str):
    def chosen(process, read) -> bool:
        return process.readable and value in values(process.mark)
    return chosen


def of_owners_over(process, read) -> bool:
    return process.readable and any(over(value, read) for value in values(process.mark))


def ancestry(pid: int, read) -> set[int]:
    """PID and the processes above it, which no sweep ends."""
    found = set()
    while pid and pid > 1 and pid not in found:
        found.add(pid)
        process = read(pid)
        pid = process.parent if process else None
    return found


def choose(listed, select, read, own: int) -> list:
    spared = ancestry(own, read)
    return [process for process in listed if process.pid not in spared and select(process, read)]


@contextlib.contextmanager
def one_sweep_at_a_time(seconds: float = LOCK_SECONDS):
    """A lock that writes nothing: on the directory of the user's account, which every run shares whatever
    HOME it is given. A sweep that cannot take it in time goes on, since it confirms before each signal."""
    directory = os.open(pwd.getpwuid(os.getuid()).pw_dir, os.O_RDONLY)
    try:
        until = time.monotonic() + seconds
        while True:
            try:
                fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    break
                time.sleep(LOOK_SECONDS)
        yield
    finally:
        os.close(directory)


def reap(process) -> None:
    if process.parent == os.getpid():
        with contextlib.suppress(ChildProcessError):
            os.waitpid(process.pid, os.WNOHANG)


def still_there(process, reader):
    """The process as it is now when it is still the same one, or None."""
    now = reader.read(process.pid)
    return now if now is not None and now.start == process.start else None


def wait_gone(targets, reader, seconds: float) -> None:
    until = time.monotonic() + seconds
    while targets:
        for process in targets:
            reap(process)
        targets = [process for process in targets if still_there(process, reader)]
        if not targets or time.monotonic() >= until:
            return
        time.sleep(LOOK_SECONDS)


def sweep(select, reader=None, *, own: int | None = None, send=os.kill, term_seconds: float = TERM_SECONDS,
          kill_seconds: float = KILL_SECONDS, lock=one_sweep_at_a_time, listed=None) -> Outcome:
    """End every process SELECT chooses: confirm, SIGTERM, wait, list and confirm again, SIGKILL what is
    left, confirm it is gone. LISTED is the processes as the caller has just listed them, when it has."""
    reader = reader or processes()
    own = os.getpid() if own is None else own
    listed = reader.all() if listed is None else listed
    unread = [process for process in listed if not process.readable and process.pid != own]
    if not choose(listed, select, reader.read, own):
        return Outcome([], [], unread)
    seen = {}

    def signal_each(found, number):
        for process in found:
            now = still_there(process, reader)
            if now is None or now.zombie or not select(now, reader.read):
                continue
            seen[(process.pid, process.start)] = now
            # A process that cannot be signalled is found still there below and reported.
            with contextlib.suppress(ProcessLookupError, PermissionError):
                send(process.pid, number)

    with lock():
        first = choose(reader.all(), select, reader.read, own)
        signal_each(first, signal.SIGTERM)
        wait_gone(list(seen.values()), reader, term_seconds)
        for _ in range(KILL_ROUNDS):
            left = choose(reader.all(), select, reader.read, own)
            if not left:
                break
            signal_each(left, signal.SIGKILL)
            wait_gone(list(seen.values()), reader, kill_seconds)
    ended, stuck = [], []
    for key, process in seen.items():
        reap(process)
        now = still_there(process, reader)
        if now is None:
            ended.append(process)
        else:
            stuck.append(process._replace(zombie=now.zombie))
    return Outcome(ended, stuck, unread)


def left_unread(unread, *, since: float, under=(), group: int | None = None) -> list:
    """Of the processes whose environment was not read, the ones a report names: started since SINCE and
    either in the command's process group or left without their starter in a directory of the run. This
    chooses what is named, never what is ended."""
    roots = [Path(path).resolve() for path in under]

    def inside(cwd):
        return bool(cwd) and any(Path(cwd).resolve().is_relative_to(root) for root in roots)

    return [process for process in unread
            if not process.zombie and process.start is not None and process.start >= since
            and ((group is not None and process.group == group) or (process.parent == 1 and inside(process.cwd)))]


def describe(process) -> str:
    command = " ".join(process.command)
    command = command[:COMMAND_SHOWN] + "..." if len(command) > COMMAND_SHOWN else command
    return (f"pid {process.pid}: {command or '(command line not read)'} "
            f"(working directory {process.cwd or 'not read'})")


def report_lines(outcome: Outcome, unread_named) -> list[str]:
    lines = [f"  ended: {describe(process)}" for process in outcome.ended]
    lines += [f"  could not be ended{' (zombie)' if process.zombie else ''}: {describe(process)}"
              for process in outcome.stuck]
    lines += [f"  environment not read, left running: {describe(process)}" for process in unread_named]
    return lines


def mark_command(env: dict) -> dict:
    """ENV with this process added as the owner of what one command starts."""
    try:
        return {**env, MARK: added(env.get(MARK), new_value())}
    except Exception as error:
        print(f"leftover processes: the command was not marked, so none it leaves is found: "
              f"{type(error).__name__}: {error}", file=sys.stderr)
        return env


def caller_session() -> dict | None:
    for variable, runtime in (("CLAUDE_CODE_SESSION_ID", "claude"), ("CODEX_THREAD_ID", "codex")):
        if os.environ.get(variable):
            return dict(session=os.environ[variable], runtime=runtime)
    return None


def tell_main(repository: str, text: str, session: dict | None) -> None:
    """Hand TEXT to the Supervisor for the main session; what cannot be handed over stays in this log."""
    who = session if session and session.get("session") else caller_session()
    if not who:
        print("leftover processes: no main session is known, so the above is kept in this log only",
              file=sys.stderr)
        return
    try:
        if str(ROOT) not in sys.path:
            sys.path.append(str(ROOT))
        from harness.supervisor import store
        store.hand_over(store.state_directory(), dict(
            kind="notice", repository=repository, text=text, session=who["session"],
            runtime=who.get("runtime") or "claude"))
    except Exception as error:
        print(f"leftover processes: the main session was not told, so the above is kept in this log only: "
              f"{type(error).__name__}: {error}", file=sys.stderr)


def end_command(env: dict, process, end_group, **told) -> None:
    """A runner that runs its command in a process group of its own, once the command has ended or is to be
    stopped. A command that ended has what it left swept and named first, and its group ended after, for
    what no mark reaches; one still running is stopped by its group first."""
    stopped = process.poll() is None
    if stopped:
        end_group()
    try:
        after_command(env, group=process.pid, **told)
    finally:
        if not stopped:
            end_group()


def after_command(env: dict, *, repository, runner: str, cwd, session=None, group: int | None = None) -> Outcome | None:
    """What every runner does once its command has ended: end what carries the mark `mark_command` gave
    it, and name each in the output and to the main session. The check's result is not changed."""
    own = values((env or {}).get(MARK))
    owner = owner_of(own[-1]) if own else None
    if owner is None or owner[0] != os.getpid():
        return None
    try:
        outcome = sweep(of_owner(own[-1]))
        named = left_unread(outcome.unread, since=owner[1], under=[cwd], group=group)
    except Exception as error:
        print(f"leftover processes of {runner} in {repository} were not swept: "
              f"{type(error).__name__}: {error}", file=sys.stderr)
        return None
    lines = report_lines(outcome, named)
    if not lines:
        return outcome
    text = "\n".join([f"The {runner} of the repository {repository} ran a check or test command that left "
                      "processes running. Make a row for this repository's tests.", *lines])
    print(text, file=sys.stderr)
    tell_main(str(repository), text, session)
    return outcome
