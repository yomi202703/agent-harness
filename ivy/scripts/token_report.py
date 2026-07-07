#!/usr/bin/env python3
# ivy token-report — Claude Code の session 転記 JSONL を集計して logic-tokens view を焼く。
# stdlib のみ・外部依存ゼロ。再生成で最新化する(rebake 思想)。
# 使い方: python3 ~/.claude/skills/ivy/scripts/token_report.py
#
# 集計ルール(偵察で実データ確定・2026-07-07):
#   対象   = ~/.claude/projects と ~/.config/claude/projects の **/*.jsonl(union)
#   行     = type=="assistant" かつ message.usage を持つ行だけ
#   dedup  = key = f"{message.id}:{requestId}"。同一 key はストリーミング途中経過なので
#            「最後の行」を採る(dict 上書き)。素朴合計は約2倍に膨れる。
#   token  = top-level の input/output/cache_creation/cache_read(iterations は使わない)
#   total  = 4種の単純加算
#   date   = timestamp[:10](ISO・UTC)
#   repo   = 行の cwd(dir 名デコードは不可逆なので使わない)
#   cost   = model 別 LiteLLM 相当単価 × token(cache は別単価)
import json, glob, os, re, html, datetime, collections

HOME = os.path.expanduser("~")
IVY = os.path.join(HOME, ".claude", "skills", "ivy")
ROOTS = [os.path.join(HOME, ".claude", "projects"),
         os.path.join(HOME, ".config", "claude", "projects")]
OUT = os.path.join(IVY, ".ivy", "logic-tokens.html")
STRIKES = os.path.join(IVY, ".ivy", "logic-tokens.strikes.md")
CANON = os.path.join(IVY, "templates", "strike-layer.js")

# USD per 1M tokens(公式 pricing・2026-07-07。cw=cache write 5m・cr=cache read)
PRICING = {
    "claude-opus-4-8":  {"in": 5,  "out": 25, "cw": 6.25,  "cr": 0.50},
    "claude-opus-4-7":  {"in": 5,  "out": 25, "cw": 6.25,  "cr": 0.50},
    "claude-sonnet-5":  {"in": 2,  "out": 10, "cw": 2.50,  "cr": 0.20},
    "claude-haiku-4-5-20251001": {"in": 1, "out": 5, "cw": 1.25, "cr": 0.10},
    "claude-haiku-4-5": {"in": 1,  "out": 5,  "cw": 1.25,  "cr": 0.10},
    "claude-fable-5":   {"in": 10, "out": 50, "cw": 12.50, "cr": 1.00},
}
DEFAULT_PRICE = {"in": 5, "out": 25, "cw": 6.25, "cr": 0.50}  # 未知 model は opus 級で代用


def reponame(cwd):
    if not cwd:
        return "(不明)"
    parts = cwd.rstrip("/").split("/")
    for anchor in ("Projects", "skills", "repos", "src", "work"):
        if anchor in parts:
            i = parts.index(anchor)
            if i + 1 < len(parts):
                return parts[i + 1]
    return parts[-1] or cwd


def collect():
    seen = {}   # dedup key -> entry(最後の行が勝つ)
    files = 0
    for root in ROOTS:
        for f in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True):
            files += 1
            try:
                fh = open(f, encoding="utf-8", errors="ignore")
            except OSError:
                continue
            with fh:
                for line in fh:
                    if '"usage"' not in line:
                        continue
                    try:
                        o = json.loads(line)
                    except ValueError:
                        continue
                    if o.get("type") != "assistant":
                        continue
                    m = o.get("message")
                    if not isinstance(m, dict):
                        continue
                    u = m.get("usage")
                    if not isinstance(u, dict):
                        continue
                    mid, rid = m.get("id"), o.get("requestId")
                    key = f"{mid}:{rid}" if (mid or rid) else o.get("uuid")
                    seen[key] = (
                        u.get("input_tokens") or 0,
                        u.get("output_tokens") or 0,
                        u.get("cache_creation_input_tokens") or 0,
                        u.get("cache_read_input_tokens") or 0,
                        m.get("model") or "?",
                        (o.get("timestamp") or "")[:10],
                        o.get("cwd") or "",
                    )
    return seen, files


