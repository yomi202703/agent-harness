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

CTX_WARN_PCT = 50
CTX_ALERT_PCT = 75
ANSI_GREEN, ANSI_YELLOW, ANSI_RED = 32, 33, 31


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


def short_model(data):
    display = (data.get("model") or {}).get("display_name") or "?"
    words = display.split()
    return words[0] if words else "?"


def human_tokens(count):
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1000:
        return f"{count // 1000}k"
    return str(count)


def context_segment(data):
    window = data.get("context_window") or {}
    total = int(window.get("total_input_tokens") or 0) + int(window.get("total_output_tokens") or 0)
    if not total:
        return None
    used = window.get("used_percentage")
    if used is None:
        return f"ctx {human_tokens(total)}"
    pct = round(float(used))
    color = ANSI_RED if pct >= CTX_ALERT_PCT else ANSI_YELLOW if pct >= CTX_WARN_PCT else ANSI_GREEN
    return f"ctx \033[{color}m{human_tokens(total)} {pct}%\033[0m"


def claude_segment(data):
    parts = [f"🤖 {short_model(data)}"]
    context = context_segment(data)
    if context:
        parts.append(context)
    rate_limits = data.get("rate_limits") or {}
    parts.append(f"5h {fmt_window(rate_limits.get('five_hour') or {}, CLAUDE_PCT_FIELD)}")
    parts.append(f"7d {fmt_window(rate_limits.get('seven_day') or {}, CLAUDE_PCT_FIELD)}")
    return " · ".join(parts)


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
