#!/usr/bin/env python3
"""Supported agent boundary: detached sends and bounded inspection."""
import argparse
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import ask
from outcomes import format_outcome
import prompt_form

HERE = Path(__file__).resolve().parent


def help_text():
    return f"""Usage: agent.py COMMAND [OPTIONS]
  send [--file PATH]... --prompt-file PATH|-
                                   Start a detached new conversation
  reply ID [--file PATH]... --prompt-file PATH|-
                                   Start a detached follow-up to an issued id
  invocation INVOCATION_ID         Inspect saved state, logs and attempt receipts
  fetch ID | read --all ID        Print a settled conversation and save its files
  attempt ATTEMPT_ID               Inspect one durable attempt
  show ID                         Show an issued conversation in the viewer
  status | windows | instances     Inspect managed runtime state
  repair status|windows --port MANAGED [--window ID]
  verify --area AREA                Run the retained guards (verify --help for areas)

send/reply accept one prompt argument or --prompt-file PATH (- reads stdin).
The literal prompt 'reply' must go by file. Input validation trims JavaScript
edge whitespace only, reports removed counts, and refuses empty/oversized input
before allocation; internal text must match the stored user message exactly.
Every prompt has exactly these level-two headings, each once, in this order,
`## Request` first and each with text under it, and no other top-level
Markdown heading (fenced code lines are none):
{', '.join(prompt_form.HEADINGS)}.
Another form exits 2; no option turns the check off.
--file PATH, once per file, attaches files in the order given. Any type the
app accepts is sent; a missing, non-regular, unreadable or empty file exits 2
before an instance is touched. Files are copied before send/reply return, and
the attempt records each one's name, size and SHA-256.
Options: --timeout SECONDS (default {ask.DEFAULT_TIMEOUT}, positive whole-send
deadline including prompt spooling and supervisor startup), --effort
none|medium|high|max|keep (default {ask.DEFAULT_EFFORT}; keep reads the existing
level), --wait SECONDS (default {ask.DEFAULT_WAIT}), --max-instances N (default
{ask.DEFAULT_MAX_INSTANCES}), --no-grow, --meta PATH. Effort is verified again
immediately before the single possible click.

send/reply return JSON with invocation_id, record and an inspect command.
Keep the invocation reference and inspect it; no id while running is still the
original operation. Inspection never sends. Once issued_id appears, fetch that
id; repeated fetch reads the same conversation. Inspect ambiguous outcomes
before deciding on a separate submission. Each launch is a separate operation.
The detached supervisor never retries its child. Private stdout/stderr and an
atomic invocation record survive caller-shell loss; supervisor death leaves
the last recorded state and logs. Inspection returns exit_code when finished,
issued_id and attempts.
Attempt receipts include observed effort and saved_composer_path, length and
sha256 when an earlier draft was saved; inspection does not print draft text.
An issued id may be printed before the answer settles. Preserve it on failure.
Direct send/reply stdout is exactly that id; launcher stdout is invocation JSON.
Foreground inspection/fetch is bounded to 300 seconds, including allocation.

fetch prints only a verified, settled whole graph:
{{"conversation_id": ID, "turns": [{{"user": TEXT, "assistant": MARKDOWN,
"user_id": ID, "assistant_id": ID, "turn_exchange_id": ID,
"update_time": TIME, "user_files": [FILE], "assistant_files": [FILE]}}],
"settled": true}}
assistant is "" when the turn has no answer text. fetch and read --all save
every file under {ask.ISSUED_PATH}.files/;
a FILE has name, mime_type, size and path, or error when it was not saved (the
read still exits 0). No partial snapshot is printed. A 429
does not prove settlement; the final NEXT line names the wait before fetching
the same id. fetch, read --all, show and reply accept issued ids only.
reply uses the conversation as it is now (no prior fetch required), binds the
current conversation and last user message before its one possible click,
and proves the exact new user message and the sent exchange's completion.

The allocator owns managed targets; ordinary operations refuse selectors.
signin, --show, plain read and render-check belong to the direct owner CLI.
Code integrations: see client.py docstrings; direct maintenance: ask.py --help.
Nonzero commands print ERROR and NEXT diagnostics. Runtime exit meanings:
{ask.help_text()}"""


class VerificationParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"ERROR: {message}\nNEXT: run agent.py verify --help\n")


