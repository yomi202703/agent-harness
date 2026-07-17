#!/usr/bin/env python3
# ivy selfmodel-view — ~/personal-ops の自己解析(self-model 週次サマリ / feature 台帳 /
# active experiment)を読み、人間向けの1枚 view を焼く。stdlib のみ・外部依存ゼロ。
# 「写し」型 view(先例 = scripts/stream_view.py)── 正本は personal-ops、再生成すれば最新化する
# (rebake 思想・first-organs.md 段階b / D1)。この view の存在理由 = self-model 週次サマリは
# 毎週火曜 03:40 に自動生成されるのに読み手フックが未配線 ── ivy で拾う。
#
# 触ってはいけない線:
#   - ~/personal-ops は read-only(1バイトも書かない)。server(:8090)・刺し層 canonical に触らない。
#   - D3(first-organs.md): view には要約と1行値・件数のみ。生ログ・会話逐語・observations(日次入力)を焼かない。
#     latest-summary.txt は owner 向けに書かれた要約なので全文可 ── ただし中に会話逐語の引用ブロック
#     (markdown blockquote / fenced code)があれば落とす。feature の falsifier / next_test は1行に clip、
#     status は weekly JSON の1語。
#
# 生成物:
#   .ivy/selfmodel.html(editorial 様式・data-style="editorial")と .ivy/selfmodel.strikes.md(空・刺し層 404 回避)。
#   view-style / 刺し層 canonical の焼き込みと様式 lint は scripts/rebake.py に委ねる(単一ソース ── 手写ししない)。
import os, sys, json, glob, html, datetime, subprocess

HOME = os.path.expanduser("~")
IVY = os.path.join(HOME, ".claude", "skills", "ivy")
REBAKE = os.path.join(IVY, "scripts", "rebake.py")
# 既定は実運用の場所。fixture テストは env で差し替える(実 HOME / 実 .ivy を触らない)。
# OUT は必ず <root>/.ivy/ 配下に置く ── rebake が data-strikes(".ivy/selfmodel.strikes.md")を root 相対で解く。
POPS = os.environ.get("IVY_SELFMODEL_POPS") or os.path.join(HOME, "personal-ops")
OUT = os.environ.get("IVY_SELFMODEL_OUT") or os.path.join(IVY, ".ivy", "selfmodel.html")
STRIKES = OUT[:-5] + ".strikes.md" if OUT.endswith(".html") else OUT + ".strikes.md"

SELF = os.path.join(POPS, "30-reviews", "self-model")


def esc(s):
    return html.escape(str(s), quote=True)


def clip(s, n):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ── 収集(全て read-only)──────────────────────────────────────────────
def latest_summary():
    # weekly/latest-summary.txt = owner 向けに書かれた要約(全文可)。会話逐語の引用ブロックだけ落とす。
    # サマリは LLM 生成で形式が揺れ得る ── belt-and-suspenders で逐語の器を広く外す:
    #   markdown blockquote(`>`)/ fenced code(``` と ~~~ の両記法)/ 4スペース・タブ indent の code block。
    # 段落は空行区切り。
    path = os.path.join(SELF, "weekly", "latest-summary.txt")
    if not os.path.isfile(path):
        return None
    try:
        raw = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return None
    kept, fence = [], None                # fence = 開いている fence の記法("```" / "~~~")or None
    for line in raw.splitlines():
        t = line.strip()
        marker = "```" if t.startswith("```") else ("~~~" if t.startswith("~~~") else None)
        if fence:                         # fence 内 ── 同じ記法の閉じ行で抜け、中身は全部落とす
            if marker == fence:
                fence = None
            continue
        if marker:                        # fenced code(会話逐語の器)を開く
            fence = marker
            continue
        if line.startswith("    ") or line.startswith("\t"):  # indent 型 code block(逐語の器)
            continue
        if t.startswith(">"):             # markdown blockquote(逐語引用)を落とす
            continue
        kept.append(line)
    # 空行区切りで段落化
    paras, cur = [], []
    for line in kept:
        if line.strip():
            cur.append(line.strip())
        elif cur:
            paras.append(" ".join(cur))
            cur = []
    if cur:
        paras.append(" ".join(cur))
    return {"paras": paras, "open": path}


