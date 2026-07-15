"""Shared reads for the two quota surfaces.

statusline.py (the Claude Code statusLine) and agent-quota.py (a command usable
from either agent's session) answer the same question from the same two places
on disk. The reading lives here; the formatting stays with each caller, because
they render at different widths for different readers.

The Claude cache file is a writer/reader contract between exactly those two
scripts, so both sides of it live in this module. Renaming a field cannot
desync them, because there is only one place to rename it.
"""
import glob
import json
import os
import time

CLAUDE_PCT_FIELD = "used_percentage"
CODEX_PCT_FIELD = "used_percent"
CLAUDE_RL_CACHE = os.environ.get("CLAUDE_RL_CACHE") or os.path.join(
    os.path.expanduser("~"), ".claude", "rate-limits-cache.json"
)

# Codex does not pin the weekly quota to a fixed slot, so a window is claimed as
# weekly by its width. Six days clears the retired 5h window without demanding
# that seven be exact.
CODEX_WEEK_MIN_MINUTES = 6 * 24 * 60

# Rollouts grow without bound; the newest rate_limits sits at the tail.
CODEX_TAIL_BYTES = 65536


def remaining_pct(window, pct_field):
    """Headroom left in `window`, or None when the field is absent.

    The stored field is *used* percentage and every caller renders the
    remainder, so the inversion happens once, here.
    """
    used = window.get(pct_field)
    if used is None:
        return None
    return max(0.0, 100.0 - float(used))


def write_claude_cache(model, rate_limits):
    """Persist Claude's rate_limits so readers outside a live render can see them.

    Best-effort: every failure is swallowed, because the statusLine must render
    whether or not this succeeds. Written via temp + replace so a concurrent
    reader never catches a half-written file.
    """
    if not rate_limits:
        return
    try:
        payload = {"model": model, "rate_limits": rate_limits, "ts": time.time()}
        os.makedirs(os.path.dirname(CLAUDE_RL_CACHE), exist_ok=True)
        tmp = CLAUDE_RL_CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        os.replace(tmp, CLAUDE_RL_CACHE)
    except Exception:
        pass


def read_claude_cache():
    """The payload written by write_claude_cache, or None if it cannot be read."""
    try:
        with open(CLAUDE_RL_CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


class CodexUnavailable(Exception):
    """No Codex rate_limits could be read. `reason` is one of the tags below.

    Raised rather than returned so each caller can word the failure for its own
    surface: the statusLine drops the segment, the command prints a row saying
    which of the three things went wrong.
    """

    NO_SESSION = "no-session"
    UNREADABLE = "unreadable"
    NO_RATE_LIMITS = "no-rate-limits"

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def read_codex_rate_limits():
    """Return (rate_limits, mtime) from the newest Codex rollout.

    Codex writes payload.rate_limits on every token_count event, so the last
    such line in the newest rollout is the freshest snapshot on disk. The
    snapshot is only as fresh as the last Codex prompt, which is why the mtime
    comes back with it.
    """
    home = os.path.expanduser("~")
    files = glob.glob(
        os.path.join(home, ".codex", "sessions", "**", "rollout-*.jsonl"),
        recursive=True,
    )
    if not files:
        raise CodexUnavailable(CodexUnavailable.NO_SESSION)
    newest = max(files, key=os.path.getmtime)
    try:
        with open(newest, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - CODEX_TAIL_BYTES))
            tail = f.read().decode("utf-8", errors="ignore")
    except OSError as error:
        raise CodexUnavailable(CodexUnavailable.UNREADABLE) from error
    for line in reversed(tail.splitlines()):
        if "rate_limits" not in line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        rate_limits = (obj.get("payload") or {}).get("rate_limits")
        if rate_limits:
            return rate_limits, os.path.getmtime(newest)
    raise CodexUnavailable(CodexUnavailable.NO_RATE_LIMITS)


def codex_week_window(rate_limits):
    """The weekly window, selected by width rather than by slot."""
    windows = [rate_limits.get("primary") or {}, rate_limits.get("secondary") or {}]
    for window in windows:
        if int(window.get("window_minutes") or 0) >= CODEX_WEEK_MIN_MINUTES:
            return window
    return rate_limits.get("secondary") or rate_limits.get("primary") or {}
