from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GONE = "gone"
UNSHOWN = "unshown"
UNKNOWN = "unknown"
FREE = ("idle", "done")
USAGE_PROVIDERS = ("claude", "codex")
INTERRUPTED = "[Request interrupted by user"
LOCAL_COMMAND = ("<local-command-", "<command-name>")


def _modules():
    sys.path.insert(0, str(ROOT / "scripts"))
    import investigate
    common, _, failures = investigate.herdr_modules()
    return investigate, common, failures


def poll_seconds() -> float:
    return float(os.environ.get("AGENT_HARNESS_TURN_POLL_S", "2"))


def supervisor():
    sys.path.append(str(ROOT))
    from harness.supervisor import supervisor as module
    return module


def hosted_row(herdr: dict) -> dict | None:
    agents = supervisor().rpc({"op": "agent_list"}, timeout=30)["agents"]
    return next((a for a in agents if a["id"] == herdr["host_agent"]), None)


def observe_hosted(herdr: dict) -> tuple[str, int | None]:
    try:
        row = hosted_row(herdr)
    except (OSError, ValueError, KeyError):
        return UNKNOWN, None
    if row is None:
        directory = Path(herdr.get("host_directory") or "/nonexistent")
        return (GONE if (directory / "record.jsonl.gz").is_file() else UNKNOWN), None
    if row["status"] in ("closed", "ended"):
        return GONE, None
    if row["status"] != "attached":
        return UNKNOWN, None
    status = "blocked" if row.get("open_requests") else "working" if row.get("turn_open") else "idle"
    return status, 2 * row.get("turns", 0)


def send_hosted(herdr: dict, text: str) -> tuple[str, str]:
    module = supervisor()
    try:
        answer = module.rpc({"op": "agent_hand", "id": herdr["host_agent"], "text": text.rstrip("\n")}, timeout=90)
    except (ConnectionRefusedError, FileNotFoundError) as error:
        return "held", f"the Supervisor does not run: {error}"
    except module.Refused as error:
        return "unsent", str(error)
    except (OSError, ValueError) as error:
        return "unstarted", f"the Supervisor did not answer: {error}"
    return answer["outcome"], answer.get("reason") or answer["outcome"]


def entry_of(herdr: dict) -> dict | None:
    if not herdr.get("ledger"):
        return None
    _, common, _ = _modules()
    saved = common.load_ledger(herdr["ledger"]) or {}
    return next((e for e in saved.get("created", []) if e.get("attempt_id") == herdr.get("attempt_id")), None)


def session_of(entry: dict | None) -> dict | None:
    return _modules()[0].herdr_modules()[1].entry_session(entry)


def registry_state() -> dict:
    return _modules()[0].herdr_modules()[1].registry_state()


def stop_report_wait_seconds() -> float:
    return float(os.environ.get("AGENT_HARNESS_STOP_REPORT_WAIT_S", "10"))


def background_work(herdr: dict, since: float, *, wait: bool = True) -> tuple[bool, float | None]:
    if herdr.get("host_agent"):
        try:
            row = hosted_row(herdr) or {}
        except (OSError, ValueError, KeyError):
            return False, None
        return bool(row.get("ended_background") or row.get("background")), None
    session = session_of(entry_of(herdr)) or {}
    if session.get("agent") != "claude":
        return False, None
    deadline = time.monotonic() + (stop_report_wait_seconds() if wait else 0)
    while True:
        try:
            sys.path.append(str(ROOT))
            from harness.supervisor.supervisor import session_key
            report = registry_state().get("stops", {}).get(session_key("claude", session.get("value"))) or {}
        except Exception:
            report = {}
        if report.get("at", 0) > since:
            return bool(report.get("background")), report["at"]
        if time.monotonic() >= deadline:
            return False, None
        time.sleep(.2)


def registered(session: dict | None) -> dict | None:
    if not session:
        return None
    try:
        sys.path.append(str(ROOT))
        from harness.supervisor.supervisor import session_key
        return registry_state()["sessions"][session_key(session["agent"], session["value"])]
    except Exception:
        return None


def moved_session(session: dict | None) -> bool:
    record = registered(session)
    if not record:
        return False
    sys.path.append(str(ROOT))
    from harness.supervisor import claude_sessions
    return claude_sessions.moved_away(record)


def moved(herdr: dict) -> bool:
    if herdr.get("host_agent"):
        return False
    return moved_session(session_of(entry_of(herdr)))


def session_ended(session: dict | None) -> bool | None:
    record = registered(session)
    if record is None:
        return None
    from harness.supervisor.supervisor import precise_start

    def running(pid, start) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return precise_start(pid) in (None, start)

    processes = [(p.get("pid"), p.get("start")) for p in [record, *record.get("instances", [])]]
    processes = [(pid, start) for pid, start in processes if pid and start]
    if any(running(*p) for p in processes):
        return False
    return True if processes or record.get("liveness") == "closed" else None


