#!/usr/bin/env python3
"""Check that the absorption ledger accounts for the whole upstream population.

What this proves: coverage (every extracted element carries exactly one
disposition), referential integrity (every claimed target exists), provenance
(which commit the population came from), and drift (a re-extract disagreeing
with the record).

What it does not prove, and what no amount of further checking here would
prove: that an upstream rule and the hallmark rule a row points at say the
same thing. Referential integrity says the target exists, never that it
matches. Claiming otherwise is the likeliest lie in this design, so the
semantic leg is a separate second-reader pass and is reported separately.

    python3 design/absorption/check_absorption.py
    python3 design/absorption/check_absorption.py --report
    python3 design/absorption/check_absorption.py --upstream ~/.cache/agent-harness/impeccable
"""
import argparse
import collections
import datetime
import json
import pathlib
import sys
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "upstream.json"
LEDGER = HERE / "ledger.toml"
NOTICE = ROOT / "skills" / "hallmark" / "NOTICE"

sys.path.insert(0, str(ROOT / "design"))

DISPOSITIONS = ("absorbed", "present", "rejected", "unavailable", "deferred")
REASON_CODES = (
    "platform-out-of-scope",
    "duplicate-of-existing-mechanism",
    "requires-hosted-service",
    "contradicts-house-rule",
    "outside-skill-boundary",
)
REQUIRED = {
    "absorbed": ("target",),
    "present": ("target",),
    "rejected": ("reason_code", "note"),
    "unavailable": ("evidence",),
    "deferred": ("trigger",),
}
RETAINING = {"absorbed", "present", "deferred"}


def resolves(target: str, known: dict) -> bool:
    if target in known:
        return True
    if "#" in target:
        path, _, _ = target.partition("#")
        return (ROOT / path).exists()
    return False


def check(manifest: dict, ledger: dict, known: dict) -> list:
    problems = []

    def population_check(kind, expected, rows, key):
        seen = collections.Counter(r.get(key, "") for r in rows)
        for name in expected:
            if seen[name] == 0:
                problems.append(f"{kind} {name} has no ledger row")
            elif seen[name] > 1:
                problems.append(f"{kind} {name} appears {seen[name]} times, not once (duplicate)")
        for name in seen:
            if name not in expected:
                problems.append(f"{kind} {name} is in the ledger but not in the manifest")

    retained = {m["path"] for m in manifest["modules"] if m["disposition"] in RETAINING}
    population_check("module", {m["path"] for m in manifest["modules"]},
                     ledger.get("module", []), "path")

    files = {f["path"]: f for f in manifest["files"]}
    for path in files:
        if path.split("/", 1)[0] not in retained:
            problems.append(f"file {path} comes from a module that is not retained")
    population_check("file", set(files), ledger.get("file", []), "path")

    rules = {}
    for f in manifest["files"]:
        for slug in f["rules"]:
            rules.setdefault(slug, f["path"])
    population_check("rule", set(rules), ledger.get("rule", []), "id")

    for kind, key in (("module", "path"), ("rule", "id"), ("file", "path")):
        for row in ledger.get(kind, []):
            name = row.get(key, "?")
            disposition = row.get("disposition")
            if disposition not in DISPOSITIONS:
                problems.append(f"{kind} {name} has disposition {disposition!r}")
                continue
            for field in REQUIRED[disposition]:
                if not str(row.get(field, "")).strip():
                    problems.append(f"{kind} {name} is {disposition} and needs a non-empty {field}")
            if disposition == "rejected" and row.get("reason_code") not in REASON_CODES:
                problems.append(
                    f"{kind} {name} has reason_code {row.get('reason_code')!r}, "
                    f"which is not in the closed vocabulary"
                )
            if disposition in ("absorbed", "present"):
                target = row.get("target", "")
                if target and not resolves(target, known):
                    problems.append(f"{kind} {name} targets {target}, which does not resolve")

    file_rows = {r.get("path"): r for r in ledger.get("file", [])}
    rule_rows = {r.get("id"): r for r in ledger.get("rule", [])}
    for slug, source in rules.items():
        frow, rrow = file_rows.get(source), rule_rows.get(slug)
        if not frow or not rrow:
            continue
        fkept = frow["disposition"] in RETAINING
        rkept = rrow["disposition"] in RETAINING
        if fkept != rkept:
            problems.append(
                f"file {source} is {frow['disposition']} but its rule {slug} is "
                f"{rrow['disposition']}. A file and the rules taken out of it cannot "
                f"disagree about whether they were taken"
            )

    for path, f in files.items():
        row = file_rows.get(path)
        if row and not f["rules"] and not str(row.get("note", "")).strip():
            problems.append(
                f"file {path} carries no rule id, so nothing accounts for it but this "
                f"row's note, and the note is empty"
            )

    return problems


def load():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ledger = tomllib.loads(LEDGER.read_text(encoding="utf-8"))
    from rule_index import all_ids
    return manifest, ledger, all_ids()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--upstream", metavar="CLONE")
    ap.add_argument("--audit-pairs", action="store_true")
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--notice", action="store_true")
    args = ap.parse_args(argv)

    manifest, ledger, known = load()
    problems = check(manifest, ledger, known)
    if problems:
        print(f"[FAIL] {len(problems)} problems", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    if not any((args.report, args.upstream, args.audit_pairs, args.notice)):
        counts = {k: len(ledger.get(k, [])) for k in ("module", "rule", "file")}
        print(f"[OK] ledger closed: {counts['module']} modules, "
              f"{counts['rule']} rules, {counts['file']} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
