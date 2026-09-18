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

SCHEMA = 2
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

# Question ledger: every answer breeds questions; the table carries them
# until each has a disposition. live = open or asked ── a question handed to
# the owner without an answer back is still undecided.
Q_STATUSES = ("open", "asked", "resolved", "dropped")
LIVE_STATUSES = ("open", "asked")
Q_TEXT_MAX_BYTES = 500  # keeps the hook's top-3 within CONTEXT_CAP_BYTES
FORBIDDEN_TOKEN = "grill-slots"  # values must not be able to fake the hook block

# Owner's words, verbatim, in the order they were said. `set` checks every
# proper noun it is handed (a path, a file name, a date, a backticked name)
# against this log: a name the owner never uttered is a default the planner
# added, and the 2026-09-06 TDF frame misread began exactly there (a dated
# schedule file written into the outcome as its spine; the owner's はい was
# taken as consent to the file). Such a name is either refused or, with
# --ask, recorded together with a script-authored question per name.
SAID_MAX_BYTES = 4000
PROPER_TOKEN_PATTERNS = (
    re.compile(r"`([^`\n]+)`"),                                   # backticked name
    re.compile(r"(?<![\w/])(?:~|\.{1,2})?/?[\w.\-~()（）【】「」・]+(?:/[\w.\-~()（）【】「」・]+)+"),   # path (absolute, ~, or relative with a dir)
    re.compile(r"[\w\-()（）【】「」・]+(?:\.(?:md|pdf|pptx?|docx?|xlsx?|csv|json|py|toml|txt|html?))+\b"),  # file, multi-extension
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{4}/\d{1,2}/\d{1,2}\b|\b\d{8}\b|(?<!\d)\d{2}-\d{2}(?!\d)"),  # date
)
UNVERIFIED_Q = "既定に足した固有名「{token}」は owner の言葉に無い。owner はこれを指しているか"

# Readings: every way the owner's last answer can be taken, listed by the
# breeder before main digests it into a slot. One entry per regen run; the
# marked item is the reading the session proceeds on ── the session's own
# choice, never the owner's word, so it stays out of the breeder's prompt
# and the owner corrects it only by replying. History stays here for
# grill-plan and frame_doubt.py; the hook re-injects the last mark only.
READING_MAX_BYTES = 300
READINGS_MAX = 5
READING_MARK = " ← この読みで進める"
READING_PREFIX = "読み: "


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
    # Session scoping: HERDR_PANE_ID reaches both the model's Bash and this
    # hook's process env, so two panes never share one state file. Absent
    # (non-herdr contexts), fall back to the legacy repo-only slug.
    pane = os.environ.get("HERDR_PANE_ID", "")
    pane_part = ("-" + re.sub(r"[^A-Za-z0-9._-]+", "-", pane)) if pane else ""
    return f"{name}-{digest}{pane_part}"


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


def _questions_ok(questions: object) -> bool:
    """Strict row validation; a ledger that fails this is corruption."""
    if not isinstance(questions, list):
        return False
    seen: set[int] = set()
    for row in questions:
        if not isinstance(row, dict):
            return False
        qid = row.get("id")
        if isinstance(qid, bool) or not isinstance(qid, int):
            return False
        if qid in seen:  # duplicate ids are corruption, not a quirk
            return False
        seen.add(qid)
        text = row.get("text")
        if (not isinstance(text, str) or not text.strip()
                or "\n" in text or "\r" in text):
            return False
        if row.get("born_from") not in SLOT_NAMES:
            return False
        if row.get("status") not in Q_STATUSES:
            return False
        if "note" in row:
            note = row.get("note")
            if not isinstance(note, str) or "\n" in note or "\r" in note:
                return False
    return True