def latest_weekly():
    # weekly/<Y>/<date>.json の最新1件。date + features(status/falsifier/next_test を内包)。
    files = sorted(glob.glob(os.path.join(SELF, "weekly", "*", "*.json")))
    if not files:
        return None
    path = files[-1]
    date = os.path.splitext(os.path.basename(path))[0]   # 2026-07-17.json -> 2026-07-17
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {"date": date, "features": [], "open": path}
    feats = []
    for f in d.get("features") or []:
        if not isinstance(f, dict):
            continue
        slug = f.get("id") or ""
        current = os.path.join(SELF, "features", slug, "CURRENT.md")
        feats.append({
            "slug": slug,
            "title": f.get("title") or slug or "(無題)",
            "status": (f.get("status") or "").strip(),
            "falsifier": f.get("falsifier") or "",
            "next_test": f.get("next_test") or "",
            "open": current if os.path.isfile(current) else path,   # data-open は CURRENT.md へ
        })
    return {"date": date, "features": feats, "open": path}


def first_heading(path):
    # md の最初の見出し行(# …)を実験の表示名に。無ければファイル名スラグ。
    try:
        for line in open(path, encoding="utf-8", errors="ignore"):
            t = line.strip()
            if t.startswith("#"):
                return t.lstrip("#").strip()
    except OSError:
        pass
    return os.path.splitext(os.path.basename(path))[0]


def active_experiments():
    # coaching/experiments/active/E-*.md の軽い一覧(見出し1行 + data-open)。
    out = []
    for f in sorted(glob.glob(os.path.join(POPS, "30-reviews", "coaching",
                                           "experiments", "active", "E-*.md"))):
        out.append({"title": first_heading(f), "open": f})
    return out


