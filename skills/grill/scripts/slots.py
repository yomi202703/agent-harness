#!/usr/bin/env python3
"""Grill's slot table: what must be settled before handoff. stdlib only.

The slot list below IS the contract ── to change what grill must settle,
edit SLOTS here, not SKILL.md. Values are single-line by construction so
the hook can re-inject them every turn without flooding the context.

State lives at ~/.local/state/agent-harness/grill/<slug>/state.json, one
live table per working tree. The slug rule is the same as session-cut's
cut_watch/cut_sense pair; hook_slots.py duplicates it rather than
importing this file, because hooks must run independently ── change the
rule in both places at once or the hook goes blind.

The table is bound to a session by hook_slots.py, not here: this script
runs inside the model's Bash tool, which carries no session id. `open`
therefore refuses while a live, unexpired table exists in the same tree ──
two concurrent grills over one tree would otherwise write over each
other in silence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = 1
TTL_HOURS = 72

# name -> what an explicit value here answers. Frame-level only: execution
# concerns (enforcement scripts, escalation rules, verification steps) belong
# to the successor's plan template, not to grill.
SLOTS: tuple[tuple[str, str], ...] = (
    ("outcome", "the visible change, in one sentence"),
    ("constraint", "what must hold while getting there"),
    ("out_of_scope", "what this work will not do"),
    ("done_criteria", "the observation that ends the work"),
)
SLOT_NAMES = tuple(name for name, _ in SLOTS)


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
    """Same rule as hook_slots.slug_for. Change both together.

    realpath first: the hook receives the payload's cwd string while this
    script sees the shell's, and on macOS those differ through /var ->
    /private/var. Unresolved, the two halves compute different slugs and
    the hook goes blind.
    """
    root = os.path.realpath(_git_toplevel(cwd) or cwd)
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(root).name) or "root"
    digest = hashlib.sha256(root.encode("utf-8")).hexdigest()[:10]
    return f"{name}-{digest}"


def state_path(cwd: str) -> Path:
    return state_root() / slug_for(cwd) / "state.json"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def stamp(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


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


def load(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return None
    if not isinstance(data.get("slots"), dict):
        return None
    return data


def save(path: Path, state: dict) -> None:
    state["updated"] = stamp(now_utc())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    tmp.replace(path)


def fresh_state(cwd: str) -> dict:
    return {
        "schema": SCHEMA,
        "cwd": _git_toplevel(cwd) or cwd,
        "session_id": None,
        "updated": stamp(now_utc()),
        "slots": {name: None for name in SLOT_NAMES},
    }


def render(state: dict) -> str:
    lines = []
    unfilled = [n for n in SLOT_NAMES if not state["slots"].get(n)]
    filled = [n for n in SLOT_NAMES if state["slots"].get(n)]
    if unfilled:
        hints = dict(SLOTS)
        lines.append("unfilled:")
        lines.extend(f"- {n} ── {hints[n]}" for n in unfilled)
    if filled:
        lines.append("filled:")
        lines.extend(f"- {n}: {state['slots'][n]}" for n in filled)
    return "\n".join(lines)


def cmd_open(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    existing = load(path)
    if existing and not is_expired(existing, now_utc()) and not args.force:
        print(
            f"a live slot table already exists (updated {existing['updated']},"
            f" {path}). Run `close` first, or `open --force` to replace it.",
            file=sys.stderr)
        return 1
    state = fresh_state(os.getcwd())
    save(path, state)
    print(f"opened {path}")
    print(render(state))
    return 0


def _live_state(path: Path) -> dict | None:
    state = load(path)
    if state is None or is_expired(state, now_utc()):
        return None
    return state


def cmd_set(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    if args.slot not in SLOT_NAMES:
        print(
            f"unknown slot {args.slot!r}; slots are: {', '.join(SLOT_NAMES)}",
            file=sys.stderr)
        return 1
    value = " ".join(args.value).strip()
    if not value:
        print("value must be non-empty", file=sys.stderr)
        return 1
    if "\n" in value or "\r" in value:
        print("value must be a single line", file=sys.stderr)
        return 1
    state["slots"][args.slot] = value
    save(path, state)
    print(render(state))
    return 0


def cmd_unset(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    if args.slot not in SLOT_NAMES:
        print(
            f"unknown slot {args.slot!r}; slots are: {', '.join(SLOT_NAMES)}",
            file=sys.stderr)
        return 1
    state["slots"][args.slot] = None
    save(path, state)
    print(render(state))
    return 0


def cmd_show(_args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    print(f"slot table {path} (updated {state['updated']})")
    print(render(state))
    return 0


def cmd_close(_args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    if not path.exists():
        print("nothing to close.")
        return 0
    path.unlink()
    print(f"closed {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Grill's slot table: what must be settled before handoff.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_open = sub.add_parser("open", help="start a slot table for this tree")
    p_open.add_argument("--force", action="store_true")
    p_open.set_defaults(func=cmd_open)
    p_set = sub.add_parser("set", help="record a settled slot")
    p_set.add_argument("slot")
    p_set.add_argument("value", nargs="+")
    p_set.set_defaults(func=cmd_set)
    p_unset = sub.add_parser("unset", help="reopen a slot")
    p_unset.add_argument("slot")
    p_unset.set_defaults(func=cmd_unset)
    p_show = sub.add_parser("show", help="print the table")
    p_show.set_defaults(func=cmd_show)
    p_close = sub.add_parser("close", help="remove the table")
    p_close.set_defaults(func=cmd_close)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
