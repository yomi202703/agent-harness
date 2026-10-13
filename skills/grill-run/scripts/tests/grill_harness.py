"""Shared controller fixtures: one immutable template repository, copied per test.

A Case runs the scripted fakes either as processes (a spine: the controller's
real invoke boundary) or in process through Runner's executor seam. Git, the
queue tools and every non-fake command stay real processes in both modes.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import uuid

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from run import Runner, RunError, StepError, invoke  # noqa: E402
from spec_contract import sha256  # noqa: E402

UNIT = "d-ah-20261007-021526"
ROW = "t-ah-20261007-022124"
BRANCH = "lane/unit-" + UNIT
FAKES = ("round", "seats", "naked-agent", "chatgpt-app", "derive", "integrate", "cleanup")


def row(name=ROW, status="open", **extra):
    return dict(id=name, decision=UNIT, body="Build the admitted unit", p=2,
                status=status, owned_paths=["code.txt"], **extra)


def finding(claim="Fix newly found defect", **kw):
    return dict(claim=claim, evidence="A replay or independent observation", affected_scope=["code.txt"],
                proposed_action="Fix the invariant", **kw)


def changes(text, **kw):
    """round.py's changes-needed envelope. A left_behind label exits 14 as round.py does in a
    fresh attempt directory (the orchestrator's turn); the controller judges the hand-off."""
    if kw.get("label") == "left_behind":
        root = kw.pop("root", kw["same_theme_as"])
        return dict(exit=14, result=dict(verdict="changes-needed", findings=[dict(finding=text, **kw)],
                                         left_behind=True, left_behind_items=[dict(
                                             id="x", same_theme_as=kw["same_theme_as"], root=root)]))
    return dict(exit=10, result=dict(verdict="changes-needed", findings=[dict(finding=text, **kw)]))


# One source for both modes: written to fake.py for process spines, and
# executed once here for in-process calls.
FAKE = r'''
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def response_for(mode, config_path, log_path, args):
    config = json.loads(Path(config_path).read_text())
    log = json.loads(Path(log_path).read_text()) if Path(log_path).exists() else []
    seat = json.loads(Path(args[args.index("--run") + 1]).read_text())["seats"][0]["seat"] if mode == "seats" else mode
    n = sum(x["mode"] == mode and x["seat"] == seat for x in log)
    responses = config.get(seat, config.get(mode, []))
    return log, seat, n, (responses[min(n, len(responses) - 1)] if responses else {})


def respond(mode, config_path, log_path, args, stdin, cwd, environ):
    """One scripted call. Returns (exit, stdout); sleeps only when scripted."""
    cwd = Path(cwd)
    log, seat, n, response = response_for(mode, config_path, log_path, args)
    request = json.loads(stdin) if mode in ("naked-agent", "chatgpt-app", "derive") else None
    entry = dict(mode=mode, seat=seat, args=args, request=request)
    if mode == "seats":
        context = environ.get("GRILL_SEAT_CONTEXT")
        entry["context"] = json.loads(Path(context).read_text()) if context else None
    if mode == "round":
        entry["history"] = json.loads(Path(environ["GRILL_HISTORY"]).read_text())
        entry["prompt"] = (Path(args[args.index("--round-dir") + 1]) / "loop-prompt.txt").read_text()
    log.append(entry)
    Path(log_path).write_text(json.dumps(log))
    if response.get("malformed"):
        if mode == "seats":
            destination = Path(args[args.index("--dest") + 1])
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "ledger.jsonl").write_text("{broken")
            return 0, ""
        return 0, "{broken\n"
    if "sleep" in response:
        time.sleep(response["sleep"])
    out = ""
    if mode == "round":
        directory = Path(args[args.index("--round-dir") + 1])
        if (directory / "stop.json").exists():
            return 2, json.dumps({"result": {"stop_state": "exhausted"}}) + "\n"
        (directory / "fake-record.json").write_text(json.dumps(response))
        if response.get("result", {}).get("stop_state") in ("exhausted", "needs_decision", "died"):
            (directory / "stop.json").write_text(json.dumps(response))
        git = dict(cwd=cwd, check=True, capture_output=True)
        if response.get("commit"):
            (cwd / "code.txt").write_text(str(n) + response["commit"])
            subprocess.run(["git", "add", "--", "code.txt"], **git)
            subprocess.run(["git", "commit", "-m", "Fake worker change", "--", "code.txt"], **git)
        if response.get("queue_edit"):
            queue = cwd / "docs/TODO.jsonl"
            before = queue.read_text()
            rows = [json.loads(x) for x in before.splitlines()]
            rows[0]["reason"] = "unauthorised worker/reviewer change"
            queue.write_text("".join(json.dumps(r) + "\n" for r in rows))
            subprocess.run(["git", "add", "--", "docs/TODO.jsonl"], **git)
            subprocess.run(["git", "commit", "-m", "Fake queue edit", "--", "docs/TODO.jsonl"], **git)
            if response.get("revert_queue"):
                queue.write_text(before)
                subprocess.run(["git", "add", "--", "docs/TODO.jsonl"], **git)
                subprocess.run(["git", "commit", "-m", "Fake queue restoration", "--", "docs/TODO.jsonl"], **git)
        result = dict(verdict="ok", findings=[])
        result.update(response.get("result", {}))
        out = json.dumps({"result": result}) + "\n"
    elif mode == "seats":
        destination = Path(args[args.index("--dest") + 1])
        destination.mkdir(parents=True, exist_ok=True)
        record = dict(seat=seat, status="none")
        record.update(response.get("record", {}))
        (destination / "ledger.jsonl").write_text(json.dumps(record) + "\n")
    elif mode in ("naked-agent", "chatgpt-app"):
        out = json.dumps(response.get("result", {"findings": []})) + "\n"
    elif mode == "derive":
        finding = request["finding"]
        verdict = dict(derived=True, body=finding["claim"], owned_paths=["code.txt"], question="", acceptance=None,
                       same_theme_as=finding.get("same_theme_as"), label=finding.get("label"))
        verdict.update(response.get("result", {}))
        out = json.dumps(verdict) + "\n"
    return response.get("exit", 0), out


if __name__ == "__main__":
    mode, config_path, log_path, *args = sys.argv[1:]
    stdin = sys.stdin.read() if mode in ("naked-agent", "chatgpt-app", "derive") else None
    code, out = respond(mode, config_path, log_path, args, stdin, os.getcwd(), os.environ)
    sys.stdout.write(out)
    sys.exit(code)
'''
_FAKE: dict = {"__name__": "grill_fake"}
exec(compile(FAKE, "<grill fake>", "exec"), _FAKE)


def alarm_state():
    """SIGALRM's disposition and ITIMER_REAL, with the monotonic clock read beside the timer."""
    return signal.getsignal(signal.SIGALRM), signal.getitimer(signal.ITIMER_REAL), time.monotonic()


# Clock reads around getitimer differ by microseconds; an extension the guard
# must catch is far larger (the reproduced one was 0.05 s).
ALARM_SLACK = .01


def alarm_disturbed(before, after):
    """Why after is not before less elapsed time; None when it is.

    The contract acceptance runs the suite under an inherited alarm (perl
    alarm, then exec), so a test that cancels, re-arms, extends or catches
    SIGALRM takes away the only bound on a hung run. Both the timer and the
    monotonic clock stop while macOS sleeps, so elapsed time is the monotonic one.
    """
    (handler, (remaining, interval), started), (handler_now, (remaining_now, interval_now), now) = before, after
    if handler_now != handler:
        return f"SIGALRM disposition changed from {handler!r} to {handler_now!r}"
    if interval_now != interval:
        return f"ITIMER_REAL interval changed from {interval} to {interval_now}"
    if remaining and not remaining_now:
        return f"the inherited alarm ({remaining:.0f}s left) was cancelled"
    expected = max(remaining - (now - started), 0) if remaining else 0
    if remaining_now > expected + ALARM_SLACK:
        return (f"ITIMER_REAL armed, re-armed or extended: {remaining:.3f}s left before, "
                f"{now - started:.3f}s elapsed, {remaining_now:.3f}s left after (expected at most {expected:.3f}s)")
    return None


@pytest.fixture(autouse=True)
def inherited_alarm():
    """Each test leaves SIGALRM and ITIMER_REAL as it found them, less elapsed time."""
    before = alarm_state()
    yield
    after = alarm_state()
    problem = alarm_disturbed(before, after)
    if problem:
        # Put the bound back before failing, so the rest of the run stays bounded.
        (handler, (remaining, interval), started) = before
        if handler is not None:
            signal.signal(signal.SIGALRM, handler)
        signal.setitimer(signal.ITIMER_REAL,
                         max(remaining - (time.monotonic() - started), .001) if remaining else 0, interval)
    assert problem is None, problem


def sample():
    return json.loads((SCRIPTS.parent / "specs/sample.json").read_text())


def fixture_spec():
    spec = sample()
    spec["scope"] = dict(paths=["code.txt", "new/"], existing=["code.txt"], new=["new/result.py"])
    return spec


def admit(case, data=None, reference=None):
    data = json.dumps(fixture_spec()).encode() if data is None else data
    (case.repo / "spec.json").write_bytes(data)
    ref = reference or dict(path="spec.json", sha256=sha256(data))
    unit = case.repo / "docs/decisions/units" / (UNIT + ".md")
    unit.write_text("# Unit\n- choice: CONFLICTING-UNIT-OBLIGATION must build forbidden.txt\n- spec_ref: " + json.dumps(ref) + "\n")
    case.git("add", ".")
    case.git("commit", "-m", "Admit fixture spec")
    return ref, data


def build_template(directory):
    """The baseline every Case copies; built once, never used as a repository."""
    repo = Path(directory)
    repo.mkdir(parents=True)
    git = lambda *args: subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True)
    git("init", "-b", "main")
    git("config", "core.hooksPath", "/dev/null")
    git("config", "user.name", "Fake Worker")
    git("config", "user.email", "fake@example.invalid")
    units = repo / "docs/decisions/units"
    units.mkdir(parents=True)
    (units / (UNIT + ".md")).write_text("# Unit\nBuild code.txt with checks. Seats authorised.\n")
    (repo / "docs/TODO.jsonl").write_text(json.dumps(row()) + "\n")
    (repo / "docs/TODO.policy.json").write_text('{"grandfathered": []}')
    (repo / "code.txt").write_text("base")
    git("add", ".")
    git("commit", "-m", "Fixture")
    git("checkout", "-b", BRANCH)
    return repo


