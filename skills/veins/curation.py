#!/usr/bin/env python3
"""
curation.py -- diff-first curation page generator for the veins skill.

Renders the vault (~/.claude/veins-lib/wiki/) and veins.db into one
self-contained HTML page, ~/.claude/veins-lib/curation.html: the owner's
reading surface. Diff-first: the top section shows what changed since the
last generation (new reports, new deep ingests, consolidated / thickened
concepts); below it a concept index (thickest first -- wiki-internal
accumulation counts, never external popularity) and the full video list.
Summaries and concept pages are embedded and expandable in place, so
reading the page never requires opening raw markdown.

LLM-zero and read-only over the vault: the only write is the output html
plus curation-state.json (the diff baseline: generation time + per-concept
section counts). Run it at the end of a processing session (not from the
heartbeat). Python 3 stdlib only. Every read degrades to "nothing here
yet" instead of crashing on an empty vault.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

LIB_DIR = os.path.expanduser("~/.claude/veins-lib")
VAULT_DIR = os.path.join(LIB_DIR, "wiki")
WIKI_DIR = os.path.join(VAULT_DIR, "wiki")
SUMMARIES_DIR = os.path.join(WIKI_DIR, "summaries")
CONCEPTS_DIR = os.path.join(WIKI_DIR, "concepts")
LOG_PATH = os.path.join(VAULT_DIR, "log.md")
STATE_PATH = os.path.join(LIB_DIR, "curation-state.json")
OUT_PATH = os.path.join(LIB_DIR, "curation.html")

SECTION_RE = re.compile(r"(?m)^##(?!#)\s")
PER_VIDEO_SECTION_RE = re.compile(r"(?m)^##(?!#).*より\s*$")
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+?)(?:\|([^\]]+))?\]\]")
LOG_LINE_RE = re.compile(r"^##\s*\[(\d{4}-\d{2}-\d{2})\]\s*(\w+)\s*\|\s*(.+)$")


def count_sources(text):
    """How many source videos feed a concept page.

    Unconsolidated pages carry one `## <video> より` section per source, so
    the より-suffixed heading count is the answer. A consolidated page is
    reorganized by argument (headings no longer map to videos) and instead
    carries a `- sources: N` header line; later deep ingests append fresh
    `## ... より` sections after it, so the true count is header + より
    sections. Fallback: a page with neither (foreign format) counts its
    plain `## ` headings."""
    header = header_field(text, "sources")
    per_video = len(PER_VIDEO_SECTION_RE.findall(text))
    if header:
        try:
            return int(header) + per_video
        except ValueError:
            pass
    if per_video:
        return per_video
    return len(SECTION_RE.findall(text))


# ---------------------------------------------------------------------------
# reading helpers
# ---------------------------------------------------------------------------

def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"WARN: failed to read {path}: {e} -- skipped", file=sys.stderr)
        return None


def md_files(dir_path):
    if not os.path.isdir(dir_path):
        return []
    return sorted(
        (name[:-3], os.path.join(dir_path, name))
        for name in os.listdir(dir_path)
        if name.endswith(".md") and not name.startswith(".")
    )


def header_field(text, field_name):
    pat = re.compile(r"^-?\s*" + re.escape(field_name) + r"\s*:\s*(.+)$", re.IGNORECASE)
    for line in text.splitlines():
        m = pat.match(line.strip())
        if m:
            return m.group(1).strip()
    return None


def h1_title(text, fallback):
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# ") and not s.startswith("##"):
            return s[2:].strip()
    return fallback


# ---------------------------------------------------------------------------
# state (diff baseline)
# ---------------------------------------------------------------------------

def load_state():
    if not os.path.isfile(STATE_PATH):
        return None
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"WARN: unreadable state {STATE_PATH}: {e} -- treating as first run", file=sys.stderr)
        return None


def save_state(concept_sections):
    state = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "concept_sections": concept_sections,
    }
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# markdown -> html (minimal, for the vault's own conventions)
# ---------------------------------------------------------------------------

def render_inline(text, concept_slugs):
    """Escape, then restore a small inline grammar: [[wikilinks]], `code`,
    **bold**, and bare markdown links."""
    out = html.escape(text, quote=False)

    def wikilink(m):
        slug = m.group(1).strip()
        label = (m.group(2) or slug).strip()
        if slug in concept_slugs:
            return f'<a class="wl" href="#concept-{html.escape(slug)}">{html.escape(label)}</a>'
        return f'<span class="wl dead">{html.escape(label)}</span>'

    out = WIKILINK_RE.sub(wikilink, out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        r'<a href="\2" target="_blank" rel="noopener">\1</a>',
        out,
    )
    return out


def render_md_body(text, concept_slugs, skip_h1=True, skip_header_block=True):
    """Render a vault markdown page body to html. Skips the leading `# `
    title and the `- field: value` header block when asked (they are shown
    as structured chrome instead)."""
    lines = text.splitlines()
    out = []
    in_list = False
    seen_h1 = False
    header_zone = skip_header_block

    def close_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    for line in lines:
        s = line.rstrip()
        stripped = s.strip()
        if skip_h1 and not seen_h1 and stripped.startswith("# ") and not stripped.startswith("##"):
            seen_h1 = True
            continue
        if header_zone and re.match(
            r"^-\s*(source video id|video id|channel|url|date ingested|depth|desc)\s*:",
            stripped, re.IGNORECASE,
        ):
            continue
        if stripped and not stripped.startswith("-"):
            header_zone = False

        if not stripped:
            close_list()
            continue
        if stripped.startswith("### "):
            close_list()
            out.append(f"<h4>{render_inline(stripped[4:], concept_slugs)}</h4>")
        elif stripped.startswith("## "):
            close_list()
            out.append(f"<h3>{render_inline(stripped[3:], concept_slugs)}</h3>")
        elif stripped.startswith("# "):
            close_list()
            out.append(f"<h3>{render_inline(stripped[2:], concept_slugs)}</h3>")
        elif stripped.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{render_inline(stripped[2:], concept_slugs)}</li>")
        else:
            close_list()
            out.append(f"<p>{render_inline(stripped, concept_slugs)}</p>")
    close_list()
    return "\n".join(out)


# ---------------------------------------------------------------------------
# collect
# ---------------------------------------------------------------------------

def collect_concepts():
    concepts = {}
    for slug, path in md_files(CONCEPTS_DIR):
        text = read_text(path)
        if text is None:
            continue
        concepts[slug] = {
            "slug": slug,
            "title": h1_title(text, slug),
            "desc": header_field(text, "desc"),
            "sections": len(SECTION_RE.findall(text)),
            "text": text,
        }
    return concepts


def collect_summaries(conn):
    """One entry per summary page, enriched from the ingests table
    (depth / date are authoritative in the db after sync_ingests)."""
    by_slug = {}
    for row in db.recent_ingests(conn):
        if row["summary_slug"]:
            by_slug[row["summary_slug"]] = row
    summaries = []
    for slug, path in md_files(SUMMARIES_DIR):
        text = read_text(path)
        if text is None:
            continue
        row = by_slug.get(slug)
        depth = (row["depth"] if row is not None and row["depth"] else None) or \
            (header_field(text, "depth") or "deep").lower()
        date = (row["ingested_date"] if row is not None else None) or \
            header_field(text, "date ingested")
        summaries.append({
            "slug": slug,
            "title": h1_title(text, slug),
            "desc": header_field(text, "desc"),
            "channel": header_field(text, "channel"),
            "video_id": header_field(text, "video id") or header_field(text, "source video id"),
            "url": header_field(text, "url"),
            "depth": depth,
            "date": date,
            "text": text,
        })
    summaries.sort(key=lambda s: (s["date"] or ""), reverse=True)
    return summaries


def consolidate_log_dates():
    """{concept_slug: date} of the latest `consolidate | <slug>` log line."""
    text = read_text(LOG_PATH) or ""
    out = {}
    for line in text.splitlines():
        m = LOG_LINE_RE.match(line.strip())
        if m and m.group(2) == "consolidate":
            out[m.group(3).strip()] = m.group(1)
    return out


# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------

def compute_diff(state, summaries, concepts, consolidations):
    """Everything that changed since the previous generation. First run
    (no state): the whole vault counts as new, by design."""
    since = state.get("generated_at") if state else None
    since_date = since[:10] if since else None
    prev_sections = (state or {}).get("concept_sections", {})

    def is_new(date):
        if since_date is None:
            return True
        return bool(date) and date >= since_date

    new_reports = [s for s in summaries if s["depth"] == "report" and is_new(s["date"])]
    new_deep = [s for s in summaries if s["depth"] != "report" and is_new(s["date"])]

    thickened = []
    for slug, c in concepts.items():
        prev = prev_sections.get(slug)
        if prev is None and since_date is not None:
            thickened.append((c, 0))
        elif prev is not None and c["sections"] > prev:
            thickened.append((c, prev))
    thickened.sort(key=lambda t: -t[0]["sections"])

    consolidated = [
        (concepts[slug], date)
        for slug, date in consolidations.items()
        if slug in concepts and is_new(date)
    ]
    consolidated.sort(key=lambda t: -t[0]["sections"])

    return {
        "since": since,
        "new_reports": new_reports,
        "new_deep": new_deep,
        "thickened": thickened,
        "consolidated": consolidated,
    }


# ---------------------------------------------------------------------------
# render page
# ---------------------------------------------------------------------------

CSS = """
:root{--ink:#1a1c23;--muted:#596270;--faint:#8a919c;--line:#ccd2da;--bg:#e9ebee;
--card:#f8f9fb;--panel:rgba(96,110,130,.08);--accent:#4c6ef5;--ok:#16a34a;--warn:#d97706;
--deep:#7048e8;--mono:ui-monospace,'SF Mono',Menlo,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.75 -apple-system,'Hiragino Sans','Noto Sans JP',sans-serif;
padding:2rem clamp(1rem,4vw,3rem) 6rem}
main{max-width:60rem;margin:0 auto}
h1{font-size:1.5rem;margin:0 0 .2rem}
h2{font-size:1.15rem;margin:2.5rem 0 .8rem;padding-bottom:.3rem;border-bottom:1px solid var(--line)}
h3{font-size:1rem;margin:1.2rem 0 .4rem}
h4{font-size:.95rem;margin:1rem 0 .3rem}
p{margin:.5rem 0}
ul{margin:.4rem 0;padding-left:1.4rem}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
code{font-family:var(--mono);font-size:.85em;background:var(--panel);padding:.1em .35em;border-radius:4px}
.meta{color:var(--muted);font-size:.85rem}
.freshness{color:var(--faint);font-size:.8rem;font-family:var(--mono)}
.badge{display:inline-block;font-size:.72rem;font-family:var(--mono);padding:.05rem .5rem;
border-radius:999px;border:1px solid var(--line);color:var(--muted);vertical-align:middle}
.badge.report{border-color:var(--ok);color:var(--ok)}
.badge.deep{border-color:var(--deep);color:var(--deep)}
.badge.consolidated{border-color:var(--warn);color:var(--warn)}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;
margin:.5rem 0;padding:.2rem .9rem}
details[open]{padding-bottom:.8rem}
summary{cursor:pointer;padding:.45rem 0;list-style-position:outside}
summary .desc{color:var(--ink)}
summary .sub{color:var(--faint);font-size:.8rem;font-family:var(--mono);margin-left:.4rem}
.empty{color:var(--faint);font-style:italic}
.diff{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:1rem 1.2rem;margin-top:1rem}
.diff h2{margin-top:.2rem;border:none}
.wl{border-bottom:1px dotted var(--accent)}
.wl.dead{border-bottom:1px dotted var(--faint);color:var(--muted)}
.count{font-family:var(--mono);font-size:.8rem;color:var(--faint)}
"""


def summary_details(s, concept_slugs, open_=False):
    badge = f'<span class="badge {html.escape(s["depth"])}">{html.escape(s["depth"])}</span>'
    desc = html.escape(s["desc"] or s["title"])
    sub_bits = []
    if s["channel"]:
        sub_bits.append(html.escape(s["channel"].split("(")[0].strip()))
    if s["date"]:
        sub_bits.append(html.escape(s["date"]))
    sub = " · ".join(sub_bits)
    body = render_md_body(s["text"], concept_slugs)
    url = ""
    if s["url"]:
        url = (f'<p class="meta"><a href="{html.escape(s["url"])}" target="_blank" '
               f'rel="noopener">source video</a></p>')
    return (
        f'<details id="summary-{html.escape(s["slug"])}"{" open" if open_ else ""}>'
        f'<summary>{badge} <span class="desc">{desc}</span>'
        f'<span class="sub">{sub}</span></summary>{url}{body}</details>'
    )


def concept_details(c, concept_slugs, badge_html="", open_=False):
    desc = html.escape(c["desc"] or "")
    body = render_md_body(c["text"], concept_slugs)
    return (
        f'<details id="concept-{html.escape(c["slug"])}"{" open" if open_ else ""}>'
        f'<summary>{badge_html}<span class="desc">{html.escape(c["title"])}</span>'
        f'<span class="sub">{c["sections"]} source{"s" if c["sections"] != 1 else ""}</span>'
        f'</summary><p class="meta">{desc}</p>{body}</details>'
    )


def build_page(diff, summaries, concepts):
    concept_slugs = set(concepts)
    now = datetime.now().isoformat(timespec="minutes")
    since = diff["since"]
    since_label = since[:16].replace("T", " ") if since else "初回生成 (全量を差分として表示)"

    parts = []
    parts.append("<main>")
    parts.append("<h1>veins — キュレーション</h1>")
    parts.append(
        f'<div class="freshness">generated {html.escape(now)} · 前回: {html.escape(since_label)}'
        f' · summaries {len(summaries)} · concepts {len(concepts)}</div>'
    )

    # --- diff (the point of the page) -----------------------------------
    parts.append('<section class="diff">')
    parts.append("<h2>前回から</h2>")
    changed = False

    if diff["consolidated"]:
        changed = True
        parts.append(f'<h3>統合された概念 <span class="count">{len(diff["consolidated"])}</span></h3>')
        for c, _date in diff["consolidated"]:
            parts.append(concept_details(
                c, concept_slugs,
                badge_html='<span class="badge consolidated">統合</span> '))

    if diff["thickened"]:
        changed = True
        parts.append(f'<h3>厚くなった概念 <span class="count">{len(diff["thickened"])}</span></h3>')
        for c, prev in diff["thickened"]:
            growth = f"{prev} → {c['sections']}" if prev else f"new · {c['sections']}"
            parts.append(concept_details(
                c, concept_slugs,
                badge_html=f'<span class="badge">{html.escape(growth)}</span> '))

    if diff["new_deep"]:
        changed = True
        parts.append(f'<h3>新しく深掘りした動画 <span class="count">{len(diff["new_deep"])}</span></h3>')
        for s in diff["new_deep"]:
            parts.append(summary_details(s, concept_slugs))

    if diff["new_reports"]:
        changed = True
        parts.append(f'<h3>新しい要約 report <span class="count">{len(diff["new_reports"])}</span></h3>')
        for s in diff["new_reports"]:
            parts.append(summary_details(s, concept_slugs))

    if not changed:
        parts.append('<p class="empty">前回の生成から変化はありません。</p>')
    parts.append("</section>")

    # --- concept index (thickest first: wiki-internal accumulation) ------
    parts.append("<h2>概念索引 (蓄積の厚い順)</h2>")
    if concepts:
        for c in sorted(concepts.values(), key=lambda c: (-c["sections"], c["slug"])):
            parts.append(concept_details(c, concept_slugs))
    else:
        parts.append('<p class="empty">concept ページがまだありません。</p>')

    # --- full video list --------------------------------------------------
    parts.append("<h2>動画一覧 (新着順)</h2>")
    if summaries:
        for s in summaries:
            parts.append(summary_details(s, concept_slugs))
    else:
        parts.append('<p class="empty">まだ動画がありません。</p>')

    parts.append("</main>")

    return (
        "<!doctype html><html lang=\"ja\"><head><meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
        f"<title>veins — キュレーション</title><style>{CSS}</style></head><body>\n"
        + "\n".join(parts) + "\n</body></html>\n"
    )


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    conn = db.connect()
    db.init_db(conn)
    try:
        summaries = collect_summaries(conn)
    finally:
        conn.close()
    concepts = collect_concepts()
    consolidations = consolidate_log_dates()
    state = load_state()
    diff = compute_diff(state, summaries, concepts, consolidations)

    page = build_page(diff, summaries, concepts)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(page)
    save_state({slug: c["sections"] for slug, c in concepts.items()})

    print(f"curation page written: {OUT_PATH}")
    print(
        f"diff since {diff['since'] or '(first run)'}: "
        f"{len(diff['new_reports'])} reports, {len(diff['new_deep'])} deep, "
        f"{len(diff['thickened'])} thickened, {len(diff['consolidated'])} consolidated"
    )


if __name__ == "__main__":
    main()
