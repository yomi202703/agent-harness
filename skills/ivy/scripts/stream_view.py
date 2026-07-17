#!/usr/bin/env python3
# ivy stream-view — ~/personal-ops(idea/task/直近 review)を読み、人間向けの1枚 view を焼く。
# stdlib のみ・外部依存ゼロ。「写し」型 view(先例 = token_report.py)── 正本は personal-ops、
# 再生成すれば最新化する(rebake 思想・first-organs.md 段階a / D1)。
# 使い方: python3 ~/.claude/skills/ivy/scripts/stream_view.py
#
# 触ってはいけない線:
#   - ~/personal-ops は read-only(1バイトも書かない)。server(:8090)・刺し層 canonical に触らない。
#   - D3(first-organs.md): view には要約と1行値のみ。inbox 生 payload・telemetry 本文・会話逐語を焼かない。
#     ここが読むのは owner 自身が書いた短い field(idea title / NEXT 1行 / task action・done_when)と
#     daily review の集計行(count 値)だけ ── いずれも要約済みの1行。
#
# 生成物:
#   .ivy/stream.html(editorial 様式・data-style="editorial")と .ivy/stream.strikes.md(空・刺し層 404 回避)。
#   view-style / 刺し層 canonical の焼き込みと様式 lint は scripts/rebake.py に委ねる(単一ソース ── 手写ししない)。
import os, sys, json, glob, html, datetime, subprocess

HOME = os.path.expanduser("~")
IVY = os.path.join(HOME, ".claude", "skills", "ivy")
REBAKE = os.path.join(IVY, "scripts", "rebake.py")
# 既定は実運用の場所。fixture テストは env で差し替える(実 HOME / 実 .ivy を触らない)。
# OUT は必ず <root>/.ivy/ 配下に置く ── rebake が data-strikes(".ivy/stream.strikes.md")を root 相対で解く。
POPS = os.environ.get("IVY_STREAM_POPS") or os.path.join(HOME, "personal-ops")
OUT = os.environ.get("IVY_STREAM_OUT") or os.path.join(IVY, ".ivy", "stream.html")
STRIKES = OUT[:-5] + ".strikes.md" if OUT.endswith(".html") else OUT + ".strikes.md"


def esc(s):
    return html.escape(str(s), quote=True)


def clip(s, n):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def first_body_line(path):
    # md の最初の非空・非見出し行(NEXT.md / STATUS.md の要点1行)
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                t = line.strip()
                if t and not t.startswith("#"):
                    return t
    except OSError:
        pass
    return ""


