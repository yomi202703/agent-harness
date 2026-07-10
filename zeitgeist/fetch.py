#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zeitgeist 網羅 fetcher — dumb・stateless・stdlib only.

役割分担（render.py と対）:
  - ここが「鮮度バックボーン」の実体。全 API を並列で叩き、velocity を
    決定論的に計算し、feed.json に数百件そのまま書く。LLM を通らないので
    量がタダ・取りこぼしゼロ。書いたら render.py で feed.html（静的）を
    焼き直す。server は立てない（2026-07-05 廃止）。
  - LLM の仕事は fetch ではない: 上位スライスへの whats_new 注釈と
    レンズ読み・WebSearch 広さだけ。注釈は `fetch.py merge notes.json` で
    feed.json に合流させる（300件を LLM が書き直さない）。
  - 反 SNS 線は fetch 側も同じ: クリック・既読・嗜好を一切記録しない。
    量を増やすのは firehose 化であって personalization ではない。

velocity:
  - velocity = score / 経過h。源ごとの単位差（pt/★/users）は源内中央値で
    正規化した vnorm で吸収し、raw リストは vnorm 降順（源間の混流順序）。
  - age < 1.5h または score 無し（arxiv 等）は順位付けせず fresh（✨）へ。

使い方:
  python3 fetch.py                  # 全源 fetch → feed.json 上書き + stdout digest
  python3 fetch.py --limit 300      # raw 件数上限（既定 300）
  python3 fetch.py --no-translate    # 非日本語題名の日本語グロスを打たない
  python3 fetch.py merge notes.json # LLM 注釈/レンズを feed.json へ合流
    notes.json: {"annotations":[{"url":..., "whats_new":..., "title_ja":...}],
                 "lenses":[{"name":..., "items":[...]}], "lenses_applied":[...]}
  python3 fetch.py repos [list]                 # consult 対象 repo の台帳を表示
  python3 fetch.py repos add <name> <path> [note...]  # 登録/上書き
  python3 fetch.py repos rm <name>              # 削除
  python3 fetch.py item <番号 or url/題名>       # consult 対象 hit を feed.json から解決

非日本語題名は build 中に gtx で日本語グロス(title_ja)を打つ(網羅=script)。
LLM は title_ja を merge で上書きして誤訳補正できる(判断=LLM)。

repos/item は consult(適用相談)の下ごしらえだけ — feed/velocity には一切
影響しない(feed は純 velocity のまま=反SNS線)。consult の判断そのものは LLM の
仕事で SKILL.md「consult」節が持つ。この script は宛先台帳と hit 解決だけ。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import render

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.path.join(HERE, "feed.json")
REPOS = os.path.join(HERE, "repos.json")  # consult 対象の宛先台帳(gitignore・個人パス)
TIMEOUT = 20
UA = {"User-Agent": "zeitgeist-fetch/1.0 (personal snapshot tool)"}

FRESH_AGE_H = 1.5   # これ未満は velocity 発散するので順位付けしない
GH_WINDOW_DAYS = 7
FRESH_CAP = 100


def now() -> datetime:
    return datetime.now(timezone.utc)


def parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def get_json(url: str):
    return json.loads(get(url).decode("utf-8"))


def item(title, url, source, score, created, comments=None, unit="pt"):
    return {
        "title": (title or "").strip(),
        "url": url or "",
        "source": source,
        "score": score,
        "comments": comments,
        "created_at": created.isoformat() if created else None,
        "unit": unit,
    }


# ---------------- 源ごとの fetcher（追加はここに1関数） ----------------

def fetch_hn():
    out = []
    for page in (0, 1):
        data = get_json(
            "http://hn.algolia.com/api/v1/search_by_date"
            f"?tags=story&numericFilters=points%3E10&hitsPerPage=100&page={page}"
        )
        for h in data.get("hits", []):
            url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
            out.append(item(h.get("title"), url, "HN", h.get("points"),
                            parse_dt(h.get("created_at")), h.get("num_comments")))
    return out


def fetch_lobsters():
    out = []
    for path in ("hottest", "newest"):
        for s in get_json(f"https://lobste.rs/{path}.json"):
            out.append(item(s.get("title"), s.get("url") or s.get("comments_url"),
                            "lobsters", s.get("score"),
                            parse_dt(s.get("created_at")), s.get("comment_count")))
    return out


