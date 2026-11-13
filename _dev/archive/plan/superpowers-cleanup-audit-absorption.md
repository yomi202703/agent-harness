# Superpowers / cleanup-audit 吸収計画

## 目的

- Superpowers と maul-team の cleanup-audit から、agent-harness にまだ無い失敗防止機構だけを既存 skill へ吸収する。
- `grill` の計画を cold-context の executor へ渡せる仕様にし、`orchestrate` の進捗・diff・検証証拠を会話 context から durable artifact へ移す。
- `rika-chan` の main-only 変異保守とは別に、whole-repo を独立観点で読む read-only `cleanup-audit` skill を追加する。

## 触ってはいけない線

- Superpowers の skill 群、常設 bootstrap、localhost server、worktree 方針、包装実装を vendoring しない。採るのは検証された不変条件だけ。
- `orchestrate` の breadth-only 委譲、typed structural leaf、重さ比例 review、main による判断を変えない。
- `grill` の build/defer/drop 関門、解釈数で問う規則、失敗時の代替、四役 governance を変えない。
- `rika-chan` を subagent 化せず、cleanup-audit に修正権限を与えない。
- 既存の未 commit `skills/teardown/scar-lexicon.txt` は触らない。

## 受け入れ基準

- `grill/reference/plan.md` が global constraints、task 間 interface、exact validation、placeholder/矛盾/scope/ambiguity の確定前監査を要求する。
- `orchestrate` が task の BASE、brief、worker report、review package、進捗 ledger を一意な run directory に保存し、compaction 後は ledger と git を正とする。
- reviewer は作業 tree、index、HEAD、branch を変更せず、依頼者の事前判定を受け入れず、`cannot verify` を欠陥と分離して返す。
- fixer/implementer の検証証拠は command、exit/result、対象 test を含み、bugfix は未改変 base の failing reproduction と修正後の同一 proof を持つ。
- `cleanup-audit` は stale-first、repo から導いた独立観点、run ごとの衝突しない report path、中央 dedupe、coverage failure、low-confidence 保持、defect-class 全 occurrence と zero-check を持つ。
- cleanup-audit の missing/failed lane は clean 扱いされず、診断と修正は別 run になる。
- registry、render、skill validation、全 unit test が通り、fresh reviewer が combined diff を承認する。

## 段階

### 1. 計画 portability を grill へ吸収

- すること: `skills/grill/reference/plan.md` に executor-facing plan contract と確定前 self-review を追加する。完全な code listing の強制は採らず、exact value、path、interface、validation と expected result を要求する。
- 確かめ方: plan の新節が placeholder、矛盾、scope、global constraints、task interface、validation、実装開始 gate をすべて扱い、既存の問い木・代替規則と重複しない。
- うまくいかない時の代替: 本文が肥大するなら `reference/plan-review.md` に分離し、plan.md は読込条件だけを持つ。

### 2. orchestrate の durable execution と review evidence gate

- すること: `skills/orchestrate/SKILL.md` と typed `implementer` / `reviewer` / `fixer` を更新する。run directory、task ledger、brief/report/diff package、BASE..HEAD、resume rule、review anti-bias、read-only git state、fix proof を契約化する。必要な機械処理だけ小さな script と test にする。
- 確かめ方: multi-commit task の差分が `HEAD~1` で欠落せず、完了 task は ledger から再 dispatch されず、reviewer の返りに spec/quality/cannot-verify が現れ、fix は対象 proof 無しで再reviewへ進めない。
- うまくいかない時の代替: helper script が orchestration より重くなるなら、run directory schema と command contract だけを残し、git の標準 command で artifact を作る。

### 3. read-only cleanup-audit skill

- すること: `skills/cleanup-audit/` を新設し registry に登録する。最初の stale catalog、repo skeleton から導く観点、独立 report、中央 synthesis、coverage manifest、class-stable finding identity、zero-check を定義する。固定 Maul Team 軸は例示に留める。
- 確かめ方: 二つの同時 run が同じ path を使わず、missing lane が failure として残り、同じ defect class の複数 occurrence が一件へ潰れず全部保持され、修正 command を実行しない。
- うまくいかない時の代替: 汎用 axis 自動導出が不安定なら、必須 skeleton scan と repo-derived axis proposal を main が確定してから dispatch する二段階にする。

### 4. 統合と受入

- すること: render、skill validate、unit test、source-only doctor を実行し、実 diff を fresh reviewer に渡す。指摘は fixer へ返し、再reviewする。最後に STATUS と decisions を現況化する。
- 確かめ方: generated Codex agents が canonical Claude agents と一致し、全 validation が green、fresh reviewer が APPROVED。
- うまくいかない時の代替: live installed surface の既存 drift は source failure と分離して報告し、この変更が生んだ drift だけを修正する。

## 実行結果

- 段階1は受入済み。`grill/reference/plan.md` に executor portability と settle 前の自己監査が入った。
- 段階2は3 review roundで未収束。stale lock 回復、package/review/complete の直列化、dirty worktree 拒否が残り、prototype は live skill から退避した。
- 段階3は3 review roundで未収束。lane finding と synthesis の全数対応、stale catalog 全 entry の評価、finding 境界と clean 宣言の排他、対象 repo 外の orchestrate artifact lane が残り、prototype は registry と live skill から退避した。
- 段階4のsource検証は、退避後に render check、29 skill validation、既存60 unit testがgreen。全task doneではないためcombined fresh reviewとinstallは行っていない。
