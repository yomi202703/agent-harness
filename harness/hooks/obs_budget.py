#!/usr/bin/env python3
"""PreToolUse observation budget ── refuse an unbounded read once context is large.

The cost this stops: an unbounded observation (`cat` on a large file, a `Read`
with no `limit`) lands its entire output in the context window. Early in a
session that is cheap. Once the window is already large it is the thing that
forces a compaction, and a compaction costs the whole session's working state,
not just the tokens the observation itself spent.

CEILING is 300,000 tokens, and it is NOT a free parameter. It is
30 per cent of the 1M window, which is exactly where compaction starts:
harness/config/settings.toml sets CLAUDE_AUTOCOMPACT_PCT_OVERRIDE = "30".
The gate is meant to bind just before the platform begins compacting, so the
two numbers are one number. Do not "tune" this in isolation ── if the override
moves, this moves with it, and if it does not, the gate either fires long
after compaction already happened or fires while there is still ample room.

Current context comes from the PreToolUse payload's `transcript_path`: the
last TAIL_CAP_BYTES of it are read, and the last main-loop `usage` row is
summed as input + cache_creation + cache_read.
That sum is what actually occupies the window; input_tokens alone is a small
fraction of it once prompt caching is on.

Fail direction: ALLOW. An unparseable payload, a missing or unreadable
transcript, a usage row that never appears ── every one of them exits 0. This
is the opposite of exec_guard.py, which denies on doubt, and the difference is
deliberate. exec-guard stops something dangerous, so a false allow is the
expensive error there. This one only saves money. A hook that bricks a session
because a transcript could not be read costs more than every observation it
would ever have bounded, so doubt resolves toward letting the work continue.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# Compaction starts at 30 per cent of the 1M window
# (harness/config/settings.toml, CLAUDE_AUTOCOMPACT_PCT_OVERRIDE = "30").
CEILING = 300_000

# A 93 MB transcript exists locally; the last usage row is always near the end.
TAIL_CAP_BYTES = 4 * 1024 * 1024

# A Bash command counts as bounded if any of these appear. The set is
# deliberately generous: a false "bounded" only forgoes a saving, while a
# false "unbounded" blocks work the model legitimately needs.
BOUNDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:head|tail|wc)\b"), "head/tail/wc"),
    # grep -c / --count, including clustered short flags (-rc, -ic). The
    # single-dash branch cannot match `--color`: after the first `-` the next
    # character is `-`, which is not a letter.
    (re.compile(r"\bgrep\b[^|;&\n]*\s(?:--count\b|-[a-zA-Z]*c[a-zA-Z]*\b)"), "grep -c"),
    (re.compile(r"\s-n\s*\d+\b"), "-n <number>"),
    # stdout redirected to a file. The lookbehind keeps `2>` out and the
    # trailing class keeps `>&2` out; both are stream plumbing, not a bound.
    (re.compile(r"(?<![0-9<>&])>>?\s*[^&\s|;<>]"), "redirect to a file"),
)

BASH_ADVICE = (
    "Add an output bound and re-run: pipe to `head -50` or `tail -50` for a "
    "slice, `| wc -l` if the count is what you need, `grep -c` for a match "
    "count, or redirect to a file and read a bounded slice of that."
)
READ_ADVICE = (
    "Add `limit` (with `offset` if the part you want is further down) and "
    "re-run. If the whole file is genuinely needed, read it in bounded slices."
)


def is_bounded(command: str) -> bool:
    return any(pattern.search(command) for pattern, _ in BOUNDS)


def context_tokens(transcript_path: object) -> int:
    """Tokens occupying the window right now, or 0 if that cannot be read.

    0 is the allow-everything answer on purpose: see the fail direction note
    in the module docstring.
    """
    if not isinstance(transcript_path, str) or not transcript_path:
        return 0
    try:
        path = Path(transcript_path)
        size = path.stat().st_size
        with path.open("rb") as fh:
            fh.seek(max(0, size - TAIL_CAP_BYTES))
            chunk = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return 0
    total = last_usage(chunk)
    return total if total > 0 else 0


def last_usage(chunk: str) -> int:
    """Window occupancy from the last main-loop usage row; sidechains are skipped."""
    context = 0
    for line in chunk.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("isSidechain"):
            continue
        msg = rec.get("message")
        usage = msg.get("usage") if isinstance(msg, dict) else None
        if isinstance(usage, dict):
            try:
                context = (
                    (usage.get("input_tokens") or 0)
                    + (usage.get("cache_creation_input_tokens") or 0)
                    + (usage.get("cache_read_input_tokens") or 0)
                )
            except TypeError:
                continue
    return context if isinstance(context, int) else 0


def refuse(used: int, what: str, advice: str) -> int:
    print(
        f"obs-budget: context is at {used:,} tokens, past the {CEILING:,} ceiling "
        "where compaction starts, so an unbounded observation here is what "
        f"triggers the compaction. {what} {advice}",
        file=sys.stderr,
    )
    return 2


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0

    tool = payload.get("tool_name")
    if tool not in ("Bash", "Read"):
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0

    used = context_tokens(payload.get("transcript_path"))
    if used < CEILING:
        return 0

    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str) or is_bounded(command):
            return 0
        return refuse(used, "This command bounds nothing.", BASH_ADVICE)

    limit = tool_input.get("limit")
    if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
        return 0
    return refuse(used, "This Read carries no `limit`.", READ_ADVICE)


if __name__ == "__main__":
    sys.exit(main())
