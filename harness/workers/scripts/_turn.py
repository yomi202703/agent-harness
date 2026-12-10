"""Judge an investigate agent, send it a message and see its turns end
(docs/specs/notice-route.md items 2 and 3; docs/specs/keep-investigate.md, the
state table of an item for the kept agent). The agent is
bound by its session, so one resumed in another pane, or after a reboot, is the
same agent.

It is *gone* when the Supervisor's registry shows that its session's process has
ended and no other process has taken the session up; when the registry holds no
process for it or cannot be read, when herdr answers and shows it in no pane. It is
*free* when herdr shows it `idle` or `done`. From the look to the judgment of
what came of it, one sending to an agent excludes every other (`sending`).

An agent the host runs (`host_agent` in its record) is free when its own report
says its turn has ended and gone when its record ends with its exit
(docs/specs/leave-herdr.md item 8); the Supervisor says both and sends the text.
"""
from __future__ import annotations

from contextlib import contextmanager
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
# A session not gone that herdr, answering, shows in no pane it can be sent to.
UNSHOWN = "unshown"
# herdr did not answer, or showed no status.
UNKNOWN = "unknown"
FREE = ("idle", "done")
# The runtimes whose usage the Supervisor can read.
USAGE_PROVIDERS = ("claude", "codex")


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
    """What the Supervisor holds of the agent the host runs, or None when it lists none; `OSError` when it does
    not answer."""
    agents = supervisor().rpc({"op": "agent_list"}, timeout=30)["agents"]
    return next((a for a in agents if a["id"] == herdr["host_agent"]), None)


def observe_hosted(herdr: dict) -> tuple[str, int | None]:
    try:
        row = hosted_row(herdr)
    except (OSError, ValueError, KeyError):
        return UNKNOWN, None
    if row is None:
        # A Supervisor started after the agent was closed lists it no more; its record is then compressed.
        directory = Path(herdr.get("host_directory") or "/nonexistent")
        return (GONE if (directory / "record.jsonl.gz").is_file() else UNKNOWN), None
    if row["status"] in ("closed", "ended"):
        return GONE, None
    if row["status"] != "attached":
        return UNKNOWN, None
    status = "blocked" if row.get("open_requests") else "working" if row.get("turn_open") else "idle"
    # herdr's sequence moves twice for a whole turn.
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


def registered(session: dict | None) -> dict | None:
    """What the Supervisor's registry holds of the session a ledger entry or
    herdr names, or None when it holds nothing or cannot be read."""
    if not session:
        return None
    try:
        sys.path.append(str(ROOT))
        from harness.supervisor import store
        from harness.supervisor.supervisor import session_key
        connection = store.Store(store.state_directory(), readonly=True)
        try:
            state = json.loads(connection.read_state() or "{}")
        finally:
            connection.close()
        return state["sessions"][session_key(session["agent"], session["value"])]
    except Exception:
        return None


def moved_session(session: dict | None) -> bool:
    """Whether the conversation of the process this session is bound to was
    moved to a background session, so nothing is typed into its pane
    (docs/specs/session-carry.md item 5)."""
    record = registered(session)
    if not record:
        return False
    sys.path.append(str(ROOT))
    from harness.supervisor import claude_sessions
    return claude_sessions.moved_away(record)


def moved(herdr: dict) -> bool:
    """`moved_session` of the session the agent's ledger entry records."""
    if herdr.get("host_agent"):
        return False
    return moved_session((entry_of(herdr) or {}).get("agent_session"))


def session_ended(session: dict | None) -> bool | None:
    """Whether the Supervisor's registry shows that the session's process has
    ended and no other process has taken the session up; None when it holds no
    process for the session or cannot be read."""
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
    """(status, state_change_seq) of the agent: herdr's status, or GONE, UNSHOWN
    or UNKNOWN."""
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
            session = entry.get("agent_session")
            ended = session_ended(session)
            if ended:
                return GONE, None
            if moved_session(session):
                return UNSHOWN, None
            call = common.run_herdr(["agent", "get", entry["pane_id"]], 30)
            agent = ((call.get("json") or {}).get("result") or {}).get("agent") or {}
            if call.get("exit") == 0 and agent:
                status = agent.get("agent_status")
                # A pane whose session herdr does not name is taken for the agent's.
                if status not in failures.DEAD_STATUSES and (
                        not session or reports.session_identity(agent) in (session, None)):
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
        return UNSHOWN, None  # Taken up, but in no one pane a message can go to.
    # In no pane: the registry may know the process still runs.
    return (UNSHOWN if ended is False else GONE), None


