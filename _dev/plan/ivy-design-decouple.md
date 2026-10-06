# plan: retire ivy の baking 層(ivy を純 viewer に・design/ へ一本化)

実行済み(2026-07-19・ivy commit e2bb697・yolo)。全 Phase 完走・gate 6段 green・viewer 検証済み。

grill: `_dev/archive/grill/ivy-design-decouple.md`(決着済み)。Q1=(b) 全部畳む。
実行先は agent-harness でなく ivy repo(`~/Projects/ivy`)。この plan doc は agent-harness に残す。

## 目的(生む、目に見える変化)
- design の正が `design/tokens.css`(agent-harness)の1つになり、ivy 側の二重 palette が消える。
- ivy は純粋な viewer(serve/save/scan + 検索/wikilink/favorites/差し)に戻る。split 以降未使用の baking 層とその gate 維持コストが消える。
- logic/explainer は今後 `design/templates/explainer.html`(自己完結)で焼く。personal-ops report は必要時に design/ テンプレで起こす(常設 baker を持たない)。

## 触ってはいけない線(検証済みの viewer 資産)
- viewer 本体に触れない: `templates/ivy-serve.py`・`workbench.html`・`strike-layer.js`・`monaco-loader.js`。差し(annotation)は ivy-serve.py が配信時に strike-layer.js を注入する viewer 機能で、rebake/view-style とは独立(確認済み ── ivy-serve は view-style を参照しない)。strike-layer.js / monaco-loader.js は baking 層でなく viewer 資産、削除しない。
- narrative/ は凍結・触らない。`.ivy/` の既存 baked view(logic-*.html 等)も削除しない ── view-style はインライン済み、strike は配信時注入なので、baking 層を消しても表示・差しとも動く。ただし今後 re-bake はできない(凍結スナップショット扱い)。
- personal-ops(agent-harness)は ivy baker を叩いていない(確認済み)── 多repo 破壊なし。
- 削除は ivy repo の git 追跡ファイル。commit は ivy 側。

## 受け入れ基準(目に見える形)
- ivy から baking 層が消えている: `scripts/rebake.py`・`templates/view-style.css`・`view-editorial.html`・`view-deck.html`・`view-rules.json`・`scripts/{stream_view,selfmodel_view,attention_view}.py` が無い。
- `.ivy/gate.sh` から baking 5段(rebake_lint_fake / rebake_date_fake / stream_view_repro / attention_view_repro / selfmodel_repro)と対応 test file が消え、残る段(residue_lint / search / title_home / favorites / wikilink / sqlite)が全て green。
- `ivy-serve.py` が起動し、narrative の1枚と `.ivy/` の logic view が開けて差しも出る(viewer 無傷)。
- ivy repo に「消したファイルへの live 宙吊り参照」ゼロ(git grep・narrative/decisions の史実は append-only ゆえ対象外)。
- agent-harness の design/ は変更なし。ivy decisions に1本 + STATUS 更新。

## 段階

### Phase 0: 依存の最終 grep(削除前)
- すること: ivy repo で削除対象ファイル名を全 git grep。live code / TODO / STATUS / foundation からの参照ゼロを確認。`.ivy/` baked view が台帳から名指しされていないかも(rika-chan scar「view を消す前に git grep」)。
- 失敗時の代替: 生きた参照が出たら、その参照側を先に処理してから削除。narrative/decisions の史実参照は触らない。

### Phase 1: safety commit(ivy repo)
- すること: ivy repo が clean か確認、未 commit があれば checkpoint commit。leak hooks が通ること。
- 失敗時の代替: 未 commit の owner WIP があれば混ぜず、owner に確認してから。

### Phase 2: gate.sh から baking 5段 + test file を外す
- すること: `.ivy/gate.sh` の line 5 から `rebake_lint_fake` / `rebake_date_fake` / `stream_view_repro` / `attention_view_repro` / `selfmodel_repro` を除去。対応 test(`tests/rebake_lint_fake.ts`・`rebake_date_fake.ts`・`stream_view_repro.py`・`attention_view_repro.py`・`selfmodel_repro.py`)を削除。gate を走らせ残る段 green。
- 失敗時の代替: 残る段(residue_lint 等)が rebake ユーティリティを import していたら、その import を先に切る(baking 依存でなければ無いはず)。

### Phase 3: baking 層のファイル削除
- すること: `git rm` ── `scripts/stream_view.py` `scripts/selfmodel_view.py` `scripts/attention_view.py` `scripts/rebake.py` `templates/view-style.css` `templates/view-editorial.html` `templates/view-deck.html` `templates/view-rules.json`。
- 失敗時の代替: 削除で宙吊りが出たら Phase 0 の grep 漏れ。1ファイルずつ戻して切り直す。

### Phase 4: 宙吊り掃除 + viewer 検証
- すること: git grep で消したファイル名の live 参照ゼロを再確認。`ivy-serve.py` を起動し、narrative 1枚 + `.ivy/` logic view を開いて表示 + 差し pill が出るのを確認。gate 全段 green。
- 失敗時の代替: 宙吊りが残る箇所は即修正でなく surface(owner 裁定)。viewer が壊れたら Phase 1 の commit へ revert。

### Phase 5: 台帳
- すること: ivy decisions に1本(baking 層 retire・design/ へ一本化・ivy=純 viewer)+ STATUS 更新 + CLAUDE.md/architecture.md に baking 記述があれば現況化。agent-harness 側: `_dev/archive/decisions/2026-07-19-tastemaker-adoption.md` の「ivy コピーは冗長」行を append で訂正・本 plan へ結線、rika-chan MEMORY の Ivy 節を「baking 層 retire 済み」に。
- 失敗時の代替: なし(一本道)。

## 任意の後続(この plan の外・別途)
- design/ テンプレに空の `<!-- ivy:strike-layer -->` マーカーを入れて ivy で差せるようにする(配信時注入・baking 層に依存しない viewer 連携)。要否は使ってみてから。

## 元に戻せるか
- 全て ivy repo の git 追跡ファイル削除/編集 ── Phase 1 の safety commit を種に revert 可。viewer に触れないので外向き/不可逆操作なし。
