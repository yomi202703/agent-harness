#!/usr/bin/env python3
"""Parse an accepted grill-plan document into executable phase records.

The plan is the contract between the planner and the executor, so this parser
is deliberately strict: a phase that does not carry every block grill-plan
requires is not executable, and saying so here is cheaper than discovering it
from a worker that stopped halfway. Nothing in this file runs a command or
touches herdr.

Plan shape (grill-plan SKILL.md, "Required header" and "Phase structure"):

    # <topic> implementation plan

    **Goal**: ...
    **Approach**: ...
    **Input frame**: ...

    ## Global Constraints
    ...

    ### Phase 1: <name>

    **Targets**: ...
    **Interfaces**:
      - Consumes: ...
      - Produces: ...
    **Acceptance**: ...
    **Validation**: ...
    **Escalation**: ...
    **When it does not work**: ...

grill-plan's templates carried Japanese labels until 2026-09-20, and the plans
written before that still do, so every label below is matched by its aliases
and reported under the canonical name.

CLI:

    phases.py list   PLAN      one line per phase: N<TAB>name<TAB>ok|missing:<f>,<f>
    phases.py show   PLAN N    the phase's blocks as JSON
    phases.py check  PLAN      exit 0 when every phase is executable, 1 otherwise
    phases.py header PLAN      the header blocks plus its sections as JSON

Exit codes are three-valued on the principle scripts/seams.py states: 0 pass,
1 fail, 2 could not evaluate. A plan this parser could not read must never be
reported as a plan with no phases.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# The blocks grill-plan requires of every phase. A phase missing any of them is
# "not ready to execute" in that file's own words, so it is not dispatched.
BLOCK_ALIASES: dict[str, tuple[str, ...]] = {
    "Targets": ("Targets", "対象"),
    "Interfaces": ("Interfaces",),
    "Acceptance": ("Acceptance",),
    "Validation": ("Validation",),
    "Escalation": ("Escalation",),
    "When it does not work": ("When it does not work", "うまくいかない時"),
}
REQUIRED_BLOCKS = tuple(BLOCK_ALIASES)

# Header fields the executor forwards to every worker, so a phase read out of
# order still carries the frame it must not violate.
HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "Goal": ("Goal", "目的"),
    "Approach": ("Approach", "方式"),
    "Input frame": ("Input frame", "入力 frame"),
}
HEADER_FIELDS = tuple(HEADER_ALIASES)

# Alias -> canonical name. A block is read under whichever label the plan used
# and reported under the canonical one, so a caller never has to know which
# generation of the template wrote the plan it was handed.
CANONICAL_BLOCK: dict[str, str] = {
    alias: canonical
    for table in (BLOCK_ALIASES, HEADER_ALIASES)
    for canonical, aliases in table.items()
    for alias in aliases
}

PHASE_RE = re.compile(r"^###\s+Phase\s+(\d+)\s*[:：]\s*(.+?)\s*$")
# Real plans write both `**Input frame**: ...` and `**Input frame**(source): ...`,
# so the parenthetical between the closing stars and the colon is optional and
# is not part of the block name. Measured 2026-09-19 against the three plans in
# this repo's _dev/plan: without it, the input frame reads as missing on a plan
# that carries it in full.
BLOCK_RE = re.compile(r"^\*\*([^*]+)\*\*\s*(?:[（(][^)）]*[)）])?\s*[:：]\s*(.*)$")
SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")
# A single-backticked command sitting alone on its own line.
INLINE_CMD_RE = re.compile(r"^`([^`]+)`\s*$")


class PlanError(Exception):
    """The plan could not be read at all. Exit 2, never exit 1."""


def read_plan(path: Path) -> list[str]:
    if not path.exists():
        raise PlanError(f"plan not found: {path}")
    if not path.is_file():
        raise PlanError(f"plan is not a regular file: {path}")
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise PlanError(f"plan is empty: {path}")
    return text.splitlines()


def _fence_mask(lines: list[str]) -> list[bool]:
    """True for every line a code fence encloses, fence lines included.

    A plan writes the file it wants produced as a fenced block, and a Markdown
    document written that way carries `##` and `###` headings inside the fence.
    They are content, not structure: a reader that splits the plan on them cuts
    a phase in half at its own example. Measured 2026-09-25 against
    `_dev/archive/plan/doc-ops-skill.md`, whose Phase 5 shows the observation file it
    must write as fenced `## observation N:` headings ── without this mask the
    phase ends at the first of them and its Acceptance, Validation, Escalation
    and "When it does not work" all read as missing.
    """
    mask: list[bool] = []
    in_fence = False
    for line in lines:
        if FENCE_RE.match(line.strip()):
            mask.append(True)
            in_fence = not in_fence
            continue
        mask.append(in_fence)
    if in_fence:
        raise PlanError("unclosed code fence in the plan")
    return mask


def _collect_blocks(lines: list[str]) -> dict[str, str]:
    """Group `**name**: value` blocks, each running until the next block."""
    blocks: dict[str, list[str]] = {}
    current: str | None = None
    in_fence = False
    for line in lines:
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            if current is not None:
                blocks[current].append(line)
            continue
        m = None if in_fence else BLOCK_RE.match(line)
        if m:
            name: str = CANONICAL_BLOCK.get(str(m.group(1)).strip(), str(m.group(1)).strip())
            current = name
            blocks.setdefault(name, [])
            first: str = str(m.group(2)).strip()
            if first:
                blocks[name].append(first)
            continue
        if current is not None:
            blocks[current].append(line)
    return {k: "\n".join(v).strip() for k, v in blocks.items()}


def parse_header(lines: list[str]) -> dict[str, Any]:
    """Everything above the first phase: the three header fields and the sections."""
    mask = _fence_mask(lines)
    head: list[str] = []
    head_mask: list[bool] = []
    for line, fenced in zip(lines, mask):
        if not fenced and PHASE_RE.match(line):
            break
        head.append(line)
        head_mask.append(fenced)

    sections: dict[str, list[str]] = {}
    current_section: str | None = None
    body: list[str] = []
    for line, fenced in zip(head, head_mask):
        m = None if fenced else SECTION_RE.match(line)
        if m:
            section: str = str(m.group(1)).strip()
            current_section = section
            sections.setdefault(section, [])
            continue
        if current_section is None:
            body.append(line)
        else:
            sections[current_section].append(line)

    blocks = _collect_blocks(body)
    return {
        "fields": {k: blocks.get(k, "") for k in HEADER_FIELDS},
        "missing_fields": [k for k in HEADER_FIELDS if not blocks.get(k)],
        "sections": {k: "\n".join(v).strip() for k, v in sections.items()},
    }


def extract_commands(block: str) -> list[str]:
    """Pull runnable commands out of a Validation block.

    grill-plan demands "the command to run and its expected result ── decidable
    by machine", so a Validation block a machine cannot run is a plan defect
    this parser names rather than papers over. Fenced blocks win; a lone backticked line is
    accepted because short plans write validations that way.
    """
    commands: list[str] = []
    fenced: list[str] = []
    in_fence = False
    for raw in block.splitlines():
        line = raw.rstrip("\n")
        if FENCE_RE.match(line.strip()):
            if in_fence:
                joined = "\n".join(fenced).strip()
                if joined:
                    commands.append(joined)
                fenced = []
            in_fence = not in_fence
            continue
        if in_fence:
            fenced.append(line)
            continue
        m = INLINE_CMD_RE.match(line.strip())
        if m:
            candidate = m.group(1).strip()
            if candidate:
                commands.append(candidate)
    if in_fence:
        # An unclosed fence is a malformed plan, not an empty validation.
        raise PlanError("unclosed code fence inside a Validation block")
    return commands


def parse_phases(lines: list[str]) -> list[dict[str, Any]]:
    phases: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal current, buf
        if current is None:
            buf = []
            return
        blocks = _collect_blocks(buf)
        current["blocks"] = blocks
        current["missing"] = [b for b in REQUIRED_BLOCKS if not blocks.get(b)]
        current["commands"] = extract_commands(blocks.get("Validation", ""))
        current["executable"] = not current["missing"] and bool(current["commands"])
        phases.append(current)
        current = None
        buf = []

    for line, fenced in zip(lines, _fence_mask(lines)):
        m = None if fenced else PHASE_RE.match(line)
        if m:
            flush()
            current = {"n": int(m.group(1)), "name": m.group(2).strip()}
            continue
        if current is not None:
            if not fenced and SECTION_RE.match(line):
                # A top-level section ends the phase run.
                flush()
                continue
            buf.append(line)
    flush()

    seen: set[int] = set()
    for p in phases:
        if p["n"] in seen:
            raise PlanError(f"duplicate phase number: {p['n']}")
        seen.add(p["n"])
    return sorted(phases, key=lambda p: p["n"])


def load(path: Path) -> dict[str, Any]:
    lines = read_plan(path)
    phases = parse_phases(lines)
    if not phases:
        raise PlanError(f"no '### Phase N: <name>' heading in {path}")
    return {"plan": str(path), "header": parse_header(lines), "phases": phases}


def cmd_list(doc: dict[str, Any]) -> int:
    bad = 0
    for p in doc["phases"]:
        if p["executable"]:
            status = "ok"
        elif p["missing"]:
            status = "missing:" + ",".join(p["missing"])
        else:
            status = "missing:Validation-command"
        if status != "ok":
            bad += 1
        print(f"{p['n']}\t{p['name']}\t{status}")
    return 1 if bad else 0


def cmd_show(doc: dict[str, Any], n: int) -> int:
    for p in doc["phases"]:
        if p["n"] == n:
            json.dump(p, sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
            sys.stdout.write("\n")
            return 0 if p["executable"] else 1
    print(f"no phase {n} in {doc['plan']}", file=sys.stderr)
    return 2


def cmd_check(doc: dict[str, Any]) -> int:
    problems: list[str] = []
    for key in doc["header"]["missing_fields"]:
        problems.append(f"header: missing **{key}**")
    if "Global Constraints" not in doc["header"]["sections"]:
        problems.append("header: missing '## Global Constraints'")
    for p in doc["phases"]:
        for b in p["missing"]:
            problems.append(f"phase {p['n']}: missing **{b}**")
        if not p["missing"] and not p["commands"]:
            problems.append(f"phase {p['n']}: Validation carries no runnable command")
    for line in problems:
        print(line)
    print(f"phases={len(doc['phases'])} problems={len(problems)}")
    return 1 if problems else 0


def cmd_header(doc: dict[str, Any]) -> int:
    json.dump(doc["header"], sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 1 if doc["header"]["missing_fields"] else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Parse a grill-plan document into phases.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "check", "header"):
        s = sub.add_parser(name)
        s.add_argument("plan")
    s = sub.add_parser("show")
    s.add_argument("plan")
    s.add_argument("n", type=int)

    args = ap.parse_args(argv)
    try:
        doc = load(Path(args.plan).expanduser())
    except PlanError as exc:
        print(f"phases: {exc}", file=sys.stderr)
        return 2
    if args.cmd == "list":
        return cmd_list(doc)
    if args.cmd == "show":
        return cmd_show(doc, args.n)
    if args.cmd == "check":
        return cmd_check(doc)
    return cmd_header(doc)


if __name__ == "__main__":
    raise SystemExit(main())
