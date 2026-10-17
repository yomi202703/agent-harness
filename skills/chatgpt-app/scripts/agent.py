#!/usr/bin/env python3
"""Supported agent boundary: detached sends and bounded inspection."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import ask
from outcomes import format_outcome

HERE = Path(__file__).resolve().parent


def invocation_path(identity):
    # Reuse the strict opaque-id validation without touching attempt state.
    ask.attempt_file(identity)
    return Path(ask.ISSUED_PATH + ".invocations") / identity


def inspect(identity):
    directory = invocation_path(identity)
    with open(directory / "invocation.json", encoding="utf-8") as handle:
        result = json.load(handle)
    for name in ("stdout", "stderr"):
        try:
            result[name] = (directory / name).read_text(encoding="utf-8")
        except FileNotFoundError:
            result[name] = ""
    with ask.issued_lock():
        rows = [row for row in ask.attempts() if row.get("invocation_id") == identity]
        issued = ask.issued_ids()
    ids = result["stdout"].split()
    candidate = ids[0] if len(ids) == 1 else None
    result["issued_id"] = next((row["issued_id"] for row in reversed(rows)
                                if row.get("issued_id") in issued),
                               candidate if candidate in issued else None)
    result["attempts"] = rows
    result["owner_action_required"] = (
        any(ask.attempt_held(row) and (row.get("owner_action_required", False)
                                      or result.get("state") == "finished") for row in rows)
        if rows else result.get("exit_code") in (5, 9, 11)
        and result.get("reason") != "not_started")
    if result.get("exit_code"):
        context = rows[-1] if rows else {"reason": result.get("reason")}
        result["next"] = format_outcome(result["exit_code"], **context)
    return result


def worker(identity):
    """Supervisor survives the caller's shell; never retries a child."""
    directory = invocation_path(identity)
    with open(directory / "invocation.json", encoding="utf-8") as handle:
        record = json.load(handle)
    argv = record["argv"]
    remaining = int(ask.remaining(record["deadline"]))
    if remaining <= 0:
        record.update(state="finished", exit_code=5, reason="not_started")
        ask.durable_json(str(directory / "invocation.json"), record)
        return 5
    argv += ["--timeout", str(remaining)]
    env = dict(os.environ, CHATGPT_APP_INVOCATION_ID=identity,
               CHATGPT_APP_INVOCATION_DEADLINE=str(record["deadline"]))
    with open(directory / "stdout", "ab", buffering=0) as out, \
            open(directory / "stderr", "ab", buffering=0) as err:
        child = subprocess.Popen([sys.executable, str(HERE / "ask.py"), *argv],
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=err, env=env)
        record.update(state="running", child_pid=child.pid)
        ask.durable_json(str(directory / "invocation.json"), record)
        rc = child.wait()
    record.update(state="finished", exit_code=rc, finished_at=time.time())
    ask.durable_json(str(directory / "invocation.json"), record)
    return rc


def launch(argv, reply=False):
    """Snapshot a private prompt file before returning its durable invocation ref."""
    timeout = ask.DEFAULT_TIMEOUT
    if "--timeout" in argv:
        at = argv.index("--timeout")
        timeout = int(argv[at + 1])
        argv = argv[:at] + argv[at + 2:]
    if timeout <= 0:
        raise ValueError("--timeout must be positive")
    started = time.monotonic()
    identity = os.urandom(16).hex()
    directory = invocation_path(identity)
    directory.mkdir(mode=0o700, parents=True)
    with ask.SendClock(min(timeout, 300), started).bounded():
        # Parse only supported mutation flags. The existing CLI owns sending.
        options, positionals = [], []
        source = None
        takes_value = {"--effort", "--wait", "--max-instances", "--meta", "--prompt-file"}
        at = 0
        while at < len(argv):
            arg = argv[at]
            if arg in takes_value:
                value = argv[at + 1]
                if arg == "--prompt-file":
                    if source is not None:
                        raise ValueError("give the prompt once")
                    source, error = ask.read_prompt_file(value)
                    if error:
                        raise ValueError(error)
                else:
                    options += [arg, value]
                at += 2
            elif arg == "--no-grow":
                options.append(arg)
                at += 1
            elif arg.startswith("--"):
                raise ValueError(f"unsupported agent option {arg}")
            else:
                positionals.append(arg)
                at += 1
        prefix = []
        if not reply and positionals[:1] == ["reply"]:
            raise ValueError("the word reply is reserved; send that prompt by --prompt-file")
        if reply:
            if len(positionals) < 2:
                raise ValueError("reply needs an issued id")
            prefix, positionals = positionals[:2], positionals[2:]
        if source is not None and positionals or source is None and len(positionals) != 1:
            raise ValueError("give one prompt argument or --prompt-file PATH|-")
        prompt = source if source is not None else positionals[0]
        prompt_path = directory / "prompt"
        fd = os.open(prompt_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(prompt)
            handle.flush()
            os.fsync(handle.fileno())
        record = {"invocation_id": identity, "state": "starting", "created_at": time.time(),
                  "deadline": started + timeout,
                  "argv": prefix + options + ["--prompt-file", str(prompt_path)]}
        ask.durable_json(str(directory / "invocation.json"), record)
        for name in ("stdout", "stderr", "supervisor.log"):
            fd = os.open(directory / name, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
            os.close(fd)
        with open(directory / "supervisor.log", "ab", buffering=0) as log:
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                                        "_worker", identity], stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=log, start_new_session=True,
                                       close_fds=True)
        return {"invocation_id": identity, "supervisor_pid": process.pid,
                "record": str(directory / "invocation.json"),
                "inspect": f"agent.py invocation {identity}"}


