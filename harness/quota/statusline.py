"""Claude Code statusLine: show Claude Max + Codex weekly quota.

Claude data: v2.1.80+ injects `rate_limits` into statusLine stdin JSON for
Pro/Max subscribers. Field is absent for API-key sessions and before first
API response of a session.

Codex data: read off disk by quota_common, so it is only as fresh as the last
Codex prompt; an elapsed window is flagged `(stale)`.

Side effect: each render also persists the Claude `rate_limits` to the shared
cache (best-effort, never fatal) so a Codex session or agent-quota.py can read
Claude's quota without a live Claude statusLine render. Override the path with
the CLAUDE_RL_CACHE env var.

Deployed to ~/.claude/statusline.py as a symlink by harnessctl, which is what
lets `import quota_common` resolve back to this directory.
"""
import json
import sys
import time

from quota_common import (
    CLAUDE_PCT_FIELD,
    CODEX_PCT_FIELD,
    CodexUnavailable,
    codex_week_window,
    read_codex_rate_limits,
    remaining_pct,
    write_claude_cache,
)


def fmt_window(window, pct_field):
    remaining = remaining_pct(window, pct_field)
    if remaining is None:
        return "—"
    out = f"{remaining:.0f}%"
    resets_at = window.get("resets_at")
    if not resets_at:
        return out
    secs = int(float(resets_at) - time.time())
    if secs <= 0:
        return out + " (stale)"
    if secs >= 86400:
        return out + f" ({secs // 86400}d{(secs % 86400) // 3600}h)"
    if secs >= 3600:
        return out + f" ({secs // 3600}h{(secs % 3600) // 60}m)"
    if secs >= 60:
        return out + f" ({secs // 60}m)"
    return out + " (<1m)"


def claude_segment(data):
    model = (data.get("model") or {}).get("display_name") or "?"
    rate_limits = data.get("rate_limits") or {}
    five = fmt_window(rate_limits.get("five_hour") or {}, CLAUDE_PCT_FIELD)
    week = fmt_window(rate_limits.get("seven_day") or {}, CLAUDE_PCT_FIELD)
    return f"🤖 {model} · 5h {five} · 7d {week}"


def codex_segment():
    try:
        rate_limits, _ = read_codex_rate_limits()
    except CodexUnavailable:
        return None
    return f"Codex 7d {fmt_window(codex_week_window(rate_limits), CODEX_PCT_FIELD)}"


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.stdout.write("statusline: bad stdin\n")
        return
    write_claude_cache((data.get("model") or {}).get("display_name"), data.get("rate_limits"))
    line = claude_segment(data)
    codex = codex_segment()
    if codex:
        line += "  |  " + codex
    sys.stdout.write(line + "\n")


if __name__ == "__main__":
    main()
