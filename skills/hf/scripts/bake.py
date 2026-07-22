#!/usr/bin/env python3
"""Bake one report. Deterministic, no model in the path.

    bake.py render --kept kept.json --labels labels.json --manifest manifest.json \
        --lineage lineage.json --floor floor.json --query-file query.txt --out report.md

`--out` picks the format by extension. Markdown is the default choice because
this report is a list of ids, labels, counts and one-line reasons, which
markdown loses no structure carrying, and it gains a diff between runs and
opens wherever the reader already keeps notes. `report.html` bakes the page for
the two things only it does: the requantisation blocks collapse, and a dark
theme follows the reader's system. Both come from one computed block list, so
neither format can show a model, a count or a caveat the other does not.

Sections are the method arms, but two kinds of arm do not get one.

An arm that contains at least 80% of another arm while being larger than it is a
category, not a method, and becomes a residual: only the rows no other section
claims. Measured, `speculative-decoding` swallows `draft-model` at 0.99 and
`dflash` at 0.82, while the other six arms swallow nothing, so this fires exactly
where it should. Exclusivity rate does not separate them: eagle3 sits at 0.21 and
speculative-decoding at 0.15.

An arm contributing nothing the others do not already hold gets no section at
all. `draft-model` is 315 models and zero unique; a peer section for it is 315
rows of restatement. It still gets one line, naming what it enumerated and what
the floor took from it, because the page claims casualties are counted per
section and an arm with no section would otherwise have its counted nowhere.

Classification here runs over what survived the floor, while the approval sheet
computed containment over the full live arms. Two arms with real unique
contribution before the floor can both come out absorbed after it, so an arm the
owner approved can end up with no heading. The renderer does not hold the
pre-floor memberships, but the manifest holds each arm's unique contribution, so
an arm with nonzero `unique` that classifies as absorbed here is exactly that
case and is named on the page.

Inside a section, rows fold by upstream family. A row belonging to several arms
is drawn under each of them and marked, since otherwise a reader counts the same
model twice as two models. Rows whose relation is
`quantized` fold into a closed line under the artifact they repack, because two
thirds of a typical pool is redistribution and unfolded it buries everything
else. A row with several parents appears under each of them; an unresolved
parent is its own bucket and never merges into a resolved one.

Within a family, rows are ordered by 30-day downloads. Sections and families
are still ordered by size, which says which arm and which lineage are large.
Rows were ordered alphabetically until a live run showed what that costs: the
reader had to sort every table by hand to find the checkpoint everyone
actually runs. Downloads rank usage, never quality, and nothing else on this
page is ordered by a judgement.

The floor's casualties are not rendered but are not hidden either: each section
carries the count it lost, counted as that arm's enumerated total minus its
survivors in the input to `render` - not minus what a section happens to
display, since a residual section deliberately narrows what it shows to rows
no other section claims and those rows are still alive elsewhere on the page.
An arm the floor wiped out completely gets its own line to the same effect,
since it never enters the section loop at all.

No surviving row can be dropped by classification. Two arms that swallow each
other completely are both `absorbed`, so a final section catches whatever no
rendered section claimed and states plainly what it is.

A fourth kind of row was never part of the arm population at all: names the
full-text mining read but that no approved arm's enumeration ever claimed.
They get their own section too, but they are kept out of the arm counts and
out of the catch-all above, since folding them into either would misstate
what was actually classified. They also passed neither the liveness floor nor
the labelling, so their section says so: an empty label there means never
judged, and a dead row surviving there while an identical row carrying an arm
tag was cut is the rule working, not a bug.
"""
import argparse
import html
import json
import os
import sys

import hfapi

# Also defined in mine.py, which shows it in the approval sheet's prose while
# only this module classifies anything with it. Importing across would invert
# the pipeline's direction, so the two copies are bound by a test instead
# (test_bake.py asserts they are equal). Move one and move the other.
SWALLOW = 0.8


