"""The single child boundary for the controller and in-memory tool adapters."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid


class RunError(RuntimeError):
    pass


class StepError(RunError):
    pass


class Terminated(SystemExit):
    """The SIGTERM unwind adapter_scope raises; nothing else raises it."""


# Keep the actual constructor private while loaded tools' run() is redirected.
_PROCESS = subprocess.Popen


def invoke(argv, *, cwd=None, timeout, payload=None, env=None, shell=False,
           phase_path=None, ledger=None, cleanup=None, text=True):
    """Launch, wait, then close/reap the owned group and ledger in one finally.

    The ledger is allocated before even the round controller starts. It names
    only this invocation's herdr workers; audit records never select processes.
    Each nested adapter invocation uses this same function and owns its group.
    """
    process = None
    if ledger is not None:
        ledger = Path(ledger)
        ledger.parent.mkdir(parents=True, exist_ok=True)
        value = dict(run_id=uuid.uuid4().hex[:8],
                     started_at=datetime.now(timezone.utc).isoformat(),
                     orchestrator_pane=os.environ.get("HERDR_PANE_ID"),
                     orchestrator_tab=os.environ.get("HERDR_TAB_ID"),
                     workspace=os.environ.get("HERDR_WORKSPACE_ID"), created=[])
        # Never revive a previously cleaned/exhausted ledger.
        with ledger.open("x") as handle:
            json.dump(value, handle)
    try:
        process = _PROCESS(argv, cwd=cwd, stdin=subprocess.PIPE if payload is not None else subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text,
                           env=env, shell=shell, start_new_session=True)
        end = time.monotonic() + timeout
        phase = None
        while True:
            if phase_path and Path(phase_path).exists():
                checkpoint = json.loads(Path(phase_path).read_text())
                if checkpoint["phase"] != phase:
                    phase = checkpoint["phase"]
                    end = time.monotonic() + max(0, checkpoint["deadline"] - time.time())
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, timeout)
            try:
                stdout, stderr = process.communicate(payload, timeout=min(remaining, .05) if phase_path else remaining)
                return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                payload = None
                if not phase_path:
                    raise
    except subprocess.TimeoutExpired as error:
        raise StepError(f"deadline exceeded ({timeout}s)") from error
    finally:
        try:
            if process is not None:
                # Only an adapter needs a graceful unwind to close its nested groups.
                # Plain commands are killed as a group before their leader is reaped.
                if env and env.get("GRILL_OWNED_GROUP") == "1":
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    except PermissionError:
                        pass  # the final kill below verifies the group
                    try:
                        process.communicate(timeout=1)
                    except subprocess.TimeoutExpired:
                        pass
                # A group that still refuses the kill raises RunError here,
                # before the unbounded communicate() below.
                kill_group(process)
                process.communicate()
                process.wait()
        finally:
            if ledger is not None:
                if cleanup is None:
                    raise RunError("owned herdr ledger requires a cleanup command")
                try:
                    closed = invoke(cleanup + ["--created-file", str(ledger)], cwd=cwd, timeout=60)
                except (StepError, OSError, ValueError) as error:
                    raise RunError("owned worker cleanup failed; cannot enter waiting_owner: " + str(error)) from error
                if closed.returncode:
                    raise RunError("owned worker cleanup failed; cannot enter waiting_owner: " + closed.stderr)


# Darwin may refuse killpg with EPERM while a group's members are exiting, but
# EPERM can also be a UID or MAC denial, so it is never taken alone as death.
KILL_ATTEMPTS = 20
KILL_RETRY_SECONDS = .1


def kill_group(process):
    """SIGKILL the group process leads; return only once the group is gone."""
    for _ in range(KILL_ATTEMPTS):
        try:
            os.killpg(process.pid, signal.SIGKILL)
            return
        except ProcessLookupError:
            return
        except PermissionError:
            if group_gone(process):
                return
        time.sleep(KILL_RETRY_SECONDS)
    raise RunError(f"process group {process.pid} refused SIGKILL with EPERM and was not confirmed gone")


def group_gone(process):
    """Confirmed only by ESRCH once the leader is reaped; anything else is alive.

    Reaping the leader first leaves its exited members, orphaned zombies
    included, to be reaped by init, after which the group no longer exists.
    """
    if process.poll() is None:
        return False
    try:
        os.killpg(process.pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


@contextmanager
def adapter_scope(timeout=None):
    """Route legacy synchronous clients through invoke without editing them.

    Seats' two streaming Popen sites have explicit synchronous bridges in their
    adapter. Any other direct Popen is refused instead of escaping ownership.
    """
    timeout = float(timeout if timeout is not None else os.environ.get("GRILL_STEP_SECONDS", 600))
    scope = type("Scope", (), {})()
    scope.deadline = time.time() + timeout
    # Set when SIGTERM arrived, so a caller can tell the unwind apart from a
    # loaded tool's own SystemExit even if the tool swallowed it.
    scope.terminated = None
    original_run, original_popen = subprocess.run, subprocess.Popen

    def run(argv, *, input=None, timeout=None, cwd=None, env=None, shell=False,
            text=False, encoding=None, errors=None, capture_output=False, check=False,
            stdin=None, stdout=None, stderr=None, **options):
        if options:
            raise ValueError("unsupported subprocess options: " + ", ".join(options))
        remaining = max(0, scope.deadline - time.time())
        try:
            result = invoke(argv, cwd=cwd, timeout=min(timeout, remaining) if timeout is not None else remaining,
                            payload=input, env=env, shell=shell, text=text or encoding is not None)
        except StepError as error:
            raise subprocess.TimeoutExpired(argv, timeout or remaining) from error
        if check and result.returncode:
            raise subprocess.CalledProcessError(result.returncode, argv, result.stdout, result.stderr)
        return result

    def refuse_popen(*args, **kwargs):
        raise RunError("direct Popen in loaded tool has no owned synchronous bridge")

    def terminate(signum, frame):
        # Raising unwinds the active invocation, including all nested scopes.
        scope.terminated = 128 + signum
        raise Terminated(scope.terminated)

    previous = signal.signal(signal.SIGTERM, terminate)
    subprocess.run, subprocess.Popen = run, refuse_popen
    try:
        yield scope
    finally:
        subprocess.run, subprocess.Popen = original_run, original_popen
        signal.signal(signal.SIGTERM, previous)
