#!/usr/bin/env python3
"""Bake gh-seek's report.md: recs.json + vetted.json (+ manifest/screen/labels/
parents) -> one markdown page in the vault.

    report.py parents recs.json --out parents.json
    report.py render --recs recs.json --vetted vetted.json --query-file query.txt \
        --out report.md [--manifest manifest.json] [--screen screen.json] \
        [--labels labels.json] [--parents parents.json]

Interfaces this reads (producers: vet.py for vetted.json, screen.py plus
reference/screen.md for screen verdicts, sweep.py for recs/manifest):

 - recs.json: sweep.py's raw GitHub search items, each carrying `full_name`,
   `fork`, `stargazers_count`, `description`, and `_arms` (the arm tags that
   surfaced this row -- a row surfaced by two arms carries both, never
   duplicated as two rows).
 - vetted.json: vet.py's verdict list, {full_name, verdict: pass|drop, reasons,
   tripped, scorable_clauses, gate_clauses, unscorable, signals}. A pass with
   unscorable=true is fail-open, not a cleared row, and the header says how many
   there are rather than letting the passed count absorb them. A drop stays IN the list with verdict "drop" -- never an
   omission, which `check_conservation` below enforces rather than assumes.
   The committed gate is
   advisory_only, so every drop's reasons carries a trailing
   "advisory: ..." entry; this report never reads a drop as strong evidence
   of malice, only as "below a benchmark-construction floor, see the
   advisory reason."
 - manifest.json (optional): sweep.py's per-arm digest. An arm carrying
   `count_drift` or `oversized_windows` had its completeness qualified by
   sweep.py itself; this report surfaces both
   as a note on that arm's section, never silently.
 - screen.json (optional): the reading agent's own recorded MALICIOUS /
   SUSPECT / CLEAR verdict for a candidate that went through screen.py
   fetch+flags, per reference/screen.md. screen.py itself never assigns a
   verdict (its flags.json carries no verdict field at all) -- this file is
   where the agent writes the one it decided, after tier-2/tier-3 reasoning,
   not screen.py's output directly.
 - labels.json (optional): the agent's one-line what-it-is label per repo,
   written from the adoption deep-read (skeleton, tests, issues/PRs as
   primary evidence -- never the README) for CLEAR repos. Merged like
   zeitgeist notes: keyed by full_name, a later entry for the same repo
   overwrites the label text in place; nothing already recorded is dropped
   by adding a new one.
 - parents.json (optional): {fork_full_name: parent_full_name_or_null},
   resolved by a batched GraphQL query (api-facts.md's "graphql batch cost"
   measurement: 3 repos' parent chain in one query costs 1 point of the
   5000-point graphql bucket, versus 3+ separate REST calls). `report.py
   parents` builds this file over network; `render` also accepts an
   already-built one so the render computation itself stays network-free
   and unit-testable, and will build it live via the same batching only
   when --parents is omitted and the recs actually contain fork rows.

Row-count conservation is the one invariant a report renderer must never
break: every full_name present in recs.json appears somewhere on the page --
passed rows under their arm section(s) (folded by fork lineage), dropped
rows under Dropped with their reasons, and (defensively, should not happen
under the vet.py contract above but never assumed) a recs row with no
matching vetted.json entry under Unvetted. This is enforced, not only
claimed: `build_report` calls `check_conservation` (gh-pulse's render.py
`check_conservation`-in-`build_render` pattern, ported here) against
`full_names_shown` before returning, and raises `ValueError` naming
exactly what full_name went missing -- e.g. a passed rec that carries no
`_arms` at all reaches no arm section, is not dropped, and is not
unvetted, so without this check it would render silently absent from the
page. No completeness claim beyond
what manifest.json itself already claims is manufactured here -- this file
folds and labels what recs.json and vetted.json already contain.

House style: no ** bold anywhere in the baked page, no em-dash (a plain
hyphen or -- stands in), same as every other model-facing gh-seek surface.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi


# ---------------------------------------------------------------------------
# pure computation
# ---------------------------------------------------------------------------

def _index_vetted(vetted):
    return {v["full_name"]: v for v in vetted}


def _index_labels(labels):
    """Later entries win; nothing already recorded is lost by adding a new
    one -- the whole merge rule, zeitgeist-note style: a label is a note
    kept up to date in place, not a growing log."""
    out = {}
    for entry in labels or []:
        out[entry["full_name"]] = entry
    return out


def _index_screen(screen):
    return {e["full_name"]: e for e in (screen or [])}


def fold_lineage(full_names, parents):
    """Group full_names by upstream fork parent. A row whose fork parent is
    known (from `parents`, e.g. {"owner/fork": "upstream/name"}) groups under
    that parent's full_name -- the parent need not itself be a candidate in
    this run, it is shown purely as provenance. Every other row (not a fork,
    or a fork whose parent could not be resolved) is its own family of one,
    keyed by its own full_name, so it never silently merges into an
    unrelated group. Returns an ordered list of (parent_or_none, [names]),
    largest family first, then alphabetically by key."""
    groups = {}
    for fn in full_names:
        parent = (parents or {}).get(fn)
        key = ("parent", parent) if parent else ("solo", fn)
        groups.setdefault(key, []).append(fn)
    ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0][1]))
    return [(k[1] if k[0] == "parent" else None, sorted(v)) for k, v in ordered]


def evidence_line(row):
    """One-liner assembled from the raw search item, never invented."""
    bits = []
    stars = row.get("stargazers_count")
    if stars is not None:
        bits.append(f"{stars} stars")
    desc = (row.get("description") or "").strip()
    if desc:
        bits.append(desc)
    return " -- ".join(bits) if bits else "(no description on the search item)"


def build_report(query, recs, vetted, manifest=None, parents=None, screen=None,
                  labels=None):
    """Pure computation over already-loaded data. Returns a dict the writer
    below renders, and that tests inspect directly rather than re-parsing
    markdown back out."""
    recs_by_name = {r["full_name"]: r for r in recs}
    vet_by_name = _index_vetted(vetted)
    label_by_name = _index_labels(labels)
    screen_by_name = _index_screen(screen)
    parents = parents or {}

    arm_membership = {}
    for r in recs:
        for arm in r.get("_arms", []):
            arm_membership.setdefault(arm, []).append(r["full_name"])

    passed, dropped, unvetted = set(), set(), set()
    unscorable = set()
    for r in recs:
        v = vet_by_name.get(r["full_name"])
        if v is None:
            unvetted.add(r["full_name"])
        elif v["verdict"] == "pass":
            passed.add(r["full_name"])
            # A pass the gate could not score is fail-open, not a cleared row
            # (vet.py module docstring). Counted separately so the header can
            # never present it as vetting that happened.
            if v.get("unscorable"):
                unscorable.add(r["full_name"])
        else:
            dropped.add(r["full_name"])

    arm_sections = []
    for arm in sorted(arm_membership):
        members = [fn for fn in arm_membership[arm] if fn in passed]
        families = []
        for parent, names in fold_lineage(members, parents):
            rows = []
            for fn in names:
                row = recs_by_name[fn]
                lab = label_by_name.get(fn, {})
                rows.append({
                    "full_name": fn,
                    "label": lab.get("label", ""),
                    "evidence": evidence_line(row),
                    "verdict": "pass",
                    "fork_of": parent,
                    "arms": row.get("_arms", []),
                })
            families.append({"parent": parent, "rows": rows})
        arm_sections.append({"tag": arm, "families": families, "n": len(members)})

    dropped_rows = []
    for fn in sorted(dropped):
        v = vet_by_name[fn]
        dropped_rows.append({
            "full_name": fn,
            "reasons": v.get("reasons", []),
            "tripped": v.get("tripped", []),
        })

    unvetted_rows = sorted(unvetted)

    screen_rows = []
    for fn in sorted(screen_by_name):
        e = screen_by_name[fn]
        screen_rows.append({
            "full_name": fn,
            "verdict": e.get("verdict", ""),
            "note": e.get("note", ""),
        })

    manifest_notes = []
    if (manifest or {}).get("pushed_since"):
        ps = manifest["pushed_since"]
        manifest_notes.append(
            f"recency bound: every repo-search arm carried pushed:>={ps} -- "
            "repos not pushed since that date are out of scope by owner "
            "ruling, never fetched, so their absence is a bound, not a "
            "completeness failure (code arms, if any, ran unbounded)")
    ms = (manifest or {}).get("min_stars")
    if ms:
        manifest_notes.append(
            f"budget bound: every repo-search arm carried stars:>={ms} -- this "
            "is a statement about how many candidates can be read deeply, NOT "
            "a claim that a repo below it is worse. Repos under the floor were "
            "never fetched and do not appear below, not even as drops, so this "
            "report's population is bounded rather than incomplete. Measured "
            "cost of the bound: on the two past sweeps carrying known-adopted "
            "repos, cutting to roughly 30 candidates kept 0 of 13 and 2 of 7 "
            "of the repos whose mechanisms were actually taken (code arms, if "
            "any, ran unbounded)")
    for entry in (manifest or {}).get("arms", []):
        flags = []
        if entry.get("count_drift"):
            flags.append("COUNT_DRIFT")
        if entry.get("oversized_windows"):
            flags.append("OVERSIZED_WINDOWS")
        if flags:
            manifest_notes.append(
                f"{entry['tag']}: {' '.join(flags)} -- this arm's sweep is "
                "qualified, not proved complete (see manifest.json for detail)")
    if (manifest or {}).get("partial"):
        manifest_notes.append(
            f"sweep manifest is PARTIAL: failed at arm "
            f"{manifest.get('failed_arm')} ({manifest.get('failure')}) -- "
            "everything below is what finished, not the whole intended sweep")

    built = {
        "query": query,
        "gross": len(recs),
        "passed": len(passed),
        "unscorable": len(unscorable),
        "dropped": len(dropped),
        "unvetted": len(unvetted_rows),
        "manifest_notes": manifest_notes,
        "arms": arm_sections,
        "dropped_rows": dropped_rows,
        "unvetted_rows": unvetted_rows,
        "screen_rows": screen_rows,
    }

    check_conservation({r["full_name"] for r in recs}, full_names_shown(built))
    return built


def full_names_shown(built):
    """Every full_name the built report actually displays somewhere -- the
    conservation check compares this against the input recs.json's own set."""
    shown = set()
    for arm in built["arms"]:
        for fam in arm["families"]:
            for row in fam["rows"]:
                shown.add(row["full_name"])
    shown.update(r["full_name"] for r in built["dropped_rows"])
    shown.update(built["unvetted_rows"])
    return shown