def classify_arms(members):
    """`section`, `residual` (a category) or `absorbed` (contributes nothing)."""
    out = {}
    names = list(members)
    for a in names:
        others = set()
        for b in names:
            if b != a:
                others |= members[b]
        if names and not (members[a] - others) and len(names) > 1:
            out[a] = "absorbed"
            continue
        swallows = False
        for b in names:
            if b == a or not members[b]:
                continue
            if (len(members[a] & members[b]) / len(members[b]) >= SWALLOW
                    and len(members[a]) > len(members[b])):
                swallows = True
                break
        out[a] = "residual" if swallows else "section"
    return out


def fold_families(rows, resolved):
    """Group rows by upstream parent. Unresolved is its own bucket, never merged."""
    families = {}
    for row in rows:
        entry = resolved.get(row["id"]) or {"parents": [], "relation": None,
                                            "resolved": False}
        parents = entry["parents"] if entry["resolved"] else ["(unresolved)"]
        for parent in parents:
            fam = families.setdefault(parent, {"ids": [], "requant": 0})
            fam["ids"].append(row["id"])
            if entry.get("relation") == "quantized":
                fam["requant"] += 1
    return families


CSS = """
body{font:14px/1.5 -apple-system,BlinkMacSystemFont,"Helvetica Neue",sans-serif;
 margin:0;padding:2rem;max-width:80rem;color:#111;background:#fff}
h1{font-size:1.4rem} h2{font-size:1.1rem;margin-top:2rem;border-bottom:1px solid #ddd}
h3{font-size:.95rem;margin:1rem 0 .3rem;color:#333;font-weight:600}
table{border-collapse:collapse;width:100%;font-size:.85rem}
td,th{padding:.25rem .5rem;border-bottom:1px solid #eee;text-align:left;vertical-align:top}
td.n{text-align:right;font-variant-numeric:tabular-nums}
.note{background:#fff8e1;border-left:3px solid #f0ad4e;padding:.6rem .9rem;margin:1rem 0}
.lost{color:#888;font-size:.8rem;margin:.4rem 0 1rem}
.tag{color:#666;font-size:.78rem}
details summary{cursor:pointer;color:#555;font-size:.85rem}
@media(prefers-color-scheme:dark){body{background:#111;color:#eee}
 td,th{border-color:#333} h2{border-color:#333} .note{background:#2a2413}
 h3{color:#ccc} .tag,.lost{color:#999}}
"""


def by_usage(rows):
    """Most-downloaded first, id ascending on ties so the report stays deterministic.

    This is the only place a number decides what a reader sees first, and it
    asserts nothing the report does not already assert: the floor deletes a row
    outright for having too few downloads, so ordering the survivors by the
    same field adds no new claim. What it replaces was alphabetical order,
    which put a family's reference checkpoint wherever its name happened to
    fall - on the worked run
    `nvidia/Nemotron-3-Nano-Omni-30B-A3B-Reasoning-BF16` sat in the middle of
    48 siblings, and the reader had to sort the table by hand to find it.

    Section order and family order stay on size. Those answer which arm and
    which lineage are large, which is a different question from which model is
    worth looking at first, and download counts are usage rather than quality:
    they rank what people already run, never what performs best.
    """
    return sorted(rows, key=lambda r: (-(r.get("downloads") or 0), r["id"]))


COLUMNS = ("id", "label", "dl 30d", "likes", "params", "created", "why")


def _cells(row, labels, repeats=None):
    """One row as plain values. Both formats render from this and nothing else.

    `repeats` maps id to the number of sections that draw it. A row belonging to
    several arms is drawn under each of them, so without a marker a reader
    cannot tell a repeat from a distinct model and reads the page as holding
    more models than it does.
    """
    lab = labels.get(row["id"]) or {}
    params = ((row.get("safetensors") or {}).get("total")) or 0
    seen_in = (repeats or {}).get(row["id"], 1)
    return {
        "id": row["id"],
        "mark": ("" if seen_in < 2 else
                 " (also in %d other section%s)"
                 % (seen_in - 1, "" if seen_in == 2 else "s")),
        "label": lab.get("label", ""),
        "dl 30d": "{:,}".format(row.get("downloads") or 0),
        "likes": str(row.get("likes") or 0),
        "params": "{:.1f}B".format(params / 1e9) if params else "",
        "created": (row.get("createdAt") or "")[:10],
        "why": lab.get("why", ""),
    }