def unregistered_tests(tests):
    """Kept test functions that no EVIDENCE.jsonl guard line registers."""
    registered = set()
    with open(tests / "EVIDENCE.jsonl", encoding="utf-8") as handle:
        for line in handle:
            guard = json.loads(line).get("guard") if line.strip() else None
            if guard:
                registered.add(guard.split("[")[0])
    root = tests.parents[2]
    found = []
    for path in sorted(tests.glob("test_*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                node_id = f"skills/{path.relative_to(root).as_posix()}::{node.name}"
                if node_id not in registered:
                    found.append(node_id)
    return found


def verify(argv):
    """Run the retained repair guards.

    The repairer classifies the behavior changed. 'other' covers documentation,
    CLI help and maintenance outside prompt loading/insertion/send/proof paths.
    Every kept test needs its guard line in tests/EVIDENCE.jsonl: a permanent
    test is added only with separate owner authorization, so an unregistered
    test refuses before any check runs. The real-app checks were deleted with
    the Spec-derived tests (d-ah-20261108-054540).
    """
    parser = VerificationParser(
        prog="agent.py verify",
        description="Run the existing guards. Refuses tests without a "
                    "scripts/tests/EVIDENCE.jsonl guard line: a permanent test "
                    "needs separate owner authorization.")
    parser.add_argument("--area", required=True,
                        choices=("prompt-loading", "insertion", "sending", "verification", "other"),
                        help="behavior changed; verification means stored-prompt/completion proof; "
                             "other is documentation/help or non-prompt maintenance")
    args = parser.parse_args(argv)
    tests = HERE / "tests"
    unregistered = unregistered_tests(tests)
    if unregistered:
        print(f"ERROR: tests without an EVIDENCE.jsonl guard line: {', '.join(unregistered)}; "
              "no checks started", file=sys.stderr)
        print("NEXT: move each to _dev/explore/, or keep it only with separate owner "
              "authorization and its line in scripts/tests/EVIDENCE.jsonl", file=sys.stderr)
        return 2
    if not any(tests.glob("test_*.py")):
        print(f"verify: passed for area {args.area}; no retained guards (d-ah-20261108-061439; rerun per d-ah-20261114-035220)")
        return 0
    print("verify: retained guards", flush=True)
    try:
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", str(tests)])
    except OSError as exc:
        print(f"ERROR: could not start retained guards: {exc}", file=sys.stderr)
        print("NEXT: repair the Python/pytest installation and rerun the same verify command",
              file=sys.stderr)
        return 1
    if done.returncode:
        print(f"ERROR: retained guards exited {done.returncode}; repair verification incomplete",
              file=sys.stderr)
        print("NEXT: inspect the failed check before rerunning", file=sys.stderr)
        return 1
    print(f"verify: passed for area {args.area}")
    return 0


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
    # Keep complete attempt receipts, including saved_composer_path, length
    # and sha256; inspection never opens the private draft copy itself.
    result["attempts"] = rows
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
        takes_value = {"--effort", "--wait", "--max-instances", "--meta", "--prompt-file",
                       "--file"}
        files = []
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
                elif arg == "--file":
                    files.append(value)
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
        refusal = (prompt_form.form_refusal(prompt.strip(ask.JS_TRIM))
                   or next(filter(None, map(ask.file_refusal, files)), None))
        if refusal:
            shutil.rmtree(directory)
            raise ValueError(f"{refusal}; nothing was sent")
        # Each file under its own name, in a directory of its own, so the
        # background send reads what was there when this was called.
        for number, path in enumerate(files):
            copy = directory / "files" / str(number) / os.path.basename(os.path.abspath(path))
            copy.parent.mkdir(mode=0o700, parents=True)
            with open(path, "rb") as handle, open(
                    os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
                shutil.copyfileobj(handle, out)
            options += ["--file", str(copy)]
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
    if argv == ["--help"]:
        print(help_text())
        return 0
    if argv[:1] == ["verify"]:
        return verify(argv[1:])
    if argv[:1] == ["_worker"] and len(argv) == 2:
        return worker(argv[1])
    if not argv:
        raise ValueError("run agent.py --help for commands")
    command = argv[0]
    if command == "invocation" and len(argv) == 2:
        with ask.SendClock(300).bounded():
            print(json.dumps(inspect(argv[1]), ensure_ascii=False))
        return 0
    # Plain read and render-check open the conversation in the visible viewer;
    # read --all does not.
    if command in ("signin", "render-check") or "--show" in argv \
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
    if command not in ("fetch", "read", "status", "windows", "instances", "attempt", "show"):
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
        # Preserve rate-limit evidence even when the foreground OS timer
        # interrupts the reader or its cleanup instead of the polling loop.
        rc = ask.fetch_timeout_code()
        print(f"ERROR: {ask.EXIT_MEANING[rc]}", file=sys.stderr)
        print("NEXT: " + format_outcome(rc, **ask.outcome_context(rc)), file=sys.stderr)
        return rc
    return rc


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, IndexError, OSError, ask.cdp.SendDeadline) as exc:
        print(f"ERROR: {exc or 'foreground inspection reached its 300-second bound'}", file=sys.stderr)
        print("NEXT: " + format_outcome(2 if isinstance(exc, (ValueError, IndexError)) else 1),
              file=sys.stderr)
        sys.exit(2 if isinstance(exc, (ValueError, IndexError)) else 1)
