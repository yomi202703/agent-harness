"""Deliver a message to an investigate agent and see its turns end
(docs/specs/keep-investigate.md, the state tables of an investigation and of an
item for the kept agent). The agent is bound by its session, so one resumed in
another pane, or after a reboot, is the same agent.
"""
from __future__ import annotations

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
# The runtimes whose usage the Supervisor can read.
USAGE_PROVIDERS = ("claude", "codex")


def _modules():
    sys.path.insert(0, str(ROOT / "scripts"))
    import investigate
    common, _, failures = investigate.herdr_modules()
    return investigate, common, failures


def poll_seconds() -> float:
    return float(os.environ.get("AGENT_HARNESS_TURN_POLL_S", "2"))


def entry_of(herdr: dict) -> dict | None:
    _, common, _ = _modules()
    saved = common.load_ledger(herdr["ledger"]) or {}
    return next((e for e in saved.get("created", []) if e.get("attempt_id") == herdr.get("attempt_id")), None)


def observe(herdr: dict) -> tuple[str, int | None]:
    """(status, state_change_seq) of the agent: herdr's status, `gone` when its
    session has ended, `unknown` when herdr could not be read."""
    investigate, common, failures = _modules()
    for rebound in (False, True):
        entry = entry_of(herdr)
        if not entry or not entry.get("pane_id"):
            return GONE, None
        call = common.run_herdr(["agent", "get", entry["pane_id"]], 30)
        agent = ((call.get("json") or {}).get("result") or {}).get("agent") or {}
        if call.get("exit") == 0 and agent:
            session = entry.get("agent_session")
            _, reports, _ = investigate.herdr_modules()
            if not session or reports.session_identity(agent) in (session, None):
                status = agent.get("agent_status")
                if status not in failures.DEAD_STATUSES:
                    return status or "unknown", agent.get("state_change_seq")
        elif failures.observation(call) != failures.WORKER_GONE:
            return "unknown", None
        if not rebound:
            investigate.bind_session(herdr["ledger"], herdr["attempt_id"])
    return GONE, None


def deliver(root: Path, name: str, herdr: dict, text: str) -> str | None:
    """Deliver TEXT into the agent's tab; why it failed, or None."""
    investigate, _, _ = _modules()
    if not herdr.get("ledger") or not herdr.get("attempt_id"):
        return "the investigation records no agent"
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as message:
        message.write(text.rstrip("\n") + "\n")
        message.flush()
        try:
            investigate.bind_session(herdr["ledger"], herdr["attempt_id"])
            done = subprocess.run(
                [sys.executable, str(HERE / "deliver.py"), "--target", name, "--created-file", herdr["ledger"],
                 "--text-file", message.name], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                env={**os.environ, "HERDR_ENV": "1"})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            return str(error)
    if done.returncode:
        return f"deliver.py exited {done.returncode}: {done.stdout[-400:]}{done.stderr[-400:]}"
    return None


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
        elif status in ("idle", "done"):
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
    for the others only a reached usage limit can be seen."""
    if provider == "claude":
        error = last_answer_error(herdr)
        if error is None:
            return None
        if error != "rate_limit":
            return "error", None
        return "limit", usage_reset(provider) or time.time() + 3600
    reset = usage_reset(provider or "")
    return ("limit", reset) if reset else None
