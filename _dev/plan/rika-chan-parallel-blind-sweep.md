# rika-chan 並列 blind sweep 吸収計画

## 目的

cleanup-audit を独立 skill として復活させず、有用な不変条件を rika-chan に吸収する。総合保守走行の冒頭で並列・read-only の blind observation を行い、一次資料の判断と全変異は main に残す。

## 境界

- rika-chan は唯一の controller のままで、全体を subagent へ配らない。
- `/orchestrate` へ配れるのは、main が固定した決定的 inventory を読む researcher lane だけ。
- researcher は対象 repo も走行 ledger も編集しない。main が返却 evidence を保存し、引用元を開き直して裁定し、既存の固定順で逐次変異する。
- narrow pass は owner が `blind sweep` または `cleanup-audit` を明示した時だけ fan-out する。
- 独立した `cleanup-audit` skill や registry entry は作らない。

## Phase

### 1. 汎用 evidence state machine を先に作る

- target の tracked + untracked inventory と、各 object の content/symlink/mode manifest を一貫した snapshot として固定する。
- state は target worktree と git common directory の外へ、run ごとに一意に保存する。
- host/PID-aware token lock、atomic exclusive create、atomic update、破損時 fail-closed を備える。
- 保存物を cache として信用せず、load と各遷移で evidence DAG 全体を再検証する。

失敗時の代替: lock、snapshot、schema の単体 primitive を分離して受入し、rika 統合へ進まない。

### 2. 観測の evidence DAG を固定する

- full-inventory `stale-references` lane を必ず最初に走らせ、その完全な catalog hash に後続 lane を結び付ける。
- 後続 axis は repo skeleton から導き、各 file を included、reason 付き skipped、failed、unassigned のいずれかとして開示する。unassigned は clean を禁止する。
- 各laneは割当 file の完全一致、finding ID、occurrence evidence、stale catalog 全件の実質的 assessment を返す。
- raw finding と occurrence を、dismissed または promoted class のどちらかへ正確に1回だけ保存する。

失敗時の代替: lane 欠落、malformed、catalog 不一致、保存則違反を partial evidence として残し、clean を返さない。

### 3. class closure と global clean を分離する

- `fix` class は mechanism/query と現在の target manifest に結び付いた full-inventory zero-check で閉じる。
- failed zero-check は trusted state へ保存しない。
- `present` と `preserve` は open のままにする。
- lane empty、zero-check pass、class closed は局所状態として返し、`clean` は全lane・全synthesis・全class・現在 evidence を再検証した global finalization だけが返す。
- target が変わった場合、dismissed finding も含めて現在 evidence で再確認する。

失敗時の代替: class 単位の evidence は保持するが、global finalization を拒否する。

### 4. rika-chan へ統合する

- broad run の C0 前に blind observation を置く。
- main が全 evidence を開き直して裁定した後、C0、doc-sync、整合追従、残骸、到達性、残りの pass を従来の固定順で走らせる。
- 並列実行できない環境では、同じ inventory と ledger contract のまま main が lane を直列実行する。
- 返りに coverage、raw finding、class/adjudication、lane failure、zero-check、open class、global verdict を含める。

失敗時の代替: blind-sweep runtime だけを quarantine し、rika-chan の現行規律を変えない。

### 5. 検証と受入

- dirty file の再編集、inventory/content race、stale catalog 差し替え、missing/failed lane、coverage gap、malformed nested state、lock owner 生存、途中停止、dismissed-only target drift、複数 class の異なる snapshot を adversarial fixture で検証する。
- repository test suite、skill validator、diff check を通す。
- fresh reviewer の独立判定を受け、最大3 review round で承認されなければ quarantine する。
- 承認後だけ rika-chan と global maintenance dispatch を更新する。

## 現在の結果

- 2026-07-20 の最初の統合 prototype は3回の fresh review で REJECTED となり quarantine 済み。live skill、reference、runtime、registry には残していない。
- Phase 1 の汎用 evidence state machine は `scripts/evidence_state.py` と `tests/test_evidence_state.py` として単独受入済み。11 mutation を11件とも拒否することを確認した。
- Phase 2 の観測 evidence DAG は `scripts/observation_dag.py` と `tests/test_observation_dag.py` として単独受入済み。25 の adversarial fixture が pytest / unittest 両 runner で green、ガード15変異を15件とも捕捉。契約は synthesis の書き込み時点で強制され、満たせない run は partial evidence(catalog+reports)を保持したまま finalization に構造的に到達できない。
- Phase 3 の class closure と global clean 分離は `scripts/class_closure.py` と `tests/test_class_closure.py` として単独受入済み。18 fixture green・ガード11変異を11件とも捕捉。fix は当該 class の full-inventory zero-check(rerunnable query 必須・不合格は raise で不保存)を要求し、present/preserve は closure の `open` 宣言として残り、finalize がそれを読んで global verdict を拒否する。前 run の dismissed を新 run が再被覆したかを検証する `assert_prior_dismissals_covered` も同居。
- Phase 4 の配線は実装済み: rika-chan step 0.5(owner 名指し時のみ・C0 前)+ reference/blind-sweep.md + 薄い CLI `scripts/blind_sweep.py`(primitive の逐次呼び出しのみ・状態機械なし)+ 静かな run のための vacuous zero-check。e2e(2-run lifecycle・CLI smoke)green。
- dogfooding 済み(対象 skills/rika-chan・researcher lane 2+1 本): finding 7件 → memory-rot / extraction-residue を promote、6箇所を main が修正、第2走(serial fallback)が recheck → 空 catalog → vacuous → closure → global clean で完走。走行中に primitive が2回本物を捕まえた: lane の path 規約逸脱の拒否(lane 自身に再正規化させ main は evidence を編集しない)、main 自身の観測中 target 編集を G6 が finalize で拒否。
- Phase 5 完了: fresh reviewer(cold context・opus)が round 1 で APPROVED・blocking finding ゼロ。攻撃列6種(finding隠し・無検査fixed・vacuous短絡・catalog差し替え・観測中編集・dismissed埋め)を全て primitive が拒否することを独立確認。非阻害指摘2件は反映済み(pass doc の緩い trigger 文言を締めた)/記録済み(recheck は finalize の前提条件でなく main の手順に依る ── 下の Deferred)。blind sweep は以後、実行可能な pass として扱う。
- 現在の rika-chan は従来の単一context・固定順pipelineを走らせる。Phase 4 がfresh reviewerに承認されて配線されるまでは、blind sweepやcleanup-auditを実行したとは扱わない。

## 受入条件

- broad rika-chan run が、assigned、skipped、failed、unassigned、found、dismissed、promoted、fixed、preserved、rechecked を証明できる。
- lane report から finalization まで finding と occurrence が1件も消えない。
- 後続laneが stale finding の assessment を省略できない。
- missing、failed、malformed、finding-bearing、unassigned、open class、stale evidence のいずれかがある状態で global clean を返せない。
- researcher は read-only、main だけが既存固定順で判断と変異を行う。