def observe(herdr: dict) -> tuple[str, int | None]:
    if herdr.get("host_agent"):
        return observe_hosted(herdr)
    investigate, common, failures = _modules()
    entry = entry_of(herdr) if herdr.get("ledger") else None
    if not entry or not entry.get("pane_id"):
        return UNSHOWN, None
    _, reports, _ = investigate.herdr_modules()
    try:
        for rebound in (False, True):
            entry = entry_of(herdr)
            session = session_of(entry)
            ended = session_ended(session)
            if ended:
                return GONE, None
            if moved_session(session):
                return UNSHOWN, None
            call = common.run_herdr(["agent", "get", entry["pane_id"]], 30)
            agent = ((call.get("json") or {}).get("result") or {}).get("agent") or {}
            if call.get("exit") == 0 and agent:
                status = agent.get("agent_status")
                if status not in failures.DEAD_STATUSES and (
                        not session or reports.session_identity(agent) in (session, None)
                        or reports.pane_shows(session, entry["pane_id"])):
                    if not session and moved_session(reports.session_identity(agent)):
                        return UNSHOWN, None
                    return status or UNKNOWN, agent.get("state_change_seq")
            elif failures.observation(call) != failures.WORKER_GONE:
                return UNKNOWN, None
            if not rebound:
                investigate.bind_session(herdr["ledger"], herdr["attempt_id"])
        if not session:
            return GONE, None
        listing = common.run_herdr(["agent", "list"], 30)
    except common.HerdrCallError:
        return UNKNOWN, None
    agents = ((listing.get("json") or {}).get("result") or {}).get("agents")
    if listing.get("exit") != 0 or not isinstance(agents, list):
        return UNKNOWN, None
    if any(isinstance(a, dict) and reports.session_identity(a) == session
           and a.get("agent_status") not in failures.DEAD_STATUSES for a in agents):
        return UNSHOWN, None
    return (UNSHOWN if ended is False else GONE), None