def main(argv):
    if argv[:1] == ["_worker"] and len(argv) == 2:
        return worker(argv[1])
    if not argv:
        raise ValueError("use send, reply, fetch, invocation, attempt, status or instances")
    command = argv[0]
    if command == "invocation" and len(argv) == 2:
        with ask.SendClock(300).bounded():
            print(json.dumps(inspect(argv[1]), ensure_ascii=False))
        return 0
    # Plain read and render-check open the conversation in the visible viewer;
    # read --all does not.
    if command in ("signin", "show", "resolve-attempt", "render-check") or "--show" in argv \
            or command == "read" and "--all" not in argv:
        print("ERROR: this action belongs to the direct owner CLI", file=sys.stderr)
        print("NEXT: " + format_outcome(2, reason="owner_only"), file=sys.stderr)
        return 2
    if command == "repair":
        # Explicit read-only repair surface; never sends or bypasses managed isolation.
        repair = argv[1:]
        # ask.py keeps the last --port, so exactly one keeps the check below binding.
        if not repair or repair[0] not in ("status", "windows") or repair.count("--port") != 1:
            raise ValueError("repair supports status/windows --port MANAGED [--window ID]")
        port = int(repair[repair.index("--port") + 1])
        if port not in ask.MANAGED_PORTS:
            raise ValueError("repair port must be managed")
        with ask.issued_lock():
            path = ask.ISSUED_PATH + ".repair.jsonl"
            with open(path, "a", encoding="utf-8") as handle:
                os.chmod(path, 0o600)
                handle.write(json.dumps({"at": time.time(), "argv": repair}) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        argv, command = repair, repair[0]
    elif any(arg in argv for arg in ("--port", "--window", "--profile", "--headless")):
        raise ValueError("agent operations let the allocator select a managed instance")
    if command in ("send", "reply"):
        print(json.dumps(launch(argv[1:] if command == "send" else argv, command == "reply")))
        return 0
    if command not in ("fetch", "read", "status", "windows", "instances", "attempt"):
        raise ValueError("unsupported agent command")
    rc = None
    try:
        # Covers claim, file I/O and output too, not just fetch's polling loop.
        with ask.SendClock(300).bounded():
            sys.argv = [str(HERE / "ask.py"), *argv]
            rc = ask.run()
    except (ask.cdp.SendDeadline, TimeoutError):
        if rc is not None:
            return rc
        outcome = getattr(ask.main, "outcome", {})
        if outcome.get("phase") != "fetch":
            raise
        # A fetch (or read --all) that meets the bound has not proven the
        # reply settled: fetch the same id later (SKILL.md step 4).
        print("NEXT: " + format_outcome(11, issued_id=outcome.get("issued_id")), file=sys.stderr)
        return 11
    return rc


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, IndexError, OSError, ask.cdp.SendDeadline) as exc:
        print(f"ERROR: {exc or 'foreground inspection reached its 300-second bound'}", file=sys.stderr)
        print("NEXT: " + format_outcome(2 if isinstance(exc, (ValueError, IndexError)) else 1),
              file=sys.stderr)
        sys.exit(2 if isinstance(exc, (ValueError, IndexError)) else 1)