def aggregate(seen):
    tot = {"in": 0, "out": 0, "cw": 0, "cr": 0}
    by_day = collections.Counter()
    by_repo = collections.Counter()
    by_repo_cost = collections.Counter()
    by_model = collections.defaultdict(lambda: {"in": 0, "out": 0, "cw": 0, "cr": 0, "cost": 0.0})
    cost_total = 0.0
    for (i, out, cw, cr, model, day, cwd) in seen.values():
        tot["in"] += i; tot["out"] += out; tot["cw"] += cw; tot["cr"] += cr
        total = i + out + cw + cr
        if day:
            by_day[day] += total
        repo = reponame(cwd)
        by_repo[repo] += total
        p = PRICING.get(model, DEFAULT_PRICE)
        c = (i * p["in"] + out * p["out"] + cw * p["cw"] + cr * p["cr"]) / 1e6
        cost_total += c
        by_repo_cost[repo] += c
        bm = by_model[model]
        bm["in"] += i; bm["out"] += out; bm["cw"] += cw; bm["cr"] += cr; bm["cost"] += c
    # 明示的な tuple で返す(呼び出し側で型が潰れないように)
    return tot, by_day, by_repo, by_repo_cost, dict(by_model), cost_total, len(seen)


# ---- 表示ヘルパ ----
def compact(n):
    n = float(n)
    if n >= 1e9: return f"{n/1e9:.2f}B"
    if n >= 1e6: return f"{n/1e6:.1f}M"
    if n >= 1e3: return f"{n/1e3:.1f}K"
    return f"{n:.0f}"


def money(x):
    if x >= 1e3: return f"${x/1e3:.1f}K"
    return f"${x:,.0f}" if x >= 100 else f"${x:.2f}"


def esc(s):
    return html.escape(str(s))


# categorical スロット(CSS 変数名)。役割: cache_read=控えめ青, output=aqua accent
C_CR, C_OUT, C_CW, C_IN = "--c1", "--c2", "--c3", "--c4"
MODEL_SLOT = {"claude-opus-4-8": "--c1", "claude-fable-5": "--c2",
              "claude-haiku-4-5-20251001": "--c3", "claude-haiku-4-5": "--c3",
              "claude-sonnet-5": "--c4", "claude-opus-4-7": "--c5"}


def stacked_bar(parts, width=680, h=30):
    # parts = [(label, value, cssvar), ...] を 100% 横積みバーに
    total = sum(v for _, v, _ in parts) or 1
    svg = [f'<svg viewBox="0 0 {width} {h}" width="100%" height="{h}" role="img">']
    x = 0.0
    for label, v, var in parts:
        w = v / total * width
        if w <= 0:
            continue
        pct = v / total * 100
        svg.append(f'<rect x="{x:.1f}" y="0" width="{max(0,w-2):.1f}" height="{h}" rx="3" fill="var({var})">'
                   f'<title>{esc(label)} {compact(v)} ({pct:.1f}%)</title></rect>')
        if w > 54:
            svg.append(f'<text x="{x+6:.1f}" y="{h/2+4:.0f}" font-size="11" fill="#fff">{pct:.0f}%</text>')
        x += w
    svg.append('</svg>')
    return "".join(svg)


def h_bars(rows, width=680, unit_fmt=compact):
    # rows = [(name, value, sub), ...] desc。単色 sequential(同一 entity の magnitude)
    if not rows:
        return "<div class='muted'>データなし</div>"
    vmax = max(v for _, v, _ in rows) or 1
    rowh, gap, labelw = 24, 8, 200
    barw = width - labelw - 90
    H = len(rows) * (rowh + gap)
    svg = [f'<svg viewBox="0 0 {width} {H}" width="100%" height="{H}" role="img">']
    for idx, (name, v, sub) in enumerate(rows):
        y = idx * (rowh + gap)
        w = v / vmax * barw
        svg.append(f'<text x="0" y="{y+rowh/2+4:.0f}" font-size="12" fill="var(--text-2)">{esc(name)[:22]}</text>')
        svg.append(f'<rect x="{labelw}" y="{y}" width="{max(1,w):.1f}" height="{rowh}" rx="3" fill="var(--c1)"/>')
        lab = unit_fmt(v) + (f'  {sub}' if sub else '')
        svg.append(f'<text x="{labelw+max(1,w)+6:.1f}" y="{y+rowh/2+4:.0f}" font-size="12" fill="var(--text-1)">{esc(lab)}</text>')
    svg.append('</svg>')
    return "".join(svg)


