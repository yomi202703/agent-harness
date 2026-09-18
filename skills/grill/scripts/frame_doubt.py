#!/usr/bin/env python3
"""Frame-doubt seat: reconstruct the four slots from the owner's words.

A grill that passed the gate can still be a misread of the ask: the planner
wrote a name the owner never uttered into a slot, and the seats audit of
grill-plan checks the plan against that table (d-ah-20260906-003). This
script builds a brief that withholds the live table, and diffs a seat's
reconstructed slots against it.

The seat is catalogue `coldread`: its withhold is already "how this came
about, the decisions already taken", which is the slot table. No new
catalogue entry.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate  # noqa: E402
import slots  # noqa: E402

# coldread withholds the decisions already taken. The live slot table is
# those decisions, so the brief names this seat and never the table.
SEAT_ID = "coldread"

# Verbatim seats report shape from the writing-run common part. A brief that
# paraphrases this spends its findings on the vocabulary instead of the
# slots.
REPORT_SHAPE = (
    '{"findings": [{"assertion": {"type": "text_at", "path": "...",'
    ' "line": 26, "text": "..."},\n'
    '               "significance": "...", "kind": "..."}],\n'
    ' "looked_at": ["path", "..."]}\n'
    "\n"
    "`assertion` is required and may be `null`; `significance` and `kind`"
    " must be non-empty strings. `looked_at` is optional."
    ' `{"findings": []}` is a complete, valid answer.\n'
    "\n"
    "The five assertion types and the fields each requires:\n"
    "\n"
    "| type | required | optional |\n"
    "|---|---|---|\n"
    "| `text_at` | `path`, `line`, `text` | `line_end` |\n"
    "| `symbol_present` / `symbol_absent` | `scope`, `symbol`"
    " (3 chars or more) | `match` |\n"
    "| `count_relation` | `scope`, `pattern`, `relation`"
    " (`==` `!=` `<` `<=` `>` `>=`), `value` |"
    " `unit` (`matching_lines` default, or `matches`,"
    " `matching_files`), `match` |\n"
    "| `command_result` | `argv`, and `expect_exit` and/or"
    " `expect_contains` | `expect_stream` |\n"
    "\n"
    "`text_at` takes `path`; the other file-scoped types take `scope`"
    " (required). `text_at` matches its text inside ONE line."
    " `pattern` and `symbol` are fixed strings; say `match`"
    " (`word` default or `substring`) when you mean it."
)

INSTRUCTION = (
    "Write the four slots as four findings. `kind` is the slot name"
    " (outcome, constraint, out_of_scope, done_criteria)."
    " `assertion` is null. `significance` is the slot value, in the"
    " owner's language. Return the seats report shape below."
)


def _live_state() -> dict | None:
    path = slots.state_path(os.getcwd())
    state = slots.load(path)
    if state is None or slots.is_expired(state, slots.now_utc()):
        return None
    return state


def _parse_paths(raw: str) -> list[str]:
    return [p.strip() for p in raw.split(",") if p.strip()]


def _said_texts(state: dict) -> list[str]:
    return [r["text"] for r in (state.get("said") or []) if r.get("text")]


def build_brief(said: list[str], paths: list[str]) -> str:
    lines = [f"seat: {SEAT_ID}", ""]
    lines.append("Owner's words, verbatim:")
    lines.extend(said)
    lines.append("")
    lines.append("Paths in scope:")
    lines.extend(paths)
    lines.append("")
    lines.append(INSTRUCTION)
    lines.append("")
    lines.append(REPORT_SHAPE)
    return "\n".join(lines) + "\n"


def cmd_brief(args: argparse.Namespace) -> int:
    state = _live_state()
    if state is None:
        print(
            "frame-doubt: no live slot table here. Run `slots.py open` first.",
            file=sys.stderr)
        return 1
    said = _said_texts(state)
    if not said:
        print(
            "frame-doubt: no said entry. Record the owner's words first.",
            file=sys.stderr)
        return 1
    text = build_brief(said, _parse_paths(args.paths))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


def _quote_tokens(tokens: list[str]) -> str:
    if not tokens:
        return "「」"
    return " ".join(f"「{t}」" for t in tokens)


def _instance_present(value: str) -> bool:
    return any(m in (value or "") for m in gate.INSTANCE_MARKERS)


def _reconstruct(payload: object) -> dict[str, str | None]:
    found: dict[str, str | None] = {name: None for name in slots.SLOT_NAMES}
    if not isinstance(payload, dict):
        return found
    findings = payload.get("findings")
    if not isinstance(findings, list):
        return found
    for item in findings:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind")
        if kind not in slots.SLOT_NAMES or found[kind] is not None:
            continue
        sig = item.get("significance")
        if isinstance(sig, str):
            found[kind] = sig
    return found


def _slot_line(name: str, live_value: str, seat_value: str) -> str:
    live_toks = slots.proper_tokens(live_value)
    seat_toks = slots.proper_tokens(seat_value)
    live_only = [t for t in live_toks if t not in seat_toks]
    seat_only = [t for t in seat_toks if t not in live_toks]
    live_inst = "yes" if _instance_present(live_value) else "no"
    seat_inst = "yes" if _instance_present(seat_value) else "no"
    return (
        f"{name}: live-only {_quote_tokens(live_only)}"
        f" seat-only {_quote_tokens(seat_only)}"
        f" instance live={live_inst} seat={seat_inst}"
    )


def cmd_diff(args: argparse.Namespace) -> int:
    state = _live_state()
    if state is None:
        print(
            "frame-doubt: no live slot table here. Run `slots.py open` first.",
            file=sys.stderr)
        return 1
    try:
        row = json.loads(Path(args.result).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"frame-doubt: unreadable seat result: {exc}", file=sys.stderr)
        return 1
    if not isinstance(row, dict):
        print("frame-doubt: seat result is not an object", file=sys.stderr)
        return 1
    reconstructed = _reconstruct(row.get("payload"))
    live_slots = state.get("slots") or {}
    missing = False
    live_only_any = False
    for name in slots.SLOT_NAMES:
        seat_value = reconstructed[name]
        if seat_value is None:
            print(f"{name}: missing from seat")
            missing = True
            continue
        live_value = live_slots.get(name) or ""
        print(_slot_line(name, live_value, seat_value))
        live_toks = slots.proper_tokens(live_value)
        seat_toks = slots.proper_tokens(seat_value)
        if any(t not in seat_toks for t in live_toks):
            live_only_any = True
    # Readings the session proceeded on, per slot: the decisions taken, shown
    # to the planner here and withheld from the seat's brief (coldread).
    readings = state.get("readings") or []
    for name in slots.SLOT_NAMES:
        for entry in readings:
            if entry.get("born_from") != name:
                continue
            item = entry["items"][entry["marked"] - 1]
            print(f"readings taken [{name}]: {item['reading']}"
                  f"(said#{entry['said_index']})")
    if missing or live_only_any:
        return 1
    print("frame-doubt: no live-only names")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Frame-doubt seat: reconstruct the four slots from the"
        " owner's words.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_brief = sub.add_parser(
        "brief", help="build the coldread brief from said + paths")
    p_brief.add_argument(
        "--paths", required=True,
        help="comma-separated paths in scope")
    p_brief.add_argument("--out", help="write the brief to FILE as well")
    p_brief.set_defaults(func=cmd_brief)
    p_diff = sub.add_parser(
        "diff", help="compare a seat result against the live table")
    p_diff.add_argument("result", help="seats per-seat result JSON")
    p_diff.set_defaults(func=cmd_diff)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