def check_conservation(all_names, shown_names):
    """The hard-failure enforcement itself: raise, naming exactly what is
    missing, rather than letting a lost row pass silently. `all_names` is
    recs.json's own full full_name set; `shown_names` is whatever the
    built report actually displays (`full_names_shown`). A row can be lost
    here in a way `passed`/`dropped`/`unvetted` bookkeeping alone never
    catches: a rec that vet.py passed but that carries no `_arms` at all
    reaches no arm section (arm_membership is built purely from `_arms`),
    is not dropped (vet said pass), and is not unvetted (it has a
    vetted.json entry) -- so it lands nowhere. Mirrors gh-pulse's
    render.py check_conservation exactly, including the defensive `extra`
    check for a shown name absent from recs.json, which should not occur
    under this file's own construction but is never assumed."""
    lost = sorted(all_names - shown_names)
    extra = sorted(shown_names - all_names)
    if lost or extra:
        parts = []
        if lost:
            parts.append(f"lost {len(lost)} rec(s) not shown anywhere: {lost}")
        if extra:
            parts.append(f"{len(extra)} shown name(s) not in recs.json: {extra}")
        raise ValueError(
            "gh-seek report count conservation failed -- " + "; ".join(parts))


# ---------------------------------------------------------------------------
# markdown writer
# ---------------------------------------------------------------------------

