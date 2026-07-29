# 継続的な自己改善と定期質問

## 目的

既存の personal-ops の観察・提案機構を、改善が滞留しない閉ループにする。安全で元に戻せる変更は自動適用して報告し、人の判断が必要な変更だけを Codex から質問する。

## Global Constraints

- Hermes Agent は一次実装の比較材料に限定し、依存、vendor、runtime install を agent-harness に追加しない。
- `stream` の idea を自動で project に昇格させず、task や commitment を暗黙に作らない。
- 自動適用できるのは、正本 repo 内の管理対象 skill に対する、baseline hash が一致し、既存の validation と test を通り、backup から rollback できる変更だけとする。
- 外部送信、credential、private data、個人像の断定、task/commitment 作成、履歴削除、管理対象外 path、uncommitted change と重なる変更は事前質問へ送る。
- 自動適用は成功後に必ず報告する。検証失敗時は元へ戻し、失敗と rollback を報告する。
- 事前質問が必要な変更は、未回答の間は適用しない。人が承認したら同じ Codex task 内で直ちに baseline 再確認、適用、検証、記録まで閉じる。
- 同一 proposal の配信と適用は冪等にする。棄却は記録し、新しい独立証拠がない限り再提案しない。
- 既存の user-owned dirty worktree を上書き、stage、commit しない。対象 file に重なる変更があれば自動適用せず質問へ送る。
- 定期処理に候補がない場合は静かに終える。自由な振り返り質問だけは月1回行う。

## 触ってはいけない線

- 現在別 task が実装中の `stream` 日次レビュー chunk は、その task の fresh review と修正が完了するまで変更しない。
- live LaunchAgent、Codex automation、外部 task は、repo 内実装と検証が通る前に作成・更新しない。
- runtime skill を直接編集しない。正本を変更し、既存の transactional harness 経路で反映する。
- raw transcript、telemetry、private dataset を repo に保存しない。

## 受け入れ基準

- 既存 proposal を入力し、低リスクなら自動適用、要判断なら pending question、適用不能なら rollback/report へ決定論的に分岐する。
- 自動適用は baseline mismatch、dirty target、validation failure で fail closed する。
- applied、asked、observed、rejected、rolled_back の状態遷移が永続化され、同じ入力を再処理しても二重適用・二重質問しない。
- Codex の定期 task が、適用結果または判断質問を1件ずつ人へ届ける。
- 月1回の自由質問が、proposal の有無と独立して届く。
- 人が承認した pending proposal は同じ task 内で即時適用される。
- focused tests、personal-ops package suite、`skillctl validate --all`、親 repo test suite が成功し、独立 task review と whole-branch review が approve する。

## Task 1: 既存 stream 日次レビュー chunk を受け入れる

### すること

- 別 Codex task の fresh review、修正、回帰テスト、docs 同期が完了するまで writer を追加しない。
- 完了報告後、main が実 diff、変更 file、validation、未実施事項を直接読む。
- 共有 checkout の status と commit 境界を確定し、この計画の merge base を記録する。
- stream 日次レビューと self-harness 改善ループの責務境界を task brief に固定する。

### 確かめ方

- fresh reviewer の Critical/Important が0件である。
- package suite と親 validation が通っている。
- stream chunk が live install、自動適用、Codex 質問まで広げていない。

### うまくいかない時の代替

- review が再び不合格なら、元 task に全 finding を返して再reviewする。この計画の writer は出さない。
- 元 task が収束しない場合は、その task を止め、accepted commit より前を merge base として stream chunk 非依存の self-harness core だけを先に実装する。

## Task 2: 改善 proposal の安全分類と状態機械を実装する

### すること

- self-harness の proposal schema に、対象、変更種別、根拠、baseline、validation、risk reason、delivery state を持たせる。
- 自動適用可能条件を allowlist で決定し、未知の変更を安全側の質問へ送る。
- applied、asked、observed、rejected、rolled_back の遷移と dedup key を実装する。
- 既存 proposal を後方互換で読み、情報不足なら質問対象として扱う。
- test-first で baseline mismatch、dirty target、unknown action、重複入力、再提案抑止を証明する。