# ── 収集(全て read-only)──────────────────────────────────────────────
def load_ideas():
    out = []
    for meta in sorted(glob.glob(os.path.join(POPS, "10-ideas", "active", "I-*", "meta.json"))):
        d = os.path.dirname(meta)
        try:
            m = json.load(open(meta, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        nxt = os.path.join(d, "NEXT.md")
        out.append({
            "title": m.get("title") or m.get("id") or "(無題)",
            "state": m.get("state") or "active",
            "next": first_body_line(nxt),
            "open": nxt if os.path.isfile(nxt) else meta,   # data-open は実ファイルへ
        })
    return out


def project_titles():
    # P-id -> 表示名(dir 名の末尾スラグ)。task の project を人が読める名へ
    names = {}
    for p in glob.glob(os.path.join(POPS, "20-work", "projects", "*", "P-*")):
        base = os.path.basename(p)
        parts = base.split("-", 4)   # P-YYYYMMDD-HHMMSS-hash-<slug>
        pid = "-".join(parts[:4])
        names[pid] = parts[4] if len(parts) > 4 else pid
    return names


def load_tasks():
    # open + waiting のみ(現に動かせる/待ちのタスク)。project 配下 + standalone を union。
    out = []
    ptitles = project_titles()
    globs = [
        os.path.join(POPS, "20-work", "projects", "*", "P-*", "tasks", "open", "T-*.json"),
        os.path.join(POPS, "20-work", "projects", "*", "P-*", "tasks", "waiting", "T-*.json"),
        os.path.join(POPS, "20-work", "standalone", "open", "T-*.json"),
        os.path.join(POPS, "20-work", "standalone", "waiting", "T-*.json"),
    ]
    seen = set()
    for g in globs:
        for f in sorted(glob.glob(g)):
            if f in seen:
                continue
            seen.add(f)
            try:
                t = json.load(open(f, encoding="utf-8"))
            except (OSError, ValueError):
                continue
            pid = t.get("project") or ""
            out.append({
                "state": t.get("state") or "",
                "action": t.get("action") or "(action 未記入)",
                "done_when": t.get("done_when") or "",
                "project": ptitles.get(pid, pid) if pid else "(standalone)",
                "open": f,
            })
    # 動かせる open を先に、waiting を後に
    out.sort(key=lambda x: 0 if x["state"] == "open" else 1)
    return out


def latest_review():
    # 30-reviews/daily/<Y>/<M>/<D>/EVIDENCE.md の最新1件 ── 集計行(要約)だけを拾う
    files = sorted(glob.glob(os.path.join(POPS, "30-reviews", "daily", "*", "*", "*", "EVIDENCE.md")))
    if not files:
        return None
    path = files[-1]
    # <Y>/<M>/<D> を日付に
    parts = path.split(os.sep)
    try:
        y, m, d = parts[-4], parts[-3], parts[-2]
        date = f"{y}-{m}-{d}"
    except IndexError:
        date = ""
    sections = {}   # 見出し -> その節の 1行 bullet 列(要約値のみ)
    cur = None
    try:
        for line in open(path, encoding="utf-8", errors="ignore"):
            t = line.rstrip("\n")
            if t.startswith("## "):
                cur = t[3:].strip()
                sections[cur] = []
            elif cur and t.strip().startswith("- "):
                sections[cur].append(t.strip()[2:].strip())
    except OSError:
        return None
    return {"date": date, "sections": sections, "open": path}


# ── 描画 ─────────────────────────────────────────────────────────────
def render(ideas, tasks, review, stamp):
    def tile(head, detail, open_path, k):
        return (f'<div class="tile" data-k="{esc(k)}" data-open="{esc(open_path)}">'
                f'<div class="h">{esc(head)}</div>'
                f'<div class="d">{esc(detail)}</div></div>')

    # 01 idea
    if ideas:
        idea_tiles = "".join(
            tile(clip(i["title"], 72),
                 (f'{i["state"]} · 次: {clip(i["next"], 90)}' if i["next"] else i["state"]),
                 i["open"], f"§idea{n+1}")
            for n, i in enumerate(ideas))
        idea_block = f'<div class="tiles" data-k="§idea一覧">{idea_tiles}</div>'
    else:
        idea_block = '<p class="sub" data-k="§idea空">active な idea はまだ無い。</p>'

    # 02 task
    if tasks:
        task_tiles = "".join(
            tile(clip(t["action"], 84),
                 " · ".join(x for x in (
                     t["state"],
                     (f'完了条件: {clip(t["done_when"], 80)}' if t["done_when"] else ""),
                     f'project: {clip(t["project"], 40)}') if x),
                 t["open"], f"§task{n+1}")
            for n, t in enumerate(tasks))
        task_block = f'<div class="tiles" data-k="§task一覧">{task_tiles}</div>'
    else:
        task_block = '<p class="sub" data-k="§task空">open / waiting のタスクはまだ無い。</p>'

    # 03 直近 review(集計行 = 要約値のみ)
    if review:
        pts = review["sections"].get("Observed", [])
        # プレースホルダ(_ で始まる案内文)や空節は落とす
        pts = [p for p in pts if p and not p.startswith("_")]
        if pts:
            lis = "".join(f"<li>{esc(clip(p, 110))}</li>" for p in pts)
            rv_inner = f'<div class="trace"><ol>{lis}</ol></div>'
        else:
            rv_inner = '<p class="sub">この日の集計要点は記録されていない。</p>'
        review_block = (
            f'<p class="sub" data-k="§review日" data-open="{esc(review["open"])}">'
            f'{esc(review["date"])} の daily review(要点・集計値)</p>{rv_inner}')
    else:
        review_block = '<p class="sub" data-k="§review空">daily review はまだ無い。</p>'

    empty_all = not ideas and not tasks and not review
    if empty_all:
        lead = "personal-ops にまだ現況が無い。idea を捕まえるか、タスクを1つ切り出すとここに映る。"
    else:
        lead = (f"active idea {len(ideas)} 件・動かせる/待ちのタスク {len(tasks)} 件・"
                f"直近 review を1枚に。深掘りは各項目をクリックで元ファイルへ。")

    body = f"""<div class="sheet">

  <p class="kicker">現況スナップショット · <span class="rev"></span></p>
  <h1>idea / task / review の現況</h1>
  <p class="lead" data-k="一言">{esc(lead)}</p>
  <hr class="rule">

  <div class="callout" data-k="§写し">この資料は <code>~/personal-ops</code> から <code>scripts/stream_view.py</code> が起こした写し。正本は personal-ops 側にあり、食い違えばそちらを直す。焼いた時刻 {esc(stamp)}。再生成 = <code>python3 scripts/stream_view.py</code>。</div>

  <div class="sec" data-k="§1"><span class="num">01</span><h2>active な idea</h2></div>
  {idea_block}

  <div class="sec" data-k="§2"><span class="num">02</span><h2>動かせる / 待ちのタスク</h2></div>
  {task_block}

  <div class="sec" data-k="§3"><span class="num">03</span><h2>直近の daily review</h2></div>
  {review_block}

  <p class="stamp"><span class="rev"></span></p>
</div>"""

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ivy — 現況(idea / task / review)</title>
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
      data-strikes=".ivy/stream.strikes.md"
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
    have = os.path.isdir(POPS)
    ideas = load_ideas() if have else []
    tasks = load_tasks() if have else []
    review = latest_review() if have else None
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    out = render(ideas, tasks, review, stamp)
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
        print("  personal-ops が無い ── 「まだ何も無い」面を焼いた")
    else:
        print(f"  active idea {len(ideas)} 件 / open+waiting task {len(tasks)} 件 / "
              f"直近 review {review['date'] if review else '—'}")
    sys.exit(rb.returncode)


if __name__ == "__main__":
    main()