def load(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") not in (1, SCHEMA):
        return None
    if not isinstance(data.get("slots"), dict):
        return None
    if data.get("schema") == 1:
        # schema 1 predates the ledger: supply an empty one in memory and
        # write schema 2 on the next save. No migration step exists.
        data["schema"] = SCHEMA
        data["questions"] = []
        data["readings"] = []
        return data
    if not _questions_ok(data.get("questions")):
        return None
    if not _said_ok(data.get("said")):
        return None
    if not _readings_ok(data.get("readings")):
        return None
    data.setdefault("said", [])
    if data.get("readings") is None:
        # An explicit null passes _readings_ok (a table written before
        # readings existed); setdefault would keep it and record_readings
        # would then append to None.
        data["readings"] = []
    return data


def save(path: Path, state: dict) -> None:
    state["schema"] = SCHEMA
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
        "questions": [],
        "said": [],
        "readings": [],
    }


def _said_ok(said: object) -> bool:
    if said is None:
        return True
    if not isinstance(said, list):
        return False
    return all(isinstance(r, dict) and isinstance(r.get("text"), str)
               and isinstance(r.get("ts"), str) for r in said)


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
    """None is fine (a table written before readings existed), like _said_ok.
    _questions_ok treats None as corruption; do not copy that here."""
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


def record_readings(path: Path, born_from: str, items: list[dict],
                    said_index: int) -> dict:
    """Append one readings entry (marked on the first item) and save.

    Raises ValueError naming the violation; writes nothing on failure."""
    state = load(path)
    if state is None or is_expired(state, now_utc()):
        raise ValueError("no live slot table")
    if born_from not in SLOT_NAMES:
        raise ValueError(f"born_from {born_from!r} is not a slot")
    if isinstance(said_index, bool) or not isinstance(said_index, int) \
            or said_index < 0:
        raise ValueError(f"said_index must be an int >= 0, got {said_index!r}")
    if not isinstance(items, list) or not 1 <= len(items) <= READINGS_MAX:
        raise ValueError(f"items must hold 1..{READINGS_MAX} readings")
    for i, item in enumerate(items, 1):
        if not _reading_item_ok(item):
            raise ValueError(
                f"item {i} is not a reading/instance pair of non-empty"
                f" single lines within {READING_MAX_BYTES} bytes each")
        if FORBIDDEN_TOKEN in item["reading"] + item["instance"]:
            # Same guard as `set`: the hook interpolates this text inside
            # its <grill-slots> block, so it must not be able to close it.
            raise ValueError(f"item {i} contains {FORBIDDEN_TOKEN!r}")
    entry = {
        "ts": stamp(now_utc()),
        "said_index": said_index,
        "born_from": born_from,
        "items": [{"reading": i["reading"], "instance": i["instance"]}
                  for i in items],
        "marked": 1,
    }
    state.setdefault("readings", []).append(entry)
    save(path, state)
    return entry


def readings_block(entry: dict) -> str:
    """The owner-facing lines. One item: one line, no mark. Two or more:
    one line each, the mark on the marked line only."""
    items = entry["items"]
    lines = []
    for k, item in enumerate(items, 1):
        line = f"{READING_PREFIX}{item['reading']}(例: {item['instance']})"
        if len(items) > 1 and k == entry["marked"]:
            line += READING_MARK
        lines.append(line)
    return "\n".join(lines)


def said_corpus(state: dict) -> str:
    return "\n".join(r["text"] for r in state.get("said") or [])


def proper_tokens(value: str) -> list[str]:
    """Names in a slot value that must come from the owner: paths, files, dates, backticked names."""
    found: list[str] = []
    for rx in PROPER_TOKEN_PATTERNS:
        for m in rx.finditer(value):
            tok = (m.group(1) if m.groups() else m.group(0)).strip()
            if not any(ch.isalpha() for ch in tok) and "-" not in tok:
                continue   # "1/2" is a ratio, not a path; dates keep their dashes
            if tok and tok not in found:
                found.append(tok)
    return found


def unverified_tokens(value: str, state: dict) -> list[str]:
    corpus = said_corpus(state).lower()
    return [t for t in proper_tokens(value) if t.lower() not in corpus]


