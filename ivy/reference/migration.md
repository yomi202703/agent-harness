# 不整合更新 — 旧様式 view の移行手順

logic genre は 2026-07-07 に抽象ダイアグラム様式(旧 throughline 由来)から報告様式へ転換した。まだ古い様式で焼かれている logic view が他 repo に残る。全部を一斉に焼き直さず、過渡期の様式不整合は許容する(owner「不整合にはなるが過渡期として耐えるべき」)。この .md は、触る番が来た view を1枚ずつ移す手順。

## 何が変わったか
- 旧: 縦一列の流れ図・ノードと矢印・ピン注釈(templates/logic.html の抽象図)。
- 新: 一見性の報告資料 ── navy ヘッダ + 見出しセクション + 大きな数字 + callout + 表(見本 .ivy/logic-ivy.html)。方法論は reference/logic-genre.md。

## 1枚を移す手順
1. 見本 .ivy/logic-ivy.html をコピーし、対象の中身(見出し・流れの箱・一本トレース・callout)に差し替える。CSS と末尾の刺し層 script は触らない。
2. `<main data-strikes="...">` を対象 view の repo ルート相対 strikes に合わせ、空 strikes ファイルを用意する(無いと /file 404 で poll が立たない)。
3. 逐語ブロック・鮮度ハッシュ・日付・刺し層 gen の機械焼き直しは `python3 scripts/rebake.py <view.html>`。rebake は stamp/rev/pr が無い view でも刺し層だけ焼き直して通る。
4. 焼き上げ確認(3点検証)は reference/poll-mechanism.md。

## やらないこと
- 旧様式 view を一括変換するスクリプトは作らない(中身の書き換えは LLM の仕事・rebake は部品だけ)。
- live view のファイル名(logic-ivy・decision-ivy-dogfooding 等)は識別子なので改名しない。新規 view から命名規則 `<repo>-<genre>-<yyyymmdd>` を適用。