def day_columns(by_day, width=680, h=200):
    days = sorted(by_day.items())
    if not days:
        return "<div class='muted'>データなし</div>"
    vmax = max(v for _, v in days) or 1
    l, r, t, b = 44, 12, 12, 26
    n = len(days)
    plotw = width - l - r
    cw = min(24, plotw / n * 0.8)
    svg = [f'<svg viewBox="0 0 {width} {h}" width="100%" height="{h}" role="img">']
    # y ticks (0, vmax)
    for frac in (0, 0.5, 1):
        yy = h - b - frac * (h - t - b)
        svg.append(f'<line x1="{l}" y1="{yy:.0f}" x2="{width-r}" y2="{yy:.0f}" stroke="var(--grid)" stroke-width="1"/>')
        svg.append(f'<text x="0" y="{yy+4:.0f}" font-size="10" fill="var(--muted)">{compact(vmax*frac)}</text>')
    peak = max(days, key=lambda kv: kv[1])
    for idx, (day, v) in enumerate(days):
        x = l + (idx + 0.5) * plotw / n - cw / 2
        bh = v / vmax * (h - t - b)
        yy = h - b - bh
        svg.append(f'<rect x="{x:.1f}" y="{yy:.1f}" width="{cw:.1f}" height="{bh:.1f}" rx="2" fill="var(--c1)"/>')
        if (day, v) == peak:
            svg.append(f'<text x="{x+cw/2:.0f}" y="{yy-3:.0f}" font-size="10" fill="var(--text-1)" text-anchor="middle">{compact(v)}</text>')
    # x 端ラベル
    svg.append(f'<text x="{l}" y="{h-6}" font-size="10" fill="var(--muted)">{days[0][0][5:]}</text>')
    svg.append(f'<text x="{width-r}" y="{h-6}" font-size="10" fill="var(--muted)" text-anchor="end">{days[-1][0][5:]}</text>')
    svg.append('</svg>')
    return "".join(svg)