def write_md(built):
    out = []
    out.append(f"# gh-seek report: {built['query']}")
    out.append("")
    out.append(
        f"gross {built['gross']} -> passed {built['passed']}, "
        f"dropped {built['dropped']}"
        + (f", unvetted {built['unvetted']}" if built["unvetted"] else "")
    )
    out.append("")
    if built.get("unscorable"):
        out.append(
            f"NOTE: {built['unscorable']} of the {built['passed']} passed rows were "
            f"UNSCORABLE -- the gate had no data to read on any clause, so they passed "
            f"fail-open. That is not a cleared population. Code-search arms produce this "
            f"by construction (/search/code items carry no stars, dates or topics); "
            f"hydrate /repos metadata for those rows and re-vet before reading the pass "
            f"as evidence."
        )
        out.append("")
    if built["manifest_notes"]:
        for note in built["manifest_notes"]:
            out.append(f"- {note}")
        out.append("")

    for arm in built["arms"]:
        out.append(f"## {arm['tag']} ({arm['n']})")
        out.append("")
        if not arm["families"]:
            out.append("no surviving rows")
            out.append("")
            continue
        for fam in arm["families"]:
            if fam["parent"]:
                out.append(f"### fork family of `{fam['parent']}` ({len(fam['rows'])})")
                out.append("")
            for row in fam["rows"]:
                label = f" -- {row['label']}" if row["label"] else ""
                fork_note = f" (fork of `{row['fork_of']}`)" if row["fork_of"] else ""
                other_arms = [a for a in row["arms"] if a != arm["tag"]]
                arms_note = f" [also: {', '.join(other_arms)}]" if other_arms else ""
                out.append(f"- `{row['full_name']}`{fork_note}{label}{arms_note}")
                out.append(f"  verdict: pass -- {row['evidence']}")
            out.append("")

    out.append("## Dropped")
    out.append("")
    if not built["dropped_rows"]:
        out.append("none")
    else:
        out.append(
            "Every vet-dropped repo, with reasons; a drop is a row, never an "
            "omission. The committed gate is advisory_only "
            "(reference/api-facts.md, measured-gate block), so a drop here is "
            "a below-floor signal, not "
            "proof of malice -- read the reasons before treating any of "
            "these as strong evidence."
        )
        out.append("")
        for row in built["dropped_rows"]:
            out.append(f"- `{row['full_name']}`: " + "; ".join(row["reasons"]))
    out.append("")

    if built["unvetted_rows"]:
        out.append("## Unvetted")
        out.append("")
        out.append(
            "Present in recs.json with no matching vetted.json entry -- "
            "shown here rather than silently absent; this should not happen "
            "under vet.py's own contract and is worth checking if it does."
        )
        out.append("")
        for fn in built["unvetted_rows"]:
            out.append(f"- `{fn}`")
        out.append("")

    out.append("## Screen")
    out.append("")
    if not built["screen_rows"]:
        out.append(
            "no candidates were screened this run (screen.py fetch+flags "
            "plus a recorded reference/screen.md verdict)"
        )
    else:
        out.append(
            "Recorded by the reading agent per reference/screen.md's tier-1/"
            "tier-2/tier-3 reasoning; screen.py's own flags.json never "
            "carries a verdict, only evidence."
        )
        out.append("")
        for row in built["screen_rows"]:
            note = f" -- {row['note']}" if row["note"] else ""
            out.append(f"- `{row['full_name']}`: {row['verdict']}{note}")
    out.append("")

    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# fork-lineage resolution (the only network-touching part of this file)
