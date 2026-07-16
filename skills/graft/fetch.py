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
import time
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


ARXIV_PER_CAT = 20
ARXIV_SPACING = 5.0  # arxiv の作法は 3s 以上。連打すると 429 が居座る。


class ArxivPartial(Exception):
    """一部カテゴリだけ取れた ── 取れた分は使い、穴は源別 status に出す。"""

    def __init__(self, items, holes):
        super().__init__(f"holes={holes}")
        self.items = items
        self.holes = holes


def fetch_arxiv_cat(cat):
    raw = get(
        f"https://export.arxiv.org/api/query?search_query=cat:{cat}"
        f"&sortBy=submittedDate&sortOrder=descending&max_results={ARXIV_PER_CAT}"
    )
    out = []
    for e in ET.fromstring(raw).findall("a:entry", ARXIV_NS):
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", ARXIV_NS)).strip()
        link = e.findtext("a:id", "", ARXIV_NS)
        summary = re.sub(r"\s+", " ", e.findtext("a:summary", "", ARXIV_NS)).strip()
        cat_el = e.find("{http://arxiv.org/schemas/atom}primary_category")
        src = f"arxiv:{cat_el.get('term')}" if cat_el is not None else "arxiv"
        # abstract は切り詰めない。切ると段2a の領域判定の材料が落ちる ── 実測
        # 2026-07-16: 400字上限は 78/78 件で発火し、全件が "In this paper, we…"
        # の手前で切れていた(何の論文かが読めないまま漏斗を通っていた)。
        out.append(item(title, link, src, parse_dt(e.findtext("a:published", "", ARXIV_NS)),
                        {"abstract": summary}))
    return out


def fetch_arxiv():
    # カテゴリ単位で順に引く。5カテゴリを OR で束ねた単発クエリは arxiv 側が絞り、
    # 実測 2026-07-16 では 46秒後に 429 ── TIMEOUT(20s)を超えるので、成功しても
    # 間に合わず源が丸ごと落ちていた。カテゴリ別なら実測 0.07s で返る。
    out, seen, holes, last = [], set(), [], None
    for i, cat in enumerate(ARXIV_CATS):
        if i:
            time.sleep(ARXIV_SPACING)
        for wait in (0, 10, 30):
            if wait:
                time.sleep(wait)
            try:
                for it in fetch_arxiv_cat(cat):
                    if it["url"] not in seen:  # cross-list の重複を落とす
                        seen.add(it["url"])
                        out.append(it)
                break
            except Exception as e:
                last = e
        else:
            holes.append(cat)  # 取れなかった源は黙って欠かさず、穴として上へ返す
    if holes:
        if not out:
            raise RuntimeError(f"arxiv 全滅 {holes}: {last}")
        raise ArxivPartial(out, holes)
    return out


# ── 人軸(主) ── 信頼する人/組織を低遅延で追う。出典の評判で人気になる前に気づく。

def load_watch():
    return json.load(open(WATCH)) if os.path.exists(WATCH) else {}


def _rss_dt(node):
    # RSS(pubDate・RFC822 or ISO)/ Atom(published/updated・ISO)両対応
    for tag in ("pubDate", "{http://www.w3.org/2005/Atom}published",
                "{http://www.w3.org/2005/Atom}updated",
                "{http://purl.org/dc/elements/1.1/}date"):
        t = node.find(tag)
        if t is not None and t.text:
            dt = parse_dt(t.text)
            if dt:
                return dt
            # RFC822(Wed, 02 Oct 2002 …)を試す
            try:
                from email.utils import parsedate_to_datetime
                d = parsedate_to_datetime(t.text)
                return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def fetch_blogs():
    """信頼する人のブログ RSS/Atom を新着で引く(人気でなく出典で早い)。"""
    people = load_watch().get("people_rss", [])
    out = []

    def one(p):
        got = []
        try:
            raw = get(p["url"])
            root = ET.fromstring(raw)
        except Exception:
            return got
        atom = "{http://www.w3.org/2005/Atom}"
        # RSS: channel/item / Atom: feed/entry
        entries = root.findall(".//item") or root.findall(f".//{atom}entry")
        for e in entries[:8]:
            title = (e.findtext("title") or e.findtext(f"{atom}title") or "").strip()
            link = e.findtext("link") or ""
            if not link:  # Atom は <link href=…>
                lk = e.find(f"{atom}link")
                link = lk.get("href") if lk is not None else ""
            summ = (e.findtext("description") or e.findtext(f"{atom}summary") or "").strip()
            summ = re.sub(r"<[^>]+>", "", summ)
            got.append(item(f"{p['name']}: {title}", link, "blog",
                            _rss_dt(e), {"who": p["name"], "excerpt": summ[:300]}))
        return got

    with ThreadPoolExecutor(max_workers=8) as ex:
        for got in ex.map(one, people):
            out.extend(got)
    return out