# ── 描画 ─────────────────────────────────────────────────────────────
def render(summary, weekly, experiments, stamp):
    def tile(head, detail, open_path, k):
        return (f'<div class="tile" data-k="{esc(k)}" data-open="{esc(open_path)}">'
                f'<div class="h">{esc(head)}</div>'
                f'<div class="d">{esc(detail)}</div></div>')

    wdate = weekly["date"] if weekly else ""

    # 01 最新の週次サマリ(latest-summary.txt 全文・段落)
    if summary and summary["paras"]:
        ps = "".join(
            f'<p class="sub" data-k="§要約{n+1}">{esc(p)}</p>'
            for n, p in enumerate(summary["paras"]))
        head = (f'<p class="sub" data-k="§要約見出し" data-open="{esc(summary["open"])}">'
                f'{esc(wdate)} の週次サマリ(owner 向け要約・全文)</p>' if wdate else
                f'<p class="sub" data-k="§要約見出し" data-open="{esc(summary["open"])}">'
                f'週次サマリ(owner 向け要約・全文)</p>')
        summary_block = head + ps
    else:
        summary_block = '<p class="sub" data-k="§要約空">週次サマリはまだ無い。火曜 03:40 の自動生成を待つ。</p>'

    # 02 feature 一覧(slug・状態・Falsifier / Next test の1行・data-open で CURRENT.md へ)
    if weekly and weekly["features"]:
        feat_tiles = "".join(
            tile(
                (f'{clip(f["title"], 64)} · {f["status"]}' if f["status"] else clip(f["title"], 64)),
                " · ".join(x for x in (
                    (f'反証: {clip(f["falsifier"], 90)}' if f["falsifier"] else ""),
                    (f'次の検証: {clip(f["next_test"], 90)}' if f["next_test"] else "")) if x)
                or "(反証条件・次の検証は未記入)",
                f["open"], f"§feature{n+1}")
            for n, f in enumerate(weekly["features"]))
        feature_block = f'<div class="tiles" data-k="§feature一覧">{feat_tiles}</div>'
    else:
        feature_block = '<p class="sub" data-k="§feature空">今週の feature 台帳はまだ無い。</p>'

    # 03 active な experiment の1行一覧
    if experiments:
        exp_tiles = "".join(
            tile(clip(e["title"], 84), "active experiment", e["open"], f"§exp{n+1}")
            for n, e in enumerate(experiments))
        experiment_block = f'<div class="tiles" data-k="§exp一覧">{exp_tiles}</div>'
    else:
        experiment_block = '<p class="sub" data-k="§exp空">active な experiment はまだ無い。</p>'

    nfeat = len(weekly["features"]) if weekly else 0
    empty_all = not (summary and summary["paras"]) and not nfeat and not experiments
    if empty_all:
        lead = "self-model にまだ蓄積が無い。週次サマリが生成されるとここに映る。"
    else:
        lead = (f"最新の週次サマリ・feature {nfeat} 件・active experiment {len(experiments)} 件を1枚に。"
                f"深掘りは各項目をクリックで元ファイル(CURRENT.md 等)へ。")

    body = f"""<div class="sheet">

  <p class="kicker">自己解析スナップショット · <span class="rev"></span></p>
  <h1>self-model の現況(週次サマリ / feature / experiment)</h1>
  <p class="lead" data-k="一言">{esc(lead)}</p>
  <hr class="rule">

  <div class="callout" data-k="§写し">この資料は <code>~/personal-ops/30-reviews/self-model</code> から <code>scripts/selfmodel_view.py</code> が起こした写し。正本は personal-ops 側にあり、食い違えばそちらを直す。焼いた時刻 {esc(stamp)}。再生成 = <code>python3 scripts/selfmodel_view.py</code>。</div>

  <div class="sec" data-k="§1"><span class="num">01</span><h2>最新の週次サマリ</h2></div>
  {summary_block}

  <div class="sec" data-k="§2"><span class="num">02</span><h2>feature 台帳(今週)</h2></div>
  {feature_block}

  <div class="sec" data-k="§3"><span class="num">03</span><h2>active な experiment</h2></div>
  {experiment_block}

  <p class="stamp"><span class="rev"></span></p>
</div>"""

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ivy — 自己解析(self-model)</title>
<!-- ivy:view-style -->
<!-- /ivy:view-style -->
<style>
  .sheet{{max-width:880px;margin:36px auto 80px;background:var(--card);border:1px solid var(--line);
         border-radius:14px;padding:52px 64px 56px;box-shadow:0 1px 2px rgba(18,24,40,.05)}}
  .sheet h1{{font-size:28px;letter-spacing:-.3px;margin:0 0 10px}}
  @media (max-width:720px){{.sheet{{margin:0;border-radius:0;padding:28px 22px}}}}
  @media print{{body{{background:var(--paper)}}.sheet{{margin:0;border:0;box-shadow:none;padding:0}}}}
</style>
</head>
<body>
<main data-style="editorial"
      data-strikes=".ivy/selfmodel.strikes.md"
      data-strike-header="# この資料への指摘(担当が読んで直し、空に戻す)"
      data-sent-msg="送信した — 担当が直す。ページが変わったら再読込"
      data-serve-cmd="sh ~/.claude/skills/ivy/.ivy/serve.sh">
{body}
</main>
<!-- ivy:strike-layer gen=0 -->
<!-- /ivy:strike-layer -->
</body>
</html>"""


def main():
    have = os.path.isdir(SELF)
    summary = latest_summary() if have else None
    weekly = latest_weekly() if have else None
    experiments = active_experiments() if os.path.isdir(POPS) else []
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    out = render(summary, weekly, experiments, stamp)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(out)
    if not os.path.exists(STRIKES):
        open(STRIKES, "w", encoding="utf-8").close()   # 空 strikes(serve は作らない)

    # view-style / 刺し層 canonical 焼き込み + 様式 lint は rebake に委譲(単一ソース)
    rb = subprocess.run([sys.executable, REBAKE, OUT], capture_output=True, text=True)
    sys.stdout.write(rb.stdout)
    if rb.stderr:
        sys.stderr.write(rb.stderr)

    print(f"焼いた: {os.path.relpath(OUT, IVY)}")
    if not have:
        print("  self-model が無い ── 「まだ何も無い」面を焼いた")
    else:
        nfeat = len(weekly["features"]) if weekly else 0
        print(f"  週次サマリ {weekly['date'] if weekly else '—'} / feature {nfeat} 件 / "
              f"active experiment {len(experiments)} 件")
    sys.exit(rb.returncode)


if __name__ == "__main__":
    main()
