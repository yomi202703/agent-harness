#!/usr/bin/env python3
"""citation graph for a superdeepresearch vault (generic, topic-agnostic).

source ノードの引用ID(arxiv / DOI)を frontmatter から拾い、citation API で
参照関係を辿って「地の構造」(fact-edge)を得る。2つの機械的用途:
 1. relationship map: corpus 内部引用エッジ。手書き wikilink(interpretive)と別の
    ground-truth topology。ハブ(内部被引用)= corpus の基盤ノード。
 2. gap frontier: external in-degree(corpus が引くが未収録の論文)= 欠けている
    基盤文献。上位を ingest 候補にする(substrate は topic 外なので人が選別)。

modes:
  analyze  : JSON で hubs(内部被引用ランキング)と missing_refs(外部被引用)を吐く。
  inject   : 各 source ページに外向き引用を marked block の wikilink で注入する
             (可視化は Obsidian/ivy の既存サーフェスに委ねる。別レンダラは作らない)。

引用IDが無い source(HF model 等)の "derived-from"(base_model)系譜も同じ fact-edge。
その取得は API が別(model hub / package manager)なので本 script の対象外。
reference/citation-graph.md の entity-lineage 節に汎用手順。GitHub 等の異質エコシステムは
別レイヤ(別 vault)。

Usage:
  cite_graph.py --vault PATH analyze [--id-field arxiv] [--mailto you@x]
  cite_graph.py --vault PATH inject  [--id-field arxiv]
network は urllib、失敗時 curl subprocess にフォールバック(proxy 環境向け)。
"""
import os, re, glob, sys, json, argparse, subprocess, urllib.request

MARK_START = "<!-- AUTO:CITES:START -->"
MARK_END = "<!-- AUTO:CITES:END -->"

def frontmatter(path):
    t = open(path, encoding="utf-8").read()
    m = re.search(r"^---\n(.*?)\n---", t, re.S)
    d = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                d[k.strip()] = v.strip()
    return d

