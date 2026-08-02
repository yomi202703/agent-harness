#!/usr/bin/env python3
"""Build an x-pulse-shaped Japanese veins report for Discord (and stdout).

Shape mirrors ~/research/x-pulse/scripts/report_digest.py:
  (1/N) header stats
  (2.. ) 今日のトピック map
  then one block per theme: # title (件数) + Japanese body + 引用
  optional 周辺 / noise block
  footer: 全文 path + 運用 line

Content is LLM-zero: concept pages and summary pages already hold Japanese
prose in the wiki. This script only selects, clips, chunks, and posts.

Usage:
  python3 report_discord.py
  python3 report_discord.py --json
  python3 report_discord.py --send
  python3 report_discord.py --send --dry-run

Config (not committed):
  ~/.claude/veins-lib/discord-target.env
    DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...

Soft skip: --send with no webhook exits 0 (cron-safe).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local
from digest import (  # type: ignore
    CONCEPTS_DIR,
    SUMMARIES_DIR,
    list_md_files,
    parse_concept,
    parse_summary,
    read_text,
)

LIB = Path(os.environ.get("VEINS_LIB", Path.home() / ".claude/veins-lib")).expanduser()
TARGET_ENV = Path(
    os.environ.get("VEINS_DISCORD_ENV", LIB / "discord-target.env")
).expanduser()
MAX_CHUNK = 1800
USER_AGENT = "veins-report/1.1 (youtube radar; x-pulse-shaped)"
# Cap theme detail so a cold vault does not spam 100 Discord messages.
MAX_CONCEPT_TOPICS = 12
MAX_INGEST_TOPICS = 6
BODY_SOFT_LIMIT = 1400
WHY_MAP_LIMIT = 90
WEBHOOK_GAP_SEC = 0.35

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:\|[^\]]+)?\]\]")
URL_RE = re.compile(r"https?://\S+")
HEADER_LINE_RE = re.compile(r"^-?\s*[\w\s/]+:\s*.+$")


def load_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().strip("\r")
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'").strip("\r")
    return out


def post_webhook(url: str, text: str) -> int:
    req = urllib.request.Request(
        url,
        data=json.dumps({"content": text}, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return int(r.status)
    except urllib.error.HTTPError as e:
        body = e.read()[:200]
        print(f"webhook HTTP {e.code}: {body!r}", file=sys.stderr)
        raise


def strip_urls(s: str) -> str:
    """Drop bare URLs; keep newlines (paragraphs) for Discord body text."""
    s = URL_RE.sub("", s or "")
    # collapse spaces/tabs but preserve newlines
    s = re.sub(r"[^\S\n]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def strip_wikilinks(s: str) -> str:
    """[[slug|label]] → label; [[slug]] → slug with hyphens spaced lightly."""

    def repl(m: re.Match) -> str:
        inner = m.group(1).strip()
        return inner.replace("-", " ")

    return WIKILINK_RE.sub(repl, s or "")


def clip(s: str, n: int) -> str:
    s = strip_urls(strip_wikilinks(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= n:
        return s
    return s[: n - 1] + "…"


def chunk_messages(parts: list[str], limit: int = MAX_CHUNK) -> list[str]:
    """Join parts into Discord-sized messages (same idea as x-pulse)."""
    msgs: list[str] = []
    buf: list[str] = []
    size = 0
    for p in parts:
        p = p.rstrip()
        if not p:
            continue
        if len(p) > limit:
            if buf:
                msgs.append("\n\n".join(buf))
                buf, size = [], 0
            paras = re.split(r"(?<=。)\s*", p)
            # if no sentence breaks (or still one huge piece), hard-slice
            if len(paras) <= 1 and len(p) > limit:
                for i in range(0, len(p), limit - 1):
                    chunk = p[i : i + limit - 1]
                    if i + limit - 1 < len(p):
                        chunk += "…"
                    msgs.append(chunk)
                continue
            cur: list[str] = []
            cur_n = 0
            for para in paras:
                if not para:
                    continue
                # single para longer than limit → hard-slice that para
                if len(para) > limit:
                    if cur:
                        msgs.append("".join(cur))
                        cur, cur_n = [], 0
                    for i in range(0, len(para), limit - 1):
                        chunk = para[i : i + limit - 1]
                        if i + limit - 1 < len(para):
                            chunk += "…"
                        msgs.append(chunk)
                    continue
                add = len(para) + (1 if cur else 0)
                if cur and cur_n + add > limit:
                    msgs.append("".join(cur))
                    cur = [para]
                    cur_n = len(para)
                else:
                    cur.append(para)
                    cur_n += add
            if cur:
                msgs.append("".join(cur))
            continue
        add = len(p) + (2 if buf else 0)
        if buf and size + add > limit:
            msgs.append("\n\n".join(buf))
            buf = [p]
            size = len(p)
        else:
            buf.append(p)
            size += add
    if buf:
        msgs.append("\n\n".join(buf))
    return msgs


def fmt_citations(handles: list[str], limit: int = 10) -> str:
    names: list[str] = []
    seen: set[str] = set()
    for h in handles or []:
        h = (h or "").strip()
        if not h:
            continue
        bare = h.lstrip("@")
        # bare channel id — skip, prefer handle/name
        if bare.startswith("UC") and len(bare) >= 22 and " " not in bare:
            continue
        key = bare.lower()
        if key in seen:
            continue
        seen.add(key)
        if not h.startswith("@") and not h.startswith("/") and " " not in h:
            names.append(f"@{bare}")
        else:
            names.append(h if h.startswith("@") or h.startswith("/") else h)
        if len(names) >= limit:
            break
    if not names:
        return ""
    return "引用: " + " · ".join(names)


def theme_block(theme: str, why_now: str, prose: str, citations: list[str], count: int) -> str:
    parts: list[str] = [f"# {theme} ({count}件)"]
    body = strip_urls(strip_wikilinks(prose or ""))
    why = strip_urls(strip_wikilinks(why_now or ""))
    if body:
        parts.append(body)
    elif why:
        parts.append(why)
    else:
        parts.append("(このトピックの本文がまだない)")
    cite = fmt_citations(citations)
    if cite:
        parts.append(cite)
    return "\n".join(parts)


def concept_desc_and_body(slug: str, path: str) -> tuple[str, str]:
    text = read_text(path) or ""
    desc = ""
    for line in text.splitlines()[:20]:
        s = line.strip()
        if s.lower().startswith("- desc:"):
            desc = s.split(":", 1)[1].strip()
            break
    # body: skip yaml-ish header lines and first h1
    lines: list[str] = []
    past_title = False
    for line in text.splitlines():
        s = line.strip()
        if not past_title:
            if s.startswith("# ") and not s.startswith("##"):
                past_title = True
            continue
        if s.startswith("- ") and ":" in s[:40]:
            # still in meta header
            if s.lower().startswith("- desc:") or s.lower().startswith("- sources:"):
                continue
        if not s:
            if lines:
                lines.append("")
            continue
        lines.append(line.rstrip())
        joined = "\n".join(lines).strip()
        if len(joined) >= BODY_SOFT_LIMIT:
            break
    body = "\n".join(lines).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    if len(body) > BODY_SOFT_LIMIT:
        # cut on sentence if possible
        cut = body[:BODY_SOFT_LIMIT]
        if "。" in cut:
            cut = cut.rsplit("。", 1)[0] + "。"
        body = cut + "…"
    return desc, body


def summary_body(slug: str) -> str:
    path = os.path.join(SUMMARIES_DIR, slug + ".md")
    if not os.path.isfile(path):
        return ""
    text = read_text(path) or ""
    lines: list[str] = []
    past_title = False
    for line in text.splitlines():
        s = line.strip()
        if not past_title:
            if s.startswith("# ") and not s.startswith("##"):
                past_title = True
            continue
        if s.startswith("- ") and ":" in s[:48]:
            continue
        if s.startswith("## "):
            if lines:
                break
            continue
        lines.append(line.rstrip())
        joined = "\n".join(lines).strip()
        if len(joined) >= BODY_SOFT_LIMIT:
            break
    body = "\n".join(lines).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    if len(body) > BODY_SOFT_LIMIT:
        cut = body[:BODY_SOFT_LIMIT]
        if "。" in cut:
            cut = cut.rsplit("。", 1)[0] + "。"
        body = cut + "…"
    return body


def channel_label(conn, channel_id: str) -> str:
    row = conn.execute(
        "SELECT name, handle FROM channels WHERE channel_id = ?",
        (channel_id,),
    ).fetchone()
    if not row:
        return channel_id
    name, handle = row[0], row[1]
    if handle:
        h = handle if handle.startswith("/") or handle.startswith("@") else f"/{handle.lstrip('@')}"
        return h
    return name or channel_id


def thickened_topics(limit: int = MAX_CONCEPT_TOPICS) -> list[dict]:
    rows: list[dict] = []
    for slug, path in list_md_files(CONCEPTS_DIR):
        c = parse_concept(slug, path)
        if c is None:
            continue
        n = int(c.get("source_count") or 0)
        if n < 2:
            continue
        desc, body = concept_desc_and_body(slug, path)
        rows.append(
            {
                "theme": c["title"],
                "why_now": desc or f"wiki 上で {n} ソースから蓄積した概念",
                "prose": body or desc,
                "citations": [],
                "count": n,
                "kind": "concept",
                "slug": slug,
            }
        )
    rows.sort(key=lambda c: (-int(c["count"]), c["theme"]))
    return rows[:limit]


def ingest_topics(conn, limit: int = MAX_INGEST_TOPICS) -> list[dict]:
    out: list[dict] = []
    for row in db.recent_ingests(conn, limit=limit):
        slug = row["summary_slug"]
        title = row["title"] or slug or row["video_id"]
        desc = ""
        prose = ""
        cites: list[str] = []
        if slug:
            s = parse_summary(slug, os.path.join(SUMMARIES_DIR, slug + ".md"))
            if s:
                desc = s.get("desc") or ""
                ch = s.get("channel") or ""
                if ch:
                    # "Name (UCxxx)" or "Name" — keep display name/handle-ish
                    cites.append(ch.split("(")[0].strip() or ch)
            prose = summary_body(slug) if slug else ""
        if not prose:
            prose = desc or title
        if not cites:
            cites.append(channel_label(conn, row["channel_id"]))
        out.append(
            {
                "theme": clip(title, 80),
                "why_now": desc or f"ingest {row['ingested_date'] or '?'}",
                "prose": prose,
                "citations": cites,
                "count": 1,
                "kind": "ingest",
                "slug": slug,
            }
        )
    return out


def follow_topic(conn, follow_rows: list) -> dict | None:
    if not follow_rows:
        return None
    lines = [
        "roster チャンネルに未ingest の latest_upload がある。"
        "自動 ingest はしない。main が select gate でどれを deep に回すかを選ぶ材料。"
    ]
    cites: list[str] = []
    for row in follow_rows[:12]:
        name = row["name"] or row["channel_id"]
        handle = (row["handle"] or "").strip()
        label = handle if handle else name
        cites.append(label)
        vid = row["latest_video_id"] or "?"
        when = row["latest_upload_date"] or "?"
        lines.append(f"{clip(name, 40)} · {when} · {vid}")
    if len(follow_rows) > 12:
        lines.append(f"…他 {len(follow_rows) - 12} 件")
    return {
        "theme": "follow-loop 未ingest",
        "why_now": (
            f"roster 新着が {len(follow_rows)} 本、wiki 未取り込み。"
            "心拍の行動キュー。"
        ),
        "prose": "\n".join(lines),
        "citations": cites,
        "count": len(follow_rows),
        "kind": "follow",
        "slug": None,
    }


def hold_noise(hold: dict) -> str:
    n = len(hold)
    if n == 0:
        return ""
    sample = []
    for channel_id, rec in list(hold.items())[:8]:
        # rec is sqlite3.Row or mapping
        try:
            name = rec["name"] or channel_id
            why = clip(rec["why"] or "", 60)
        except (TypeError, KeyError, IndexError):
            name = channel_id
            why = ""
        sample.append(f"- {clip(str(name), 40)}" + (f" · {why}" if why else ""))
    more = f"\n…他 {n - 8} 件" if n > 8 else ""
    return (
        f"# 周辺 · hold ({n}件)\n"
        "split read などで判定が割れたチャンネル。reject ではなく次の audition で拾う。"
        "本線の概念蓄積や follow-loop とは別枠。\n"
        + "\n".join(sample)
        + more
    )


def build_report(conn=None, max_concepts: int | None = None) -> dict:
    concept_cap = max_concepts if max_concepts and max_concepts > 0 else MAX_CONCEPT_TOPICS
    own = conn is None
    if own:
        conn = db.connect()
        db.init_db(conn)
    try:
        counts = db.status_counts(conn)
        follow_rows = db.roster_uningested_latest(conn)
        hold = db.channels_with_status(conn, "hold")
        concepts = thickened_topics(concept_cap)
        ingests = ingest_topics(conn, MAX_INGEST_TOPICS)
        follow = follow_topic(conn, follow_rows)
    finally:
        if own:
            conn.close()

    # Main line = concepts + follow + recent ingests (x-pulse: main themes)
    main: list[dict] = list(concepts)
    if follow:
        main.append(follow)
    main.extend(ingests)

    noise_block = hold_noise(hold)
    today = date.today().isoformat()
    digest_path = LIB / "latest-digest.md"

    header = (
        f"veins {today}\n"
        f"roster {counts.get('roster', 0)} · candidate {counts.get('candidate', 0)} · "
        f"hold {counts.get('hold', 0)} · rejected {counts.get('rejected', 0)} · "
        f"parked {counts.get('parked', 0)} · screened-out {counts.get('screened-out', 0)}\n"
        f"厚概念 {len(concepts)} · follow-loop {len(follow_rows)} · "
        f"直近ingest {len(ingests)} · トピック {len(main)}"
        f"（本線 {len(main)} / hold周辺 {1 if noise_block else 0}）\n"
        "概念・ingest ベースの日本語本文 · チャンネルは引用のみ · URLなし"
    )

    map_lines = ["今日のトピック"]
    for i, c in enumerate(main, 1):
        why = clip(c.get("why_now") or "", WHY_MAP_LIMIT)
        if why:
            map_lines.append(f"{i}. {c['theme']} ({c['count']}) - {why}")
        else:
            map_lines.append(f"{i}. {c['theme']} ({c['count']})")
    topic_map = "\n".join(map_lines)

    detail_blocks = [
        theme_block(
            c["theme"],
            c.get("why_now") or "",
            c.get("prose") or "",
            c.get("citations") or [],
            int(c.get("count") or 0),
        )
        for c in main
    ]

    foot = (
        f"全文: {digest_path}\n"
        "運用: veins-cron 日次 7:15 · LLM-zero 心拍 · 判定/deep は対話 /veins · 話題本文＋引用"
    )

    parts: list[str] = [header, topic_map]
    parts.extend(detail_blocks)
    if noise_block:
        parts.append(noise_block)
    parts.append(foot)

    messages = chunk_messages(parts, MAX_CHUNK)
    if len(messages) > 1:
        total = len(messages)
        messages = [f"({i}/{total})\n{m}" for i, m in enumerate(messages, 1)]

    full_text = "\n\n---MSG---\n\n".join(messages)
    return {
        "date": today,
        "counts": counts,
        "follow_n": len(follow_rows),
        "hold_n": len(hold),
        "concept_n": len(concepts),
        "ingest_n": len(ingests),
        "theme_n": len(main),
        "message_chunks": len(messages),
        "messages": messages,
        "full_text": full_text,
        "stats": {
            "themes": len(main),
            "concepts": len(concepts),
            "ingests": len(ingests),
            "follow": len(follow_rows),
            "hold": len(hold),
            "message_chunks": len(messages),
            "no_urls": True,
            "topic_prose": True,
            "llm_zero": True,
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="veins Discord report (x-pulse-shaped)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--send", action="store_true", help="POST chunks to Discord webhook")
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="with --send, build only (no network)",
    )
    ap.add_argument("--write", type=Path, default=None, help="also write full text to path")
    ap.add_argument(
        "--max-concepts",
        type=int,
        default=None,
        help=f"cap concept topics (default {MAX_CONCEPT_TOPICS})",
    )
    args = ap.parse_args(argv)

    report = build_report(max_concepts=args.max_concepts)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print("\n\n---MSG---\n\n".join(report["messages"]))

    if args.write:
        args.write.write_text(report["full_text"] + "\n", encoding="utf-8")

    if not args.send:
        return 0

    if args.dry_run:
        print(
            f"DRY-RUN send would post {len(report['messages'])} chunk(s) via {TARGET_ENV}"
        )
        return 0

    env = load_env(TARGET_ENV)
    url = env.get("DISCORD_WEBHOOK_URL") or ""
    if not url.startswith("https://"):
        print(
            f"SKIP: DISCORD_WEBHOOK_URL not set in {TARGET_ENV} "
            f"(copy discord-target.env.example)",
            file=sys.stderr,
        )
        return 0

    n = len(report["messages"])
    for i, msg in enumerate(report["messages"], 1):
        status = post_webhook(url, msg)
        print(f"sent chunk {i}/{n} status={status}")
        if i < n:
            time.sleep(WEBHOOK_GAP_SEC)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
