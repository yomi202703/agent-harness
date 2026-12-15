#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import fcntl
import json
import os
from pathlib import Path
import sys
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))
import investigation_lock
import process_reader
import run_marks

VARIABLE = "AGENT_HARNESS_WORK"
RECORDED = "work_mark"
EXPLORE = Path("_dev/explore")
LANE_DIRECTORY = "agent-harness-work"
AGENT_GONE_SECONDS = 15.0


class Ending(RuntimeError):
    pass


class Work(NamedTuple):
    kind: str
    name: str
    root: Path
    path: Path
    value: str | None

    def as_json(self) -> dict:
        return dict(kind=self.kind, name=self.name, root=str(self.root), path=str(self.path), value=self.value)

    @staticmethod
    def from_json(data: dict) -> "Work":
        return Work(data["kind"], data["name"], Path(data["root"]), Path(data["path"]), data.get("value"))


def investigation_value(name: str, started_at: str) -> str:
    return f"investigation:{name}:{started_at}"


def lane_value(lane: str) -> str:
    return f"lane:{lane}"


def investigation_directory(root, name: str) -> Path:
    return Path(root) / EXPLORE / name


def investigation_work(root, name: str) -> Work:
    directory = investigation_directory(root, name)
    try:
        status = json.loads((directory / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        status = {}
    value = status.get(RECORDED) if isinstance(status, dict) else None
    return Work("investigation", name, Path(root), directory, value if isinstance(value, str) and value else None)


def lane_work(root, lane: str, worktree) -> Work:
    return Work("lane", lane, Path(root), Path(worktree), lane_value(lane))


def fixed_value(status: dict, name: str) -> str | None:
    if isinstance(status.get(RECORDED), str) and status[RECORDED]:
        return status[RECORDED]
    if isinstance(status.get("started_at"), str) and status["started_at"]:
        return investigation_value(name, status["started_at"])
    return None


def record_investigation(root, name: str) -> Work:
    directory = investigation_directory(root, name)
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(investigation_lock.locked(directory))
        except FileNotFoundError as error:
            raise Ending(f"investigation {name} has no directory: {directory}") from error
        path = directory / "status.json"
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Work("investigation", name, Path(root), directory, None)
        value = fixed_value(status, name)
        if value and status.get(RECORDED) != value:
            status[RECORDED] = value
            temporary = path.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(path)
        return Work("investigation", name, Path(root), directory, value)



def lane_files(work: Work) -> tuple[Path, Path]:
    import records
    common = records.common_dir(work.root)
    if common is None:
        raise Ending(f"{work.root} has no git directory to hold the marker of lane {work.name}")
    directory = common / LANE_DIRECTORY
    return directory / f"{work.name}.ending", directory / f"{work.name}.lock"


def marker(work: Work) -> Path:
    if work.kind == "investigation":
        return work.path / investigation_lock.ENDING
    return lane_files(work)[0]


@contextlib.contextmanager
def held(work: Work):
    if work.kind == "investigation":
        with contextlib.ExitStack() as stack:
            try:
                stack.enter_context(investigation_lock.locked(work.path))
            except FileNotFoundError as error:
                raise Ending(f"{work.kind} {work.name} has no path: {work.path}") from error
            yield
        return
    _, lock = lane_files(work)
    lock.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def refuse_when_over(work: Work) -> None:
    if marker(work).exists():
        raise Ending(f"{work.kind} {work.name} is ending, so no agent of it is started")
    if not work.path.is_dir():
        raise Ending(f"{work.kind} {work.name} has no path left ({work.path}), so no agent of it is started")


def admit(work: Work) -> None:
    with held(work):
        refuse_when_over(work)


@contextlib.contextmanager
def launching(work: Work):
    with held(work):
        refuse_when_over(work)
        yield


def begin_ending(work: Work) -> None:
    try:
        with held(work):
            path = marker(work)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
    except Ending:
        if work.kind == "lane":
            raise



def codex_arguments(value: str) -> list[str]:
    return ["-c", f"shell_environment_policy.set.{VARIABLE}={json.dumps(value)}"]


def launch_argv(kind: str, executable: str, agent_argv: list, value: str | None, line: str) -> list[str]:
    if not value:
        return [executable, *agent_argv, line]
    if kind == "codex":
        return [executable, *agent_argv, *codex_arguments(value), line]
    return ["env", f"{VARIABLE}={value}", executable, *agent_argv, line]


def without_mark(start: dict) -> dict:
    fields = dict(start)
    if isinstance(fields.get("env"), dict):
        fields["env"] = {key: value for key, value in fields["env"].items() if key != VARIABLE}
    config = fields.get("codex_config")
    if isinstance(config, dict):
        config = json.loads(json.dumps(config))
        policy = config.get("shell_environment_policy")
        if isinstance(policy, dict) and isinstance(policy.get("set"), dict):
            policy["set"].pop(VARIABLE, None)
            if not policy["set"]:
                policy.pop("set")
            if not policy:
                config.pop("shell_environment_policy")
        fields["codex_config"] = config
    argv = fields.get("herdr_argv")
    if isinstance(argv, list):
        kept, index = [], 0
        while index < len(argv):
            if argv[index] == "-c" and index + 1 < len(argv) and isinstance(argv[index + 1], str) \
                    and argv[index + 1].startswith(f"shell_environment_policy.set.{VARIABLE}="):
                index += 2
                continue
            kept.append(argv[index])
            index += 1
        fields["herdr_argv"] = kept
    return fields



class Ended(NamedTuple):
    ended: list
    left: list
    problems: list


def processes() -> process_reader.Processes:
    return process_reader.Processes(VARIABLE)


def of_work(value: str):
    def chosen(process, read) -> bool:
        return process.readable and process.mark == value
    return chosen


def mark_in_own_environment(value: str, environ=None) -> bool:
    return (os.environ if environ is None else environ).get(VARIABLE) == value


def sweep(value: str, reader=None, *, environ=None, **options) -> Ended:
    if mark_in_own_environment(value, environ):
        return Ended([], [], [f"the process running this removal carries the mark of the work "
                                  f"({VARIABLE}), so it neither sweeps nor removes: run it from outside the work"])
    reader = reader or processes()
    own = os.getpid()
    chosen = of_work(value)
    outcome = run_marks.sweep(chosen, reader, own=own, **options)
    again = (run_marks.choose(reader.all(), chosen, reader.read, own) if outcome.ended or outcome.stuck else [])
    left = {process.pid: process for process in [*outcome.stuck, *again]}
    problems = []
    if left:
        problems.append("processes of the work could not be ended: "
                        + "; ".join(run_marks.describe(process) for process in left.values()))
    return Ended(outcome.ended, list(left.values()), problems)


def report(work: Work, outcome: Ended) -> None:
    for line in run_marks.report_lines(run_marks.Outcome(outcome.ended, outcome.left, []), []):
        print(f"stray-proc: {work.kind} {work.name}: {line.strip()}", file=sys.stderr)


def end_processes(work: Work) -> list[str]:
    if not work.value:
        return []
    outcome = sweep(work.value)
    report(work, outcome)
    return outcome.problems



def hosted_agents(work: Work, rpc) -> list[dict] | None:
    try:
        listed = rpc({"op": "agent_list"}, timeout=30)["agents"]
    except (OSError, ValueError, KeyError):
        return None
    key = "investigation" if work.kind == "investigation" else "lane"
    found = []
    for agent in listed:
        harness = agent.get("harness") or {}
        if harness.get(key) == work.name and agent.get("status") != "closed" \
                and Path(harness.get("repository") or work.root).resolve() == Path(work.root).resolve():
            found.append(agent)
    return found


def close_hosted(work: Work) -> list[str]:
    import time
    root = str(HERE.parent)
    if root not in sys.path:
        sys.path.append(root)
    from harness.supervisor import supervisor
    rpc = supervisor.rpc
    agents = hosted_agents(work, rpc)
    if not agents:
        return []
    problems = []
    for agent in agents:
        try:
            rpc({"op": "agent_close", "id": agent["id"]}, timeout=90)
        except (OSError, ValueError, KeyError) as error:
            problems.append(f"hosted agent {agent['id']} was not closed: {error}")
    until = time.monotonic() + AGENT_GONE_SECONDS
    while True:
        try:
            now = {a["id"]: a for a in rpc({"op": "agent_list"}, timeout=30)["agents"]}
        except (OSError, ValueError, KeyError) as error:
            return problems + [f"hosted agents were not seen gone: {error}"]
        alive = [a["id"] for a in agents if a["id"] in now
                 and (now[a["id"]].get("host_alive") or now[a["id"]].get("status") != "closed")]
        if not alive:
            return problems
        if time.monotonic() >= until:
            return problems + [f"hosted agent {identity} is not seen gone" for identity in alive]
        time.sleep(0.2)


def ledger_entries(paths) -> list[dict]:
    found = []
    for path in dict.fromkeys(str(each) for each in paths):
        try:
            found += [entry for entry in json.loads(Path(path).read_text(encoding="utf-8")).get("created", [])
                      if isinstance(entry, dict)]
        except (OSError, ValueError, AttributeError):
            continue
    return found


def lane_ledgers(main, lane: str) -> list[Path]:
    import records
    common = records.common_dir(Path(main))
    index = None if common is None else common / "herdr-ops" / "lane-runs" / f"{lane}.txt"
    if index is None or not index.is_file():
        return []
    return [Path(line) for line in dict.fromkeys(index.read_text(encoding="utf-8").splitlines()) if line.strip()]


def agents_ended(work: Work, ledgers) -> list[str]:
    return close_hosted(work) + agent_pids_gone(ledger_entries(ledgers))


def agent_pids_gone(entries, reader=None, *, seconds: float = AGENT_GONE_SECONDS) -> list[str]:
    import time
    reader = reader or processes()
    wanted = [(entry.get("start_pid"), entry.get("submitted_epoch"), entry.get("name"), entry.get("launch_line"))
              for entry in entries if isinstance(entry, dict) and isinstance(entry.get("start_pid"), int)]
    until = time.monotonic() + seconds
    while True:
        there = []
        for pid, submitted, name, line in wanted:
            process = reader.read(pid)
            if process is None or process.zombie:
                continue
            if submitted is not None and process.start is not None and process.start < float(submitted) - 5:
                continue
            if line and process.command and line not in process.command[1:]:
                continue
            there.append(f"the agent {name} (pid {pid}) is not seen gone")
        if not there or time.monotonic() >= until:
            return there
        time.sleep(0.2)
