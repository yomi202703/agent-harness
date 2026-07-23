#!/usr/bin/env python3
"""hn-pulse's themed markdown render: feed.json + notes.json ->
~/research/hn-pulse/YYYY-MM-DD.md.

    hnrender.py merge <notes.json> [--feed feed.json] [--out-dir DIR]

Judgment (which stories matter, themes, why-now, notes, which comment to
quote) lives in the reading agent's notes.json; this file only folds it
with feed.json into one page. Inherited invariants, same as gh-pulse's
render (that file is the reference implementation and its docstring the
fuller argument):

- Count conservation is a hard ValueError: every feed item lands in
  exactly one theme cluster, the Risers section, or the Unclustered tail.
- A notes.json id absent from the feed is a hard ValueError (stale notes
  or a typo -- a silent drop would be worse).
- The dated filename comes from feed.json's own generated_at (idempotent
  re-render); a DIFFERENT feed landing on an existing date first moves the
  old page to `YYYY-MM-DD.superseded-HHMMSSZ.md` (stamped from the old
  page's own generated_at header, no wall clock) -- the same-day clobber
  was a real gh-pulse defect caught on its first test drive, inherited
  here as a birth defect fix.

notes.json contract:

    {"clusters": [{"theme": "...", "why_now": "...",
                   "items": [{"id": "...", "note": "...",
                              "quote": "optional one-line comment quote"}]}]}
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path


def date_from_generated_at(generated_at):
    d = dt.datetime.fromisoformat(str(generated_at).replace("Z", "+00:00"))
    return d.date().isoformat()


def _row(item, note, quote=""):
    return {
        "id": item["id"],
        "title": item["title"],
        "url": item.get("url"),
        "hn_url": item["hn_url"],
        "points": item["points"],
        "comments": item["comments"],
        "why_now": item.get("why_now", ""),
        "kind": item["kind"],
        "note": note,
        "quote": quote,
    }


def build_render(feed, notes):
    ordered = [dict(it, kind="new") for it in feed.get("new", [])] + \
              [dict(it, kind="riser") for it in feed.get("risers", [])]
    by_id = {it["id"]: it for it in ordered}
    order = [it["id"] for it in ordered]

    placed = {}
    cluster_rows = []
    for cluster in notes.get("clusters", []):
        theme = cluster["theme"]
        rows = []
        for entry in cluster.get("items", []):
            sid = str(entry["id"])
            if sid not in by_id:
                raise ValueError(
                    f"notes.json cluster {theme!r} references id {sid!r}, "
                    "not present in feed.json -- stale notes or a typo")
            if sid in placed:
                continue
            placed[sid] = theme
            rows.append(_row(by_id[sid], entry.get("note", ""),
                             entry.get("quote", "")))
        cluster_rows.append({"theme": theme,
                             "why_now": cluster.get("why_now", ""),
                             "rows": rows})

    riser_rows = [_row(by_id[i], "") for i in order
                  if i not in placed and by_id[i]["kind"] == "riser"]
    for r in riser_rows:
        placed[r["id"]] = "__risers__"
    unclustered_rows = [_row(by_id[i], "") for i in order if i not in placed]

    built = {"clusters": cluster_rows, "risers": riser_rows,
             "unclustered": unclustered_rows, "total": len(order)}

    shown = set()
    for c in built["clusters"]:
        shown.update(r["id"] for r in c["rows"])
    shown.update(r["id"] for r in built["risers"])
    shown.update(r["id"] for r in built["unclustered"])
    lost = sorted(set(order) - shown)
    extra = sorted(shown - set(order))
    if lost or extra:
        parts = []
        if lost:
            parts.append(f"lost {len(lost)} feed item(s): {lost}")
        if extra:
            parts.append(f"{len(extra)} shown id(s) not in feed: {extra}")
        raise ValueError("hn-pulse render count conservation failed -- "
                         + "; ".join(parts))
    return built


def _fmt_row(row):
    lines = [f"- [{row['title']}]({row['url'] or row['hn_url']}) -- "
             f"{row['points']} pts, {row['comments']} comments, "
             f"{row['kind'].upper()} ([HN]({row['hn_url']}))"]
    if row["note"]:
        lines.append(f"  note: {row['note']}")
    if row["quote"]:
        lines.append(f"  > {row['quote']}")
    if row["why_now"] and row["kind"] == "riser":
        lines.append(f"  why_now: {row['why_now']}")
    return "\n".join(lines)


def write_md(built, feed):
    win = feed["window"]
    date = date_from_generated_at(feed["generated_at"])
    out = [f"# hn-pulse feed: {date}", "",
           f"generated_at: {feed['generated_at']}",
           f"window: {win['days']} day(s), floor>={win['floor_points']} pts",
           f"counts: new={len(feed.get('new', []))} "
           f"risers={len(feed.get('risers', []))} total={built['total']}", ""]

    for cluster in built["clusters"]:
        out.append(f"## {cluster['theme']} ({len(cluster['rows'])})")
        out.append("")
        if cluster["why_now"]:
            out.append(cluster["why_now"])
            out.append("")
        for row in cluster["rows"]:
            out.append(_fmt_row(row))
        out.append("")

    out.append(f"## Risers ({len(built['risers'])})")
    out.append("")
    if built["risers"]:
        for row in built["risers"]:
            out.append(_fmt_row(row))
    else:
        out.append("none this run")
    out.append("")

    out.append(f"## Unclustered ({len(built['unclustered'])})")
    out.append("")
    if built["unclustered"]:
        out.append("No theme assigned this run -- shown rather than silently "
                   "absent (count conservation).")
        out.append("")
        for row in built["unclustered"]:
            out.append(_fmt_row(row))
    else:
        out.append("none -- every item landed in a theme or Risers")
    out.append("")
    return "\n".join(out).rstrip() + "\n"


def _read_generated_at_header(path):
    for line in path.read_text(encoding="utf-8").splitlines()[:8]:
        if line.startswith("generated_at: "):
            return line[len("generated_at: "):].strip()
    return None


def _preserve_existing(out_path, new_generated_at):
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
        i = 1
        while True:
            dest = out_path.with_name(f"{out_path.stem}.superseded-{i}.md")
            if not dest.exists():
                break
            i += 1
    out_path.replace(dest)
    return dest


def merge_and_write(feed_path, notes_path, out_dir):
    feed = json.loads(Path(feed_path).read_text(encoding="utf-8"))
    notes = json.loads(Path(notes_path).read_text(encoding="utf-8"))
    built = build_render(feed, notes)
    md = write_md(built, feed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{date_from_generated_at(feed['generated_at'])}.md"
    preserved = _preserve_existing(out_path, feed["generated_at"])
    out_path.write_text(md, encoding="utf-8")
    return out_path, built, preserved


def _default_home():
    import os
    return Path(os.environ.get("HN_PULSE_HOME", "~/research/hn-pulse")).expanduser()


def cmd_merge(args):
    home = _default_home()
    feed_path = Path(args.feed) if args.feed else home / "feed.json"
    out_dir = Path(args.out_dir) if args.out_dir else home
    out_path, built, preserved = merge_and_write(feed_path, args.notes, out_dir)
    if preserved is not None:
        print(f"[hn-pulse merge] existing page held a different feed -- "
              f"preserved as {preserved.name}")
    print(f"[hn-pulse merge] total={built['total']} "
          f"clusters={len(built['clusters'])} risers={len(built['risers'])} "
          f"unclustered={len(built['unclustered'])} -> {out_path}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("merge")
    m.add_argument("notes")
    m.add_argument("--feed", default=None)
    m.add_argument("--out-dir", default=None, dest="out_dir")
    m.set_defaults(func=cmd_merge)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