@contextmanager
def sending(root: Path, name: str):
    investigate, _, _ = _modules()
    with (investigate.run_path(root, name) / "send.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield stream.fileno()


def envelope_of(output: str) -> dict:
    try:
        found = json.loads(output.strip().splitlines()[-1])
        if found.get("detail_path"):
            found = json.loads(Path(found["detail_path"]).read_text(encoding="utf-8"))
        return found
    except (OSError, ValueError, IndexError, AttributeError):
        return {}


def judge(returncode: int, output: str) -> str:
    envelope = envelope_of(output)
    result, error = envelope.get("result"), envelope.get("error")
    if returncode == 0 and isinstance(result, dict):
        nothing = result.get("confirmed_by") == "worker_report" and not result.get("prompts")
        return "unsent" if nothing else "started"
    if not isinstance(error, dict) or error.get("given", True):
        return "unstarted"
    return "held" if error.get("held") else "unsent"


def send(root: Path, name: str, herdr: dict, text: str, lock: int) -> tuple[str, str]:
    if herdr.get("host_agent"):
        return send_hosted(herdr, text)
    if not herdr.get("ledger") or not herdr.get("attempt_id"):
        return "unsent", "the investigation records no agent"
    investigate, _, _ = _modules()
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as message:
        message.write(text.rstrip("\n") + "\n")
        message.flush()
        try:
            investigate.bind_session(herdr["ledger"], herdr["attempt_id"])
            if moved(herdr):
                return "unsent", "the agent's conversation was moved to a background session"
            done = subprocess.run(
                [sys.executable, str(HERE / "deliver.py"), "--target", name, "--created-file", herdr["ledger"],
                 "--text-file", message.name], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                env={**os.environ, "HERDR_ENV": "1"}, pass_fds=(lock,), start_new_session=True)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            return "unsent", str(error)
    output = f"deliver.py exited {done.returncode}\n{done.stdout}{done.stderr}"
    return judge(done.returncode, done.stdout), output


class Turn:

    def __init__(self, herdr: dict, *, delivered: bool, base: int | None = None):
        self.herdr = herdr
        self.started = delivered
        self.base = None if delivered else observe(herdr)[1] if base is None else base
        self.seq = None
        self.status = None

    def poll(self) -> str | None:
        status, seq = observe(self.herdr)
        self.status = status
        if status == GONE:
            return GONE
        if status in ("working", "blocked"):
            self.started = True
        elif status in FREE:
            if self.started or (isinstance(seq, int) and isinstance(self.base, int) and seq - self.base >= 2):
                self.seq = seq
                return "ended"
            if self.base is None:
                self.base = seq
        return None


def usage_reset(provider: str) -> float | None:
    if provider not in USAGE_PROVIDERS:
        return None
    try:
        override = os.environ.get("AGENT_HARNESS_USAGE_ARGV")
        if override:
            done = subprocess.run(json.loads(override), capture_output=True, text=True, timeout=120)
            read = json.loads(done.stdout)
        else:
            spec = importlib.util.spec_from_file_location(
                f"usage_{provider}", ROOT / f"harness/supervisor/usage_{provider}.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            read = module.read()
        resets = [w["reset_at"] for w in read.get("windows", [])
                  if w.get("used_percent") == 100 and isinstance(w.get("reset_at"), (int, float))]
    except Exception:
        return None
    return max(resets) if resets and max(resets) > time.time() else None


def texts_of(record: dict) -> list[str]:
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return [content]
    return [block.get("text") or "" for block in content or []
            if isinstance(block, dict) and block.get("type") == "text"]


def transcript_file(session: str | None, config_dir: str | None = None) -> Path | None:
    if not session or "/" in session:
        return None
    config = Path(config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
    return next(iter(sorted(config.glob(f"projects/*/{session}.jsonl"))), None)


def transcript_end(transcript: Path, tail: int = 1_000_000) -> dict:
    found: dict = dict(outcome=None, error=None, text=None, model=None)
    decided = False
    try:
        with transcript.open("rb") as stream:
            stream.seek(max(0, transcript.stat().st_size - tail))
            lines = stream.read().splitlines()
    except OSError:
        return found
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("type") not in ("user", "assistant") or record.get("isSidechain"):
            continue
        if record["type"] == "assistant":
            error = bool(record.get("isApiErrorMessage"))
            if not decided:
                decided = True
                if error:
                    kind = record.get("error")
                    found.update(outcome="usage_limit" if kind == "rate_limit" else "failed", error=kind,
                                 text=next(iter(texts_of(record)), None))
            model = (record.get("message") or {}).get("model")
            if not error and isinstance(model, str) and model != "<synthetic>":
                found["model"] = model
                return found
            continue
        if decided:
            continue
        texts = texts_of(record)
        if texts and texts[0].startswith(LOCAL_COMMAND):
            continue
        decided = True
        if any(text.startswith(INTERRUPTED) for text in texts):
            found["outcome"] = "interrupted"
    return found


def transcript_detail(herdr: dict) -> dict | None:
    entry = entry_of(herdr) or {}
    session = session_of(entry) or {}
    if session.get("agent") != "claude":
        return None
    path = transcript_file(session.get("value"))
    return transcript_end(path) if path else None


TURN_ENDS = ("task_complete", "turn_complete", "turn_aborted")
TURN_STARTS = ("task_started", "turn_started")


def codex_ending(herdr: dict) -> str | None:
    session = session_of(entry_of(herdr)) or {}
    thread = session.get("value") if session.get("agent") == "codex" else None
    if not isinstance(thread, str) or not thread or "/" in thread:
        return None
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    for rollout in sorted(home.glob(f"sessions/*/*/*/rollout-*-{thread}.jsonl")):
        with rollout.open("rb") as stream:
            stream.seek(max(0, rollout.stat().st_size - 1_000_000))
            lines = stream.read().splitlines()
        for line in reversed(lines):
            try:
                record = json.loads(line)
            except ValueError:
                continue
            payload = record.get("payload") if record.get("type") == "event_msg" else None
            kind = payload.get("type") if isinstance(payload, dict) else None
            if kind in TURN_STARTS:
                return None
            if kind in TURN_ENDS:
                return "interrupted" if kind == "turn_aborted" and payload.get("reason") == "interrupted" else None
    return None


def stamped(record: dict) -> float | None:
    stamp = record.get("timestamp")
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def tail_records(path: Path, since: float, tail: int = 20_000_000):
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - tail))
        lines = stream.read().splitlines()
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        at = stamped(record)
        if at is not None and at < since:
            return
        yield record


def claude_call(record: dict) -> bool:
    content = (record.get("message") or {}).get("content")
    return record.get("type") == "assistant" and isinstance(content, list) and any(
        isinstance(block, dict) and block.get("type") == "tool_use" for block in content)


def codex_call(record: dict) -> bool:
    payload = record.get("payload")
    kind = payload.get("type") if isinstance(payload, dict) else None
    return record.get("type") == "response_item" and isinstance(kind, str) and kind.endswith("_call")


def calls_since(herdr: dict, since: float) -> bool | None:
    try:
        session = session_of(entry_of(herdr)) or {}
        agent, value = session.get("agent"), session.get("value")
        if not isinstance(value, str) or not value or "/" in value:
            return None
        if agent == "claude":
            path, found = transcript_file(value), claude_call
        elif agent == "codex":
            home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
            path, found = next(iter(sorted(home.glob(f"sessions/*/*/*/rollout-*-{value}.jsonl"))), None), codex_call
        else:
            return None
        if path is None:
            return None
        return any(found(record) for record in tail_records(path, since))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def turn_failure(herdr: dict, provider: str | None) -> str | None:
    if herdr.get("host_agent"):
        try:
            row = hosted_row(herdr) or {}
        except (OSError, ValueError, KeyError):
            return None
        if row.get("limit"):
            return "usage_limit"
        outcome = row.get("last_outcome")
        return None if outcome == "completed" else outcome
    if provider == "claude":
        return (transcript_detail(herdr) or {}).get("outcome")
    if provider == "codex" and (ending := codex_ending(herdr)):
        return ending
    return "usage_limit" if usage_reset(provider or "") else None
