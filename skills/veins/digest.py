#!/usr/bin/env python3
"""
digest.py -- daikoku push surface for the veins skill.

Reads the veins-wiki vault (~/.claude/veins-lib/wiki/) and the veins
state dir (~/.claude/veins-lib/) and prints a Japanese digest to
stdout so the owner can read the radar state without opening the vault.

Read-only: never writes anything. Python 3 stdlib only. Every read is
guarded so a missing file/dir degrades to "nothing here yet" text instead
of a crash -- this must work against a totally empty, not-yet-crawled
vault as well as a populated one.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

VAULT_DIR = os.path.expanduser("~/.claude/veins-lib/wiki/")
WIKI_DIR = os.path.join(VAULT_DIR, "wiki")
SUMMARIES_DIR = os.path.join(WIKI_DIR, "summaries")
CONCEPTS_DIR = os.path.join(WIKI_DIR, "concepts")

# Channel/ingest state moved to veins.db in Phase 2. The name-list counts,
# recent-ingest list (incl. ingested_date), and hold list now read the db;
# concept-thickening still scans the wiki markdown (the wiki is never copied
# into the db). The old log.md date heuristic is gone -- the ingests table
# carries ingested_date directly.

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)")
HEADER2_RE = re.compile(r"(?m)^##(?!#)\s")
PER_VIDEO_SECTION_RE = re.compile(r"(?m)^##(?!#).*より\s*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------------------
# read helpers -- every one degrades to a safe default instead of raising
# ---------------------------------------------------------------------------

def read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"WARN: failed to read {path}: {e} -- skipped", file=sys.stderr)
        return None


def list_md_files(dir_path):
    """Sorted list of (slug, full path) for .md files directly in dir_path.
    Missing directory yields an empty list, not an error."""
    if not os.path.isdir(dir_path):
        return []
    out = []
    for name in os.listdir(dir_path):
        if name.endswith(".md") and not name.startswith("."):
            out.append((name[:-3], os.path.join(dir_path, name)))
    return sorted(out)


# ---------------------------------------------------------------------------
# summary page parsing
# ---------------------------------------------------------------------------

def header_field(text, field_name):
    """Find a `- field_name: value` or `field_name: value` header line
    (case-insensitive) and return the value, or None if not present."""
    pat = re.compile(r"^-?\s*" + re.escape(field_name) + r"\s*:\s*(.+)$", re.IGNORECASE)
    for line in text.splitlines():
        m = pat.match(line.strip())
        if m:
            return m.group(1).strip()
    return None


def h1_title(text, fallback):
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("##"):
            return stripped[2:].strip()
    return fallback


def parse_summary(slug, path):
    text = read_text(path)
    if text is None:
        return None
    return {
        "slug": slug,
        "path": path,
        "title": h1_title(text, slug),
        "desc": header_field(text, "desc"),
        "video_id": header_field(text, "video id"),
        "channel": header_field(text, "channel"),
        "date_ingested": header_field(text, "date ingested"),
        "concept_links": sorted(set(WIKILINK_RE.findall(text))),
    }


# ---------------------------------------------------------------------------
# concept page parsing
# ---------------------------------------------------------------------------

def parse_concept(slug, path):
    text = read_text(path)
    if text is None:
        return None
    # Source count: unconsolidated pages carry one `## <video> より` section
    # per source; a consolidated page (reorganized by argument) instead
    # carries a `- sources: N` header, plus any より sections appended by
    # later ingests. Plain `## ` count is the last-resort fallback.
    header = header_field(text, "sources")
    per_video = len(PER_VIDEO_SECTION_RE.findall(text))
    if header:
        try:
            source_count = int(header) + per_video
        except ValueError:
            source_count = per_video or len(HEADER2_RE.findall(text))
    else:
        source_count = per_video or len(HEADER2_RE.findall(text))
    return {
        "slug": slug,
        "title": h1_title(text, slug),
        "source_count": source_count,
    }


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------

def section_recent_ingest(since, conn):
    print("# 直近 ingest した動画")
    print()

    # Recency, dates, and the video/channel/slug identity now come from the
    # ingests table (newest-first). The wiki summary page is read only to
    # enrich the display with desc + concept links, which the db does not
    # store; a missing page degrades to the db title, never a crash. This
    # replaces the old log.md title-overlap date heuristic -- ingested_date
    # is authoritative in the db.
    rows = db.recent_ingests(conn)  # all, newest-first
    if not rows:
        print("(まだ ingest した動画がありません -- db は空か、まだ ingest 前です)")
        print()
        return

    entries = []
    for row in rows:
        digest_date = row["ingested_date"]
        if since and not (digest_date and digest_date >= since):
            continue
        slug = row["summary_slug"]
        desc = None
        concept_links = []
        if slug:
            page_path = os.path.join(SUMMARIES_DIR, slug + ".md")
            if os.path.isfile(page_path):
                s = parse_summary(slug, page_path)
                if s is not None:
                    desc = s["desc"]
                    concept_links = s["concept_links"]
        entries.append({
            "desc": desc or row["title"],
            "video_id": row["video_id"],
            "channel": row["channel_id"],
            "slug": slug,
            "concept_links": concept_links,
            "digest_date": digest_date,
        })

    if not since and len(entries) > 10:
        entries = entries[:10]

    if not entries:
        print(f"(--since {since} 以降の ingest はありません)")
        print()
        return

    rel_summaries = os.path.relpath(SUMMARIES_DIR, VAULT_DIR)
    for e in entries:
        desc = e["desc"] or "(desc なし)"
        print(f"- {desc}")
        video_id = e["video_id"] or "?"
        channel = e["channel"] or "?"
        print(f"  video: {video_id} (channel: {channel})")
        page = os.path.join(rel_summaries, e["slug"] + ".md") if e["slug"] else "?"
        print(f"  page: {page}")
        if e["concept_links"]:
            print(f"  links: {', '.join('[[' + s + ']]' for s in e['concept_links'])}")
        if e["digest_date"]:
            print(f"  date: {e['digest_date']}")
        print()


def section_thickened_concepts():
    print("# 厚くなった概念")
    print()

    files = list_md_files(CONCEPTS_DIR)
    if not files:
        print("(concept ページがまだありません)")
        print()
        return

    thickened = []
    for slug, path in files:
        c = parse_concept(slug, path)
        if c is None:
            continue
        if c["source_count"] >= 2:
            thickened.append(c)

    if not thickened:
        print("(まだ2動画以上から蓄積した概念はありません)")
        print()
        return

    thickened.sort(key=lambda c: (-c["source_count"], c["title"]))
    for c in thickened:
        print(f"- {c['title']} ({c['slug']}) -- {c['source_count']} 件のソースから蓄積")
    print()


def section_roster_state(conn):
    print("# 名簿の状態")
    print()

    counts = db.status_counts(conn)
    hold = db.channels_with_status(conn, "hold")

    print(f"- roster {counts['roster']} (hub 化した良質チャンネル)")
    print(f"- rejected {counts['rejected']} (永続棄却)")
    print(f"- hold {counts['hold']} (split read など、次の audition で拾う)")
    print(f"- candidates {counts['candidate']} (未audition)")
    print(f"- parked {counts['parked']} (判定材料なし・巡回外。個名は載せない)")
    print(f"- screened-out {counts['screened-out']} (概要欄のみの gate 1 で除外・transcript 未取得)")
    print()

    return hold


def section_follow_loop(conn):
    print("# follow loop 候補 (roster の新着未ingest)")
    print()
    print("(注: これは main-select 用の候補一覧 -- 自動ingestはしない。どれを深掘りするかは main が select gate で選ぶ)")
    print()

    rows = db.roster_uningested_latest(conn)
    if not rows:
        print("(roster チャンネルの最新アップロードはすべて ingest 済みです)")
        print()
        return

    for row in rows:
        name = row["name"] or row["channel_id"]
        handle = row["handle"]
        label = f"{name} ({handle})" if handle else name
        print(f"- {label}")
        print(f"  latest_upload_date: {row['latest_upload_date'] or '?'}")
        print(f"  latest_video_id: {row['latest_video_id']}")
    print()


def section_hold_list(hold):
    print("# hold 一覧")
    print()

    if not hold:
        print("(hold は空です -- 後で拾い直すチャンネルはありません)")
        print()
        return

    for channel_id, rec in hold.items():
        name = rec["name"] or channel_id
        why = rec["why"] or "(理由なし)"
        print(f"- {name} ({channel_id})")
        print(f"  why: {why}")
    print()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="veins digest -- daikoku push surface")
    ap.add_argument("--since", help="YYYY-MM-DD, filter recent-ingest section by log date (default: show all, or last ~10)")
    args = ap.parse_args()

    since = args.since
    if since and not DATE_RE.match(since):
        print(f"ERROR: --since must be YYYY-MM-DD, got {since!r}", file=sys.stderr)
        sys.exit(1)

    if not os.path.isdir(VAULT_DIR):
        print(f"(vault が見つかりません: {VAULT_DIR} -- まだ ingest されていません)")
        print()

    print("veins digest")
    print()

    conn = db.connect()
    db.init_db(conn)
    try:
        section_recent_ingest(since, conn)
        section_thickened_concepts()
        hold = section_roster_state(conn)
        section_follow_loop(conn)
        section_hold_list(hold)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