# ---------------------------------------------------------------------------

def batch_resolve_parents(full_names, graphql, batch_size=25):
    """One GraphQL query per `batch_size` repos (api-facts.md's graphql batch
    cost measurement: 3 repos' parent chain in one query costs 1 of the
    5000-point graphql bucket -- batching is strictly cheaper than one call
    per repo, and the cost barely grows with batch size). Returns
    {full_name: parent_full_name_or_None}. `graphql(query) -> parsed JSON`,
    same contract as ghapi.graphql; injectable so this stays testable
    without a real network call."""
    out = {}
    names = list(full_names)
    for i in range(0, len(names), batch_size):
        chunk = names[i:i + batch_size]
        parts = []
        for j, fn in enumerate(chunk):
            owner, name = fn.split("/", 1)
            parts.append(
                f"r{j}: repository(owner: {json.dumps(owner)}, "
                f"name: {json.dumps(name)}) {{ nameWithOwner isFork "
                f"parent {{ nameWithOwner }} }}"
            )
        query = "query {\n" + "\n".join(parts) + "\n}"
        resp = graphql(query) or {}
        data = resp.get("data") or {}
        for j, fn in enumerate(chunk):
            node = data.get(f"r{j}")
            if node and node.get("isFork") and node.get("parent"):
                out[fn] = node["parent"]["nameWithOwner"]
            else:
                out[fn] = None
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_parents(args):
    recs = json.loads(Path(args.recs).read_text(encoding="utf-8"))
    forks = sorted({r["full_name"] for r in recs if r.get("fork")})
    result = batch_resolve_parents(forks, graphql=ghapi.graphql) if forks else {}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False),
                              encoding="utf-8")
    named = sum(1 for v in result.values() if v)
    print(f"{len(forks)} fork rows, {named} with a resolved parent -> {args.out}")
    return 0