def question_line(row: dict) -> str:
    note = f" ({row['note']})" if row.get("note") else ""
    return f"q{row['id']} [{row['born_from']}] {row['text']} ── {row['status']}{note}"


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
    questions = state.get("questions", [])
    live = [q for q in questions if q.get("status") in LIVE_STATUSES]
    lines.append(f"questions: {len(live)} live / {len(questions)}")
    lines.extend(f"- q{q['id']} [{q['born_from']}] {q['text']}" for q in live)
    said = state.get("said") or []
    if said:
        lines.append(f"said: {len(said)} owner utterances on record")
    readings = state.get("readings") or []
    if readings:
        lines.append(f"readings: {len(readings)} entries on record")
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
    if FORBIDDEN_TOKEN in value:
        print(f"value must not contain {FORBIDDEN_TOKEN!r}", file=sys.stderr)
        return 1
    missing = unverified_tokens(value, state)
    if missing and not getattr(args, "ask", False):
        print(
            "unverified proper nouns (the owner never said them; record their"
            " words with `said` first, or `set --ask` to record the value and"
            " breed one question per name): " + ", ".join(missing),
            file=sys.stderr)
        return 2
    state["slots"][args.slot] = value
    qids: list[int] = []
    if missing:
        questions = state.setdefault("questions", [])
        for tok in missing:
            qid = max((q["id"] for q in questions), default=0) + 1
            questions.append({
                "id": qid, "text": UNVERIFIED_Q.format(token=tok),
                "born_from": args.slot, "status": "open",
            })
            qids.append(qid)
    save(path, state)
    if qids:
        print("bred " + ", ".join(f"q{q}" for q in qids)
              + " for names the owner has not said")
    print(render(state))
    return 0


