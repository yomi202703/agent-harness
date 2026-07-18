# 不整合更新 — 旧様式 view の移行手順

logic genre は 2026-07-07 に抽象ダイアグラム様式(旧 throughline 由来)から報告様式へ転換した。まだ古い様式で焼かれている logic view が他 repo に残る。全部を一斉に焼き直さず、過渡期の様式不整合は許容する(owner「不整合にはなるが過渡期として耐えるべき」)。この .md は、触る番が来た view を1枚ずつ移す手順。

## 何が変わったか
- 旧: 縦一列の流れ図・ノードと矢印・ピン注釈(旧 templates/logic.html の抽象図)。初代の濃紺報告様式(navy ヘッダ)も 2026-07-10 に退役した ── 移行先は常に現行見本。
- 新: 一見性の読める資料 ── editorial(白シート・文字階層・kicker/lead/sec/callout・見本 templates/view-editorial.html。会議用は view-deck.html)。中身の契約は reference/strike-mechanism.md、様式・部品・禁則は reference/design.md + house style。

## 1枚を移す手順
1. 見本 templates/view-editorial.html(会議用は view-deck.html)をコピーし、対象の中身(見出し・流れのステップ・一本トレース・callout)に差し替える。CSS の token/部品と末尾の刺し層 script は触らない。
2. `<main data-strikes="...">` を対象 view の repo ルート相対 strikes に合わせ、空 strikes ファイルを用意する(無いと /file 404 で刺しが焼けない)。
3. 逐語ブロック・鮮度ハッシュ・日付・刺し層 gen の機械焼き直しは `python3 ~/Projects/ivy/scripts/rebake.py <view.html>`。rebake は stamp/rev/pr が無い view でも刺し層だけ焼き直して通る。この時「YYYY-MM-DD 時点」は据え置かれる ── 日付が進むのは rebake が実際にデータを読み直した時(逐語ブロックあり、または data-hash-src あり)だけで、読み直していない view の日付は最後に本当にデータを見た日のまま残るのが真実。据え置きは stdout に出るので、古い日付を手で書き換えない。
4. 焼き上げ確認(3点検証)は reference/strike-mechanism.md。

## やらないこと
- 旧様式 view を一括変換するスクリプトは作らない(中身の書き換えは LLM の仕事・rebake は部品だけ)。
- live view のファイル名(logic-ivy 等)は識別子なので改名しない。新規 view から命名規則 `<repo>-<genre>-<yyyymmdd>` を適用。(decision-ivy-dogfooding は grill html 撤去 2026-07-14 で narrative/ へ凍結済み。)