def blocks(query, rows, labels, members, resolved, manifest, floor_stats,
           residue=()):
    """Everything the report says, computed once, in the order it is said.

    Both writers below consume this and only this, so a format cannot show a
    model, a count or a caveat the other does not. Blocks carry plain text;
    a backtick span is the one piece of markup they may use, because both
    formats have somewhere to put it.
    """
    by_id = {r["id"]: r for r in rows}
    kinds = classify_arms(members)
    claimed = set()
    for arm, kind in kinds.items():
        if kind == "section":
            claimed |= members[arm]

    out = [{"kind": "title", "text": query}]
    out.append({"kind": "trail", "text":
                "enumerated %d -> union %d -> arm rows that survived the floor "
                "and are on this page %d%s"
                % (manifest["gross"], manifest["union"], len(rows),
                   ("; plus %d full-text-only row%s the floor never judged"
                    % (len(residue), "" if len(residue) == 1 else "s"))
                   if residue else "")})

    classes = manifest.get("classes", {})
    if manifest.get("single_instrument"):
        if classes.get("arxiv", 0) == 0:
            out.append({"kind": "note", "text":
                        "This run used a single arm class. Tag arms alone are a "
                        "relevance-ranked sample of an unmoderated label space: "
                        "the worked example missed the EAGLE authors' own "
                        "checkpoints at 619,972 and 395,881 downloads, whose "
                        "tags carry only `arxiv:` ids. Add "
                        "`filter=arxiv:<paper-id>` arms before reading this "
                        "page as coverage of the topic."})
        else:
            out.append({"kind": "note", "text":
                        "This run used a single arm class. Paper-id arms alone "
                        "only reach models whose card names the exact `arxiv:` "
                        "id: the wider, tag-labelled population that never "
                        "cites the paper is invisible to this run. Add "
                        "`filter=<tag>` arms before reading this page as "
                        "coverage of the topic."})

    out.append({"kind": "note", "text":
                "Per-arm exhaustion is proved. Topical coverage is not, and is "
                "not claimed. The floor removed %d rows (%s); they are counted "
                "per section below, not listed."
                % (floor_stats.get("dropped", 0),
                   ", ".join("%s %d" % (k, v) for k, v
                             in sorted(floor_stats.get("by_reason", {}).items()))
                   or "none")})

    flipped = [e["tag"] for e in manifest.get("arms", [])
               if e.get("unique") and kinds.get(e["tag"]) == "absorbed"]
    if flipped:
        out.append({"kind": "note", "text":
                    "The arms were approved against their full live "
                    "memberships; the sections below are classified over what "
                    "survived the floor, and the two can disagree. These arms "
                    "contributed rows of their own before the floor and "
                    "contribute nothing after it, so they get no heading here "
                    "even though the approval sheet implied one: %s."
                    % ", ".join("`%s`" % a for a in sorted(flipped))})

    order = sorted(members, key=lambda a: (kinds[a] != "section", -len(members[a])))
    plan = []
    for arm in order:
        kind = kinds[arm]
        if kind == "absorbed":
            plan.append((arm, kind, []))
            continue
        ids = (members[arm] - claimed) if kind == "residual" else members[arm]
        plan.append((arm, kind, [i for i in sorted(ids) if i in by_id]))

    repeats = {}
    for _arm, _kind, ids in plan:
        for rid in ids:
            repeats[rid] = repeats.get(rid, 0) + 1

    rendered = set()
    for arm, kind, ids in plan:
        survivors = members[arm] & by_id.keys()
        lost = _lost_for(arm, manifest, len(survivors))
        if kind == "absorbed":
            # Finding: an absorbed arm skipped the section loop before the lost
            # line was emitted, and the wiped-out loop below only covers arms
            # with no survivors at all, so a partly-surviving absorbed arm had
            # its casualties counted nowhere while the notice above says they
            # are counted per section.
            out.append({"kind": "lost", "text":
                        "%s: %d enumerated, contributing nothing that is not "
                        "already shown under another section, so it gets none "
                        "of its own; the floor removed %d of them."
                        % (arm, _enumerated(arm, manifest), lost)})
            continue
        if kind == "residual":
            tag = "residual: %d of %d not in another section" % (
                len(members[arm] - claimed), len(members[arm]))
        else:
            tag = str(len(members[arm]))
        section_rows = [by_id[i] for i in ids]
        out.append({"kind": "section", "text": arm, "tag": tag})
        if not section_rows:
            out.append({"kind": "lost", "text": "no surviving rows"})
        else:
            rendered.update(r["id"] for r in section_rows)
            out.extend(_family_blocks(section_rows, by_id, resolved, labels, repeats))
        if lost > 0:
            out.append({"kind": "lost", "text":
                        "%d more were enumerated under this arm and removed by "
                        "the floor." % lost})

    for entry in manifest.get("arms", []):
        if entry["tag"] not in members or not members[entry["tag"]]:
            out.append({"kind": "lost", "text":
                        "%s: %d enumerated, all removed by the floor."
                        % (entry["tag"], entry["total"])})

    stray = by_id.keys() - rendered
    if stray:
        stray_rows = [by_id[i] for i in sorted(stray)]
        out.append({"kind": "section", "tag": str(len(stray_rows)), "text":
                    "Rows belonging only to arms that were absorbed into others"})
        out.extend(_family_blocks(stray_rows, by_id, resolved, labels, None))

    if residue:
        out.append({"kind": "section", "text": "full-text only",
                    "tag": "%d, no arm tag" % len(residue)})
        out.append({"kind": "lost", "text":
                    "%d name%s read while mining the vocabulary that no "
                    "approved arm's enumeration claimed. They were already "
                    "fetched, so carrying them costs nothing, but they are "
                    "governed by different rules than everything above: they "
                    "did not pass the liveness floor and they were not part of "
                    "the labelling pass, so an empty label and reason here "
                    "means never judged, not judged and left blank. They are "
                    "shown because they were paid for and because no "
                    "completeness claim on this page covers them either way."
                    % (len(residue), "" if len(residue) == 1 else "s")})
        out.append({"kind": "table",
                    "rows": [_cells(r, labels) for r in by_usage(residue)]})
    return out