def fetch_github():
    since = (now() - timedelta(days=GH_WINDOW_DAYS)).strftime("%Y-%m-%d")
    data = get_json(
        "https://api.github.com/search/repositories"
        f"?q=created:%3E{since}&sort=stars&order=desc&per_page=100"
    )
    out = []
    for r in data.get("items", []):
        title = r.get("full_name", "")
        if r.get("description"):
            title += f" — {r['description'][:80]}"
        out.append(item(title, r.get("html_url"), "GH", r.get("stargazers_count"),
                        parse_dt(r.get("created_at")), None, unit="★"))
    return out


ARXIV_NS = {"a": "http://www.w3.org/2005/Atom"}


ARXIV_CATS = ["cs.AI", "cs.LG", "cs.CL", "cs.CR", "cs.SE", "cs.HC",
              "q-bio.NC", "econ.GN", "stat.ME", "physics.soc-ph"]


def fetch_arxiv():
    query = "+OR+".join(f"cat:{c}" for c in ARXIV_CATS)
    raw = get(
        f"http://export.arxiv.org/api/query?search_query={query}"
        "&sortBy=submittedDate&sortOrder=descending&max_results=200"
    )
    out = []
    for e in ET.fromstring(raw).findall("a:entry", ARXIV_NS):
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", ARXIV_NS)).strip()
        link = e.findtext("a:id", "", ARXIV_NS)
        cat = e.find("{http://arxiv.org/schemas/atom}primary_category")
        src = f"arxiv:{cat.get('term')}" if cat is not None else "arxiv"
        out.append(item(title, link, src, None, parse_dt(e.findtext("a:published", "", ARXIV_NS))))
    return out


HATENA_CATS = ["", "it", "knowledge", "economics", "fun"]  # "" = 総合
RDF_NS = {
    "rss": "http://purl.org/rss/1.0/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "hb": "http://www.hatena.ne.jp/info/xmlns#",
}


def fetch_hatena():
    out = []
    for cat in HATENA_CATS:
        path = f"hotentry/{cat}.rss" if cat else "hotentry.rss"
        raw = get(f"https://b.hatena.ne.jp/{path}")
        for it in ET.fromstring(raw).findall("rss:item", RDF_NS):
            cnt = it.findtext("hb:bookmarkcount", None, RDF_NS)
            out.append(item(it.findtext("rss:title", "", RDF_NS),
                            it.findtext("rss:link", "", RDF_NS), "はてな",
                            int(cnt) if cnt else None,
                            parse_dt(it.findtext("dc:date", "", RDF_NS)), unit="users"))
    return out


def fetch_v2ex():
    out = []
    for t in get_json("https://www.v2ex.com/api/topics/hot.json"):
        created = datetime.fromtimestamp(t.get("created", 0), tz=timezone.utc)
        out.append(item(t.get("title"), t.get("url"), "V2EX", t.get("replies"),
                        created, unit="replies"))
    return out


def fetch_zenn():
    out = []
    for page in (1, 2):
        data = get_json(f"https://zenn.dev/api/articles?order=latest&count=96&page={page}")
        for a in data.get("articles", []):
            out.append(item(a.get("title"), "https://zenn.dev" + a.get("path", ""),
                            "Zenn", a.get("liked_count"),
                            parse_dt(a.get("published_at")), a.get("comments_count"),
                            unit="likes"))
    return out


def fetch_qiita():
    out = []
    for q in get_json("https://qiita.com/api/v2/items?per_page=100"):
        out.append(item(q.get("title"), q.get("url"), "Qiita", q.get("likes_count"),
                        parse_dt(q.get("created_at")), q.get("comments_count"),
                        unit="likes"))
    return out


LEMMY_INSTANCES = [
    # lemmy.world（汎用・US 寄り最大手）は 2026-07-06 撤去 — ミーム/画像が多く
    # ノイズ過多とのオーナー判断。地域3口は score+timestamp が揃い地域網羅の
    # 実体なので残す。
    ("feddit.uk", "Lemmy(UK)"),      # イギリス
    ("feddit.org", "Lemmy(DE)"),     # ドイツ語圏
    ("jlai.lu", "Lemmy(FR)"),        # フランス語圏
]


