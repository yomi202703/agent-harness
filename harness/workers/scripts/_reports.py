"""Report identity, atomic publication and orchestrator-observed finality (G7).

The body remains freeform. A worker publishes it through publish_report.py;
only the orchestrator seals it, after the bound agent has ended its response.
A durable seal permits recovery even after the pane has gone away.
"""
from __future__ import annotations

import hashlib
import functools
import os
import subprocess
import time
from pathlib import Path

import _run_state as R
import _worker_failure as F

FINAL_SETTLE_S = 3.0


@functools.cache
def current_boot_id():
    monitor = F.infrastructure()
    try:
        return monitor.boot_identifier() if monitor else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def recorded_reboots():
    monitor = F.infrastructure()
    try:
        return monitor.reboots(monitor.state_directory()) if monitor else []
    except (OSError, ValueError):
        return []  # an unreadable monitor record is no reboot; boot ids still decide


def predates_reboot(entry):
    """Process and pane evidence is local to one boot, including old ledgers."""
    if entry.get("recovery_required"):
        return True
    boot = entry.get("boot_id")
    current = current_boot_id() if boot else None
    if boot and current and boot != current:
        return True
    monitor = F.infrastructure()
    for event in recorded_reboots():
        if boot:
            if boot == event["previous_boot_id"]:
                return True
        elif entry.get("created_at") and monitor.timestamp(entry["created_at"]) <= monitor.timestamp(event["at"]):
            return True
    return False


def session_identity(agent):
    """Only herdr's explicit agent session id, never a pane, title or path."""
    if not isinstance(agent, dict):
        return None
    session = agent.get("agent_session")
    kind = agent.get("agent")
    if (isinstance(session, dict) and session.get("kind") == "id"
            and session.get("agent") == kind and session.get("source") == f"herdr:{kind}"
            and isinstance(session.get("value"), str) and session["value"].strip()):
        return {key: session[key] for key in ("agent", "kind", "source", "value")}
    return None


def saved_session(entry):
    # The Codex thread was found from this attempt's unique bootstrap brief.
    # It remains usable when herdr did not yet expose agent_session before boot.
    return entry.get("agent_session") or (
        {"agent": "codex", "kind": "id", "source": "herdr:codex", "value": entry["codex_thread"]}
        if entry.get("kind") == "codex" and entry.get("codex_thread") else None)


def remember_session(ledger_path, entry, agent):
    session = session_identity(agent)
    if not session or entry.get("agent_session") or not matches_agent(entry, agent):
        return
    import _common as C
    recorded = None
    with R.lock(R.run_dir(ledger_path) / "ledger.lock"):
        ledger = C.load_ledger(ledger_path)
        matches = [e for e in ledger["created"] if e.get("attempt_id") == entry.get("attempt_id")]
        if len(matches) == 1 and not matches[0].get("agent_session") and not predates_reboot(matches[0]):
            matches[0]["agent_session"] = session
            C.write_ledger(ledger_path, ledger)
            entry["agent_session"] = session
            recorded = matches[0]
    if recorded is not None:
        # The Supervisor reads no ledger: it matches the worker's session by
        # this id, and wakes a Codex worker on the thread deliver.py wrote
        # before (docs/specs/supervisor-stall.md item 9).
        C.register_worker(ledger_path, recorded)


def identity(entry):
    if not isinstance(entry, dict):
        raise ValueError("report identity is not an object")
    keys = ("run_id", "task_id", "worker_id", "attempt_id", "dispatch_id")
    value = {key: entry.get(key) for key in keys}
    if not all(isinstance(v, str) and v for v in value.values()):
        raise ValueError("report identity is incomplete")
    return value


def snapshot(report):
    path = Path(report)
    if path.is_symlink() or Path(str(path) + ".tmp").exists():
        return None
    try:
        with path.open("rb") as fh:
            before = os.fstat(fh.fileno())
            body = fh.read()
            after = os.fstat(fh.fileno())
        current = path.stat()
        stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
        if not body.strip() or stamp(before) != stamp(after) or stamp(after) != stamp(current):
            return None
        body.decode("utf-8")
    except (OSError, UnicodeError):
        return None
    return hashlib.sha256(body).hexdigest()


def legacy(entry):
    """A ledger entry written before G7: spawn recorded no dispatch and no identity request.

    Its worker writes the report directly, so the published body is the report
    file itself; the seal still waits for the orchestrator's observation of the
    bound agent, and binds the attempt and report path instead of an identity.
    """
    return (isinstance(entry, dict) and isinstance(entry.get("report"), str) and bool(entry["report"])
            and not entry.get("dispatch_id") and not os.path.lexists(entry["report"] + ".identity.json"))


def receipt(entry):
    if legacy(entry):
        return {"legacy": True, "attempt_id": entry.get("attempt_id") or entry.get("name"),
                "report": entry["report"]}
    return identity(entry)


def prepared(entry):
    if legacy(entry):
        return bool(snapshot(entry["report"]))
    try:
        expected = identity(entry)
        request = R.read_json(entry["report"] + ".identity.json")
        ready = R.read_json(entry["report"] + ".ready.json")
        digest = snapshot(entry["report"])
        return bool(digest and request == expected and ready == {**expected, "sha256": digest})
    except (OSError, ValueError, TypeError, KeyError):
        return False


