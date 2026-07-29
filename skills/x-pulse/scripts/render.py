#!/usr/bin/env python3
"""x-pulse themed markdown render: feed.json + notes.json ->
~/research/x-pulse/YYYY-MM-DD.md.

    render.py merge <notes.json> [--feed feed.json] [--out-dir DIR]

Judgment lives in the reading agent's notes.json; this file only folds it
with feed.json. Same invariants as hn-pulse/gh-pulse render:

- Count conservation is a hard ValueError.
- A notes.json post_id absent from the feed is a hard ValueError.
- Dated filename from feed generated_at; a DIFFERENT feed on an existing
  date first moves the old page to YYYY-MM-DD.superseded-HHMMSSZ.md.

Report shell language is Japanese by default (owner-facing). Post body text
from X stays as transcribed (any language). notes.json theme/why_now/note
are expected to already be Japanese per SKILL.md.

notes.json contract:

    {"clusters": [{"theme": "...", "why_now": "...",
                   "items": [{"post_id": "...", "note": "..."}]}]}
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

# Report chrome (headers, kind labels, boilerplate). Judgment prose comes
# from notes.json and is Japanese by skill contract.
KIND_JA = {"new": "新規", "riser": "再浮上", "quiet": "quiet"}


def date_from_generated_at(generated_at):
    d = dt.datetime.fromisoformat(str(generated_at).replace("Z", "+00:00"))
    return d.date().isoformat()


def _row(item, note):
    return {
        "post_id": item["post_id"],
        "url": item.get("url"),
        "handle": item.get("handle") or "",
        "text": item.get("text") or "",
        "likes": item.get("likes") or 0,
        "reposts": item.get("reposts"),
        "why_now": item.get("why_now", ""),
        "kind": item["kind"],
        "note": note or "",
        "factor": item.get("factor"),
    }


def build_render(feed, notes):
    ordered = [dict(it, kind="new") for it in feed.get("new", [])] + \
              [dict(it, kind="riser") for it in feed.get("risers", [])]
    by_id = {str(it["post_id"]): it for it in ordered}
    order = [str(it["post_id"]) for it in ordered]

    placed = {}
    cluster_rows = []
    for cluster in notes.get("clusters", []):
        theme = cluster["theme"]
        rows = []
        for entry in cluster.get("items", []):
            pid = str(entry.get("post_id") or entry.get("id") or "")
            if pid not in by_id:
                raise ValueError(
                    f"notes.json cluster {theme!r} references post_id {pid!r}, "
                    "not present in feed.json -- stale notes or a typo")
            if pid in placed:
                continue
            placed[pid] = theme
            rows.append(_row(by_id[pid], entry.get("note", "")))
        cluster_rows.append({"theme": theme,
                             "why_now": cluster.get("why_now", ""),
                             "rows": rows})

    riser_rows = [_row(by_id[i], "") for i in order
                  if i not in placed and by_id[i]["kind"] == "riser"]
    for r in riser_rows:
        placed[r["post_id"]] = "__risers__"
    unclustered_rows = [_row(by_id[i], "") for i in order if i not in placed]

    built = {"clusters": cluster_rows, "risers": riser_rows,
             "unclustered": unclustered_rows, "total": len(order)}

    shown = set()
    for c in built["clusters"]:
        shown.update(r["post_id"] for r in c["rows"])
    shown.update(r["post_id"] for r in built["risers"])
    shown.update(r["post_id"] for r in built["unclustered"])
    lost = sorted(set(order) - shown)
    extra = sorted(shown - set(order))
    if lost or extra:
        parts = []
        if lost:
            parts.append(f"lost {len(lost)} feed item(s): {lost}")
        if extra:
            parts.append(f"{len(extra)} shown id(s) not in feed: {extra}")
        raise ValueError("x-pulse render count conservation failed -- "
                         + "; ".join(parts))
    return built


def _fmt_row(row):
    handle = row["handle"]
    text = (row["text"] or "").replace("\n", " ")
    if len(text) > 160:
        text = text[:157] + "..."
    kind_ja = KIND_JA.get(row["kind"], row["kind"])
    header = (f"- [@{handle}]({row['url']}) -- {row['likes']} likes, "
              f"{kind_ja}")
    if row.get("reposts") is not None:
        header += f", {row['reposts']} reposts"
    lines = [header, f"  {text}"]
    if row["note"]:
        lines.append(f"  メモ: {row['note']}")
    if row["why_now"] and row["kind"] == "riser":
        lines.append(f"  いま理由: {row['why_now']}")
    return "\n".join(lines)


def write_md(built, feed):
    """Japanese report shell. Judgment strings come from notes as-is."""
    win = feed.get("window") or {}
    floor = feed.get("floor") or {}
    date = date_from_generated_at(feed["generated_at"])
    days = win.get("days", "?")
    floor_s = floor.get("value", "?")
    out = [
        f"# x-pulse フィード: {date}",
        "",
        f"generated_at: {feed['generated_at']}",
        f"窓: {days} 日, floor>={floor_s} likes, "
        f"domain={feed.get('domain', 'ai')}",
        f"件数: new={len(feed.get('new', []))} "
        f"risers={len(feed.get('risers', []))} total={built['total']} "
        f"floor落ち={feed.get('floor_dropped', 0)} "
        f"不正落ち={feed.get('invalid_dropped', 0)}",
        "",
    ]
    acq = feed.get("acquisition") or {}
    if acq.get("notes"):
        out.append(f"取得メモ: {acq['notes']}")
        out.append("")

    for cluster in built["clusters"]:
        out.append(f"## {cluster['theme']} ({len(cluster['rows'])})")
        out.append("")
        if cluster["why_now"]:
            out.append(cluster["why_now"])
            out.append("")
        for row in cluster["rows"]:
            out.append(_fmt_row(row))
        out.append("")

    out.append(f"## 再浮上 Risers ({len(built['risers'])})")
    out.append("")
    if built["risers"]:
        for row in built["risers"]:
            out.append(_fmt_row(row))
    else:
        out.append("今回なし")
    out.append("")

    out.append(f"## 未分類 ({len(built['unclustered'])})")
    out.append("")
    if built["unclustered"]:
        out.append("今回テーマ未割当。黙って消さず表示（件数保存）。")
        out.append("")
        for row in built["unclustered"]:
            out.append(_fmt_row(row))
    else:
        out.append("なし -- 全件がテーマまたは再浮上に入った")
    out.append("")
    return "\n".join(out).rstrip() + "\n"


def _read_generated_at_header(path):
    for line in path.read_text(encoding="utf-8").splitlines()[:10]:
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
    return Path(os.environ.get("X_PULSE_HOME", "~/research/x-pulse")).expanduser()


def cmd_merge(args):
    home = _default_home()
    feed_path = Path(args.feed) if args.feed else home / "feed.json"
    out_dir = Path(args.out_dir) if args.out_dir else home
    out_path, built, preserved = merge_and_write(feed_path, args.notes, out_dir)
    if preserved is not None:
        print(f"[x-pulse merge] existing page held a different feed -- "
              f"preserved as {preserved.name}")
    print(f"[x-pulse merge] total={built['total']} "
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