def fetch_lemmy():
    out = []
    for host, label in LEMMY_INSTANCES:
        for p in get_json(f"https://{host}/api/v3/post/list?sort=Hot&limit=50").get("posts", []):
            post, counts = p.get("post", {}), p.get("counts", {})
            url = post.get("url") or f"https://{host}/post/{post.get('id')}"
            out.append(item(post.get("name"), url, label, counts.get("score"),
                            parse_dt(post.get("published")), counts.get("comments")))
    return out


def fetch_devto():
    # dev.to = US/グローバル圏の Zenn/Qiita 相当。top=1（直近24hの上位）で
    # score(reactions)+published が取れる。
    out = []
    for a in get_json("https://dev.to/api/articles?top=1&per_page=100"):
        out.append(item(a.get("title"), a.get("url"), "dev.to",
                        a.get("positive_reactions_count"),
                        parse_dt(a.get("published_at")), a.get("comments_count"),
                        unit="reactions"))
    return out


def fetch_ynet():
    # イスラエル圏。score 付き公開口が見つからず（Geektime/Calcalist/ToI は
    # Cloudflare で遮断）、Ynet デジタル面 RSS のみ到達可＝score 無し fresh 軸。
    out = []
    for it in ET.fromstring(get("https://www.ynet.co.il/Integration/StoryRss544.xml")).iter("item"):
        from email.utils import parsedate_to_datetime
        try:
            created = parsedate_to_datetime(it.findtext("pubDate", ""))
        except (TypeError, ValueError):
            created = None
        out.append(item(it.findtext("title", ""), it.findtext("link", ""),
                        "Ynet(IL)", None, created))
    return out


def fetch_latentspace():
    # AI エンジニアリング系ニュースレター（swyx）。Substack RSS。score 付き公開口が
    # 無いため score 無し fresh 軸の例外（オーナー指名 2026-07-06）。単一ブログだが
    # 一次情報の質が高くノイズ源ではないので firehose 化の懸念は薄い。
    from email.utils import parsedate_to_datetime
    out = []
    for it in ET.fromstring(get("https://www.latent.space/feed")).iter("item"):
        try:
            created = parsedate_to_datetime(it.findtext("pubDate", ""))
        except (TypeError, ValueError):
            created = None
        out.append(item(it.findtext("title", ""), it.findtext("link", ""),
                        "Latent.Space", None, created))
    return out


def fetch_huggingface():
    out = []
    for m in get_json("https://huggingface.co/api/models?sort=trendingScore&limit=50"):
        out.append(item(m.get("id"), f"https://huggingface.co/{m.get('id')}",
                        "HF", m.get("likes"), parse_dt(m.get("createdAt")),
                        unit="likes"))
    return out


SOURCES = {
    "HN": fetch_hn,
    "lobsters": fetch_lobsters,
    "GH": fetch_github,
    "arxiv": fetch_arxiv,
    "はてな": fetch_hatena,
    "V2EX": fetch_v2ex,
    "Zenn": fetch_zenn,
    "Qiita": fetch_qiita,
    "Lemmy": fetch_lemmy,
    "HF": fetch_huggingface,
    "dev.to": fetch_devto,
    "Ynet": fetch_ynet,
    "Latent.Space": fetch_latentspace,
}

# ---------------- velocity・正規化・組み立て ----------------


def norm_url(u: str) -> str:
    return re.sub(r"[/#?]+$", "", (u or "").strip().lower())


IMG_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".avif")


def is_image_url(url: str) -> bool:
    # 画像直リンの投稿を落とす。Lemmy(pictrs 画像ホスト)や画像拡張子で終わる URL は
    # 一次情報を持たないミーム/写真＝発見リストの1行として読めない。オーナー判断
    # 「画像完全撤去」（2026-07-06）。link 先が記事の項目は素通り。
    u = (url or "").split("?")[0].split("#")[0].lower()
    return "/pictrs/image/" in u or u.endswith(IMG_EXT)


def has_kana(s: str) -> bool:
    # ひらがな(U+3040-309F)＋カタカナ(U+30A0-30FF)を含めば日本語題名とみなす。
    # 中国語(V2EX)は漢字だけで kana を持たない＝日本人読者には読めないので
    # 「翻訳対象(非日本語)」側に落ちる。source ラベルに依らない unicode 判定。
    return any("぀" <= c <= "ヿ" for c in (s or ""))