def binding(entry, agent):
    """Whether `agent` is this entry's worker; None when process-info did not answer."""
    if predates_reboot(entry):
        return False
    if (not isinstance(agent, dict) or agent.get("pane_id") != entry.get("pane_id")
            or agent.get("tab_id") != entry.get("tab_id") or agent.get("agent") != entry.get("kind")):
        return False
    if entry.get("restored_session"):
        return session_identity(agent) == entry["restored_session"]
    if entry.get("launch_line"):
        # A fast first response can precede registration/rename. The exact
        # bootstrap argv still identifies its dispatch, even under a generic name.
        import _start
        proc, answered = _start.launched_process(entry["pane_id"], entry["kind"], entry["launch_line"])
        if not answered:
            return None
        return bool(proc and (not entry.get("start_pid") or proc["pid"] == entry["start_pid"]))
    return agent.get("name") == entry.get("name")


def matches_agent(entry, agent):
    return binding(entry, agent) is True


def launch_held(entry):
    """Whether this entry's launched process still holds its launch line in its pane.

    For a worker herdr does not show (launched_unregistered), this is the only
    view of it: True while it runs, False once process-info answers without it,
    None when process-info did not answer or the entry was not launched. herdr
    answering that the pane or tab is gone is an answer: nothing holds it there.
    """
    if predates_reboot(entry):
        return False
    if not entry.get("launch_line") or not entry.get("pane_id"):
        return None
    import _common as C
    import _start
    try:
        call = _start.process_info(entry["pane_id"])
    except C.HerdrCallError:
        return None
    if not (call["exit"] == 0 and "result" in call["json"]):
        return False if F.observation(call) == F.WORKER_GONE else None
    proc = _start.launch_in(call["json"]["result"].get("process_info") or {}, entry["kind"], entry["launch_line"])
    return bool(proc and (not entry.get("start_pid") or proc["pid"] == entry["start_pid"]))


def exited(entry, observed):
    """Whether `observed` is the exit that makes this entry's published report final.

    herdr shows no agent in the pane (a launch it never registered, or one
    that has exited) or shows it dead: once the pane answers without the
    launched process, or is itself gone, nothing can rewrite the published
    report, so that exit is its finality, however herdr shows it. A worker
    with no launch line is one herdr registered, so its gone verdict is the
    exit itself. Reads only; complete() writes the seal.
    """
    if predates_reboot(entry) or not observed or F.observation(observed) != F.WORKER_GONE:
        return False
    result = (observed.get("json") or {}).get("result")
    agent = result.get("agent") if isinstance(result, dict) else None
    if entry.get("restored_session") and isinstance(agent, dict) and not matches_agent(entry, agent):
        return False  # a restored pane may now hold another agent, dead or not
    return not entry.get("launch_line") or launch_held(entry) is False


def complete(entry, observed=None):
    """Never infer finality from a file, worker prose, or an unbound pane."""
    if not prepared(entry):
        return False
    expected = {**receipt(entry), "sha256": snapshot(entry["report"]), "final": True}
    path = entry["report"] + ".final.json"
    try:
        if R.read_json(path) == expected:
            return True
    except ValueError:
        pass  # an unreadable seal is rewritten below from what is observed now
    except OSError:
        return False
    if predates_reboot(entry):
        return False  # only an already durable final seal survives without rebinding
    if not observed:
        return False
    if F.observation(observed) == F.WORKER_GONE:
        if not exited(entry, observed):
            return False
        R.atomic_json(path, expected)
        return prepared(entry) and R.read_json(path) == expected
    if observed.get("exit") != 0:
        return False
    result = observed.get("json", {}).get("result")
    agent = result.get("agent") if isinstance(result, dict) else None
    if not isinstance(agent, dict):
        return False
    pending = entry["report"] + ".settled.json"
    status = agent.get("agent_status")
    if status not in ("done", "idle") or not matches_agent(entry, agent):
        Path(pending).unlink(missing_ok=True)
        return False
    if status == "idle":
        # herdr 0.9.0 represents a finished Claude turn with an idle prompt.
        # Observe that state holding on the exact launch, rather than promote
        # an instantaneous idle classification to finality.
        try:
            candidate = R.read_json(pending)
        except ValueError:
            candidate = None  # an unreadable marker restarts the settle window below
        if not isinstance(candidate, dict) or candidate.get("report") != expected:
            R.atomic_json(pending, {"report": expected, "since": time.time()})
            return False
        since = candidate.get("since")
        if not isinstance(since, (int, float)) or time.time() - since < FINAL_SETTLE_S:
            return False
    R.atomic_json(path, expected)
    return prepared(entry) and R.read_json(path) == expected


def publish(report, attempt_id, source):
    """Publish body then its identity/hash receipt, each with an atomic rename."""
    report = str(Path(report).absolute())
    request = R.read_json(report + ".identity.json")
    if identity(request or {}) != request or request["attempt_id"] != attempt_id:
        raise ValueError("report does not belong to this attempt")
    source = Path(source).absolute()
    if source != Path(report + ".tmp") or source.is_symlink():
        raise ValueError("publish only the report's own .tmp file")
    body = source.read_bytes()
    body.decode("utf-8")
    if not body.strip():
        raise ValueError("report is empty")
    with source.open("rb") as fh:
        os.fsync(fh.fileno())
    os.replace(source, report)
    R.atomic_json(report + ".ready.json", {**request, "sha256": hashlib.sha256(body).hexdigest()})
