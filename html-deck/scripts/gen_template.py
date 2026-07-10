# -*- coding: utf-8 -*-
# html-deck 推奨雛形のジェネレータ。templates/template.html はこれの出力。
# 思想: 情報設計の規律(判定を動かす生数値だけを列にし、該当セルを閾値超で着色、
#       該当を上・重い順に並べる。verdictラベル列・チップ・死に列・免責注釈を持たない)。
#       見た目は ivy デザインハーネス(skills/ivy/templates/view-style.css)の token/質感に揃える:
#       肌色紙(--bg/--card)・横罫のみの表・状態色は token(ok/warn/danger)・背景色は :root に集約。
# 使い方: rows と2つの閾値を自分の案件に差し替えて実行 → template.html を上書き生成。
#   行の着色と並べ替えはコードが決める(行を手編集しない、の実演)。
#   軸が2本でないとき(1本/3本以上)は both_hit と列定義を増減する。

THRESH_TURN = 4.0
THRESH_FEE  = 5.0

rows = [
    ("田中 一郎", "新宿支店",  18, 7.8, 9.2),
    ("佐藤 美咲", "梅田支店",  24, 6.1, 7.4),
    ("鈴木 健太", "名古屋支店",31, 5.2, 3.1),
    ("高橋 結衣", "横浜支店",  12, 4.3, 6.0),
    ("渡辺 翔",   "札幌支店",  22, 3.9, 5.6),
    ("伊藤 さくら","福岡支店", 19, 2.1, 2.4),
    ("山本 大樹", "仙台支店",  27, 1.4, 1.1),
    ("中村 楓",   "神戸支店",  15, 3.2, 2.9),
]

def both_hit(t, f): return t >= THRESH_TURN and f >= THRESH_FEE
rows_sorted = sorted(rows, key=lambda r: (0 if both_hit(r[3], r[4]) else 1, -r[3]))

def cell(val, hit, suffix=""):
    return f'<td class="num{" hit" if hit else ""}">{val}{suffix}</td>'

trs = []
for name, branch, accts, turn, fee in rows_sorted:
    flag = ' class="watch"' if both_hit(turn, fee) else ""
    trs.append(
        f"<tr{flag}>"
        f"<td class='name'>{name}</td>"
        f"<td class='branch'>{branch}</td>"
        f"<td class='num'>{accts}</td>"
        f"{cell(turn, turn >= THRESH_TURN)}"
        f"{cell(fee, fee >= THRESH_FEE, '%')}"
        "</tr>"
    )
tbody = "\n".join(trs)
n_hit = sum(1 for r in rows if both_hit(r[3], r[4]))

html = f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="UTF-8">
<title>取引レビュー — 回転売買の確認対象</title>
<style>
  /* token・質感は ivy view-style.css の canonical に揃える(肌色紙・横罫のみ・状態色は token)。
     背景色のリテラル直書きは禁止 ── 全て :root に集約する(ivy reference/design.md 2026-07-10)。 */
  :root {{
    --ink:#1a1c23; --muted:#596270; --faint:#8a919c;
    --line:#d8c8ab; --bg:#ede1cc; --card:#fdf9f0; --panel:rgba(216,200,171,.18);
    --accent:#4c6ef5; --ok:#16a34a; --warn:#d97706; --danger:#dc2626;
    --mono:ui-monospace,"SF Mono",Menlo,monospace;
    --hit-bg:rgba(220,38,38,.10);   /* 該当(danger)セルの地 */
    --watch-bg:rgba(220,38,38,.05); /* 該当行の淡い地 */
  }}
  * {{ box-sizing:border-box; }}
  body {{ font-family:-apple-system,BlinkMacSystemFont,"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif;
          color:var(--ink); margin:0; background:var(--bg); font-size:15px; line-height:1.75;
          -webkit-font-smoothing:antialiased; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:28px 32px;
           max-width:760px; margin:48px auto; box-shadow:0 1px 2px rgba(18,24,40,.05); }}
  h1 {{ font-size:20px; font-weight:700; line-height:1.35; margin:0 0 4px; }}
  .lede {{ color:var(--muted); margin:0 0 22px; font-size:13.5px; line-height:1.6; }}
  /* 表: 横罫のみ(全張り格子は出さない ── ivy design.md)。数値右・等幅数字は維持 */
  table {{ border-collapse:collapse; width:100%; font-size:13.5px; }}
  thead th {{ background:none; color:var(--muted); font-weight:700; font-size:12.5px; letter-spacing:.4px;
              padding:8px 12px; text-align:right; border-bottom:2px solid var(--ink); }}
  thead th.l {{ text-align:left; }}
  tbody td {{ padding:8px 12px; text-align:right; border-bottom:1px solid var(--line); vertical-align:top; }}
  tbody td.name {{ text-align:left; font-weight:700; }}
  tbody td.branch {{ text-align:left; color:var(--muted); }}
  tbody td.num {{ font-variant-numeric:tabular-nums; }}
  tbody tr.watch {{ background:var(--watch-bg); }}
  /* 該当セル: 地+文字色+太字+左ラインの多重符号化 ── モノクロ印刷で色が落ちても該当が読める */
  tbody td.hit {{ background:var(--hit-bg); color:var(--danger); font-weight:700;
                  box-shadow:inset 3px 0 0 var(--danger); }}
  .note {{ color:var(--muted); font-size:12.5px; margin-top:16px; }}
  @media print {{ body {{ background:#fff; }}
                  .card {{ border:0; box-shadow:none; margin:0; }}
                  tbody td.hit,tbody tr.watch {{ -webkit-print-color-adjust:exact; print-color-adjust:exact; }} }}
</style></head>
<body>
<div class="card">
<h1>取引レビュー — 回転売買の確認対象</h1>
<p class="lede">回転率と手数料化率の両方が高い担当を上に。色のセルが基準超え、両方が色＝確認対象({n_hit}名)。</p>
<table>
  <thead><tr>
    <th class="l">担当</th><th class="l">部店</th><th>口座数</th>
    <th>年間回転率</th><th>手数料化率</th>
  </tr></thead>
  <tbody>
{tbody}
  </tbody>
</table>
<p class="note">回転率 {THRESH_TURN} 以上・手数料化率 {THRESH_FEE}% 以上で着色。</p>
</div>
</body></html>"""

import os
out = os.path.join(os.path.dirname(__file__), "..", "templates", "template.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(html)
print(f"wrote {os.path.normpath(out)} ({len(html)} bytes), 確認対象 {n_hit}名")
