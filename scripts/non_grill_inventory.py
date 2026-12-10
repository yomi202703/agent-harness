#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser


ROOT = Path(__file__).resolve().parents[1]
SPEC_SKILLS = (
    "chatgpt-app", "inv", "investigate", "xlsx-router",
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
            raise ValueError(f"{name}: skill changed or disappeared, so review the inventory")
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


def main(argv=None):
    parser = OneLineParser()
    parser.add_argument("--check-complete", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = inventory(ROOT)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: inventory is unreadable or stale, so review the changed skill and repair its "
              f"scripts/script_ownership.json: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.check_complete and report["remaining_rule_groups"]:
        print(f"ERROR: {report['remaining_rule_groups']} checkable prose rule groups remain, so {report['next']}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
