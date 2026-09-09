# herdr-ops skill 実装計画 ── 監査履歴

plan 本体: `_dev/plan/herdr-ops-skill.md`。1 行 = 1 往復(検査役 / runtime / 所見数 / 何を直したか)。世代の境目を `──` で示す。収束 = 同じ席の検査役が 1 round で全員 `findings: []`。raw の所見と disposition は `~/.claude/seats-rounds/` の ledger。

## frame(grill、2026-09-09)

- slot table `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-w8T-p1/state.json`。18 問すべて disposition 済、gate 通過。
- draft は grill の前に書かれていたので、frame 確定後に 2 点を改稿: global md は「4 行に縮める」→「herdr の言及を零にする」(owner 逐語「globalにはherdrへの言及なしでOK」)、done_criteria を slot の逐語に差し替え。
- frame_doubt seat(coldread、slot table を見せずに said + R3 + SUMMARY + global CLAUDE.md + registry から再構成): 結果は下の行。

## 自己監査(seats 投入前、2026-09-09)

- coverage: 4 slot の各文を phase に対応付け。「新規タブ」→ Global Constraints + Phase 1 spawn。「pane の中でだけ」→ `require_herdr_env`。「委譲は grok」→ `flags.py`。「計測値だけ」→ Global Constraints 1 行目。out_of_scope 5 項目 → Global Constraints と「採らなかった案」。done_criteria 4 項目 → 完了条件表。
- interface: `herdr pane process-info` の呼び方を positional から `--pane <id>` に訂正(live で exit 2 を確認)。`foreground_processes[].name/argv0` の形は自 pane で実測。
- validation: `harnessctl audit` の行形式 `target=<t> name=<n> status=ok-link` を実測し、P2-AUDIT-OK を件数 2 の等値比較に変更。TODO 行は `- P<n>: herdr-ops: ` 接頭辞で数える形に変更(他 session の herdr 行に動かされない)。
- placeholder scan: 禁止句なし。
- 289 行、5 phase(Phase 0 は完了済みの確認のみ)。
- frame_doubt(coldread、grok-4.6、`_dev/plan/herdr-ops-skill.frame-doubt/g1/00-coldread.json`): outcome の live-only 3 名(`skills/herdr-ops/SKILL.md` `~/.claude/skills/herdr-ops` `SKILL.md`)のみ差分。この 3 名は `set --ask` が産んだ q1–q3 で仮説として owner に出し、said #8「OK」で resolved(ledger に記録)。seat は said だけを読むので「OK」から名前を復元できない。constraint / out_of_scope / done_criteria は差分なし。seat の done_criteria 再構成も「global に herdr への言及がない」を含み、owner 逐語 #9 と一致。frame は保つ。

## seats 第 1 世代(coldread / assumption / attacker / citation、grok-4.6 --effort high)

- round 1 count: `seats-rounds herdr-ops-skill-b7e53ae0 round 1: 73 findings (coldread=26, assumption=20, attacker=18, citation=9), 73 without disposition — NOT ZERO. DO NOT STOP`
- 処置: folded 71、refuted 2、owner 0。
  - refuted r1-assumption-14(process-info の positional は clap の「unexpected argument」だという主張)── 0.9.0 で 2 回計測、`unknown option: w8T:p1` exit 2。
  - refuted r1-attacker-1(空の tests でも `OK` が出る)── Python 3.14.6 で `NO TESTS RAN`。件数 gate も併せて残す。
