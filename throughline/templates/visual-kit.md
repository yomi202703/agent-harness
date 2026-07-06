# visual-kit — 構造で見せるための部品箱（inline 前提・自己完結）

throughline 出力(logic view)と、刺しレイヤーを被せる成果物の両方が copy-inline する部品集。
2026-07-06 に lab_akatsuki の報告/図(勧誘理由の記録判定_{妥当性検証,ロジック図}_260707)から harvest。
「図は構造で・読ませる3スロット」(SKILL 出力節)を実装に落とすための道具で、丸コピーでなく必要な部品だけ取る。

規律(絶対):
- 外部依存ゼロ・単一HTML。ここの CSS/JS は `<style>`/`<script>` に inline する ── リンクした .css/.js は file:// で開けず違反。
- 数字は必ずソースから機械算出して焼く(手書きの数値を置かない)。列挙は意味でグループ分け、並列は縦並列(`/`で潰さない)。
- 刺しレイヤー(note-layer)を被せる時は「localhost 配信時だけ起動・file://と印刷では不可視」を保つ ── 出荷物の見た目を汚さない。canonical 実装は `templates/logic.html` の2つの `<script>`(逐語ブロックの Cmd+S 保存＋要素クリックの刺し)。

---

## 色トークン(:root)

```css
:root{
  --navy:#1A237E; --navy2:#283593; --ink:#1f2330; --muted:#5b6172;
  --line:#e3e6ee; --bg:#eef0f6; --card:#fff;
  --green:#2e7d57; --amber:#c77700; --red:#b3253e;
}
```

font-family は `-apple-system,"Hiragino Kaku Gothic ProN","Yu Gothic","Meiryo",sans-serif`。
ヘッダは navy 地・白文字、見出し h2 は navy 色に navy2 の下線。

---

## 1. 貫く一文 / 結論カード(スロット1)

ページ頭に「この仕組みは結局何をする1本か」。断定は緑カード、限界は琥珀カード。

```css
.lead{font-size:15px;color:#3a3f45;margin:10px 0 16px}
.okbox{background:#eaf6ee;border:1px solid #b6dec6;border-radius:10px;padding:13px 16px;margin:14px 0;font-size:14px}
.warnbox{background:#fff6e6;border:1px solid #f0d9a8;border-radius:10px;padding:13px 16px;margin:14px 0;font-size:14px}
.note{font-size:12.5px;color:var(--muted);margin-top:8px}
```

## 2. チップ(意味を運ぶピル・汎用の箱にしない)

```css
.chip{display:inline-block;font-size:11px;font-weight:700;border-radius:7px;padding:1px 8px}
.chip.hot{background:#fdecef;color:var(--red);border:1px solid #f2c4cd}    /* 要注意・違反寄り */
.chip.cool{background:#e8f1fb;color:#1c4fae;border:1px solid #c4d8f0}      /* 参考・新規・リンク変化 */
.chip.warn{background:#fff6e6;color:var(--amber);border:1px solid #f0d9a8} /* 前回選別済み・注記 */
```

## 3. 数字ファネル / 縦並列リスト(列挙は縦で・「/」で潰さない)

段が分岐するなら縦並列リスト(vlist)、絞り込みの流量ならファネル。3層目は左インデント。

```css
.funnel{display:flex;flex-wrap:wrap;gap:10px;align-items:stretch;margin:14px 0}
.fbox{flex:1;min-width:120px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 10px;text-align:center}
.fbox .big{font-size:26px;font-weight:800;color:var(--navy2)} .fbox.hot .big{color:var(--red)}
.fbox .lab{font-size:12px;color:var(--muted);margin-top:5px}
.vlist{margin:10px 0;max-width:560px}
.vrow{display:flex;justify-content:space-between;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:9px;padding:7px 14px;margin:5px 0 5px 26px}
.vrow.vhead{margin-left:0;background:#f2f5f8;font-weight:700}
.vrow.lv3{margin-left:60px}  /* 「あり」の内訳などの3層目 */
.vrow .vn{font-size:18px;font-weight:800;color:var(--navy2)} .vrow.hot .vn{color:var(--red)}
```

## 4. 原文を折り畳む表(一本トレースの器・スロット3)

列は絞る(口座/主体/原文…)。原文セルは常時表示で潰れないよう広く取り、長文はセル内 `<details>` で。
理由・根拠は `<mark>` でハイライト。日付など従属情報は `.mini` で小さく同居。

```css
table.k{width:100%;border-collapse:collapse;font-size:13px;background:var(--card);margin:.6em 0}
table.k th,table.k td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
table.k th{background:var(--navy2);color:#fff;font-weight:600;font-size:12.5px;white-space:nowrap}
table.k td.gen{width:72%;line-height:1.75}   /* 原文セルは広く */
.mini{font-size:11px;color:var(--muted);margin-bottom:2px}
mark{background:#ffe08a;padding:0 2px;border-radius:3px}
details>summary{cursor:pointer;font-size:12.5px;color:var(--navy2);font-weight:700;user-select:none}
```

