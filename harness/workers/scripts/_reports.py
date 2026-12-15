from __future__ import annotations

import hashlib
import functools
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import _run_state as R
import _worker_failure as F

FINAL_SETTLE_S = 3.0
ROOT = Path(__file__).resolve().parents[3]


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
        return []


def predates_reboot(entry):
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
    if not isinstance(agent, dict):
        return None
    session = agent.get("agent_session")
    kind = agent.get("agent")
    if (isinstance(session, dict) and session.get("kind") == "id"
            and session.get("agent") == kind and session.get("source") == f"herdr:{kind}"
            and isinstance(session.get("value"), str) and session["value"].strip()):
        return {key: session[key] for key in ("agent", "kind", "source", "value")}
    return None


def entry_session(entry):
    if not isinstance(entry, dict):
        return None
    if entry.get("agent_session"):
        return entry["agent_session"]
    thread = entry.get("codex_thread")
    if entry.get("kind") == "codex" and isinstance(thread, str) and thread.strip():
        return {"agent": "codex", "kind": "id", "source": "codex_thread", "value": thread}
    return None


def remember_session(ledger_path, entry, agent):
    session = session_identity(agent)
    if not session or entry_session(entry) or not matches_agent(entry, agent):
        return
    import _common as C
    recorded = None
    with R.lock(R.run_dir(ledger_path) / "ledger.lock"):
        ledger = C.load_ledger(ledger_path)
        matches = [e for e in ledger["created"] if e.get("attempt_id") == entry.get("attempt_id")]
        if len(matches) == 1 and not entry_session(matches[0]) and not predates_reboot(matches[0]):
            matches[0]["agent_session"] = session
            C.write_ledger(ledger_path, ledger)
            entry["agent_session"] = session
            recorded = matches[0]
    if recorded is not None:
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


def prepared(entry):
    try:
        expected = identity(entry)
        request = R.read_json(entry["report"] + ".identity.json")
        ready = R.read_json(entry["report"] + ".ready.json")
        digest = snapshot(entry["report"])
        return bool(digest and request == expected and ready == {**expected, "sha256": digest})
    except (OSError, ValueError, TypeError, KeyError):
        return False


def placed(entry, agent):
    if predates_reboot(entry):
        return False
    return not (not isinstance(agent, dict) or agent.get("pane_id") != entry.get("pane_id")
                or agent.get("tab_id") != entry.get("tab_id") or agent.get("agent") != entry.get("kind"))


def registry_state():
    sys.path.append(str(ROOT))
    from harness.supervisor import store
    connection = store.Store(store.state_directory(), readonly=True)
    try:
        return json.loads(connection.read_state() or "{}")
    finally:
        connection.close()


def pane_file(pane_id, sessions):
    import _start
    sys.path.append(str(ROOT))
    from harness.supervisor import claude_sessions, supervisor as S
    call = _start.process_info(pane_id)
    result = (call.get("json") or {}).get("result") or {}
    process = S.pane_process(result.get("process_info") or {}, S.process_table(), "claude")
    if call.get("exit") != 0 or not process:
        return None, None
    return process, claude_sessions.counted(process["pid"], process["start"], sessions.values())


def claude_session(session, pane_id):
    return (isinstance(session, dict) and session.get("agent") == "claude" and bool(session.get("value"))
            and bool(pane_id))


def pane_names(session, pane_id):
    if not claude_session(session, pane_id):
        return False
    try:
        sessions = registry_state().get("sessions") or {}
    except Exception:
        sessions = {}
    try:
        found = pane_file(pane_id, sessions)[1]
    except Exception:
        return False
    return bool(found and found["sessionId"] == session["value"])


def pane_shows(session, pane_id):
    if not claude_session(session, pane_id):
        return False
    try:
        sys.path.append(str(ROOT))
        from harness.supervisor.supervisor import session_key
        sessions = registry_state().get("sessions") or {}
        process, found = pane_file(pane_id, sessions)
        record = sessions.get(session_key("claude", session["value"]))
        if not process or not isinstance(record, dict) or record.get("identity") != "confirmed":
            return False
        if (record.get("pid"), record.get("start")) != (process["pid"], process["start"]):
            return False
    except Exception:
        return False
    return bool(found and found["sessionId"] == session["value"] and not found.get("parkedJobId"))


def held_by_process(entry, agent):
    return bool(placed(entry, agent) and pane_shows(entry.get("restored_session"), entry.get("pane_id")))


def binding(entry, agent):
    if not placed(entry, agent):
        return False
    if entry.get("restored_session"):
        return session_identity(agent) == entry["restored_session"]
    if entry.get("launch_line"):
        import _start
        proc, answered = _start.launched_process(entry["pane_id"], entry["kind"], entry["launch_line"])
        if not answered:
            return None
        if proc and (not entry.get("start_pid") or proc["pid"] == entry["start_pid"]):
            return True
        return resumed(entry, agent)
    return agent.get("name") == entry.get("name")


def registry_binds(session, pane_id):
    if not (isinstance(session, dict) and session.get("agent") and isinstance(session.get("value"), str)
            and session["value"] and pane_id):
        return False
    try:
        import _start
        sys.path.append(str(ROOT))
        from harness.supervisor.supervisor import precise_start, session_key
        record = (registry_state().get("sessions") or {}).get(session_key(session["agent"], session["value"]))
        if not isinstance(record, dict) or record.get("identity") != "confirmed" or record.get("pane") != pane_id:
            return False
        pid, start = record.get("pid"), record.get("start")
        if not pid or not start or precise_start(pid) != start:
            return False
        call = _start.process_info(pane_id)
        info = ((call.get("json") or {}).get("result") or {}).get("process_info") or {}
        return call.get("exit") == 0 and any(proc.get("pid") == pid for proc in info.get("foreground_processes") or [])
    except Exception:
        return False


def resumed(entry, agent):
    if entry.get("kind") == "codex":
        session = entry_session(entry)
        return bool(session and session.get("agent") == "codex" and registry_binds(session, entry.get("pane_id")))
    session = entry_session(entry)
    return session_identity(agent) == session and pane_shows(session, entry.get("pane_id"))


def matches_agent(entry, agent):
    return binding(entry, agent) is True


def launch_held(entry):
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
    if predates_reboot(entry) or not observed or F.observation(observed) != F.WORKER_GONE:
        return False
    result = (observed.get("json") or {}).get("result")
    agent = result.get("agent") if isinstance(result, dict) else None
    if entry.get("restored_session") and isinstance(agent, dict) and not matches_agent(entry, agent):
        return False
    return not entry.get("launch_line") or launch_held(entry) is False


def complete(entry, observed=None):
    if not prepared(entry):
        return False
    expected = {**identity(entry), "sha256": snapshot(entry["report"]), "final": True}
    path = entry["report"] + ".final.json"
    try:
        if R.read_json(path) == expected:
            return True
    except ValueError:
        pass
    except OSError:
        return False
    if predates_reboot(entry):
        return False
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
        try:
            candidate = R.read_json(pending)
        except ValueError:
            candidate = None
        if not isinstance(candidate, dict) or candidate.get("report") != expected:
            R.atomic_json(pending, {"report": expected, "since": time.time()})
            return False
        since = candidate.get("since")
        if not isinstance(since, (int, float)) or time.time() - since < FINAL_SETTLE_S:
            return False
    R.atomic_json(path, expected)
    return prepared(entry) and R.read_json(path) == expected


def publish(report, attempt_id, source):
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