def _family_blocks(section_rows, by_id, resolved, labels, repeats):
    """Fold `section_rows` by upstream family into family and table blocks."""
    out = []
    families = fold_families(section_rows, resolved)
    for parent in sorted(families, key=lambda p: (-len(families[p]["ids"]), p)):
        fam = families[parent]
        visible = by_usage([by_id[i] for i in fam["ids"]
                            if (resolved.get(i) or {}).get("relation") != "quantized"])
        requants = by_usage([by_id[i] for i in fam["ids"]
                             if (resolved.get(i) or {}).get("relation") == "quantized"])
        out.append({"kind": "family", "text": parent, "tag": str(len(fam["ids"]))})
        if visible:
            out.append({"kind": "table",
                        "rows": [_cells(r, labels, repeats) for r in visible]})
        if requants:
            out.append({"kind": "table", "fold": "%d requantisations" % len(requants),
                        "rows": [_cells(r, labels, repeats) for r in requants]})
    return out


HREF = "https://huggingface.co/%s"


def _inline_html(text):
    """Escape, then turn backtick spans into <code>."""
    parts = text.split("`")
    return "".join(("<code>%s</code>" % html.escape(p)) if i % 2 else html.escape(p)
                   for i, p in enumerate(parts))


def _table_html(block):
    out = []
    if block.get("fold"):
        out.append("<details><summary>%s</summary>" % html.escape(block["fold"]))
    out.append("<table><tr>%s</tr>"
               % "".join("<th>%s</th>" % c for c in COLUMNS))
    for c in block["rows"]:
        out.append(
            "<tr><td><a href='%s'>%s</a>%s</td><td>%s</td><td class='n'>%s</td>"
            "<td class='n'>%s</td><td class='n'>%s</td><td>%s</td>"
            "<td class='tag'>%s</td></tr>"
            % (html.escape(HREF % c["id"]), html.escape(c["id"]),
               ("" if not c["mark"] else
                " <span class='tag'>%s</span>" % html.escape(c["mark"].strip())),
               html.escape(c["label"]), c["dl 30d"], c["likes"], c["params"],
               html.escape(c["created"]), html.escape(c["why"])))
    out.append("</table>")
    if block.get("fold"):
        out.append("</details>")
    return out


