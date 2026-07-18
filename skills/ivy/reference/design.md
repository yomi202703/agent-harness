# design — 読む面の様式ハーネス(4層)

視覚 house style の一次ソースは `harness/global/reference/visual-design.md`(surface 非依存の原則＋禁則台帳)。この file はそれを ivy の読む面に**焼き込む機構**(4層ハーネス)と、ivy 固有の enactment(token・rebake・view-rules.json 連携)だけを持つ。原則そのものは重ねて書かない ── house style を読んでから、ここで ivy への束ね方を読む。

view を焼く agent が毎回ゼロから見た目を発明し、owner が毎回同じ指摘を繰り返す ── その修正ループを機構で止める。層は4つ、それぞれ置き場がある(導入 2026-07-10・decisions 同日):

- 制約層 = `~/Projects/ivy/templates/view-style.css`(token+部品 kit)と2枚の template(`~/Projects/ivy/templates/view-editorial.html` / `view-deck.html`)。新規 view は必ずどちらかのコピーから始める ── 素の HTML から書き起こさない。bespoke CSS はページ固有レイアウトだけ。
- コンテキスト層 = house style(`harness/global/reference/visual-design.md`)＋この file。焼く前に原則と禁則を house style で読み、ivy 固有の束ね方をここで読む。
- 検証層 = `~/Projects/ivy/scripts/rebake.py` の様式 lint(`<main data-style=…>` を宣言した view のみ・旧様式 view は黙って通る)。detector は機械可読な禁則 registry `~/Projects/ivy/templates/view-rules.json`(id/category/severity/detector/alternative)から読む ── error は焼いた上で exit 1、warn は注意を出して通す。
- フィードバック層 = 見た目への owner の刺しを直したら、散文の般化は house style の台帳へ1行足す(追記のみ・消さない)。detector で機械化できる刺しは、あわせて `view-rules.json` に detector 1件を足す(検証層が自動で捕まえる)。散文でしか表せない審美は house style 側に残る ── 判断の分け目は「モデルが賢くなっても要る機械的 gate か」。Yes だけが ivy の registry へ、それ以外は house style の散文台帳へ。

## template の使い分け

- editorial(view-editorial.html)── 読んで確認する資料。logic 確認・仕組みの説明・review の verdict 一覧。白いシート・文字階層・余白。
- deck(view-deck.html)── 会議で配る・映す資料。1画面=1主張・大数字・印刷で1節=1ページ。
- 迷ったら editorial。深い内容を deck に詰めない ── 節を割るか editorial にする。
- 幅の使い分け: 散文が主役の view は読める列幅(シート 880px)・表や一覧が主役の view は幅を活かす(max-width を張らず左右 padding だけ ── 広いペインで両サイドを余らせない。owner 刺し 2026-07-10)。

## ivy への束ね方(house style の token バインド)

house style の原則を ivy の token/kit に落とした所だけをここに残す(原則の再掲はしない ── visual-design.md が真実):

- 「枠付き区画」= ivy では kit 部品 steps/tiles/kpi/callout/trace/pr が全て `--panel` 地＋`--line` 実線を持つ。散文と見出しはシートが枠。階層は文字サイズと枠の両方で立てる(owner 刺し 2026-07-10 ×2「枠が見えない」「背景直書き NG」── 当初の箱ダイエット方針は撤回された)。
- 「背景リテラル禁止」= ivy では枠付き区画の地は必ず `--panel` 経由。token に無い色が要る時は token を足してから使う。
- スケールの床(ivy token 表): 本文15 / 二次13 / コード12.5 / 床12。「入り切らない時は小さくせず省くか割る」の床はこれ。
- accent は token の `--accent` 1色。状態色は `--ok/--warn/--danger`。

## 禁則(ivy 固有のみ ── 汎用の台帳は house style へ)

汎用の禁則(抽象図・比喩・脚注/畳みバナー・極小文字/淡色・官公庁様式・箱スープ・全張り格子表・真っ白な大面)は `harness/global/reference/visual-design.md` の台帳が真実。ここには ivy の token/rebake に縛られる分だけ残す:

- 2026-07-10 真っ白(#fff 系)の大面を読む面の地にしない ── ivy の地は token の bg/card が真実。chrome(workbench)は 案A の冷色のまま ── 紙(読む面)と道具(chrome)は意図的に別調。
- 2026-07-10 地の色を変えたら枠の視認性を同時に検算する ── card と bg の明度差・line と bg のコントラストが枠の認識を担保する(card/bg/line の三点セットで調整する)。
- 2026-07-10 地は白に近い灰色(bg #e9ebee / card #f8f9fb / line #ccd2da)── 同日の肌色紙はこれで撤回(owner「背景が一生肌色。白に近い灰色の方が良い」)。色の好みは1日で2転した ── 地の色は暫定と扱い、変える時は token 3点+panel を一括で。
- 2026-07-11 「背景直書き NG」「真っ白 #fff の大面禁止」を機械化(COLOR_NO_LITERAL・severity=warn)── page CSS の background/color/border 等に #hex・rgb()・hsl() を直書きすると注意を出す(var()・box-shadow は対象外)。melta-ui(AI-Ready DS)の rules.json パターンを ivy idiom へ翻訳した反映。詳細 = `~/Projects/ivy/templates/view-rules.json`。
