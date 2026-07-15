# Derived from github.com/yzhao062/anywhere-agents (Apache-2.0)
"""Cross-agent quota: show Claude 5h / 7d and Codex 7d remaining from disk.

Runs in any terminal, in either agent's session. This is the symmetric,
agent-independent view of usage that the Claude statusLine already shows
inside Claude Code, made readable from a Codex session (or a plain shell) too.

Data sources (both on disk, no live render or API call needed):
  - Claude: the cache statusline.py writes on each statusLine render
    (override via CLAUDE_RL_CACHE).
  - Codex:  most recent ~/.codex/sessions/**/rollout-*.jsonl.
Both reads live in quota_common, which also owns the writer side of the Claude
cache, so this file and statusline.py cannot drift apart on its format.

Each side is only as fresh as that agent's last activity; the age is shown
in brackets so a stale snapshot is obvious.

Run: python3 ~/.claude/agent-quota.py
"""
import os
import time

from quota_common import (
    CLAUDE_PCT_FIELD,
    CODEX_PCT_FIELD,
    CodexUnavailable,
    codex_week_window,
    read_claude_cache,
    read_codex_rate_limits,
    remaining_pct,
)

CODEX_UNAVAILABLE_TEXT = {
    CodexUnavailable.NO_SESSION: "(no session rollout found under ~/.codex/sessions/)",
    CodexUnavailable.UNREADABLE: "(latest rollout unreadable)",
    CodexUnavailable.NO_RATE_LIMITS: "(no rate_limits in latest rollout)",
}


def _age(ts):
    if not ts:
        return "?"
    secs = int(time.time() - float(ts))
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{secs // 60}m ago"
    if secs < 86400:
        return f"{secs // 3600}h{(secs % 3600) // 60}m ago"
    return f"{secs // 86400}d ago"


def _reset(window):
    resets_at = window.get("resets_at")
    if not resets_at:
        return ""
    secs = int(float(resets_at) - time.time())
    if secs <= 0:
        return "resetting"
    if secs >= 86400:
        return f"resets {secs // 86400}d{(secs % 86400) // 3600}h"
    if secs >= 3600:
        return f"resets {secs // 3600}h{(secs % 3600) // 60}m"
    if secs >= 60:
        return f"resets {secs // 60}m"
    return "resets <1m"


def _fmt(window, pct_field):
    # The rendered number is the remaining headroom. The "left" suffix makes the
    # row self-describing so neither a human nor an agent reads it inverted:
    # "94% left" means plenty of quota remains, not "94% consumed".
    remaining = remaining_pct(window, pct_field)
    if remaining is None:
        return "—"
    reset = _reset(window)
    return f"{remaining:.0f}% left" + (f" ({reset})" if reset else "")


def _codex_model():
    try:
        import tomllib
    except Exception:
        return "codex"
    path = os.path.join(os.path.expanduser("~"), ".codex", "config.toml")
    try:
        with open(path, "rb") as f:
            return tomllib.load(f).get("model") or "codex"
    except Exception:
        return "codex"


def claude_row():
    cache = read_claude_cache()
    if cache is None:
        return "Claude   (no statusLine cache yet — open Claude Code once to populate)"
    rate_limits = cache.get("rate_limits") or {}
    model = cache.get("model") or "?"
    five = _fmt(rate_limits.get("five_hour") or {}, CLAUDE_PCT_FIELD)
    week = _fmt(rate_limits.get("seven_day") or {}, CLAUDE_PCT_FIELD)
    return f"Claude   {model:<12}  5h {five:<20}  7d {week:<20}  [{_age(cache.get('ts'))}]"


def codex_row():
    try:
        rate_limits, mtime = read_codex_rate_limits()
    except CodexUnavailable as error:
        return "Codex    " + CODEX_UNAVAILABLE_TEXT[error.reason]
    week = _fmt(codex_week_window(rate_limits), CODEX_PCT_FIELD)
    return f"Codex    {_codex_model():<12}  7d {week:<20}  [{_age(mtime)}]"


def main():
    print(claude_row())
    print(codex_row())


if __name__ == "__main__":
    main()