def write_html(block_list):
    title = next((b["text"] for b in block_list if b["kind"] == "title"), "")
    out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
           "<meta name='viewport' content='width=device-width,initial-scale=1'>",
           "<title>hf: %s</title><style>%s</style></head><body>"
           % (html.escape(title), CSS)]
    for b in block_list:
        kind = b["kind"]
        if kind == "title":
            out.append("<h1>%s</h1>" % html.escape(b["text"]))
        elif kind == "trail":
            out.append("<p class='tag'>%s</p>" % _inline_html(b["text"]))
        elif kind == "note":
            out.append("<div class='note'>%s</div>" % _inline_html(b["text"]))
        elif kind == "lost":
            out.append("<p class='lost'>%s</p>" % _inline_html(b["text"]))
        elif kind == "section":
            out.append("<h2>%s <span class='tag'>(%s)</span></h2>"
                       % (html.escape(b["text"]), html.escape(b["tag"])))
        elif kind == "family":
            out.append("<h3>%s <span class='tag'>(%s)</span></h3>"
                       % (html.escape(b["text"]), html.escape(b["tag"])))
        elif kind == "table":
            out.extend(_table_html(b))
    out.append("</body></html>")
    return "\n".join(out)


def _md_cell(text):
    """A pipe inside a why line would split the row into extra columns."""
    return text.replace("|", "\\|")


def write_md(block_list):
    out = []
    for b in block_list:
        kind = b["kind"]
        if kind == "title":
            out.append("# hf: %s\n" % b["text"])
        elif kind in ("trail", "lost"):
            out.append("%s\n" % b["text"])
        elif kind == "note":
            out.append("> %s\n" % b["text"].replace("\n", " "))
        elif kind == "section":
            out.append("## %s (%s)\n" % (b["text"], b["tag"]))
        elif kind == "family":
            out.append("### %s (%s)\n" % (b["text"], b["tag"]))
        elif kind == "table":
            if b.get("fold"):
                out.append("<details><summary>%s</summary>\n" % b["fold"])
            out.append("| %s |" % " | ".join(COLUMNS))
            out.append("| %s |" % " | ".join("---" for _ in COLUMNS))
            for c in b["rows"]:
                out.append("| [%s](%s)%s | %s | %s | %s | %s | %s | %s |"
                           % (_md_cell(c["id"]), HREF % c["id"], _md_cell(c["mark"]),
                              c["label"], c["dl 30d"], c["likes"], c["params"],
                              c["created"], _md_cell(c["why"])))
            out.append("")
            if b.get("fold"):
                out.append("</details>\n")
    return "\n".join(out)


WRITERS = {"html": write_html, "md": write_md}


def render(query, rows, labels, members, resolved, manifest, floor_stats,
           residue=(), fmt="html"):
    """Compute the report once, then write it in `fmt`."""
    if fmt not in WRITERS:
        raise ValueError("unknown format %r; expected one of %s"
                         % (fmt, ", ".join(sorted(WRITERS))))
    return WRITERS[fmt](blocks(query, rows, labels, members, resolved, manifest,
                                floor_stats, residue=residue))


def format_for(path):
    """The output format is the extension. An unknown one is an error, not html:
    silently baking a page for someone who asked for markdown wastes the run.
    """
    ext = str(path).rsplit(".", 1)[-1].lower()
    if ext not in WRITERS:
        raise SystemExit("--out must end in .html or .md, got %r" % str(path))
    return ext


