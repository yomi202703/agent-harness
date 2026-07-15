# rebake の marker regex が CSS コメント内の閉じ文字列で早期終了し、二重焼きで view を壊す

- 発見: 2026-07-10(デザインハーネス導入の rebake 実射で lint が検出)
- 症状: `python3 scripts/rebake.py <view>` を2回以上通すと、view-style マーカーの中身が壊れる ──
  canonical CSS の尾部+`</style>`+実閉じマーカーが marker の外に取り残され、:root token 定義が
  ページ CSS 側に漏れる(様式 lint が「canonical token の :root 再定義」として検出した)。
- 根因: step 5 の非貪欲 regex `<!-- ivy:view-style -->.*?<!-- /ivy:view-style -->` が、
  view-style.css 自身のヘッダコメントに書かれていた逐語の閉じマーカー文字列
  (「各 view は <!-- ivy:view-style --> ... <!-- /ivy:view-style --> マーカーへ」)で早期終了する。
  1回目の焼き(空マーカーへの注入)は無事、2回目(既に CSS が入った状態)で opener→コメント内closer
  までしか置換されず尾部が漏れる。
- 修正(2026-07-10 同 commit):
  1. 根治 ── view-style.css のコメントから逐語マーカー文字列を除去(「ivy:view-style マーカー(開き/閉じの HTML コメント対)へ」に言い換え)。
  2. 防御 ── rebake step 4/5 と lint の除外 regex の閉じを行頭 anchor(`^<!-- /ivy:... -->` + re.M)に。
     中身のコメントに閉じ文字列が現れても、行頭に単独で立つ実閉じまで食む。
- 教訓(scar): インライン展開マーカーの canonical ファイル自身に、マーカーの逐語文字列をコメントとして
  書かない。マーカー対を regex で畳む時は閉じを行頭 anchor にする。strike-layer.js は逐語閉じを
  持っていなかったため無事(開き文字列のみ)。
- 併記(同日発見の別件): step 2 鮮度ハッシュの regex が `<div class="stamp" data-hash-src=` 限定で、
  既存 view の実態(`<main data-hash-src=`)では一度も発火せず rev が空のままだった。
  `data-hash-src="…"` の最初の出現を採る形に緩めて実動化(000000000000 を種に置けば置換が回る)。
- 併記2(同日・同クラス3件目): step 0 の strikes 保証 regex が `<main data-strikes=` 直結で、
  data-style 等の属性が先に付く新様式 main に不発 → 新規 view の空 strikes が作られず
  poll が「⚠ strikes 404」で死ぬ(owner スクショで発覚・logic-ade)。`<main[^>]*\bdata-strikes=` に緩めた。
  教訓の般化: rebake の錨 regex は「属性の順・コメント内の逐語」という実 HTML の揺れに耐える形で書く。