def translate_ja(text: str) -> str | None:
    # 非日本語題名 → 日本語グロス。網羅(非日本語の全項目)は script の仕事＝
    # ここで決定論的に翻訳し、LLM の whats_new は上位への判断注釈に温存する
    # (SKILL の「網羅=スクリプト、判断=LLM」線)。無認証の公開 gtx 口。失敗は
    # None を返し、render 側が元題名にフォールバックする(翻訳落ち≠行の欠落)。
    q = urllib.parse.quote((text or "")[:500])
    try:
        data = get_json(
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=auto&tl=ja&dt=t&q={q}"
        )
        segs = data[0] or []
        ja = "".join(s[0] for s in segs if s and s[0]).strip()
        return ja or None
    except Exception:
        return None


def translate_items(items: list) -> int:
    # kana を含む＝日本語なので触らない。含まない(英/中/ヘブライ等)だけ翻訳。
    # dedup と選抜を通った後の raw+fresh にだけ掛けるので件数は有界(~数百)。
    # 1件ずつ gtx を叩くのを thread pool で並列化。失敗項目は title_ja 無しで
    # 素通り(元題名表示)。
    targets = [it for it in items if not has_kana(it.get("title", ""))]
    hit = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        pairs = [(it, ex.submit(translate_ja, it.get("title", ""))) for it in targets]
        for it, fut in pairs:
            try:
                ja = fut.result()
            except Exception:
                ja = None
            if ja and ja != it.get("title"):
                it["title_ja"] = ja
                hit += 1
    return hit


def build(limit: int, translate: bool = True):
    items, failures = [], []
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as ex:
        futs = {name: ex.submit(fn) for name, fn in SOURCES.items()}
        for name, fut in futs.items():
            try:
                items.extend(fut.result())
            except Exception as e:
                failures.append(f"{name}: {type(e).__name__} {e}")

    before_img = len(items)
    items = [it for it in items if not is_image_url(it["url"])]
    img_dropped = before_img - len(items)

    # URL dedup（源をまたいだ重複は源ラベルを連結し velocity 大を採る）
    seen: dict[str, dict] = {}
    for it in items:
        k = norm_url(it["url"]) or it["title"]
        if k in seen:
            prev = seen[k]
            if it["source"].split(":")[0] not in prev["source"]:
                prev["source"] += f"/{it['source']}"
            if (it["score"] or 0) > (prev["score"] or 0):
                prev.update({f: it[f] for f in ("score", "created_at", "comments", "unit")})
        else:
            seen[k] = it
    items = list(seen.values())

    t = now()
    ranked, fresh = [], []
    for it in items:
        created = parse_dt(it["created_at"] or "")
        age_h = (t - created).total_seconds() / 3600 if created else None
        it["age_h"] = round(age_h, 2) if age_h is not None else None
        if it["score"] is None or age_h is None or age_h < FRESH_AGE_H:
            fresh.append(it)
        else:
            it["velocity"] = it["score"] / age_h
            ranked.append(it)

    # 源内中央値で正規化（pt/★/users の単位差を吸収して混流）。
    # 中央値は正の velocity のみで取る — latest 系（Zenn/Qiita）は score 0 が
    # 大半で、0 を含めると中央値 0 → vnorm 発散する。
    med: dict[str, float] = {}
    for src in {i["source"] for i in ranked}:
        vs = [i["velocity"] for i in ranked if i["source"] == src and i["velocity"] > 0]
        med[src] = statistics.median(vs) if vs else 1.0
    for it in ranked:
        m = med.get(it["source"]) or 1e-9
        # score/(score+10): 極小 score（2likes 等）の velocity はノイズなので
        # 減衰させる。score が二桁後半以上ならほぼ 1 で効かない。
        damp = it["score"] / (it["score"] + 10)
        it["vnorm"] = round(it["velocity"] / max(m, 1e-9) * damp, 2)
        it["why_now"] = (f"{it['source']} {it['score']}{it['unit']}/{it['age_h']:.1f}h "
                         f"≈{it['velocity']:.1f}/h（源内中央値の{it['vnorm']:.1f}倍・低score減衰後）")
        it["velocity"] = round(it["velocity"], 2)
        it["whats_new"] = ""

    ranked.sort(key=lambda i: i["vnorm"], reverse=True)
    ranked = ranked[:limit]

    # fresh は源ごとにインターリーブして cap を公平配分する。created 降順の
    # 一本ソートだと量の多い latest 系（Zenn/Qiita）が枠を食い潰し、
    # arxiv 等の score 無し軸が feed から消える。バケツは source 全文
    # （arxiv はカテゴリ別）— arxiv に cap 内の枠を厚めに与える意図込み。
    by_src: dict[str, list] = {}
    for it in sorted(fresh, key=lambda i: i["created_at"] or "", reverse=True):
        by_src.setdefault(it["source"], []).append(it)
    fresh = []
    while len(fresh) < FRESH_CAP and any(by_src.values()):
        for q in by_src.values():
            if q and len(fresh) < FRESH_CAP:
                fresh.append(q.pop(0))
    for it in fresh:
        age = f"{it['age_h']:.1f}h前" if it["age_h"] is not None else "時刻不明"
        score = f"・{it['score']}{it['unit']}" if it["score"] is not None else "・score無し"
        it["reason"] = f"{age}{score}（勢い未確定）"

    # 非日本語題名を日本語グロス化(title_ja)。日本人読者の「日本語題名しか
    # 見ない」癖で非日本語の高 velocity 項目が読み飛ばされるのを、面の一等地を
    # 日本語にして殴る。網羅なので script 側(決定論)が持つ。
    translated = translate_items(ranked + fresh) if translate else 0

    return {
        "generated_at": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lenses_applied": [],
        "raw": ranked,
        "fresh": fresh,
        "lenses": [],
        "failures": failures,
        "img_dropped": img_dropped,
        "translated": translated,
    }, len(items)