TEMP_ROOTS = ("/tmp/", "/private/tmp/", "/var/folders/")


def check_destination(path, exists=os.path.exists):
    """Refuse the two destinations that lose or destroy the deliverable.

    A report under a session scratchpad is gone when the session ends and
    cannot be opened from the owner's own machine in the meantime; the first
    live run wrote one to `/private/tmp` and had to be told where it went.

    An hf report written into an arxiv vault is worse than lost. The two
    schemas share `report.md`, `recs.json` and `manifest.json`, so the run
    would overwrite a paper vault's deliverable and enumeration with records
    of a different shape, and neither skill would say a word. `predicates.json`
    is the marker: no hf run writes one, and no arxiv vault lacks one.
    """
    full = os.path.abspath(str(path))
    if full.startswith(TEMP_ROOTS):
        raise SystemExit(
            "refusing to write the report under a temp directory (%s). It is "
            "deleted with the session and the owner cannot open it. Write it "
            "into a vault: ~/research/models/<topic>/ (reference/vault-schema.md)"
            % full)
    if exists(os.path.join(os.path.dirname(full), "predicates.json")):
        raise SystemExit(
            "refusing to write into %s: it holds predicates.json, so it is an "
            "arxiv vault, and this report would overwrite its report.md, "
            "recs.json and manifest.json with records of another schema. hf "
            "vaults live under ~/research/models/ (reference/vault-schema.md)"
            % os.path.dirname(full))


def _enumerated(arm, manifest):
    """How many rows this arm's walk actually returned, per the manifest."""
    for entry in manifest.get("arms", []):
        if entry["tag"] == arm:
            return entry["total"]
    return 0


def _lost_for(arm, manifest, survivors):
    """Floor casualties for `arm`: its enumerated total minus its survivors in
    the input to `render`. `survivors` must count every row of this arm that is
    present in `rows`, regardless of which heading (if any) ends up displaying
    it - claim-filtering for a residual section is a display choice, not a
    change in what the floor removed.
    """
    for entry in manifest.get("arms", []):
        if entry["tag"] == arm:
            return max(0, entry["total"] - survivors)
    return 0


def cmd_render(args):
    rows = json.load(open(args.kept, encoding="utf-8"))
    labels = {e["id"]: e for e in json.load(open(args.labels, encoding="utf-8"))}
    manifest = json.load(open(args.manifest, encoding="utf-8"))
    resolved = json.load(open(args.lineage, encoding="utf-8"))
    floor_stats = json.load(open(args.floor, encoding="utf-8"))
    members = {}
    for row in rows:
        for arm in row.get("_arms", []):
            members.setdefault(arm, set()).add(row["id"])
    residue = []
    if args.residue:
        residue = json.load(open(args.residue, encoding="utf-8"))
    args.query = hfapi.resolve_query(args.query, getattr(args, "query_file", None))
    fmt = format_for(args.out)
    check_destination(args.out)
    page = render(args.query, rows, labels, members, resolved, manifest,
                  floor_stats, residue=residue, fmt=fmt)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    kinds = classify_arms(members)
    for arm, kind in sorted(kinds.items()):
        print("%-28s %s" % (arm, kind))
    print("rows on page: %d  -> %s" % (len(rows), args.out))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(required=True)
    r = sub.add_parser("render", help="bake the report, format by --out extension")
    for flag in ("kept", "labels", "manifest", "lineage", "floor", "out"):
        r.add_argument("--" + flag, required=True)
    # The want is required, but from exactly one of two sources; see
    # hfapi.resolve_query for why supplying both is refused rather than ranked.
    r.add_argument("--query", default=None)
    r.add_argument("--query-file", default=None,
                   help="read the want from the vault's query.txt instead")
    r.add_argument("--residue", default=None,
                   help="mined hits no arm claims (mine.py residue)")
    r.set_defaults(func=cmd_render)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
