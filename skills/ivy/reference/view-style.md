# view-style — 読む面の canonical 様式

読む面(木/logic/review の view)の design token と基礎様式は `~/Projects/ivy/templates/view-style.css` が真実。
chrome(索引/workbench/刺し層)の 案A と同じ token 表・スケールを view 側に効かせるための単一ソース。
2026-07-10 から同ファイルが共有部品(kit: kicker/lead/sec/callout/steps/kpis/trace/pr/stamp)も供給する ──
部品の使い分け・原則・禁則台帳と template(editorial/deck)の選び方は reference/design.md(4層ハーネス)。

## 使い方(新規 view)
- `<head>` の先頭(bespoke `<style>` の前)にマーカーを置く:
  ```
  <!-- ivy:view-style -->
  <style></style>
  <!-- /ivy:view-style -->
  ```
- `python3 ~/Projects/ivy/scripts/rebake.py <view.html>` を通す。rebake の step 5 がマーカー内を
  `view-style.css` の今の中身(`<style>` 包み)で焼き直す(strike-layer と同型・手写しコピー禁止)。
  マーカーが無い view は黙って飛ばす。
- canonical はマーカーの位置で先頭に来る ── `:root` token と素の要素(body/見出し/a/code/pre/表/.sub)の
  基礎値だけを供給する。ページ側の明示指定は後に来るので勝つ。

## view が守ること
- token(色)は `view-style.css` が真実。view の bespoke `:root` で `--ink/--muted/--faint/--line/--bg/--card/--accent/--ok/--warn/--danger/--mono` を再定義しない
  ── canonical に譲る(再定義すると後勝ちで canonical を潰す)。ページ固有色(navy バナー・図の系統色など)だけ view が持つ。
- スケール(読む面): 本文15 / 二次13 / コード・パス12.5 / 床12 / 行間1.7〜1.8。12px 未満を新設しない。
- 重要情報を `--faint`(純装飾のみ)や 12.5px 未満に置かない。入り切らないなら小さくせず省くか改行する。
- dark mode は持たない ── canonical=chrome と同じ light 単一系(token 表に dark 値は無い)。

## token 表(読む面)
ink #1a1c23 / muted #596270(読ませる二次)/ faint #8a919c(装飾のみ)/ line #ccd2da /
bg #e9ebee / card #f8f9fb / panel rgba(96,110,130,.08) / accent #4c6ef5 / ok #16a34a / warn #d97706 / danger #dc2626 /
mono = ui-monospace,'SF Mono',Menlo,monospace。

由来: 案A を chrome だけでなく view にも反映+「小さい文字・淡い色をやめる」矯正(owner 2026-07-09)。
2026-07-10 に地の色が2転: 白→肌色紙(owner「白色ベースは見づらい」)→ 白に近い灰色(owner「背景が
一生肌色。白に近い灰色が良い」)。真っ白 #fff の大面禁止と枠の三点検算(card/bg/line)は色に依らず生きる。
文字・状態色は chrome(案A)と共通のまま(design.md)。