def digest(feed: dict, total: int):
    by_src: dict[str, int] = {}
    for it in feed["raw"] + feed["fresh"]:
        s = it["source"].split("/")[0].split(":")[0]
        by_src[s] = by_src.get(s, 0) + 1
    print(f"feed.json 書き込み: raw {len(feed['raw'])}件 + fresh {len(feed['fresh'])}件"
          f"（dedup前 {total}件） 内訳: "
          + " ".join(f"{k}={v}" for k, v in sorted(by_src.items(), key=lambda x: -x[1])))
    if feed.get("img_dropped"):
        print(f"画像直リン除外: {feed['img_dropped']}件（pictrs/画像拡張子）")
    if feed.get("translated"):
        print(f"日本語グロス: {feed['translated']}件（非日本語題名を title_ja に翻訳）")
    for f in feed["failures"]:
        print(f"取得失敗: {f}")
    print("--- velocity top 40（注釈対象の候補。全量は feed.html） ---")
    for i, it in enumerate(feed["raw"][:40], 1):
        ja = f" 〔{it['title_ja']}〕" if it.get("title_ja") else ""
        print(f"{i:2}. {it['why_now']} | {it['title'][:90]}{ja} | {it['url']}")
    print(f"--- fresh {len(feed['fresh'])}件（新着・勢い未確定・順位付けなし、上位のみ表示） ---")
    for it in feed["fresh"][:15]:
        print(f"    [{it['source']}] {it['reason']} | {it['title'][:90]}")


def merge(notes_path: str):
    with open(FEED, encoding="utf-8") as fh:
        feed = json.load(fh)
    with open(notes_path, encoding="utf-8") as fh:
        notes = json.load(fh)
    ann = {norm_url(a["url"]): a for a in notes.get("annotations", [])}
    hit = 0
    for it in feed.get("raw", []) + feed.get("fresh", []):
        k = norm_url(it.get("url", ""))
        if k in ann:
            a = ann[k]
            if "whats_new" in a:
                it["whats_new"] = a.get("whats_new", "")
            # LLM は上位項目の title_ja を判断で上書きできる(MT の誤訳補正)。
            if a.get("title_ja"):
                it["title_ja"] = a["title_ja"]
            hit += 1
    if notes.get("lenses"):
        feed["lenses"] = notes["lenses"]
    if notes.get("lenses_applied"):
        feed["lenses_applied"] = notes["lenses_applied"]
    with open(FEED, "w", encoding="utf-8") as fh:
        json.dump(feed, fh, ensure_ascii=False, indent=1)
    out = render.write_html(feed)
    print(f"merge 完了: 注釈 {hit}/{len(ann)} 件一致・レンズ {len(feed.get('lenses', []))} ブロック → {out}")