def fingerprint(directory):
    digest = hashlib.sha256()
    for path in sorted(Path(directory).rglob("*")):
        digest.update(str(path.relative_to(directory)).encode() + b"\0")
        if path.is_file() and not path.is_symlink():
            digest.update(path.read_bytes())
    return digest.hexdigest()


class Case:
    """An independent copy of the template plus its scripted fakes.

    inprocess=True answers the fake commands through Runner's executor seam;
    everything else (git, queue tools, wrapper scripts) still goes to invoke.
    """

    def __init__(self, tmp_path, template, *, inprocess=True):
        self.inprocess = inprocess
        self.repo = tmp_path / "repo"
        shutil.copytree(template, self.repo, symlinks=True)
        self.config = tmp_path / "config.json"
        self.config.write_text("{}")
        self.log = tmp_path / "calls.json"
        self.fake = tmp_path / "fake.py"
        self.fake.write_text(FAKE)
        self.commands = {name: [sys.executable, str(self.fake), name, str(self.config), str(self.log)]
                         for name in FAKES}
        self.queue = self.repo / "docs/TODO.jsonl"

    def git(self, *args, check=True):
        return subprocess.run(["git", *args], cwd=self.repo, text=True, capture_output=True, check=check)

    def write_rows(self, rows):
        self.queue.write_text("".join(json.dumps(r) + "\n" for r in rows))

    def seed(self, rows):
        self.write_rows(rows)
        self.git("add", "docs/TODO.jsonl")
        self.git("commit", "-m", "Seed queue")

    def setup(self, **config):
        self.config.write_text(json.dumps(config))

    def runner(self, **kw):
        if self.inprocess:
            kw.setdefault("executor", self.execute)
        return Runner(self.repo, UNIT, commands=self.commands, **kw)

    def calls(self, name=None):
        log = json.loads(self.log.read_text()) if self.log.exists() else []
        return [c for c in log if name is None or c["mode"] == name]

    def execute(self, argv, *, cwd=None, timeout, payload=None, env=None, shell=False,
                phase_path=None, ledger=None, cleanup=None, text=True):
        """invoke's contract for the fakes and queue tools, without their process.

        A scripted sleep is a deadline under test, so that call (and only that
        call) still runs as a real process under the real invoke.
        """
        def real():
            return invoke(argv, cwd=cwd, timeout=timeout, payload=payload, env=env, shell=shell,
                          phase_path=phase_path, ledger=ledger, cleanup=cleanup, text=text)
        if not shell and isinstance(argv, list) and argv[:1] == [sys.executable] and argv[1:2] in (
                [str(QUEUE_TOOLS / "check_todo.py")], [str(QUEUE_TOOLS / "new_todo.py")]):
            return queue_tool(argv, cwd, payload)
        if shell or not isinstance(argv, list) or argv[:2] != [sys.executable, str(self.fake)]:
            return real()
        mode, config, log, *args = argv[2:]
        if "sleep" in _FAKE["response_for"](mode, config, log, args)[3]:
            return real()
        if ledger is not None:
            # invoke allocates the owned ledger before launch and never revives one.
            ledger = Path(ledger)
            ledger.parent.mkdir(parents=True, exist_ok=True)
            value = dict(run_id=uuid.uuid4().hex[:8], started_at=datetime.now(timezone.utc).isoformat(),
                         orchestrator_pane=os.environ.get("HERDR_PANE_ID"),
                         orchestrator_tab=os.environ.get("HERDR_TAB_ID"),
                         workspace=os.environ.get("HERDR_WORKSPACE_ID"), created=[])
            with ledger.open("x") as handle:
                json.dump(value, handle)
        try:
            code, out = _FAKE["respond"](mode, config, log, args, payload, cwd,
                                         os.environ if env is None else env)
        finally:
            if ledger is not None:
                if cleanup is None:
                    raise RunError("owned herdr ledger requires a cleanup command")
                try:
                    closed = self.execute(cleanup + ["--created-file", str(ledger)], cwd=cwd, timeout=60)
                except (StepError, OSError, ValueError) as error:
                    raise RunError("owned worker cleanup failed; cannot enter waiting_owner: " + str(error)) from error
                if closed.returncode:
                    raise RunError("owned worker cleanup failed; cannot enter waiting_owner: " + closed.stderr)
        return subprocess.CompletedProcess(argv, code, out, "")