def http_post(url, body, headers):
    data = json.dumps(body).encode()
    try:
        req = urllib.request.Request(url, data=data, headers={**headers, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.load(r)
    except Exception:
        # curl フォールバック(sandbox が urllib を塞ぐ環境向け)
        h = sum((["-H", f"{k}: {v}"] for k, v in {**headers, "Content-Type": "application/json"}.items()), [])
        p = subprocess.run(["curl", "-s", "--max-time", "90", "-X", "POST", url, *h, "-d", json.dumps(body)],
                           capture_output=True, text=True)
        return json.loads(p.stdout)

def collect_ids(vault, id_field):
    """source ノードから引用IDを拾う。id_field(既定 arxiv)、無ければ source URL/DOI から。"""
    ids = {}  # arxiv-or-doi -> filepath
    for f in sorted(glob.glob(os.path.join(vault, "sources", "*.md"))):
        fm = frontmatter(f)
        v = fm.get(id_field)
        if not v:
            src = fm.get("source", "")
            m = re.search(r"(\d{4}\.\d{4,5})", os.path.basename(f)) or re.search(r"arxiv\.org/abs/(\S+)", src)
            v = m.group(1) if m else None
        if v:
            ids[v.strip()] = f
    return ids

def s2_batch(ids, mailto):
    """Semantic Scholar batch(<=500/req)。references.externalIds を返す。
    OpenAlex は arxiv preprint の referenced_works が空になりがちで citation graph には不適。"""
    out = []
    key = list(ids)
    for i in range(0, len(key), 480):
        chunk = key[i:i+480]
        def tag(x):
            return ("ARXIV:" + x) if re.match(r"^\d{4}\.\d+$", x) else ("DOI:" + x if "/" in x else x)
        body = {"ids": [tag(x) for x in chunk]}
        url = "https://api.semanticscholar.org/graph/v1/paper/batch?fields=title,year,citationCount,references.externalIds,references.title"
        headers = {"User-Agent": f"superdeepresearch-cite/1.0 ({mailto})"} if mailto else {}
        res = http_post(url, body, headers)
        if isinstance(res, dict) and res.get("code") == "429":
            sys.stderr.write("S2 429 rate-limited; retry later or request an API key.\n")
            return None, chunk
        out.extend(res if isinstance(res, list) else [])
    return out, key

def build(ids, data, order):
    corpus = set(ids)
    nodes, edges = {}, []
    for i, e in enumerate(data):
        if not e or i >= len(order):
            continue
        a = order[i]
        nodes[a] = {"title": e.get("title"), "year": e.get("year"), "cby": e.get("citationCount")}
        for r in (e.get("references") or []):
            rx = (r.get("externalIds") or {}).get("ArXiv")
            if rx and rx in corpus and rx != a:
                edges.append((a, rx))
    edges = sorted({t for t in edges})
    indeg, outdeg, ext = {}, {}, {}
    ext_title = {}
    for a, b in edges:
        indeg[b] = indeg.get(b, 0) + 1
        outdeg[a] = outdeg.get(a, 0) + 1
    # external in-degree(未収録の被引用) = gap frontier + per-paper 未収録参照
    unres_by_paper = {}
    for i, e in enumerate(data):
        if not e or i >= len(order):
            continue
        a = order[i]
        for r in (e.get("references") or []):
            rx = (r.get("externalIds") or {}).get("ArXiv")
            if rx and rx not in corpus:
                ext[rx] = ext.get(rx, 0) + 1
                if r.get("title"):
                    ext_title[rx] = r["title"]
                unres_by_paper.setdefault(a, set()).add(rx)
    return nodes, edges, indeg, outdeg, ext, ext_title, unres_by_paper

def strip_block(text):
    pat = re.compile(r"\n*" + re.escape(MARK_START) + r".*?" + re.escape(MARK_END) + r"\n*", re.S)
    return pat.sub("\n", text).rstrip() + "\n"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("mode", choices=["analyze", "inject"])
    ap.add_argument("--id-field", default="arxiv")
    ap.add_argument("--mailto", default="")
    ap.add_argument("--max-unresolved", type=int, default=6,
                    help="inject 時に各ページへ載せる未収録・調査候補の上限(external in-degree順・0で無効)")
    a = ap.parse_args()
    ids = collect_ids(a.vault, a.id_field)
    if not ids:
        print(json.dumps({"error": "no citation ids found in sources/ frontmatter"}))
        return
    data, order = s2_batch(ids, a.mailto)
    if data is None:
        print(json.dumps({"error": "rate-limited", "retry_ids": order[:5]}))
        return
    nodes, edges, indeg, outdeg, ext, ext_title, unres_by_paper = build(ids, data, order)

    if a.mode == "analyze":
        hubs = sorted(nodes.items(), key=lambda kv: -indeg.get(kv[0], 0))[:30]
        missing = sorted(ext.items(), key=lambda kv: -kv[1])[:30]
        print(json.dumps({
            "vault": a.vault, "resolved": len(nodes), "internal_edges": len(edges),
            "hubs": [{"id": k, "internal_in": indeg.get(k, 0), "title": (v.get("title") or "")[:70]} for k, v in hubs],
            "missing_refs_frontier": [{"id": k, "cited_by_corpus": c, "title": (ext_title.get(k, "") or "")[:70]} for k, c in missing],
        }, ensure_ascii=False, indent=2))
        return

    # inject: 各 source ページの marked block に参照を注入(reversible)。
    # 参照先が corpus にあれば wikilink 化、無ければ「調査候補」(上位 max_unresolved)を列挙。
    # 調べて ingest されると次回 inject で自動的に link 側へ移る(未収録→調査→リンクの自走)。
    out = {}
    for a2, b in edges:
        out.setdefault(a2, []).append(b)
    n = n_cand = 0
    for cid, fp in ids.items():
        if not os.path.exists(fp):
            continue
        refs = sorted(set(out.get(cid, [])))
        # 未収録参照を external in-degree 降順で上位 max_unresolved 件
        cand = sorted(unres_by_paper.get(cid, set()), key=lambda x: -ext.get(x, 0))
        cand = cand[:a.max_unresolved] if a.max_unresolved > 0 else []
        t = strip_block(open(fp, encoding="utf-8").read())
        if refs or cand:
            lines = [MARK_START, "## 引用(自動・citation API)"]
            if refs:
                lines.append("corpus 内(wikilink・graph に出る):")
                for r in refs:
                    # title は対象 source 自身の frontmatter 優先(S2 非依存で確実)、無ければ S2
                    ttl = ""
                    if r in ids and os.path.exists(ids[r]):
                        ttl = frontmatter(ids[r]).get("title", "").strip('"')
                    ttl = (ttl or nodes.get(r, {}).get("title") or "")[:60]
                    lines.append(f"- [[sources/{r}]] {ttl}")
            if cand:
                lines.append("")
                lines.append(f"未収録・調査候補(corpus の {'/'.join(str(ext.get(c,0)) for c in cand[:1])}+ 本が引く上位。ingest すれば上の link へ移る。substrate は対象外と判断したら残さない):")
                for c in cand:
                    lines.append(f"- arxiv:{c} (被引用 {ext.get(c,0)}) {(ext_title.get(c,'') or '')[:54]}")
                n_cand += 1
            lines.append(MARK_END)
            t = t.rstrip() + "\n\n" + "\n".join(lines) + "\n"
            if refs:
                n += 1
        open(fp, "w", encoding="utf-8").write(t)
    print(json.dumps({"injected_pages": n, "pages_with_candidates": n_cand, "internal_edges": len(edges)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