## 5. 問いと答え(Q&A履歴・消さずに残す=教える散文)

刺しの問いはこの緑カードに回答つきで積む。

```html
<div class="okbox" data-k="QA-1" style="background:#eef6f1">
  <b>Q.</b> (owner の問い・逐語) <br><b>A.</b> (回答=そのまま「教える散文」になる)
</div>
```

## 6. 背景トグル(設計why・可視の機能説明とは別物)

`<details>` 素の畳み(JS不要・既定閉)。「過去にこう決めたから今こう」だけに付ける。

```css
details.why>summary{cursor:pointer;font-size:11.5px;font-weight:700;color:var(--navy2);list-style:none}
details.why>summary::before{content:"▸ 背景"} details.why[open]>summary::before{content:"▾ 背景"}
details.why .wb{font-size:12px;color:#3a3f45;margin-top:6px;line-height:1.55}
```

---

## 7. 構造図(inline SVG・文字チップの積み上げに逃げない)

流れ/パイプラインは inline SVG のレーン+箱+ラベル付き矢印にする。生成スクリプトが
「箱の語・矢印の動詞・数値・座標」を吐けば毎回同じに焼ける＝再生成と構造は両立する。
中心にある成果物はその1個を大きく据え、帰還はループごとに戻り弧で描く(固定4段に流し込まない)。

各ノードには機能オリエンテーション1行(スロット2)を添える ── 「これは何をする / 無いと何が壊れる」。
背景トグル(設計why)とは別・可視・機能の役。

Python 側の最小ヘルパ(座標は生成側が持つ・手描きしない):

```python
def box(x, y, w, h, title, sub="", fill="#fff", stroke="#283593", big=None, bigcol="#283593"):
    t = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>',
         f'<text x="{x+w/2}" y="{y+22}" text-anchor="middle" font-size="13" font-weight="700" fill="#1f2330">{title}</text>']
    if sub:  # 機能オリエンテーション1行(muted)
        t.append(f'<text x="{x+w/2}" y="{y+40}" text-anchor="middle" font-size="11" fill="#5b6172">{sub}</text>')
    if big is not None:
        t.append(f'<text x="{x+w/2}" y="{y+h-12}" text-anchor="middle" font-size="20" font-weight="800" fill="{bigcol}">{big}</text>')
    return "".join(t)

def arrow(x1, y1, x2, y2, label="", curve=0):  # curve>0 で戻り弧
    mid = f'Q {(x1+x2)/2} {(y1+y2)/2 - curve} ' if curve else ""
    d = f'M {x1} {y1} {mid}{x2} {y2}' if curve else f'M {x1} {y1} L {x2} {y2}'
    s = f'<path d="{d}" fill="none" stroke="#5b6172" stroke-width="1.6" marker-end="url(#ar)"/>'
    if label:
        s += f'<text x="{(x1+x2)/2}" y="{(y1+y2)/2 - (curve+8 if curve else 6)}" text-anchor="middle" font-size="12" fill="#5b6172">{label}</text>'
    return s
# <defs><marker id="ar" markerWidth="9" markerHeight="9" refX="7" refY="4.5" orient="auto">
#   <path d="M0,0 L8,4.5 L0,9 z" fill="#5b6172"/></marker></defs>
```

SVG ルート: `<svg viewBox="0 0 W H" style="width:100%;height:auto;background:#fff;border:1px solid #e3e6ee;border-radius:12px">`。
数値を持つ箱(件数など)は `big=` に機械算出値を入れて焼く。

---

## 8. 刺しレイヤーを成果物に被せる(見た目不変)

出荷物(成果物HTML)を `.lavish/` から symlink 配信し、note-layer を inline する。invariants:
- `<style>` に `@media print{.anno-ui,.send,.strike-save,.sfree,.sfree-h{display:none!important}}` を必ず入れる。
- JS は `if (location.protocol !== 'http:' && location.protocol !== 'https:') return;` で file:// を弾く。
- 刺したい要素に `data-k="..."`(接触ID等の安定キー)を振る ── 並べ替えに耐える。
- `<main data-strikes=".lavish/<slug>.strikes.md">`。空 strikes ファイルを同時に作り、送信で起きる watcher を張る。
- 成果物の「真実」は生成スクリプト+データ+オーナー裁定の定数(除外/グルーピング/逐語上書き)。裁定は定数に畳んで冪等に焼き直す ── view≠真実は同型。

canonical な note-layer script 2本は `templates/logic.html` からそのまま持つ(新実装を書かない=分岐防止)。