CSS = """
:root{
 --surface-1:#fcfcfb; --page:#f9f9f7; --text-1:#0b0b0b; --text-2:#52514e;
 --muted:#898781; --grid:#e1e0d9; --axis:#c3c2b7; --good:#006300; --line:#e4e3dc;
 --c1:#2a78d6; --c2:#1baf7a; --c3:#eda100; --c4:#008300; --c5:#4a3aa7; --c6:#e34948;
 --navy:#1f2b3a;
}
@media (prefers-color-scheme:dark){:root{
 --surface-1:#1a1a19; --page:#0d0d0d; --text-1:#ffffff; --text-2:#c3c2b7;
 --muted:#898781; --grid:#2c2c2a; --axis:#383835; --good:#0ca30c; --line:#2c2c2a;
 --c1:#3987e5; --c2:#199e70; --c3:#c98500; --c4:#008300; --c5:#9085e9; --c6:#e66767;
 --navy:#11161d;
}}
:root[data-theme="dark"]{
 --surface-1:#1a1a19; --page:#0d0d0d; --text-1:#ffffff; --text-2:#c3c2b7;
 --muted:#898781; --grid:#2c2c2a; --axis:#383835; --good:#0ca30c; --line:#2c2c2a;
 --c1:#3987e5; --c2:#199e70; --c3:#c98500; --c4:#008300; --c5:#9085e9; --c6:#e66767;
 --navy:#11161d;
}
:root[data-theme="light"]{
 --surface-1:#fcfcfb; --page:#f9f9f7; --text-1:#0b0b0b; --text-2:#52514e;
 --muted:#898781; --grid:#e1e0d9; --axis:#c3c2b7; --good:#006300; --line:#e4e3dc;
 --c1:#2a78d6; --c2:#1baf7a; --c3:#eda100; --c4:#008300; --c5:#4a3aa7; --c6:#e34948;
 --navy:#1f2b3a;
}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--text-1);
 font-family:-apple-system,BlinkMacSystemFont,"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif;
 line-height:1.5;font-size:15px}
.wrap{max-width:820px;margin:0 auto;padding-bottom:72px}
header.t{background:var(--navy);color:#fff;padding:18px 26px}
header.t h1{margin:0;font-size:19px;font-weight:700}
header.t .m{margin-top:4px;color:#9fb0c4;font-size:12px}
main{padding:0 26px}
.lead{font-size:15px;margin:18px 0 6px}
.lead b{font-weight:700}
h2{font-size:13.5px;font-weight:700;margin:26px 0 10px;padding-bottom:5px;border-bottom:1px solid var(--line);color:var(--text-1)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:8px 0}
.tile{background:var(--surface-1);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.tile .k{font-size:11.5px;color:var(--text-2)}
.tile .v{font-size:30px;font-weight:600;margin-top:3px;letter-spacing:-.5px}
.tile.hero .v{font-size:38px}
.tile .v small{font-size:14px;color:var(--text-2);font-weight:400}
.card{background:var(--surface-1);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:6px 0}
.legend{display:flex;flex-wrap:wrap;gap:12px;margin-top:8px;font-size:11.5px;color:var(--text-2)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
.muted{color:var(--muted);font-size:12px}
.okbox{background:var(--surface-1);border:1px solid var(--line);border-left:3px solid var(--c2);
 border-radius:8px;padding:10px 13px;margin:20px 0;font-size:12.5px;color:var(--text-2)}
svg text{font-family:inherit}
/* poll(刺し層)UI */
body.anno [data-k]:hover{outline:2px dashed var(--c1);outline-offset:3px;cursor:context-menu}
body.anno .anno-ui,body.anno .anno-ui *{cursor:auto}
.anno-ui{display:flex;gap:6px;align-items:center;margin-top:6px}
.snote{flex:1;font-size:11.5px;border:1px solid var(--line);border-radius:6px;padding:3px 8px;font-family:inherit;min-width:120px;background:var(--surface-1);color:var(--text-1)}
textarea.sfree{width:100%;box-sizing:border-box;min-height:66px;font-family:inherit;font-size:12.5px;border:1px solid var(--line);border-radius:8px;padding:8px 10px;resize:vertical;background:var(--surface-1);color:var(--text-1)}
.strike-save{position:fixed;right:14px;bottom:12px;font-size:11px;background:#eef6f1;color:#2c7a4b;border:1px solid #cfe3d7;border-radius:7px;padding:3px 10px;z-index:9}
.strike-save.off{background:#fdeeec;color:#c0392b;border-color:#f0c6bf}
.send{position:fixed;right:14px;bottom:44px;font-size:12.5px;font-weight:700;background:var(--c1);color:#fff;border:0;border-radius:8px;padding:7px 16px;cursor:pointer;z-index:9;font-family:inherit;box-shadow:0 2px 8px rgba(42,120,214,.35)}
.send:active{transform:translateY(1px)}
.poll-dead{position:sticky;top:0;z-index:99;background:#c0392b;color:#fff;font-size:13px;font-weight:700;padding:10px 24px;border-bottom:2px solid #8e2a20}
@media print{.poll-dead,.strike-save,.send,.anno-ui,.sfree{display:none}}
@media(max-width:640px){.tiles{grid-template-columns:repeat(2,1fr)}}
"""