### 確かめ方

- focused tests が各分岐を実 file と一時 HOME で検証する。
- unknown proposal と user dirty file を自動適用しない。
- 同じ proposal の反復処理が no-op になる。

### うまくいかない時の代替

- 既存 `self_harness.py` が肥大化して責務を分離できない場合は、proposal policy/state を新しい小さな module に切り出し、CLI は薄い adapter にする。
- dirty 判定を file 単位で安全に証明できない場合は、第一版の自動適用を clean repo 全体に限定し、それ以外を質問へ送る。

## Task 3: 自動適用、即時承認適用、rollback、報告 artifact を閉じる

### すること

- Task 2 の判定結果から、低リスク proposal を baseline 再確認後に適用する executor を実装する。
- 既存 validation、backup、rollback を再利用し、失敗時は元 file を復元する。
- pending question に対する apply、observe、reject の応答 command を実装する。
- apply 応答は同一実行内で適用、検証、状態更新まで完了する。
- Codex が読む applied report と question artifact を、private local state にatomicに出力する。
- test-first でvalidation failure、rollback failureの安全な停止、二重承認、古いbaselineを検証する。

### 確かめ方

- 成功時は変更、validation evidence、backup、rollback id、報告が1つの状態として残る。
- 失敗時は target が元内容へ戻り、applied と記録されない。
- observe/reject は file を変更せず、再配信を止める。

### うまくいかない時の代替

- 即時 full validation が時間超過する場合は、focused validation 成功後に provisional apply とし、親 suite 失敗時に同一 task が rollback する二段階にする。
- rollback 自体を保証できない対象は自動適用 allowlist から外し、質問対象へ送る。

## Task 4: Codex 配信と月次質問を接続する

### すること

- repo 内に、Codex automation が実行する安定した command と中立な prompt contract を記述する。
- 日次 automation は既存の夜間処理後に新しい artifact を1件処理し、applied report または判断質問を表示する。候補なしは静かに終える。
- 月次 automation は、候補の有無と独立して「最近、直してほしい振る舞いはあるか」を尋ねる。
- main が Codex automation を live に作成し、重複 automation があれば更新する。
- canonical path を使い、旧 `~/Projects/personal-ops-skill` を参照する live scheduler を残さない。

### 確かめ方

- dry-run で applied、asked、no-op の3出力を確認する。
- live automation の project、schedule、prompt、status を再読して一致を確認する。
- test proposal 1件を end-to-end で処理し、二重配信されないことを確認する。

### うまくいかない時の代替

- Codex automation から local command を安定実行できない場合は、LaunchAgent が artifact を生成し、Codex automation は読取・質問・報告だけを担う二段構成にする。
- no-op task が UI の雑音になる場合は、日次を週次へ落とし、local evaluator の日次実行は維持する。

## Task 5: 統合検証、documentation、live reconciliation を完了する

### すること

- mechanism を説明する STATUS、TODO、decisions、skill reference、SETUP を現在形へ同期する。
- 旧 scheduler path と新 canonical path の重複、orphan LaunchAgent、重複 automation を監査する。
- transactional harness の dry-run、install、audit を必要範囲で実行し、runtime を正本へ一致させる。
- combined validation と whole-branch review を通す。

### 確かめ方

- focused tests、package suite、親 suite、`python3 scripts/skillctl.py validate --all` が成功する。
- runtime audit がcanonical sourceとの一致を報告する。
- live schedulerとCodex automationが各1系統だけ存在する。
- final reviewer がplan compliance、data safety、rollback、dedup、prompt neutralityをapproveする。

### うまくいかない時の代替

- live reconcile が protected state mismatch で止まる場合は mutation を中断し、`adopt-state --dry-run` の差分を確認してから正規の adopt/install 経路へ戻す。
- parent suite の unrelated failure は merge base でも再現を確認し、既存 failure と証明できた場合のみ記録してfocused acceptanceを続ける。新規 failure は担当 task をreopenする。