QUEUE_TOOLS = SCRIPTS.parents[2] / "scripts"


def queue_tool(argv, cwd, payload):
    """The real check_todo.py / new_todo.py main, in process: their exit, stdout and stderr."""
    import contextlib
    import importlib
    import io
    import traceback
    if str(QUEUE_TOOLS) not in sys.path:
        sys.path.insert(0, str(QUEUE_TOOLS))
    module = importlib.import_module(Path(argv[1]).stem)
    out, err, previous = io.StringIO(), io.StringIO(), (os.getcwd(), sys.stdin)
    try:
        os.chdir(cwd)
        sys.stdin = io.StringIO(payload or "")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = module.main(list(map(str, argv[2:])))
            except SystemExit as error:  # as the interpreter reports a SystemExit
                code = error.code
                if code is not None and not isinstance(code, int):
                    print(code, file=sys.stderr)
                    code = 1
            except Exception:  # an uncaught error: traceback, exit 1
                traceback.print_exc()
                code = 1
    finally:
        os.chdir(previous[0])
        sys.stdin = previous[1]
    return subprocess.CompletedProcess(argv, code or 0, out.getvalue(), err.getvalue())


# Read-only queries whose answer cannot change while seats find nothing and
# nothing commits; the checkpoint builder observes each once.
STABLE_GIT = ("rev-parse", "diff", "show", "branch", "status")


