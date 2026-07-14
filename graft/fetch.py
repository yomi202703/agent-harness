#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""graft 網羅 fetcher ── 低遅延・新着軸・stateless・stdlib only.

芯: 人気順(score/velocity)を使わない。人気順は構造的に遅い(人気になった頃に
出る = 薦められる頃に出る)。graft は recency(提出/作成/更新の新しさ)だけで
引き、良さ(設計的重要性)の判定は後段の LLM がやる。だから score での並べ替えは
一切しない ── 各源から新着順にそのまま出す。

役割分担:
  - ここは「新着バックボーン」。全 API を並列で叩き、per-item timestamp で
    新着順に並べて candidates.json に書く。LLM を通らないので取りこぼしゼロ。
  - LLM の仕事は fetch でなく merit 判定(Phase 2)と radar ログ化。候補を読んで
    「設計として重要か」を人気でなく中身で判定し、notes.json を log.py で合流。

使い方:
  python3 fetch.py                 # 全源 fetch → candidates.json 上書き + stdout digest
  python3 fetch.py --days 14       # 新規 repo/リリースの遡及窓(既定 14日)
  python3 fetch.py --limit 250     # raw 件数上限(既定 250)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CAND = os.path.join(HERE, "candidates.json")
WATCH = os.path.join(HERE, "watchlist.json")  # GitHub releases を追う repo 台帳
TIMEOUT = 20
UA = {"User-Agent": "graft-radar/1.0 (personal early-warning tool)"}
GH_WINDOW_DAYS = 14


def now():
    return datetime.now(timezone.utc)


def get(url, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8", "replace")


def get_json(url, headers=None):
    return json.loads(get(url, headers))


def parse_dt(s):
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def item(title, url, source, published, extra=None):
    return {
        "title": (title or "").strip(),
        "url": url,
        "source": source,
        "published": published.isoformat() if published else None,
        "extra": extra or {},
    }


# ── 源 ── いずれも per-item timestamp を持ち、新着順で取れる無認証の公開口。
# score(人気)は取っても並べ替えに使わない ── graft の芯。

ARXIV_NS = {"a": "http://www.w3.org/2005/Atom"}
# AI 開発ツール/agent 設計に効く領域に絞る(範囲決定 2026-07-14)。
ARXIV_CATS = ["cs.AI", "cs.SE", "cs.CL", "cs.MA", "cs.HC"]


def fetch_arxiv():
    query = "+OR+".join(f"cat:{c}" for c in ARXIV_CATS)
    raw = get(
        f"http://export.arxiv.org/api/query?search_query={query}"
        "&sortBy=submittedDate&sortOrder=descending&max_results=120"
    )
    out = []
    for e in ET.fromstring(raw).findall("a:entry", ARXIV_NS):
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", ARXIV_NS)).strip()
        link = e.findtext("a:id", "", ARXIV_NS)
        summary = re.sub(r"\s+", " ", e.findtext("a:summary", "", ARXIV_NS)).strip()
        cat = e.find("{http://arxiv.org/schemas/atom}primary_category")
        src = f"arxiv:{cat.get('term')}" if cat is not None else "arxiv"
        out.append(item(title, link, src, parse_dt(e.findtext("a:published", "", ARXIV_NS)),
                        {"abstract": summary[:400]}))
    return out


# 新規 repo は「作成が新しい」順で引く(star 順=人気軸は使わない)。
# keyword で AI 開発ツール/agent 設計に寄せ、client 側で created_at 降順に並べる。
GH_QUERIES = [
    "claude code skill", "agent harness", "llm agent framework",
    "mcp server", "ai agent orchestration", "coding agent",
]


def fetch_github_new():
    since = (now() - timedelta(days=GH_WINDOW_DAYS)).strftime("%Y-%m-%d")
    out = []
    for kw in GH_QUERIES:
        q = urllib.parse.quote(f'{kw} created:>{since}')
        try:
            data = get_json(
                "https://api.github.com/search/repositories"
                f"?q={q}&sort=updated&order=desc&per_page=20",
                headers={"Accept": "application/vnd.github+json"},
            )
        except Exception:
            continue
        for r in data.get("items", []):
            title = r.get("full_name", "")
            if r.get("description"):
                title += f" ── {r['description'][:100]}"
            out.append(item(title, r.get("html_url"), "GH-new",
                            parse_dt(r.get("created_at")),
                            {"stars": r.get("stargazers_count"), "kw": kw}))
    # url で dedup(複数 keyword に跨る repo)
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


def fetch_github_releases():
    """watchlist.json の repo の最新リリース(changelog)を引く。低遅延・設計向き。"""
    if not os.path.exists(WATCH):
        return []
    repos = json.load(open(WATCH)).get("repos", [])
    out = []
    for full in repos:
        try:
            rel = get_json(f"https://api.github.com/repos/{full}/releases?per_page=3",
                           headers={"Accept": "application/vnd.github+json"})
        except Exception:
            continue
        for r in rel if isinstance(rel, list) else []:
            body = (r.get("body") or "").strip()
            out.append(item(f"{full} {r.get('tag_name', '')} ── {r.get('name', '')}",
                            r.get("html_url"), "GH-release",
                            parse_dt(r.get("published_at")),
                            {"changelog": body[:400]}))
    return out


SOURCES = {
    "arxiv": fetch_arxiv,
    "GH-new": fetch_github_new,
    "GH-release": fetch_github_releases,
}


def main():
    global GH_WINDOW_DAYS
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=GH_WINDOW_DAYS)
    ap.add_argument("--limit", type=int, default=250)
    args = ap.parse_args()
    GH_WINDOW_DAYS = args.days

    raw, errors = [], {}
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as ex:
        futs = {name: ex.submit(fn) for name, fn in SOURCES.items()}
        for name, fut in futs.items():
            try:
                got = fut.result()
                raw.extend(got)
                errors[name] = f"{len(got)} 件"
            except Exception as e:
                errors[name] = f"FAIL: {e}"

    # 新着順(published 降順)。timestamp 無しは末尾。score では並べない。
    raw.sort(key=lambda it: it["published"] or "", reverse=True)
    raw = raw[: args.limit]

    payload = {
        "generated_at": now().isoformat(),
        "count": len(raw),
        "sources": errors,
        "candidates": raw,
    }
    json.dump(payload, open(CAND, "w"), ensure_ascii=False, indent=1)

    # stdout digest ── 源別件数 + 新着 top 30(LLM が merit 判定へ渡す入口)
    print(f"graft fetch: {len(raw)} 候補 / {now().strftime('%Y-%m-%d %H:%M')}Z")
    for name, stat in errors.items():
        print(f"  {name}: {stat}")
    print("── 新着 top 30 ──")
    for i, it in enumerate(raw[:30], 1):
        d = (it["published"] or "")[:10]
        print(f"{i:2}. [{it['source']}] {d}  {it['title'][:90]}")
    print(f"\ncandidates.json 更新。merit 判定は SKILL.md「Phase 2」。")


if __name__ == "__main__":
    main()
