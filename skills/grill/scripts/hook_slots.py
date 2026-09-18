#!/usr/bin/env python3
"""UserPromptSubmit hook ── re-inject grill's slot fill state every turn.

Prose read once decays over a long session; this is the enforcement half of
grill's "scripts are the contract" rule. Silent for any session whose working
tree carries no live slot table, so the ordinary cost is one stat per prompt.

Does not import slots.py: hooks must run independently of the skill's
install state, so the slug rule and the state layout are duplicated here in
the same shape session-cut's cut_watch/cut_sense pair uses. Change them in
slots.py and here at once, or the hook goes blind.

Binding: slots.py cannot see a session id (the model's Bash carries none),
so the first session that prompts over an unbound table claims it here, and
any other session is told the table exists without being shown it ── the same
sibling rule session-cut carries, for the same reason: reading another
session's state as your own is worse than a cold start.

Fails OPEN everywhere: this layer aids memory and gates nothing. The gate is
scripts/gate.py at handoff. A table with an unreadable schema is reported
rather than eaten ── corruption must not present as a cold start.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

READ_SCHEMAS = (1, 2)  # 1 predates the question ledger; read both
TTL_HOURS = 72
CONTEXT_CAP_BYTES = 4000
SLOT_ORDER = ("outcome", "constraint", "out_of_scope", "done_criteria")
Q_STATUSES = ("open", "asked", "resolved", "dropped")
LIVE_STATUSES = ("open", "asked")


def _questions_ok(questions: object) -> bool:
    """Duplicated from slots._questions_ok ── hooks run independently.
    Change both together or corruption presents as a cold start."""
    if not isinstance(questions, list):
        return False
    seen: set[int] = set()
    for row in questions:
        if not isinstance(row, dict):
            return False
        qid = row.get("id")
        if isinstance(qid, bool) or not isinstance(qid, int):
            return False
        if qid in seen:
            return False
        seen.add(qid)
        text = row.get("text")
        if (not isinstance(text, str) or not text.strip()
                or "\n" in text or "\r" in text):
            return False
        if row.get("born_from") not in SLOT_ORDER:
            return False
        if row.get("status") not in Q_STATUSES:
            return False
        if "note" in row:
            note = row.get("note")
            if not isinstance(note, str) or "\n" in note or "\r" in note:
                return False
    return True


READING_MAX_BYTES = 300
READINGS_MAX = 5
SLOT_NAMES = SLOT_ORDER


def _reading_item_ok(item: object) -> bool:
    if not isinstance(item, dict):
        return False
    for key in ("reading", "instance"):
        val = item.get(key)
        if not isinstance(val, str) or not val.strip():
            return False
        if "\n" in val or "\r" in val:
            return False
        if len(val.encode("utf-8")) > READING_MAX_BYTES:
            return False
    return True


def _readings_ok(readings: object) -> bool:
    """Duplicated from slots._readings_ok ── change both together.
    None is fine (a table written before readings existed)."""
    if readings is None:
        return True
    if not isinstance(readings, list):
        return False
    for entry in readings:
        if not isinstance(entry, dict):
            return False
        if not isinstance(entry.get("ts"), str):
            return False
        idx = entry.get("said_index")
        if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0:
            return False
        if entry.get("born_from") not in SLOT_NAMES:
            return False
        items = entry.get("items")
        if (not isinstance(items, list) or not 1 <= len(items) <= READINGS_MAX
                or not all(_reading_item_ok(i) for i in items)):
            return False
        marked = entry.get("marked")
        if (isinstance(marked, bool) or not isinstance(marked, int)
                or not 1 <= marked <= len(items)):
            return False
    return True


def state_root() -> Path:
    override = os.environ.get("GRILL_STATE_ROOT")
    if override:
        return Path(override)
    return Path(os.path.expanduser("~/.local/state/agent-harness/grill"))


def _git_toplevel(cwd: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    top = out.stdout.strip()
    return top or None


def slug_for(cwd: str) -> str:
    """Same rule as slots.slug_for. Change both together.

    realpath first: this hook receives the payload's cwd string while
    slots.py sees the shell's, and on macOS those differ through /var ->
    /private/var. Unresolved, the two halves compute different slugs and
    this hook goes blind.
    """
    root = os.path.realpath(_git_toplevel(cwd) or cwd)
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(root).name) or "root"
    digest = hashlib.sha256(root.encode("utf-8")).hexdigest()[:10]
    # Session scoping: HERDR_PANE_ID reaches both the model's Bash and this
    # hook's process env, so two panes never share one state file. Absent
    # (non-herdr contexts), fall back to the legacy repo-only slug.
    pane = os.environ.get("HERDR_PANE_ID", "")
    pane_part = ("-" + re.sub(r"[^A-Za-z0-9._-]+", "-", pane)) if pane else ""
    return f"{name}-{digest}{pane_part}"


def is_expired(state: dict, now: datetime) -> bool:
    raw = state.get("updated")
    if not isinstance(raw, str):
        return True
    try:
        when = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return True
    return now > when + timedelta(hours=TTL_HOURS)


def render(state: dict) -> str:
    slot_vals = state.get("slots", {})
    names = [n for n in SLOT_ORDER if n in slot_vals]
    names += [n for n in slot_vals if n not in SLOT_ORDER]
    unfilled = [n for n in names if not slot_vals.get(n)]
    filled = [n for n in names if slot_vals.get(n)]
    lines = ["<grill-slots>"]
    if unfilled:
        lines.append("unfilled: " + ", ".join(unfilled))
    if filled:
        lines.append("filled:")
        lines.extend(f"- {n}: {slot_vals[n]}" for n in filled)
    questions = state.get("questions") or []
    live = [q for q in questions if q.get("status") in LIVE_STATUSES]
    # The last marked reading and the rule sit BEFORE the floor line and the
    # live questions, so the byte clip in main() drops questions, never these.
    readings = state.get("readings") or []
    if readings:
        last = readings[-1]
        item = last["items"][last["marked"] - 1]
        line = f"reading(last): {item['reading']}(例: {item['instance']})"
        if len(last["items"]) > 1:
            line += (f" ── {len(last['items']) - 1} more:"
                     " slots.py readings --list")
        lines.append(line)
    lines.append(
        "After regen.py, copy its 読み block into the reply verbatim, before"
        " Q:. It asks nothing; the hypothesis stands on the marked reading.")
    if unfilled:
        lines.append("Floor not met ── keep filling the table. The owner ends this session.")
        lines.append(
            "Fill order: look it up → propose a default"
            " → ask only on a real split.")
    else:
        lines.append(
            f"Floor met. Live questions: {len(live)}."
            " The owner ends this session ── do not propose handoff.")
        lines.extend(
            f"- q{q['id']} [{q['born_from']}] {q['text']}" for q in live[:3])
    lines.append("</grill-slots>")
    return "\n".join(lines)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    cwd = str(payload.get("cwd") or os.getcwd())
    session_id = str(payload.get("session_id") or "")
    path = state_root() / slug_for(cwd) / "state.json"
    if not path.is_file():
        return 0
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    out: dict = {}
    readable = (
        isinstance(state, dict)
        and state.get("schema") in READ_SCHEMAS
        and isinstance(state.get("slots"), dict)
        and (state.get("schema") == 1
             or (_questions_ok(state.get("questions"))
                 and _readings_ok(state.get("readings"))))
    )
    if not readable:
        out["systemMessage"] = (
            f"grill: slot table {path} has an unreadable schema; this hook"
            f" reads schema={'/'.join(map(str, READ_SCHEMAS))} only."
            " Reported rather than ignored so"
            " corruption does not present as a cold start.")
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if is_expired(state, datetime.now(timezone.utc)):
        return 0

    bound = state.get("session_id")
    if not bound and session_id:
        state["session_id"] = session_id
        try:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(state, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass  # binding is a courtesy; injection still proceeds
        bound = session_id
    if bound and session_id and bound != session_id:
        context = (
            "A grill slot table for this working tree belongs to another"
            " session (not shown). Do not open a second grill here.")
    else:
        context = render(state)
    clipped = context.encode("utf-8")[:CONTEXT_CAP_BYTES].decode(
        "utf-8", errors="ignore")
    out["hookSpecificOutput"] = {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": clipped,
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
