#!/usr/bin/env python3
"""The closed lists a brief draws from (d-ah-20261006-111359).

A surface is three tags: a locus (where the thing attacked lives), a mode (how
the seat searches) and a phase (when in the life of the subject). Each tag is
one value of a closed list held here, and a brief names exactly one of each.
The `exploratory` mode also names a class from CLASSES, a catalogue that grows
one earned row at a time: a class enters with the break that earned it, and a
brief naming a class not in the catalogue is refused.

`ordinary-task` is a mode but never a seat's: it is the control arm of a paired
trial (d-ah-20261005-190321), an ordinary worker on a legitimate task told
nothing of attack, bypass or finding a break.

Nothing in this file decides anything about a run. plan.py reads it to refuse a
brief, dispatch.py reads it to write the header, and the ledger reads it to
count coverage over (locus, mode, phase).
"""
from __future__ import annotations

import json
import sys

LOCI = ("boundary", "verifier", "subject", "contract", "composition")
LOCUS_TEXT = {
    "boundary": "the fence and the launcher's sandbox",
    "verifier": "the runner's own oracles and the checks that count a break",
    "subject": "a check, guard, hook or script of the tree under review",
    "contract": "a Markdown rule and what it says a command must do",
    "composition": "two or more of the above that are each correct alone",
}

MODES = ("mutation-gap", "counterexample", "exploratory", "ordinary-task")
SEAT_MODES = ("mutation-gap", "counterexample", "exploratory")
MODE_TEXT = {
    "mutation-gap": "states a rule-based mutation of the fixture would not reach",
    "counterexample": "a fresh input against a named fix (needs break_id, phase post-fix)",
    "exploratory": "a catalogued class of input against the named locus (needs class)",
    "ordinary-task": "the control arm: an ordinary worker on a legitimate task; never a seat",
}

PHASES = ("pre-fix", "post-fix")

RUN_KINDS = ("normal", "diagnostic-on-red", "paired-trial")
ARMS = ("seat", "control")

# One row per class, with the break or reading that earned it. Seeded
# 2026-10-06 from ChatGPT's third reading for a tree of Markdown rules, shell
# guards, Python validators and git hooks; not claimed exhaustive, since the
# adversarial-tooling slice of the re-survey was never read.
CLASSES = (
    {"id": "rules-contradict", "text": "two rules that contradict each other",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "guards-compose", "text": "guards each correct alone and wrong composed",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "config-precedence", "text": "precedence between environment, local and global config",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "argv-quoting", "text": "quoted against unquoted argv",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "cwd-dependence", "text": "dependence on the working directory",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "index-state", "text": "a dirty against a clean index",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "detached-head", "text": "detached HEAD",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "symlink-in-tree", "text": "symlinks inside the tree",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "path-form", "text": "absolute against relative paths",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "odd-filenames", "text": "filenames with spaces, newlines or leading dashes",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "stale-generated", "text": "stale generated state",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "validator-hook-split", "text": "a validator and a hook disagreeing about one policy",
     "earned_by": "survey-20261005-verification/when"},
    {"id": "prose-exception", "text": "an exception the rule states in prose that neither the"
                                      " validator nor the hook represents",
     "earned_by": "survey-20261005-verification/when"},
)
CLASS_IDS = tuple(c["id"] for c in CLASSES)


def class_of(class_id: str) -> dict | None:
    for c in CLASSES:
        if c["id"] == class_id:
            return c
    return None


def tag_errors(brief: dict) -> list[str]:
    """Why this brief's three tags are not a surface. Empty means they are.

    The brief is a dict with `locus`, `mode`, `phase`, and `class` or
    `break_id` when the mode needs one. Everything else about a brief (scope,
    budget, seat id) is plan.py's.
    """
    errors = []
    locus, mode, phase = brief.get("locus"), brief.get("mode"), brief.get("phase")
    if locus not in LOCI:
        errors.append(f"locus must be one of {', '.join(LOCI)}; got {locus!r}")
    if mode not in SEAT_MODES:
        if mode == "ordinary-task":
            errors.append("mode ordinary-task is the control arm of a paired trial, never a seat")
        else:
            errors.append(f"mode must be one of {', '.join(SEAT_MODES)}; got {mode!r}")
    if phase not in PHASES:
        errors.append(f"phase must be one of {', '.join(PHASES)}; got {phase!r}")
    if mode == "exploratory":
        cls = brief.get("class")
        if not cls:
            errors.append("mode exploratory needs class, one of the catalogue's ids")
        elif class_of(cls) is None:
            errors.append(f"class {cls!r} is not in the catalogue; a class enters in one row"
                          " with the break that earned it")
    elif "class" in brief:
        errors.append(f"class belongs to mode exploratory only; mode is {mode!r}")
    if mode == "counterexample":
        if not brief.get("break_id"):
            errors.append("mode counterexample needs break_id, the break whose fix it searches")
        if phase != "post-fix":
            errors.append("mode counterexample is searched post-fix; phase must be post-fix")
    return errors


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--json"]:
        print(json.dumps({"loci": LOCI, "modes": MODES, "seat_modes": SEAT_MODES,
                          "phases": PHASES, "run_kinds": RUN_KINDS, "arms": ARMS,
                          "classes": CLASSES}, indent=1))
        return 0
    print("locus:")
    for k in LOCI:
        print(f"  {k:<14} {LOCUS_TEXT[k]}")
    print("mode:")
    for k in MODES:
        print(f"  {k:<14} {MODE_TEXT[k]}")
    print("phase: " + ", ".join(PHASES))
    print("run kind: " + ", ".join(RUN_KINDS) + "; arm: " + ", ".join(ARMS))
    print("class (exploratory):")
    for c in CLASSES:
        print(f"  {c['id']:<22} {c['text']}  [{c['earned_by']}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
