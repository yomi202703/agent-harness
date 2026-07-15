# design — 読む面の様式ハーネス(4層)

view を焼く agent が毎回ゼロから見た目を発明し、owner が毎回同じ指摘を繰り返す ── その修正ループを機構で止める。層は4つ、それぞれ置き場がある(導入 2026-07-10・decisions 同日):

- 制約層 = `templates/view-style.css`(token+部品 kit)と2枚の template(`templates/view-editorial.html` / `templates/view-deck.html`)。新規 view は必ずどちらかのコピーから始める ── 素の HTML から書き起こさない。bespoke CSS はページ固有レイアウトだけ。
- コンテキスト層 = この file。焼く前に「原則」と「禁則」を読む。
- 検証層 = `scripts/rebake.py` の様式 lint(`<main data-style=…>` を宣言した view のみ・旧様式 view は黙って通る)。detector は機械可読な禁則 registry `templates/view-rules.json`(id/category/severity/detector/alternative)から読む ── error は焼いた上で exit 1、warn は注意を出して通す。
- フィードバック層 = 見た目への owner の刺しを直したら、同じ commit で禁則を1行足す(個別の直しで終わらせず般化する。追記のみ・消さない)。二段: detector で機械化できる刺しは `view-rules.json` に detector 1件も足す(検証層が自動で捕まえる)。散文でしか表せない審美(diagram 様式・箱スープ・官公庁様式 等)はこの file の台帳に散文で残す。判断の分け目は「モデルが賢くなっても要る機械的 gate か」── Yes だけが registry へ。

## template の使い分け

- editorial(view-editorial.html)── 読んで確認する資料。logic 確認・仕組みの説明・review の verdict 一覧。白いシート・文字階層・余白。
- deck(view-deck.html)── 会議で配る・映す資料。1画面=1主張・大数字・印刷で1節=1ページ。
- 迷ったら editorial。深い内容を deck に詰めない ── 節を割るか editorial にする。
- 幅の使い分け: 散文が主役の view は読める列幅(シート 880px)・表や一覧が主役の view は幅を活かす(max-width を張らず左右 padding だけ ── 広いペインで両サイドを余らせない。owner 刺し 2026-07-10)。

## 原則

- 内容ブロックは地に直置きしない ── steps/tiles/kpi/callout/trace/pr は全て枠付き(--panel 地+--line 実線)。散文と見出しはシートが枠。階層は「文字サイズ」と「枠」の両方で立てる(owner 刺し 2026-07-10 ×2「枠が見えない」「枠がないのが気になる・背景直書き NG」── 当初の箱ダイエット方針は owner が撤回させた)。
- 背景色をリテラルで直書きしない ── 枠付き区画の地は必ず token(--panel)経由。token に無い色が要る時は token を足してから使う。
- 遠目で飛び込む要素は1画面に1つ(大見出し・大数字・リード文のどれか)。全部を強調すると何も立たない。
- 1 view に accent は1色(token の --accent)。他の色(ok/warn/danger)は状態にだけ意味を持たせ、飾りに使わない。
- 入り切らない時は、文字を小さくせず、省くか割る(スケールの床は token 表: 本文15/二次13/コード12.5/床12)。
- 散文の語は一般語だけ(logic-genre の内部語ゼロ規律)。逐語プロンプトブロック(.pr)だけが例外。

## 禁則(蓄積・追記のみ ── owner の刺しの般化)

- 2026-07-07 抽象 node/矢印ダイアグラム(小さい文字・規則的な箱と辺)を焼かない(owner「価値を感じない・MTG 資料のような一見性特化を」)。
- 2026-07-07 比喩・言い換え(「窓」「刺し」等)を人向け散文に出さない。
- 2026-07-07 脚注・凡例・メタ説明(「これは何々の説明です」)・畳みバナー・太字乱用を置かない。
- 2026-07-09 小さい文字(12.5px 未満)・淡い色(--faint)に情報を載せない(owner 案A 採用時の矯正)。
- 2026-07-10 濃紺バナー+h2 全幅下線の官公庁報告様式を新規に焼かない ── editorial/deck へ(owner「非常にダサい」)。
- 2026-07-10 箱スープ(全要素を角丸ボーダー箱で並べる)をしない ── 階層が消える(owner「一見性がない」)。
- 2026-07-10 全張り格子の表を読む面に出さない ── 横罫のみ(kit の table 既定)。
- 2026-07-10 真っ白(#fff 系)の大面を読む面の地にしない ── 肌色系の紙地(token の bg/card が真実。owner「白色ベースは見づらい。肌色あたりが良い」)。chrome(workbench)は 案A の冷色のまま ── 紙(読む面)と道具(chrome)は意図的に別調。
- 2026-07-10 地の色を変えたら枠の視認性を同時に検算する ── card と bg の明度差・line と bg のコントラストが枠の認識を担保する(warm 化初版で近すぎて owner「枠が認識しづらい」── card/bg/line の三点セットで調整する)。
- 2026-07-10 内容ブロックを地に直置きしない・背景色のリテラル直書き禁止(--panel 経由)── steps も枠付きに(owner「ここらへんに枠がない・背景直書き NG」。同日の「箱を持つ部品は3つだけ」の精密化はこれで上書き ── 枠は例外でなく既定)。
- 2026-07-10 地は白に近い灰色(bg #e9ebee / card #f8f9fb / line #ccd2da)── 同日の肌色紙はこれで撤回(owner「背景が一生肌色。白に近い灰色の方が良い」)。真っ白 #fff の大面禁止と枠の三点検算はそのまま生きる。色の好みは1日で2転した ── 地の色は暫定と扱い、変える時は token 3点+panel を一括で。
- 2026-07-11 上記「背景直書き NG」「真っ白 #fff の大面禁止」を機械化(COLOR_NO_LITERAL・severity=warn)── page CSS の background/color/border 等に #hex・rgb()・hsl() を直書きすると注意を出す(var()・box-shadow は対象外)。既存 live view 3枚に latent な background:#fff を検出済み(warn ゆえ焼きは止めない・token 化は追って)。melta-ui(AI-Ready DS)の rules.json パターンを ivy idiom へ翻訳した反映。詳細 = `templates/view-rules.json`。
