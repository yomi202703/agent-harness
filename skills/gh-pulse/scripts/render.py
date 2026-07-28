#!/usr/bin/env python3
"""gh-pulse's themed markdown render (Task 10): feed.json + notes.json ->
~/research/gh-pulse/YYYY-MM-DD.md.

    render.py merge <notes.json> [--feed feed.json] [--out-dir DIR]

Also reachable as `fetch.py merge <notes.json>` (thin CLI passthrough --
see fetch.py's own `merge` subparser). Coverage (fetch, vet, velocity) is
fetch.py's job; judgment (clustering the pool into themes, why-now prose,
per-repo notes, consult) is the reading agent's job, recorded in
notes.json -- this file only folds the two into one page. Division of
labor inherited from zeitgeist, same as fetch.py's own module docstring
says.

notes.json contract (defined here, written by the reading agent):

    {"clusters": [{"theme": "...", "why_now": "...",
                   "items": [{"full_name": "owner/name", "note": "..."}]}],
     "consult": [{"full_name": "owner/name", "target": "ledger-name",
                  "note": "..."}]}

CONTROLLER RULING (binding, same invariant as gh-seek's report.py): every
feed.json item (both `new` and `risers`) must appear in exactly one
section of the rendered page, or the render is a bug -- never a silent
loss. `build_render` places each item into (in this priority order):

    1. the theme cluster notes.json claims for it (first cluster wins if
       notes.json accidentally repeats a full_name across clusters --
       documented in `build_render`'s docstring, not a hard failure, since
       the item is still shown exactly once);
    2. the `risers` section, if it is a riser notes.json did not cluster
       by theme (a riser is itself an "explicit tail", worth a dedicated
       heading rather than the plain unclustered dump -- an agent that
       skips theming a re-surfacing repo has not lost information about
       it, it is exactly as informative shown under Risers);
    3. the plain `unclustered` tail, for anything else (almost always a
       `new` item the agent did not get to).

`check_conservation` then asserts the union of every section's full_names
equals feed.json's own full set, and raises ValueError naming exactly what
went missing if not -- this is the hard-failure enforcement the task brief
asks for, not just a property that happens to hold by construction.

A notes.json cluster naming a full_name absent from feed.json entirely
(new+risers) is ALSO a hard ValueError -- it usually means the agent
clustered against a stale feed.json or mistyped a full_name, either way a
silent drop would be worse than a loud stop.

Date naming: the output file is named from feed.json's own `generated_at`
date (not wall-clock `datetime.now()`), so re-rendering the same feed.json
after editing notes.json (e.g. fixing a typo in a why_now line) overwrites
the same file rather than drifting to a new one. Overwrite-in-place is
ONLY for that same-feed re-render: when the dated file already holds a
DIFFERENT feed's page (a second fetch+merge landing on the same date), the
existing page is first moved aside to `YYYY-MM-DD.superseded-HHMMSSZ.md`
(stamped from ITS OWN generated_at header, still no wall clock) --
a day's earlier digest is owner-facing work product, never silently
clobbered by a later run (`_preserve_existing`).

House style: no ** bold, no em-dash (a plain hyphen or " -- " stands in),
same as every other model-facing surface in this repo.
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path


# =========================================================================
# pure computation
# =========================================================================

def date_from_generated_at(generated_at):
    """The stable filename date -- feed.json's own `generated_at`, never
    wall-clock `datetime.now()`, so a re-render of the same feed.json is
    idempotent regardless of when it is re-run."""
    d = dt.datetime.fromisoformat(str(generated_at).replace("Z", "+00:00"))
    return d.date().isoformat()


def _row(item, note):
    return {
        "full_name": item["full_name"],
        "url": item["url"],
        "stars": item["stars"],
        "velocity": item["velocity"],
        "why_now": item.get("why_now", ""),
        "kind": item["kind"],
        "fork": item.get("fork", False),
        "parent": item.get("parent"),
        "hn": item.get("hn"),
        "note": note,
    }


def build_render(feed, notes):
    """Pure over already-loaded feed.json + notes.json dicts. Returns a
    dict `write_md` renders and tests inspect directly (report.py's own
    pattern -- assert on the built structure, not by re-parsing markdown
    back out, except where the fixture explicitly wants to check page
    text)."""
    ordered = [dict(it, kind="new") for it in feed.get("new", [])] + \
              [dict(it, kind="riser") for it in feed.get("risers", [])]
    by_name = {it["full_name"]: it for it in ordered}
    order = [it["full_name"] for it in ordered]

    placed = {}  # full_name -> theme it was actually rendered under
    cluster_rows = []
    for cluster in notes.get("clusters", []):
        theme = cluster["theme"]
        rows = []
        for entry in cluster.get("items", []):
            fn = entry["full_name"]
            if fn not in by_name:
                raise ValueError(
                    f"notes.json cluster {theme!r} references {fn!r}, "
                    "which is not present in feed.json's new+risers -- "
                    "stale notes.json or a typo'd full_name")
            if fn in placed:
                # notes.json repeated this full_name in an earlier cluster
                # already; the item is shown exactly once (first cluster
                # wins), not silently dropped or duplicated.
                continue
            placed[fn] = theme
            rows.append(_row(by_name[fn], entry.get("note", "")))
        cluster_rows.append({
            "theme": theme,
            "why_now": cluster.get("why_now", ""),
            "rows": rows,
        })

    riser_rows = [_row(by_name[fn], "") for fn in order
                  if fn not in placed and by_name[fn]["kind"] == "riser"]
    for r in riser_rows:
        placed[r["full_name"]] = "__risers__"

    unclustered_rows = [_row(by_name[fn], "") for fn in order if fn not in placed]

    built = {
        "clusters": cluster_rows,
        "risers": riser_rows,
        "unclustered": unclustered_rows,
        "consult": notes.get("consult", []),
        "total": len(order),
    }

    shown = full_names_shown(built)
    check_conservation(set(order), shown)
    return built


def full_names_shown(built):
    """Every full_name the built render actually displays somewhere --
    the conservation check compares this against feed.json's own set
    (report.py's identical pattern)."""
    shown = set()
    for c in built.get("clusters", []):
        shown.update(r["full_name"] for r in c["rows"])
    shown.update(r["full_name"] for r in built.get("risers", []))
    shown.update(r["full_name"] for r in built.get("unclustered", []))
    return shown


def check_conservation(all_names, shown_names):
    """The hard-failure enforcement itself: raise, naming exactly what is
    missing, rather than letting a lost item pass silently. `all_names` is
    feed.json's own full new+risers set; `shown_names` is whatever the
    render actually produced (`full_names_shown`). Extra names (shown but
    not in feed.json) should not occur under `build_render`'s own
    construction -- named too, defensively, if it ever does."""
    lost = sorted(all_names - shown_names)
    extra = sorted(shown_names - all_names)
    if lost or extra:
        parts = []
        if lost:
            parts.append(f"lost {len(lost)} feed item(s) not shown anywhere: {lost}")
        if extra:
            parts.append(f"{len(extra)} shown name(s) not in feed.json: {extra}")
        raise ValueError("gh-pulse render count conservation failed -- " + "; ".join(parts))


# =========================================================================
# markdown writer
# =========================================================================

def _fmt_row(row):
    bits = [f"{row['stars']} stars", f"{row['velocity']:.2f}/h", row["kind"].upper()]
    # NEW items: fold age into the header and drop the why_now line. Every
    # other number in fetch.py's why_now already sits on the header; only age
    # is new. Regex reads fetch.py's own format string at classify_repo
    # (scripts/fetch.py ~462-463):
    #   f"new: {stars} stars, {vel:.2f}/h since creation"
    #   + (f" ({age_hours:.1f}h old)" if age_hours is not None else "")
    # so a future change to that string is findable from here.
    if row["kind"] == "new":
        m = re.search(r"\((\d+(?:\.\d+)?)h old\)\s*$", row.get("why_now") or "")
        if m:
            bits.append(f"{m.group(1)}h old")
    url = row.get("url") or ""
    if url:
        lines = [f"- [`{row['full_name']}`]({url}) -- {', '.join(bits)}"]
    else:
        lines = [f"- `{row['full_name']}` -- {', '.join(bits)}"]
    if row["fork"]:
        parent = f"`{row['parent']}`" if row["parent"] else "unresolved upstream"
        lines.append(f"  fork of {parent}")
    if row.get("hn"):
        h = row["hn"]
        extra = f" ({h['stories']} stories)" if h.get("stories", 1) > 1 else ""
        lines.append(f"  HN: {h['points']} pts, {h['comments']} comments{extra} "
                     f"{h['hn_url']}")
    if row["note"]:
        lines.append(f"  note: {row['note']}")
    # NEW: no why_now line (header already carries stars/velocity/age).
    # Risers and any future kind: keep the full why_now line as today.
    if row["kind"] != "new" and row.get("why_now"):
        lines.append(f"  why_now: {row['why_now']}")
    return "\n".join(lines)


def write_md(built, feed):
    win = feed["window"]
    vd = feed["vet_dropped"]
    date = date_from_generated_at(feed["generated_at"])

    out = []
    out.append(f"# gh-pulse feed: {date}")
    out.append("")
    out.append(f"generated_at: {feed['generated_at']}")
    out.append(f"window: {win['days']} days, domain={win['domain']}, floor>={win['floor']}")
    out.append(
        f"counts: new={len(feed.get('new', []))} risers={len(feed.get('risers', []))} "
        f"total={built['total']} vet_dropped={vd['count']}"
    )
    if vd.get("reasons_histogram"):
        hist = " ".join(f"{k}={v}" for k, v in
                         sorted(vd["reasons_histogram"].items(), key=lambda kv: -kv[1]))
        out.append(f"vet_dropped histogram (by tripped signal): {hist}")
    else:
        out.append("vet_dropped histogram: none")
    out.append("")

    for cluster in built["clusters"]:
        out.append(f"## {cluster['theme']} ({len(cluster['rows'])})")
        out.append("")
        if cluster["why_now"]:
            out.append(cluster["why_now"])
            out.append("")
        if not cluster["rows"]:
            out.append("(no surviving rows)")
            out.append("")
            continue
        for row in cluster["rows"]:
            out.append(_fmt_row(row))
        out.append("")

    out.append(f"## Risers ({len(built['risers'])})")
    out.append("")
    if built["risers"]:
        out.append(
            "Repos seen before whose velocity jumped again since they were "
            "last shown, not placed in a theme cluster this run."
        )
        out.append("")
        for row in built["risers"]:
            out.append(_fmt_row(row))
        out.append("")
    else:
        out.append("none this run")
        out.append("")

    out.append(f"## Unclustered ({len(built['unclustered'])})")
    out.append("")
    if built["unclustered"]:
        out.append(
            "Present in feed.json with no theme assigned this run -- shown "
            "here rather than silently absent (count conservation)."
        )
        out.append("")
        for row in built["unclustered"]:
            out.append(_fmt_row(row))
        out.append("")
    else:
        out.append("none -- every item landed in a theme or Risers")
        out.append("")

    if built["consult"]:
        out.append(f"## Consult ({len(built['consult'])})")
        out.append("")
        out.append(
            "Run only against items the owner or this run explicitly named, "
            "grounded in primary sources (never the README alone)."
        )
        out.append("")
        for entry in built["consult"]:
            out.append(f"- `{entry['full_name']}` -> {entry.get('target', '(no target named)')}")
            if entry.get("note"):
                out.append(f"  {entry['note']}")
        out.append("")

    return "\n".join(out).rstrip() + "\n"


# =========================================================================
# CLI: merge feed.json + notes.json -> the dated markdown file
# =========================================================================

def _read_generated_at_header(path):
    """The `generated_at:` header write_md itself emits near the top of
    every page -- read back from an existing dated file to decide whether
    an overwrite is a same-feed re-render or a different feed landing on
    the same date. Returns None when no such header is found (not a
    gh-pulse page, or a hand-edited one)."""
    for line in path.read_text(encoding="utf-8").splitlines()[:8]:
        if line.startswith("generated_at: "):
            return line[len("generated_at: "):].strip()
    return None


def _preserve_existing(out_path, new_generated_at):
    """Same-feed re-render (identical generated_at) overwrites in place --
    that is the typo-fix path the module docstring promises. A DIFFERENT
    feed landing on an already-written date first moves the existing page
    to `YYYY-MM-DD.superseded-HHMMSSZ.md`, stamped from the OLD page's own
    generated_at header (no wall clock anywhere), so a same-day second run
    never silently destroys the day's earlier digest. Returns the path the
    old page was moved to, or None when nothing needed preserving."""
    out_path = Path(out_path)
    if not out_path.exists():
        return None
    old_gen = _read_generated_at_header(out_path)
    if old_gen == str(new_generated_at):
        return None
    if old_gen:
        old_dt = dt.datetime.fromisoformat(old_gen.replace("Z", "+00:00"))
        stamp = old_dt.astimezone(dt.timezone.utc).strftime("%H%M%S") + "Z"
        dest = out_path.with_name(f"{out_path.stem}.superseded-{stamp}.md")
    else:
        # No readable generated_at header (foreign or hand-edited file):
        # still preserve rather than guess, under the first free slot.
        i = 1
        while True:
            dest = out_path.with_name(f"{out_path.stem}.superseded-{i}.md")
            if not dest.exists():
                break
            i += 1
    out_path.replace(dest)
    return dest


def merge_and_write(feed_path, notes_path, out_dir):
    """Reads feed.json + notes.json exactly once, builds+renders exactly
    once, writes the dated file, and returns (out_path, built, preserved)
    -- `built` is handed back so a caller (cmd_merge below) can print a
    digest without re-parsing the same two files and re-running
    build_render a second time (IMPORTANT fix: this used to happen twice
    per merge invocation); `preserved` is the path an existing
    different-feed page was moved to (`_preserve_existing`), or None."""
    feed = json.loads(Path(feed_path).read_text(encoding="utf-8"))
    notes = json.loads(Path(notes_path).read_text(encoding="utf-8"))
    built = build_render(feed, notes)
    md = write_md(built, feed)

    date = date_from_generated_at(feed["generated_at"])
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{date}.md"
    preserved = _preserve_existing(out_path, feed["generated_at"])
    out_path.write_text(md, encoding="utf-8")
    return out_path, built, preserved


def _default_state_home():
    import os
    return Path(os.environ.get("GH_PULSE_HOME", "~/research/gh-pulse")).expanduser()


def cmd_merge(args):
    state_home = _default_state_home()
    feed_path = Path(args.feed) if args.feed else state_home / "feed.json"
    out_dir = Path(args.out_dir) if args.out_dir else state_home
    out_path, built, preserved = merge_and_write(feed_path, args.notes, out_dir)

    if preserved is not None:
        print(f"[gh-pulse merge] existing page for this date held a different "
              f"feed -- preserved it as {preserved.name}")
    print(
        f"[gh-pulse merge] total={built['total']} clusters={len(built['clusters'])} "
        f"risers={len(built['risers'])} unclustered={len(built['unclustered'])} "
        f"consult={len(built['consult'])} -> {out_path}"
    )
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("merge", help="fold notes.json into feed.json's dated markdown page")
    m.add_argument("notes")
    m.add_argument("--feed", default=None, help="default: <GH_PULSE_HOME>/feed.json")
    m.add_argument("--out-dir", default=None, dest="out_dir",
                   help="default: <GH_PULSE_HOME> (~/research/gh-pulse)")
    m.set_defaults(func=cmd_merge)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
