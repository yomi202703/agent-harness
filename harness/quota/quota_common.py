import glob
import json
import os
import time

CLAUDE_PCT_FIELD = "used_percentage"
CODEX_PCT_FIELD = "used_percent"
CLAUDE_RL_CACHE = os.environ.get("CLAUDE_RL_CACHE") or os.path.join(
    os.path.expanduser("~"), ".claude", "rate-limits-cache.json"
)

CODEX_WEEK_MIN_MINUTES = 6 * 24 * 60

CODEX_TAIL_BYTES = 65536


def remaining_pct(window, pct_field):
    used = window.get(pct_field)
    if used is None:
        return None
    return max(0.0, 100.0 - float(used))


def write_claude_cache(model, rate_limits):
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


class CodexUnavailable(Exception):

    NO_SESSION = "no-session"
    UNREADABLE = "unreadable"
    NO_RATE_LIMITS = "no-rate-limits"

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def read_codex_rate_limits():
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
    windows = [rate_limits.get("primary") or {}, rate_limits.get("secondary") or {}]
    for window in windows:
        if int(window.get("window_minutes") or 0) >= CODEX_WEEK_MIN_MINUTES:
            return window
    return rate_limits.get("secondary") or rate_limits.get("primary") or {}