- 主な fold(plan の変更): Phase 2/4 の Produces から「CLAUDE.md の Herdr 節 4 行」「path を指す」を削除(out_of_scope と矛盾していた)/ Phase 0 の pin 書き換え・n=5 を廃し frame の穴として escalation / Phase 3 の fail-forward を廃し 3/3 まで Phase 4 に進まない / `hold_too_short` 60000 を廃し `subagents: true` は idle/done 無視 / `flags.grok_args` を R3 §2 の実測 argv(`--always-approve` + 12 deny)+ house 4 deny = 16 に / `cleanup.py` は tab list を前後に読み `already_gone` / `refused_self` / `leftover` を返す(`tab_not_found` の推測を除去)/ leftover_tabs を「ledger の tab_id が残っているか」に(他 session の tab を数えない)/ grok-manual の編集を Phase 4 から外し TODO (f) に / 必須 test を 33 件に列挙 / 契約表に result 列 / 一次資料に 2026-09-09 の live JSON 4 file(`agent get` 正常・不在、`tab list`、`process-info`)を追加 / Validation の判定を強化(validate は `VALID 1 skills` 完全一致、flags は import して検査、guard は file ごと、decisions は question 行で特定、TODO は trigger 逐語 6 本、porcelain は path ごと、realpath 比較、install log 捕捉)/ 引用の是正(sha の出典 skill-vs-report.md:3、§9 表 7 行、R3 冒頭 5 行目、REPORT.md:42 の launch_pending、Gaps 11 bullet、§1 本文 2 文、15000 と poll 500 は skill-shape の設計値)。
- 新規 evidence file: `_dev/plan/herdr-api-skill/research/probes-0.9.0/live/{agent-get-p1,agent-get-missing,tab-list-w8T,process-info-p1}-20260909.json`(この pane で取得、read-only command のみ)。
- round 2 count: `seats-rounds herdr-ops-skill-b7e53ae0 round 2: 15 findings (coldread=4, assumption=4, attacker=7, citation=0), 15 without disposition — NOT ZERO. DO NOT STOP`(citation は零。4 席とも resume、実費 $9.44、wall 21 分)
- 処置: folded 15、refuted 0、owner 0。round 1 の fold が開けた穴が主(9 件が round 1 の修正の取りこぼし)。
  - ledger に `workspace` と `created[].started` を追加。spawn は `tab create` 直後に `started: false` で追記し、agent start 失敗でも要素を残す(ledger に無い tab は誰も閉じられない、の穴)。
  - `agent get` を閉じた tab の agent に対して 2026-09-09 に 3 回計測(`live/agent-get-closed-20260909.json`): exit 1、`agent_not_found`。`agent_not_running` は `agent wait` の code だったので `get` の died 条件から外し、それ以外の code は `error`(test 1 件追加、合計 34)。
  - cleanup の `leftover` は close を試みた id だけ(`refused_self` 単独で exit 0)。hold 3 s を Phase 0 Produces から除去。spawn timeout の代替は retry 間隔を変えず同じ既定値でやり直す。
  - smoke は開始時に前回の ledger へ cleanup を掛けてから 3 つの run dir を作り直し、summary.json を消す。Validation は smoke の exit を捕捉(`SMOKE-EXIT-OK`)して P3-OK を gate、18 の `<script>.json` の存在(`P3-STEPS-OK`)、`len(made) >= 3`、両 test suite(`P3-*-TESTS-OK`)を追加。
  - P1 の grep guard は `scripts/*.py` が 8 file ある時だけ判定(`P1-FILES-OK`)、禁止文字列は comment も含む。P2 audit は install exit 0 を前提(`INSTALL-OK`)。P4 の registry.toml / STATUS は他 session で dirty なので `git diff HEAD` の追加行で判定。
- round 3 count: `seats-rounds herdr-ops-skill-b7e53ae0 round 3: 1 findings (coldread=0, assumption=0, attacker=1, citation=0), 1 without disposition — NOT ZERO. DO NOT STOP`(3 席が零。実費 $3.89、wall 7 分)
- 処置: folded 1。`P3-STEPS-OK` が file の存在だけを見ていたので、`<script>.json` の形を定めて 18 file の exit 0 と result の中身(spawn の id が ledger と一致、cleanup の closed に ledger の tab、leftover 空 など)を parse で判定する形に。
- round 4: `seats-rounds herdr-ops-skill-b7e53ae0 round 4: 1 findings (coldread=0, assumption=1, attacker=0, citation=0), 1 without disposition — NOT ZERO. DO NOT STOP`。3 席が零。実費 $1.64、wall 5 分。folded 1: wait_report の `report` 値と smoke の相対 `--out` が噛み合わず P3-STEPS-OK が誤判定しうる → `--report` は絶対 path 必須(exit 2 `report_not_absolute`)、`report` は逐語保存、`smoke_live.py` は `<out>` を `os.path.abspath` 化。tests 34→35。refuted 0。
- round 5: `seats-rounds herdr-ops-skill-b7e53ae0 round 5: 0 findings from all 4 seats (coldread=0, assumption=0, attacker=0, citation=0) — converged`。4 席とも零。実費 $1.87、wall 6 分。generation 1 はここで閉じる(round 1→5: 73→15→1→1→0、refuted 2、owner split 0)。
- 受理: 2026-09-09、owner「足さなくていいや. 他はplan全て確認し、問題ないです」。起動の仕方(`/herdr-ops <task>`)を SKILL.md に足す提案は owner が不要と判断。plan は generation 1 収束時の内容のまま受理。実行は未開始、commit 無し。