def cmd_render(args):
    recs = json.loads(Path(args.recs).read_text(encoding="utf-8"))
    vetted = json.loads(Path(args.vetted).read_text(encoding="utf-8"))
    query = Path(args.query_file).read_text(encoding="utf-8").strip()
    if not query:
        sys.exit(f"--query-file {args.query_file} is empty; the want is the "
                  "run's contract")
    manifest = (json.loads(Path(args.manifest).read_text(encoding="utf-8"))
                if args.manifest else None)
    screen = (json.loads(Path(args.screen).read_text(encoding="utf-8"))
              if args.screen else None)
    labels = (json.loads(Path(args.labels).read_text(encoding="utf-8"))
              if args.labels else None)
    if args.parents:
        parents = json.loads(Path(args.parents).read_text(encoding="utf-8"))
    else:
        forks = sorted({r["full_name"] for r in recs if r.get("fork")})
        parents = batch_resolve_parents(forks, graphql=ghapi.graphql) if forks else {}

    built = build_report(query, recs, vetted, manifest=manifest, parents=parents,
                          screen=screen, labels=labels)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(write_md(built), encoding="utf-8")

    print(f"gross={built['gross']} passed={built['passed']} "
          f"dropped={built['dropped']}"
          + (f" unvetted={built['unvetted']}" if built["unvetted"] else ""))
    for note in built["manifest_notes"]:
        print(f"NOTE: {note}")
    print(f"-> {args.out}")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("parents", help="batch-resolve fork parents via GraphQL")
    p.add_argument("recs")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_parents)

    r = sub.add_parser("render", help="bake report.md from recs+vetted")
    r.add_argument("--recs", required=True)
    r.add_argument("--vetted", required=True)
    r.add_argument("--query-file", required=True, dest="query_file")
    r.add_argument("--out", required=True)
    r.add_argument("--manifest", default=None)
    r.add_argument("--screen", default=None)
    r.add_argument("--labels", default=None)
    r.add_argument("--parents", default=None)
    r.set_defaults(func=cmd_render)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