def cmd_said(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    if args.list:
        for i, row in enumerate(state.get("said") or [], 1):
            print(f"{i}. [{row['ts']}] {row['text']}")
        return 0
    text = " ".join(args.text).strip()
    if not text:
        print("text must be non-empty (the owner's words, verbatim)", file=sys.stderr)
        return 1
    if len(text.encode("utf-8")) > SAID_MAX_BYTES:
        print(f"text exceeds {SAID_MAX_BYTES} bytes (UTF-8)", file=sys.stderr)
        return 1
    if FORBIDDEN_TOKEN in text:
        print(f"text must not contain {FORBIDDEN_TOKEN!r}", file=sys.stderr)
        return 1
    state.setdefault("said", []).append({"ts": stamp(now_utc()), "text": text})
    save(path, state)
    print(f"said #{len(state['said'])} recorded")
    return 0


def cmd_readings(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    readings = state.get("readings") or []
    if args.list and (args.verb is not None or args.k is not None):
        print("usage: readings --list | readings mark <k>", file=sys.stderr)
        return 2
    if args.list:
        if not readings:
            print("(no readings on record)")
            return 0
        for n, entry in enumerate(readings, 1):
            print(f"#{n} said#{entry['said_index']} [{entry['born_from']}]"
                  f" {entry['ts']}")
            print(readings_block(entry))
        return 0
    if args.verb == "mark" and args.k is not None:
        if not readings:
            print("no readings on record", file=sys.stderr)
            return 1
        entry = readings[-1]
        if not 1 <= args.k <= len(entry["items"]):
            print(f"k out of range 1..{len(entry['items'])}", file=sys.stderr)
            return 1
        entry["marked"] = args.k
        save(path, state)
        print(readings_block(entry))
        return 0
    print("usage: readings --list | readings mark <k>", file=sys.stderr)
    return 2


def cmd_q_add(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    if args.born_from not in SLOT_NAMES:
        print(
            f"unknown born_from {args.born_from!r}; slots are:"
            f" {', '.join(SLOT_NAMES)}", file=sys.stderr)
        return 1
    text = " ".join(args.text).strip()
    if not text:
        print("text must be non-empty", file=sys.stderr)
        return 1
    if "\n" in text or "\r" in text:
        print("text must be a single line", file=sys.stderr)
        return 1
    if len(text.encode("utf-8")) > Q_TEXT_MAX_BYTES:
        print(f"text exceeds {Q_TEXT_MAX_BYTES} bytes (UTF-8)",
              file=sys.stderr)
        return 1
    if FORBIDDEN_TOKEN in text:
        print(f"text must not contain {FORBIDDEN_TOKEN!r}", file=sys.stderr)
        return 1
    questions = state.setdefault("questions", [])
    qid = max((q["id"] for q in questions), default=0) + 1
    questions.append({
        "id": qid, "text": text, "born_from": args.born_from,
        "status": "open",
    })
    save(path, state)
    print(f"q{qid}")
    return 0


def cmd_q_set(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    if args.status not in Q_STATUSES:
        print(
            f"unknown status {args.status!r}; statuses are:"
            f" {', '.join(Q_STATUSES)}", file=sys.stderr)
        return 1
    questions = state.get("questions", [])
    row = next((q for q in questions if q["id"] == args.id), None)
    if row is None:
        ids = sorted(q["id"] for q in questions)
        held = f"{ids[0]}..{ids[-1]}" if ids else "none"
        print(f"unknown question id {args.id}; ledger holds ids: {held}",
              file=sys.stderr)
        return 1
    note = " ".join(args.note).strip() if args.note else None
    if note is not None:
        if "\n" in note or "\r" in note:
            print("note must be a single line", file=sys.stderr)
            return 1
        if FORBIDDEN_TOKEN in note:
            print(f"note must not contain {FORBIDDEN_TOKEN!r}",
                  file=sys.stderr)
            return 1
    row["status"] = args.status
    if note is not None:  # omitted note keeps the existing one
        row["note"] = note
    save(path, state)
    print(question_line(row))
    return 0


def cmd_q_list(args: argparse.Namespace) -> int:
    path = state_path(os.getcwd())
    state = _live_state(path)
    if state is None:
        print("no live slot table here. Run `open` first.", file=sys.stderr)
        return 1
    rows = state.get("questions", [])
    if args.live:
        rows = [q for q in rows if q.get("status") in LIVE_STATUSES]
    for row in rows:
        print(question_line(row))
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
    p_set.add_argument("--ask", action="store_true",
                       help="record even with names the owner has not said; breeds one question per name")
    p_set.set_defaults(func=cmd_set)
    p_said = sub.add_parser("said", help="record the owner's words verbatim (or --list)")
    p_said.add_argument("text", nargs="*")
    p_said.add_argument("--list", action="store_true")
    p_said.set_defaults(func=cmd_said)
    p_r = sub.add_parser(
        "readings", help="readings on record (--list) or move the mark (mark <k>)")
    p_r.add_argument("--list", action="store_true")
    p_r.add_argument("verb", nargs="?", choices=("mark",))
    p_r.add_argument("k", nargs="?", type=int)
    p_r.set_defaults(func=cmd_readings)
    p_unset = sub.add_parser("unset", help="reopen a slot")
    p_unset.add_argument("slot")
    p_unset.set_defaults(func=cmd_unset)
    p_show = sub.add_parser("show", help="print the table")
    p_show.set_defaults(func=cmd_show)
    p_close = sub.add_parser("close", help="remove the table")
    p_close.set_defaults(func=cmd_close)
    p_q = sub.add_parser("q", help="question ledger")
    q_sub = p_q.add_subparsers(dest="q_command", required=True)
    q_add = q_sub.add_parser("add", help="breed a question into the ledger")
    q_add.add_argument("born_from")
    q_add.add_argument("text", nargs="+")
    q_add.set_defaults(func=cmd_q_add)
    q_set = q_sub.add_parser("set", help="record a question's disposition")
    q_set.add_argument("id", type=int)
    q_set.add_argument("status")
    q_set.add_argument("note", nargs="*")
    q_set.set_defaults(func=cmd_q_set)
    q_list = q_sub.add_parser("list", help="print the ledger")
    q_list.add_argument("--live", action="store_true")
    q_list.set_defaults(func=cmd_q_list)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