def fetch_github_users():
    """信頼する人の GitHub 活動(新 repo・release・公開)を新着で引く。"""
    users = load_watch().get("people_github", [])
    out = []

    def one(login):
        got = []
        try:
            events = get_json(f"https://api.github.com/users/{login}/events/public?per_page=30",
                              headers={"Accept": "application/vnd.github+json"})
        except Exception:
            return got
        for ev in events if isinstance(events, list) else []:
            et = ev.get("type")
            repo = ev.get("repo", {}).get("name", "")
            when = parse_dt(ev.get("created_at"))
            if et == "CreateEvent" and ev.get("payload", {}).get("ref_type") == "repository":
                got.append(item(f"{login} 新 repo: {repo}", f"https://github.com/{repo}",
                                "GH-user", when, {"who": login, "kind": "new-repo"}))
            elif et == "ReleaseEvent":
                rel = ev.get("payload", {}).get("release", {})
                got.append(item(f"{login} release: {repo} {rel.get('tag_name','')}",
                                rel.get("html_url") or f"https://github.com/{repo}",
                                "GH-user", when, {"who": login, "kind": "release"}))
            elif et == "PublicEvent":
                got.append(item(f"{login} 公開: {repo}", f"https://github.com/{repo}",
                                "GH-user", when, {"who": login, "kind": "made-public"}))
        return got

    with ThreadPoolExecutor(max_workers=8) as ex:
        for got in ex.map(one, users):
            out.extend(got)
    # url で dedup
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq


# 網羅の補助(脇) ── watchlist 外の新 repo も取りこぼさないための keyword 探索。
# agent 系 + design(生成 UI・デザインエージェント)系の両輪。
GH_QUERIES = ["claude code skill", "agent harness", "coding agent",
              "generative ui", "ai design agent", "figma mcp"]


README_CAP = 12000
README_NAMES = ("README.md", "README.rst", "README.txt", "readme.md", "README")


def fetch_readme(full_name):
    # raw の CDN から引く。API(未認証 60回/時)では 80件規模で即枯れるが、CDN は
    # API 枠を消費しない(実測 2026-07-16: 3件取得しても core remaining 41 のまま)。
    for name in README_NAMES:
        try:
            return get(f"https://raw.githubusercontent.com/{full_name}/HEAD/{name}")
        except Exception:
            continue
    return ""


def fetch_github_new():
    since = (now() - timedelta(days=GH_WINDOW_DAYS)).strftime("%Y-%m-%d")
    out = []
    for kw in GH_QUERIES:
        q = urllib.parse.quote(f'{kw} created:>{since}')
        try:
            data = get_json(
                "https://api.github.com/search/repositories"
                f"?q={q}&sort=updated&order=desc&per_page=15",
                headers={"Accept": "application/vnd.github+json"},
            )
        except Exception:
            continue
        for r in data.get("items", []):
            full = r.get("full_name", "")
            title = full
            if r.get("description"):
                title += f" ── {r['description'][:100]}"
            # description は切らずに extra へ持つ(title の 100字は digest の見出し用)。
            # stars は載せない ── 人気は graft の判定材料に入れない芯。並べ替えに
            # 使わないだけでは足りず、judge の目の前に数字を置けば引きずられる。
            out.append(item(title, r.get("html_url"), "GH-new",
                            parse_dt(r.get("created_at")),
                            {"kw": kw, "full_name": full,
                             "description": r.get("description") or ""}))
    seen, uniq = set(), []
    for it in out:
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)

    # README を候補に載せる。これが無いと段2a は description の 100字だけで
    # 領域を判定することになる(実測 2026-07-16: extra は stars と kw だけだった)。
    # 段2a の routing 用の材料であって merit 用ではない ── merit は段2b が clone して
    # 実コードで下す(README は著者の自己申告で、実測 6/6 で実物と食い違った)。
    def attach(it):
        it["extra"]["readme"] = fetch_readme(it["extra"]["full_name"])[:README_CAP]
        return it

    with ThreadPoolExecutor(max_workers=8) as ex:
        uniq = list(ex.map(attach, uniq))
    return uniq


def fetch_github_releases():
    """watchlist.json の repo の最新リリース(changelog)を引く。低遅延・設計向き。"""
    repos = load_watch().get("repos", [])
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
    # 人軸(主) ── 信頼する人/組織を低遅延で。出典の評判で人気になる前に気づく。
    "blog": fetch_blogs,
    "GH-user": fetch_github_users,
    "GH-release": fetch_github_releases,
    # 網羅の補助 ── watchlist 外の取りこぼし防止。
    "GH-new": fetch_github_new,
    # 研究レーン(脇) ── 論文発の設計思想。
    "arxiv": fetch_arxiv,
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
            except ArxivPartial as p:
                # 一部の穴で源を全損させない。取れた分は使い、穴は status に残す。
                raw.extend(p.items)
                errors[name] = f"{len(p.items)} 件 (穴: {', '.join(p.holes)})"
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