def seat_checkpoint(case, passes=None):
    """Advance the stored checkpoint through empty seat passes with the real next_seat.

    Every record, directory, context file and seat ledger is written by the
    production bookkeeping; only the dispatches are answered in process (to a
    log of their own, so the case's call log shows the test's calls alone) and
    repeated read-only git queries are observed once. passes=None continues
    while the unit needs seats: through the first pass, then the final sweep
    when every row is done. test_seat_checkpoint_matches_a_real_spine proves
    the result against a checkpoint a process spine emits.
    """
    empty = case.config.with_name("build-config.json")
    empty.write_text("{}")
    log = case.log.with_name("build-calls.json")
    commands = dict(case.commands, **{name: [sys.executable, str(case.fake), name, str(empty), str(log)]
                                      for name in ("seats", "naked-agent", "chatgpt-app", "derive")})
    observed = {}

    def executor(argv, **options):
        key = tuple(argv) if isinstance(argv, list) and argv[:1] == ["git"] and argv[1] in STABLE_GIT else None
        if key not in observed:
            result = case.execute(argv, **options)
            if key is None:
                return result
            observed[key] = result
        return observed[key]

    runner = Runner(case.repo, UNIT, commands=commands, executor=executor)
    runner.prepare_contract()
    done = 0
    while (passes is None or done < passes) and runner.inspect().state == "NEEDS_SEATS":
        records = len(runner.state["seat_records"])
        runner.next_seat()
        assert len(runner.state["seat_records"]) == records + 1 and not runner.state["seat_records"][-1]["added"]
        done += 1
    assert passes is None or done == passes, (
        f"the unit stopped needing seats early: {runner.inspect()} rows {runner.selected()}")
    runner.save()
    return runner.state


def work(runner, row_id=ROW):
    """run()'s RUNNABLE step while the row stays open: rounds only, no seats or readiness."""
    while (next(r for r in runner.selected() if r["id"] == row_id)["status"] == "open"
           and not runner.state.get("guard_failure")):
        runner.work_row(row_id)
    return next(r for r in runner.selected() if r["id"] == row_id)