@contextmanager
def sending(root: Path, name: str):
    """One sending to this investigation's agent excludes every other, from the
    look at the agent to the judgment. Yields the lock's descriptor, which
    `send` hands to deliver.py so a sender that is killed holds the others back
    until its delivery has ended."""
    investigate, _, _ = _modules()
    with (investigate.run_path(root, name) / "send.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield stream.fileno()


def envelope_of(output: str) -> dict:
    """The result or error object of a deliver.py run, read whole from its
    detail file when the line was cut."""
    try:
        found = json.loads(output.strip().splitlines()[-1])
        if found.get("detail_path"):
            found = json.loads(Path(found["detail_path"]).read_text(encoding="utf-8"))
        return found
    except (OSError, ValueError, IndexError, AttributeError):
        return {}


def judge(returncode: int, output: str) -> str:
    """What came of a deliver.py run: `started`; `held`, nothing sent and the
    message can wait; `unsent`, it could not be sent; or `unstarted`, it may
    have reached the agent, which was not seen to start on it."""
    envelope = envelope_of(output)
    result, error = envelope.get("result"), envelope.get("error")
    if returncode == 0 and isinstance(result, dict):
        nothing = result.get("confirmed_by") == "worker_report" and not result.get("prompts")
        return "unsent" if nothing else "started"
    if not isinstance(error, dict) or error.get("given", True):
        return "unstarted"
    return "held" if error.get("held") else "unsent"


def send(root: Path, name: str, herdr: dict, text: str, lock: int) -> tuple[str, str]:
    """Send TEXT into the agent's tab with deliver.py, under `sending`; to an
    agent the host runs, through the Supervisor.
    Returns (outcome, output): `judge`'s word and what deliver.py printed."""
    if herdr.get("host_agent"):
        return send_hosted(herdr, text)
    if not herdr.get("ledger") or not herdr.get("attempt_id"):
        return "unsent", "the investigation records no agent"
    investigate, _, _ = _modules()
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as message:
        message.write(text.rstrip("\n") + "\n")
        message.flush()
        try:
            # Learns the session of an agent whose entry holds none yet, and
            # follows it to the pane it was resumed in.
            investigate.bind_session(herdr["ledger"], herdr["attempt_id"])
            if moved(herdr):  # Since the look that found it free.
                return "unsent", "the agent's conversation was moved to a background session"
            done = subprocess.run(
                [sys.executable, str(HERE / "deliver.py"), "--target", name, "--created-file", herdr["ledger"],
                 "--text-file", message.name], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                env={**os.environ, "HERDR_ENV": "1"}, pass_fds=(lock,))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            return "unsent", str(error)
    output = f"deliver.py exited {done.returncode}\n{done.stdout}{done.stderr}"
    return judge(done.returncode, done.stdout), output


class Turn:
    """The turn in progress, or the next one. `delivered` says a message was
    just taken in, so the agent's next rest ends that turn; otherwise a turn
    must first be seen to start."""

    def __init__(self, herdr: dict, *, delivered: bool):
        self.herdr = herdr
        self.started = delivered
        self.base = None if delivered else observe(herdr)[1]

    def poll(self) -> str | None:
        """`ended` once the turn has ended, `gone` when the agent is gone,
        else None."""
        status, seq = observe(self.herdr)
        if status == GONE:
            return GONE
        if status in ("working", "blocked"):
            self.started = True
        elif status in FREE:
            # A whole turn between two reads moves the sequence twice; a
            # `done` the owner has looked at moves it once.
            if self.started or (isinstance(seq, int) and isinstance(self.base, int) and seq - self.base >= 2):
                return "ended"
        return None


def usage_reset(provider: str) -> float | None:
    """The reset time when the provider's usage limit is reached, else None."""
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
        return None  # An unreadable usage is no limit, as the Supervisor reads it.
    return max(resets) if resets and max(resets) > time.time() else None


def last_answer_error(herdr: dict) -> str | None:
    """The error of the last answer in the agent's Claude Code transcript, as
    `rate_limit` or `server_error`, or None."""
    entry = entry_of(herdr) or {}
    session = (entry.get("agent_session") or {}).get("value")
    if not session or "/" in session:
        return None
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
    for transcript in config.glob(f"projects/*/{session}.jsonl"):
        with transcript.open("rb") as stream:
            stream.seek(max(0, transcript.stat().st_size - 1_000_000))
            lines = stream.read().splitlines()
        for line in reversed(lines):
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record.get("type") == "assistant" and not record.get("isSidechain"):
                return str(record.get("error") or "error") if record.get("isApiErrorMessage") else None
    return None


def turn_failure(herdr: dict, provider: str | None) -> tuple[str, float | None] | None:
    """What stopped the turn that just ended: ("limit", when it resets or
    None), ("error", None), or None. A Claude Code agent's transcript says so;
    for the others only a reached usage limit can be seen. The host's record
    says it of an agent the host runs."""
    if herdr.get("host_agent"):
        try:
            row = hosted_row(herdr) or {}
        except (OSError, ValueError, KeyError):
            return None
        if row.get("limit"):
            return "limit", row["limit"].get("reset_at") or time.time() + 3600
        return ("error", None) if row.get("last_outcome") == "failed" else None
    if provider == "claude":
        error = last_answer_error(herdr)
        if error is None:
            return None
        if error != "rate_limit":
            return "error", None
        return "limit", usage_reset(provider) or time.time() + 3600
    reset = usage_reset(provider or "")
    return ("limit", reset) if reset else None
