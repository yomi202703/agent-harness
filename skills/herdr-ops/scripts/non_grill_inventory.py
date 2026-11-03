#!/usr/bin/env python3
"""Read the reviewed inventory for t-ah-20261015-213020; never edit skills.

    python3 skills/herdr-ops/scripts/non_grill_inventory.py
    python3 skills/herdr-ops/scripts/non_grill_inventory.py --check-complete

Each skill owns scripts/script_ownership.json, including the SHA-256 of the
SKILL.md reviewed, exact prose excerpts still to move, candidate code owners,
and the caller choices to retain. Classification is a manual code review, not
a natural-language detector. Code references identify investigation sites, not
proof that an entire rule is enforced. Review the skill again after a change;
do not update its fingerprint without reviewing its remaining prose rules.

The default prints the inventory as JSON. --check-complete also refuses any
remaining rule. Both modes refuse stale reviews, missing references and skill
additions/removals. No tool is launched and no file is written. The controller
owns the per-skill lane rows and the final decision; this command creates neither.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
# The adopted Spec names nine; investigate landed later (f-ah-20261025-175120).
# Absent grok-ops stays visible in output. The owner removed work-report on 2026-11-03.
SPEC_SKILLS = (
    "adopt", "chatgpt-app", "codex-ops", "deadcode", "grok-ops", "herdr-ops",
    "investigate", "leak-check", "opencode-ops", "xlsx-router",
)
EXCLUDED = {"grill", "grill-run"}


def inventory(root: Path) -> dict:
    actual = {p.parent.name for p in (root / "skills").glob("*/SKILL.md")}
    unexpected = actual - set(SPEC_SKILLS) - EXCLUDED
    if unexpected:
        raise ValueError("unreviewed non-grill skills: " + ", ".join(sorted(unexpected)))
    records = []
    for name in SPEC_SKILLS:
        skill = root / "skills" / name
        review = skill / "scripts/script_ownership.json"
        if name not in actual:
            if name != "grok-ops" or skill.exists():
                raise ValueError(f"{name}: skill changed or disappeared; review the inventory")
            records.append({"skill": name, "status": "absent", "remaining_rules": [],
                            "note": "Named in the Spec; no directory or SKILL.md in this tree. "
                                    "Do not recreate it as part of this task."})
            continue
        record = json.loads(review.read_text(encoding="utf-8"))
        if record["skill"] != name:
            raise ValueError(f"{review.relative_to(root)}: wrong skill identity")
        expected_status = "prose-remains" if record["remaining_rules"] else "reviewed-clear"
        if record["status"] != expected_status:
            raise ValueError(f"{name}: status must be {expected_status}")
        source = skill / "SKILL.md"
        raw = source.read_bytes()
        if hashlib.sha256(raw).hexdigest() != record["reviewed_sha256"]:
            raise ValueError(f"{source.relative_to(root)}: changed since the prose review")
        lines = raw.decode("utf-8").splitlines()
        ids = set()
        for rule in record["remaining_rules"]:
            if rule["id"] in ids:
                raise ValueError(f"{name}: duplicate rule {rule['id']}")
            ids.add(rule["id"])
            start, end = rule["lines"]
            if not 1 <= start <= end <= len(lines) or "\n".join(lines[start - 1:end]) != rule["excerpt"]:
                raise ValueError(f"{name}:{rule['id']}: excerpt no longer matches")
            if not rule["code_sites"]:
                raise ValueError(f"{name}:{rule['id']}: no candidate code site")
            for ref in rule["code_sites"]:
                code = (root / ref["path"]).read_text(encoding="utf-8")
                if ref["anchor"] not in code:
                    raise ValueError(f"{name}:{rule['id']}: missing code anchor {ref}")
        records.append(record)
    return {
        "task": "t-ah-20261015-213020",
        "review_kind": "manual prose/code inventory; fingerprints check freshness only",
        "skills": records,
        "remaining_rule_groups": sum(len(r["remaining_rules"]) for r in records),
        "next": "Controller creates one lane row per present skill from its remaining_rules; "
                "after those rows finish, review the inventory and record the final decision.",
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"ERROR: {message}\nNEXT: run non_grill_inventory.py --help\n")


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--check-complete", action="store_true",
                        help="exit 1 when reviewed checkable prose rules remain")
    args = parser.parse_args(argv)
    try:
        report = inventory(ROOT)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: inventory is unreadable or stale: {exc}", file=sys.stderr)
        print("NEXT: review the changed skill and repair its scripts/script_ownership.json; "
              "retain exact excerpts and code references.", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.check_complete and report["remaining_rule_groups"]:
        print(f"ERROR: {report['remaining_rule_groups']} checkable prose rule groups remain", file=sys.stderr)
        print("NEXT: " + report["next"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
