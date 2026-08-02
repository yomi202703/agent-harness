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
AUDIT_VALUES = ("covers", "partial", "no")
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
            audit = str(row.get("audit", "")).strip()
            if audit:
                if audit not in AUDIT_VALUES:
                    problems.append(
                        f"{kind} {name} has audit {audit!r}, "
                        f"which is not in the closed vocabulary"
                    )
                if not str(row.get("audit_by", "")).strip():
                    problems.append(
                        f"{kind} {name} carries audit and needs a non-empty audit_by"
                    )
                if not str(row.get("audit_date", "")).strip():
                    problems.append(
                        f"{kind} {name} carries audit and needs a non-empty audit_date"
                    )

    file_rows = {r.get("path"): r for r in ledger.get("file", [])}
    rule_rows = {r.get("id"): r for r in ledger.get("rule", [])}
    for slug, source in rules.items():
        frow, rrow = file_rows.get(source), rule_rows.get(slug)
        if not frow or not rrow:
            continue
        fkept = frow["disposition"] in RETAINING
        rkept = rrow["disposition"] in RETAINING
        # One direction only. A file nobody retained cannot have yielded a rule,
        # so a retained rule out of a rejected file is a contradiction. The
        # reverse is ordinary: a file is read whole and parts of it are declined
        # on their own merits, which is what the 59 statements under cli/ do
        # (d-ah-20260803-001). Requiring agreement in both directions forced a
        # rejection to be recorded as a deferral, which is the wrong record.
        if rkept and not fkept:
            problems.append(
                f"file {source} is {frow['disposition']} but its rule {slug} is "
                f"{rrow['disposition']}. Nothing can be taken out of a file that "
                f"was not retained"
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


def _counts(rows):
    c = collections.Counter(r["disposition"] for r in rows)
    return " · ".join(f"{d} {c[d]}" for d in DISPOSITIONS if c[d])


def report(manifest: dict, ledger: dict) -> str:
    age = (datetime.date.today() - datetime.date.fromisoformat(manifest["extracted"])).days
    # Task-11 fixtures use a bare "r"; real manifests use owner/name or a URL.
    repo_parts = manifest["repo"].rstrip("/").rsplit("/", 2)
    repo_label = (
        f"{repo_parts[-2]}/{repo_parts[-1]}" if len(repo_parts) >= 2 else repo_parts[-1]
    )
    out = [f"upstream {repo_label}"
           f" @ {manifest['commit'][:12]}  (extracted {manifest['extracted']}, {age} days ago)",
           ""]
    for kind, key in (("modules", "module"), ("rules", "rule"), ("files", "file")):
        rows = ledger.get(key, [])
        out.append(f"{kind:8} {len(rows):4}   {_counts(rows)}")
        if key == "module":
            for d in ("rejected", "deferred"):
                named = [r["path"] for r in rows if r["disposition"] == d]
                if named:
                    out.append(f"{'':13}{d}: {', '.join(named)}")
    out.append("")

    reasons = collections.Counter(
        r["reason_code"] for k in ("module", "rule", "file")
        for r in ledger.get(k, []) if r["disposition"] == "rejected"
    )
    out.append("rejected by reason (modules + rules + files):")
    for code, n in reasons.most_common():
        out.append(f"  {code:34}{n}")
    out.append("")

    claimed = [r for r in ledger.get("rule", []) if r["disposition"] in ("absorbed", "present")]
    audited = [r for r in claimed if str(r.get("audit", "")).strip()]
    covers = [r for r in audited if r["audit"] == "covers"]
    partials = [r for r in audited if r["audit"] == "partial"]
    nos = [r for r in audited if r["audit"] == "no"]
    out.append(f"audited {len(audited)} / {len(claimed)}  (absorbed + present, rules)")
    out.append(f"  covers {len(covers)} · partial {len(partials)} · no {len(nos)}")
    if nos:
        out.append(f"  audit said no on {len(nos)}: {', '.join(r['id'] for r in nos)}")
    # Threshold counts only covers (stricter than the design-spec wording of
    # "more than half audited with no 'no' verdicts"). partial is visible but
    # does not credit the absorbed claim.
    absorbed_ok = len(claimed) and len(covers) * 2 > len(claimed) and not nos
    out.append("")
    out.append(
        "This ledger may be described as absorbed." if absorbed_ok else
        "This ledger may be described as accounted for, NOT as absorbed: the claim needs "
        "more than half of absorbed+present audited as covers with no 'no' verdicts."
    )
    return "\n".join(out)


def audit_pairs(manifest: dict, ledger: dict, clone: pathlib.Path, sample: int = 0) -> list:
    """(upstream text, claimed hallmark text, disposition). The note is left
    out on purpose: a reader shown the author's reasoning judges the reasoning."""
    by_rule = {r: f["path"] for f in manifest["files"] for r in f["rules"]}
    pairs = []
    for row in ledger.get("rule", []):
        if row["disposition"] not in ("absorbed", "present"):
            continue
        src = clone / by_rule.get(row["id"], "")
        upstream = ""
        if src.is_file():
            for line in src.read_text(encoding="utf-8", errors="replace").split("\n"):
                if f"rule:{row['id']}" in line:
                    upstream = line.strip()
                    break
        pairs.append({
            "rule": row["id"],
            "disposition": row["disposition"],
            "upstream": upstream,
            "hallmark_target": row.get("target", ""),
        })
    if sample:
        # present is where a false row is cheapest to write, so it gets read twice
        # as often as absorbed rather than being sampled uniformly.
        weighted = sorted(pairs, key=lambda p: (p["disposition"] != "present", p["rule"]))
        pairs = weighted[:sample]
    return pairs


def notice(manifest: dict, ledger: dict) -> str:
    lines = [
        "This product includes material from Impeccable.",
        "",
        f"  Source:  {manifest['repo']}",
        f"  Commit:  {manifest['commit']}",
        "  License: Apache License 2.0",
        "",
        "The material below was taken into this skill and modified: wording, file",
        "layout and rule ids differ from the originals. Everything else in this",
        "repository is the owner's own work.",
        "",
    ]
    for row in ledger.get("rule", []):
        if row["disposition"] == "absorbed":
            lines.append(f"  {row['id']}  ->  {row.get('target', '')}")
    for row in ledger.get("file", []):
        if row["disposition"] == "absorbed":
            lines.append(f"  {row['path']}  ->  {row.get('target', '')}")
    return "\n".join(lines) + "\n"


def _diff_upstream(manifest: dict, clone: pathlib.Path) -> list:
    """Re-extract from clone and list how the population drifted from the record."""
    from extract_upstream import extract
    modules = {m["path"]: m["disposition"] for m in manifest["modules"]}
    fresh = extract(clone, modules)
    problems = []
    if fresh["commit"] != manifest["commit"]:
        problems.append(
            f"commit moved: record {manifest['commit'][:12]} vs clone {fresh['commit'][:12]}"
        )
    rec_mods = {m["path"]: m["disposition"] for m in manifest["modules"]}
    new_mods = {m["path"]: m["disposition"] for m in fresh["modules"]}
    for name in sorted(set(rec_mods) | set(new_mods)):
        if name not in rec_mods:
            problems.append(f"module {name} appeared in re-extract")
        elif name not in new_mods:
            problems.append(f"module {name} disappeared from re-extract")
        elif rec_mods[name] != new_mods[name]:
            problems.append(
                f"module {name} disposition {rec_mods[name]!r} vs re-extract {new_mods[name]!r}"
            )
    rec_files = {f["path"]: f for f in manifest["files"]}
    new_files = {f["path"]: f for f in fresh["files"]}
    for path in sorted(set(rec_files) | set(new_files)):
        if path not in rec_files:
            problems.append(f"file {path} appeared in re-extract")
        elif path not in new_files:
            problems.append(f"file {path} disappeared from re-extract")
        else:
            if rec_files[path]["sha256"] != new_files[path]["sha256"]:
                problems.append(f"file {path} sha256 changed")
            if rec_files[path]["rules"] != new_files[path]["rules"]:
                problems.append(f"file {path} rule set changed")
    return problems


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

    if args.report:
        print(report(manifest, ledger))
    if args.notice:
        NOTICE.write_text(notice(manifest, ledger), encoding="utf-8")
        print(f"[OK] wrote {NOTICE.relative_to(ROOT)}")
    if args.audit_pairs:
        clone = pathlib.Path(args.upstream).expanduser() if args.upstream else (
            pathlib.Path.home() / ".cache" / "agent-harness" / "impeccable"
        )
        for pair in audit_pairs(manifest, ledger, clone, sample=args.sample):
            print(json.dumps(pair, ensure_ascii=False))
    if args.upstream:
        drift = _diff_upstream(manifest, pathlib.Path(args.upstream).expanduser())
        if drift:
            print(f"[FAIL] {len(drift)} upstream drift", file=sys.stderr)
            for p in drift:
                print(f"  {p}", file=sys.stderr)
            return 1
        print(f"[OK] upstream matches record @ {manifest['commit'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