# ---------------- consult 下ごしらえ（登録台帳 + hit 解決） ----------------
# ここは決定論の config 管理と feed.json 参照だけ。consult の判断（hit を repo の
# 実装に当てて価値を判定する）は LLM の仕事＝SKILL「consult」節。fetch/velocity
# には触れない — 登録 repo で feed を並べ替え/強調しない（それは personalization
# ＝反SNS線に抵触）。feed は純 velocity のまま、consult は後段の別レイヤ。

def load_repos() -> list:
    try:
        with open(REPOS, encoding="utf-8") as fh:
            return json.load(fh).get("repos", [])
    except (FileNotFoundError, ValueError):
        return []


def save_repos(repos: list) -> None:
    with open(REPOS, "w", encoding="utf-8") as fh:
        json.dump({"repos": repos}, fh, ensure_ascii=False, indent=1)


def repos_cmd(rest: list) -> None:
    action = rest[0] if rest else "list"
    repos = load_repos()
    if action == "list":
        if not repos:
            print("登録 repo なし。 fetch.py repos add <name> <path> [note] で登録。")
            return
        for r in repos:
            note = f"  — {r['note']}" if r.get("note") else ""
            print(f"{r['name']}\t{r['path']}{note}")
        return
    if action == "add":
        if len(rest) < 3:
            sys.exit("repos add <name> <path> [note...]")
        name = rest[1]
        path = os.path.abspath(os.path.expanduser(rest[2]))
        if not os.path.isdir(path):
            sys.exit(f"パスが dir でない: {path}")
        note = " ".join(rest[3:])
        repos = [r for r in repos if r["name"] != name]
        repos.append({"name": name, "path": path, "note": note})
        save_repos(repos)
        print(f"登録: {name} → {path}" + (f"  ({note})" if note else ""))
        return
    if action in ("rm", "remove"):
        if len(rest) < 2:
            sys.exit("repos rm <name>")
        name = rest[1]
        new = [r for r in repos if r["name"] != name]
        save_repos(new)
        print(f"削除: {name}" if len(new) < len(repos) else f"該当なし: {name}")
        return
    sys.exit(f"未知の repos サブコマンド: {action}（list/add/rm）")


def item_cmd(ref: str) -> None:
    # consult 対象の hit を feed.json から解決して全項目を印字（LLM が正確な
    # url/題名/why_now を掴む用）。整数 N は velocity プール(raw)の N 番目＝digest
    # と同じ 1-index。文字列は url/原題/title_ja の部分一致で raw+fresh を探す。
    try:
        with open(FEED, encoding="utf-8") as fh:
            feed = json.load(fh)
    except FileNotFoundError:
        sys.exit("feed.json が無い。先に fetch.py を走らせる。")
    raw, fresh = feed.get("raw", []), feed.get("fresh", [])
    hit = None
    if ref.isdigit():
        i = int(ref) - 1
        if 0 <= i < len(raw):
            hit = raw[i]
    if hit is None:
        needle = ref.lower()
        for it in raw + fresh:
            hay = " ".join(str(it.get(k, "")) for k in ("url", "title", "title_ja")).lower()
            if needle in hay:
                hit = it
                break
    if hit is None:
        sys.exit(f"該当 hit なし: {ref}（番号は velocity プール[raw]の 1-index、"
                 "文字列は url/題名の部分一致）")
    print(json.dumps(hit, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="fetch",
                    choices=["fetch", "merge", "repos", "item"])
    ap.add_argument("rest", nargs="*",
                    help="merge:notes.json / repos:サブコマンド / item:番号 or url/題名")
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--no-translate", action="store_true",
                    help="非日本語題名の日本語グロス(title_ja)を打たない")
    args = ap.parse_args()
    if args.cmd == "merge":
        if not args.rest:
            sys.exit("merge には notes.json のパスが要る")
        return merge(args.rest[0])
    if args.cmd == "repos":
        return repos_cmd(args.rest)
    if args.cmd == "item":
        if not args.rest:
            sys.exit("item には参照（番号 or url/題名）が要る")
        return item_cmd(args.rest[0])
    feed, total = build(args.limit, translate=not args.no_translate)
    with open(FEED, "w", encoding="utf-8") as fh:
        json.dump(feed, fh, ensure_ascii=False, indent=1)
    out = render.write_html(feed)
    digest(feed, total)
    print(f"feed: {out}")


if __name__ == "__main__":
    main()
