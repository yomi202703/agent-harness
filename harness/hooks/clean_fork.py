#!/usr/bin/env python3
"""PreToolUse clean-fork gate ── refuse a spawn that ships bulk parent context.

What this enforces: a child's prompt is task text plus the path of the contract
it works against. Pasting the parent's own material into it ── file contents
already on disk, transcript excerpts, prior findings ── is opt-in, and the
opt-in is one written line saying why. The cost being controlled is not the
paste itself but its shape: the child re-reads material it could have opened by
path, the parent pays for it once in its own window and again in the spawn
call, and nothing downstream can tell which parts of the child's answer came
from the contract and which from a snapshot of the parent that is already
stale. A path stays true after the file changes; a paste does not.

The opt-in is a line of the prompt beginning `parent-context:` followed by at
least MIN_REASON_CHARS characters of reason. The marker alone is a checkbox and
would be typed reflexively, which is why the reason has to be long enough to be
a sentence; 20 characters is roughly the shortest honest one ("reviewing prior
findings" is 24). The gate never reads the reason ── it only requires that one
exist and be legible to whoever audits the spawn later.

BULK_CHARS is 4,000, and the number is measured rather than picked. Across the
3,710 local transcripts under ~/.claude/projects the 1,945 recorded Agent/Task
spawns have median prompt length 2,139 characters, p75 3,137 and p90 4,309, so
4,000 sits just under the ninetieth percentile: it leaves the ordinary shape
(task text plus a contract path, which lands well below p75) untouched and
binds on roughly the top eighth of spawns, which is where a prompt stops being
instructions and starts being an attachment. A threshold at the median would
refuse more than half of all historical spawns and would be removed within the
week; one at 6,000 would catch 1.4 per cent and enforce nothing. It is a
character count, not a token count, because the payload carries the string and
counting characters needs no tokeniser and no guess about the model.

Fail direction: ALLOW. An unparseable payload, a tool_input that is not a dict,
a prompt that is not a string ── every one of them exits 0. This is the same
direction as obs_budget.py and the opposite of exec_guard.py, deliberately.
exec-guard refuses acts that are dangerous in themselves, so doubt there argues
for refusal. This one refuses acts that are merely expensive and untidy, and
the likeliest cause of a payload it cannot parse is a platform change to the
Agent tool's input shape, not an evasion. A gate that bricks every delegation
the first time a field is renamed costs more than every paste it would ever
have stopped.

Matcher scope: the spawn tool's canonical name is `Agent` (Claude Code 2.1.222
maps the legacy alias `Task` onto it, and the matcher string is alias-expanded
before comparison, so either spelling matches). Both names are accepted here so
the script is correct whichever one the payload carries. Claude only: codex was
not verified to carry PreToolUse.
"""
from __future__ import annotations

import json
import re
import sys

# Just under the p90 of 1,945 measured spawn prompts; see the module docstring.
BULK_CHARS = 4_000

# Shortest length a stated reason can honestly be.
MIN_REASON_CHARS = 20

SPAWN_TOOLS = ("Agent", "Task")

# The opt-in line. `^` under re.M keeps it a line of its own: the marker
# appearing mid-sentence inside pasted material does not count as a reason.
REASON = re.compile(r"^[ \t]*parent-context[ \t]*:[ \t]*(\S.*)$", re.M | re.I)

ADVICE = (
    "If the child needs a file, give it the path and let it read what it "
    "actually uses; a path stays true after the file changes and a paste does "
    "not. If the parent context genuinely has to travel with the spawn, keep "
    "it and add one line saying why, e.g. `parent-context: the child grades "
    "output the parent already produced and cannot regenerate`."
)


def stated_reason(prompt: str) -> str | None:
    """The reason text of the opt-in line, or None if there is no usable one."""
    match = REASON.search(prompt)
    if match is None:
        return None
    reason = match.group(1).strip()
    return reason if len(reason) >= MIN_REASON_CHARS else None


def refuse(size: int) -> int:
    print(
        f"clean-fork: this spawn prompt is {size:,} characters, past the "
        f"{BULK_CHARS:,} mark where a prompt stops being task text and starts "
        "carrying the parent's own material, and it states no reason for "
        f"carrying it. {ADVICE}",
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

    if payload.get("tool_name") not in SPAWN_TOOLS:
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0

    prompt = tool_input.get("prompt")
    if not isinstance(prompt, str):
        return 0

    if len(prompt) <= BULK_CHARS:
        return 0
    if stated_reason(prompt) is not None:
        return 0
    return refuse(len(prompt))


if __name__ == "__main__":
    sys.exit(main())