def render(tot, by_day, by_repo, by_repo_cost, by_model, cost_total, turns, files):
    grand = tot["in"] + tot["out"] + tot["cw"] + tot["cr"]
    cr_pct = 100 * tot["cr"] / grand if grand else 0
    days = sorted(by_day)
    period = f"{days[0]}〜{days[-1]}" if days else "—"
    # 内訳バー
    breakdown = stacked_bar([
        ("cache 読取", tot["cr"], C_CR), ("cache 作成", tot["cw"], C_CW),
        ("出力", tot["out"], C_OUT), ("入力", tot["in"], C_IN)])
    legend = (
        f'<span><i style="background:var(--c1)"></i>cache 読取 {compact(tot["cr"])} ({cr_pct:.0f}%)</span>'
        f'<span><i style="background:var(--c3)"></i>cache 作成 {compact(tot["cw"])}</span>'
        f'<span><i style="background:var(--c2)"></i>出力 {compact(tot["out"])}</span>'
        f'<span><i style="background:var(--c4)"></i>入力 {compact(tot["in"])}</span>')
    # repo bars(token・cost 併記)
    repo_rows = [(r, v, money(by_repo_cost[r]))
                 for r, v in by_repo.most_common(8)]
    # model bars
    model_rows = []
    for model, d in sorted(by_model.items(), key=lambda kv: -sum(v for k, v in kv[1].items() if k != "cost")):
        tk = d["in"] + d["out"] + d["cw"] + d["cr"]
        model_rows.append((model.replace("claude-", ""), tk, money(d["cost"])))

    canon = open(CANON, encoding="utf-8").read()
    gen = re.search(r"gen=(\d+)", canon)
    gen = gen.group(1) if gen else "2"
    strike_block = f"<!-- ivy:strike-layer gen={gen} -->\n<script>\n{canon}</script>\n<!-- /ivy:strike-layer -->"
    today = datetime.date.today().isoformat()

    body = f"""<div class="wrap">
<header class="t"><h1>Claude Code の token 消費</h1><div class="m">更新 {today} <span class="rev"></span></div></header>
<main data-strikes=".ivy/logic-tokens.strikes.md" data-strike-header="# この資料への指摘(担当が読んで直し、空に戻す)" data-sent-msg="送信した — 担当が直す。ページが変わったら再読込" data-serve-cmd="sh ~/.claude/skills/ivy/.ivy/serve.sh">
 <p class="lead" data-k="一言"><b>ほとんどが cache の読取。</b>= 常駐セッションが起きるたびに文脈を読み直しているコスト。出力そのものは全体のごく一部。{esc(period)} の全セッションを ~/.claude の転記ログから集計。</p>

 <div class="tiles" data-k="§KPI">
  <div class="tile hero"><div class="k">総 token</div><div class="v">{compact(grand)}</div></div>
  <div class="tile"><div class="k">cache 読取の割合</div><div class="v">{cr_pct:.0f}<small>%</small></div></div>
  <div class="tile"><div class="k">概算コスト</div><div class="v">{money(cost_total)}</div></div>
  <div class="tile"><div class="k">セッション / 応答</div><div class="v">{files:,}<small> / {turns//1000}K</small></div></div>
 </div>

 <h2 data-k="§内訳">token の内訳</h2>
 <div class="card" data-k="§内訳バー">{breakdown}<div class="legend">{legend}</div></div>

 <h2 data-k="§日次">日別の消費</h2>
 <div class="card" data-k="§日次図">{day_columns(by_day)}</div>

 <h2 data-k="§repo">repo 別(上位・cost 併記)</h2>
 <div class="card" data-k="§repo図">{h_bars(repo_rows)}</div>

 <h2 data-k="§model">model 別</h2>
 <div class="card" data-k="§model図">{h_bars(model_rows)}</div>

 <div class="okbox" data-k="§写し">この資料は ~/.claude/projects の JSONL から <code>scripts/token_report.py</code> が起こした写し。正本はログ。同一応答のストリーミング重複は message.id で除いてある。再生成すれば最新化する。</div>
</main>
{strike_block}
</div>"""
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ivy — token 消費</title><style>{CSS}</style></head>
<body>{body}</body></html>"""


def main():
    seen, files = collect()
    tot, by_day, by_repo, by_repo_cost, by_model, cost_total, turns = aggregate(seen)
    htmlout = render(tot, by_day, by_repo, by_repo_cost, by_model, cost_total, turns, files)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(htmlout)
    if not os.path.exists(STRIKES):
        open(STRIKES, "w", encoding="utf-8").close()  # 空 strikes(serve は作らない)
    grand = tot["in"] + tot["out"] + tot["cw"] + tot["cr"]
    days = sorted(by_day)
    print(f"焼いた: {os.path.relpath(OUT, IVY)}")
    print(f"  {files} sessions / {turns} 応答(dedup 後) / {days[0] if days else '—'}〜{days[-1] if days else '—'}")
    print(f"  総 {compact(grand)} token  cache読取 {compact(tot['cr'])}({100*tot['cr']/grand:.0f}%)  出力 {compact(tot['out'])}  概算 {money(cost_total)}")


if __name__ == "__main__":
    main()
