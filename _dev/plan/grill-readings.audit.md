# grill 読み一覧(readings) 実装計画 ── 監査履歴

plan 本体: `_dev/plan/grill-readings.md`。1 行 = 1 往復(検査役 / runtime / 所見数 / 何を直したか)。収束 = 同じ席の検査役が 1 round で全員 `findings: []`。raw の所見と disposition は `~/.claude/seats-rounds/grill-readings-80390a33/` の ledger。

## frame(grill、2026-09-17)

- slot table `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wA2-p1/state.json`。13 問すべて disposition 済(resolved 5、dropped 8)、gate 通過、breeder の最終 2 回は零。
- owner 逐語 11 件。置き場所(seats の新 seat ではなく regen 拡張)は #10「問題ないです」で確定。
- frame_doubt seat(coldread、grok-4.7、said 4 file を読ませ slot table は見せず、`_dev/plan/grill-readings.frame-doubt/g1/00-coldread.json`、$0.67): 4 slot とも live-only / seat-only の固有名なし、`frame-doubt: no live-only names`、exit 0。seat の再構成は constraint に「『最低 4 つで足りるか』は片方へ落とさない」を含む。live 表では q14 を owner の「ok」(#11)で範囲外に落としており、seat は said だけを読むので「ok」がどの仮説への ok かを復元できない。frame は保つ。

## 自己監査(seats 投入前、2026-09-18)

- coverage: 4 slot と台帳既定 q1〜q14 を「完了条件と slot の対応」表で Phase と token に対応付け。
- placeholder scan: 禁止句なし。
- interface: Phase 1 の `record_readings(path, born_from, items)` / `readings_block(entry)` を Phase 2 が同名で消費。hook の一行 `reading(last): ` と規則行を Phase 1 の test 名で固定。
- validation: `P1-HOOK-INDEPENDENT-OK` の ast 検査を `ImportFrom.module` も見る形に訂正。stdlib only を `P2-STDLIB-OK`(`sys.stdlib_module_names`、Python 3.14.7 で存在を確認)で機械判定に。check_decision_records は成功時に何も出さない(script は issue だけを stderr に出す)ので、`$UNIT` を名指す行が無いことで判定。
- 引用: regen.py の `SCHEMA` / `PROMPT` の行番号を実測に訂正(51 行目から / 73-89)。test_regen の既存 test 数を 10 に訂正。hook の注入量 1590 bytes は `render` 直接と hook 実行(bound session id)の 2 経路で一致。
- 348 行、4 phase。

## seats 第 1 世代(coldread / assumption / attacker / citation、grok-4.7 --effort high)

- 手順の注意: `rounds.py run` を `--state` 無しで呼ぶと、同じ cwd に登録済みの前の loop(`herdr-ops-skill-b7e53ae0`、converged)に解決され `loop is converged; nothing to run` exit 1 で何も走らない。この loop は `--state ~/.claude/seats-rounds/grill-readings-80390a33` を毎回付ける。
- round 1 count: `seats-rounds grill-readings-80390a33 round 1: 54 findings (coldread=13, assumption=14, attacker=15, citation=12), 54 without disposition — NOT ZERO. DO NOT STOP`(実費 $15.12、4 席の cost_usd の和)
- 処置: folded 53、refuted 1、owner 0。
  - refuted r1-attacker-9(`render_harness.py --check` は別 session の dirty な generated file で落ちる)── 2026-09-18 に dirty のまま exit 0 を計測。
  - 主な fold(plan の変更): frame の質問数を 15 に、台帳既定を 15 件すべて逐語で(q6 の「bare no moves you」、q9 の「frame-doubt が読める」を復元)/ q9 の frame-doubt 側は `frame_doubt.py diff` が印付き読みを slot ごとに出す形(seat の brief には渡さない)/ done_criteria の固定入力を「はい、ただ逆算的に作れるはず」の逐語に(test も Validation も)/ Phase 5 を追加(owner の生きたターンの観測、P5-LIVE-OK)/ dispatch B が読みを返さなければ commit しない(Escalation)/ `record_readings` に `said_index` 引数、typed answer は 0 / `readings` parser の形を明記(`--list` flag + `mark <k>`)/ `_readings_ok(None)` は真(`_said_ok` 流)/ 読みの検査を質問の記録より先にし、空なら何も書かず exit 1(再実行で台帳が二重にならない)/ `record` は list を返し main が印字 / hook の一行を質問より前に置く(clip は質問側)/ unittest の redirect を `> FILE 2>&1` に / exit code を rc 変数に取り token の条件に / Phase 4 の Validation ブロックが手順そのもの(実 dispatch はちょうど 2 回、`UNIT` はブロック内で導出、q id は `q add` の出力から取得、REGEN_* を unset)/ unit は staged にしてから checker(numeric gate は staged のみ)/ commit 検査は HEAD subject と committed set の完全一致(`cmp`)/ `skillctl validate grill grill-plan` を `VALID 2 skills` で完全一致(`--all` は他 skill が壊れていると JSON を出す)/ `**` 禁止を grill SKILL.md に限定(grill-plan の template は `**` を持つ)/ 引用の是正(regen.py 88 行目は ASCII ピリオド、6c5403d は最終変更 commit、JSON でない fixture は触らない、said #10 は regen も seats も名指していない、d-ah-20260909-001 の範囲、check_decision_records の baseline は今 exit 0、vet の message 形)。
- plan 348 行 → 398 行、4 phase → 5 phase。
- round 2 count: `seats-rounds grill-readings-80390a33 round 2: 7 findings (coldread=4, assumption=2, attacker=1, citation=0), 7 without disposition — NOT ZERO. DO NOT STOP`(4 席とも resume、実費 $16.31、citation は零)
- 処置: folded 7、refuted 0、owner 0。round 1 の fold(Phase 5 新設、unit を staged にして checker)が開けた穴が主。
  - Phase 5: entry の `said_index` は owner のターン後に読む said 件数 S に等しい(S+1 は誤り)。live 表の slug は pane 付きなので `HERDR_PANE_ID=wA2:p1` を export し、state file の存在を `P5-TABLE-OK` で確認。画面の観測は owner の言葉として `said` に残し token にしない(`P5-ENTRY-OK` は状態の半分だけ)。
  - Global Constraint の実 dispatch 回数に Phase 5 の 1 回(再実行 1 回まで)を加えた。
  - hook の一行の目印を `filled:`(未記入の表では出ない)から `Floor met` / `Floor not met` の行(常に出る)に。
  - unit を staged にすると `gate_metrics.py` の数値 gate(数字+単位に凍結日か n= が同じ段落に要る)が掛かる。plan の指示文にその規則と書き方(field に計測日を入れる、「2 倍」を「二重」と書く)を足した。
- round 3 count: `seats-rounds grill-readings-80390a33 round 3: 4 findings (coldread=1, assumption=1, attacker=1, citation=1), 4 without disposition — NOT ZERO. DO NOT STOP`(4 席とも resume、実費 $8.97)
- 処置: folded 4、refuted 0、owner 0。4 席が同じ一点を指した: round 2 の fold で plan に書いた数値 gate の規則が「凍結日 か n=」だったが、`gate_metrics.py` 67 行目は `qualified = bool(FREEZE.search(para)) and bool(SAMPLE.search(para))` で両方必須。2026-09-18 に `find_unqualified_claims` へ直接 6 段落を入れて計測(日付だけ → `no n in this paragraph`、`n=` だけ → `no freeze point`、両方 → 空、「二重」「二度」 → 空)。plan は「両方」に訂正し、例を `2026-09-18 計測、n=2` に、片方だけの書き方は無いと明記。
- round 4 count: `seats-rounds grill-readings-80390a33 round 4: 0 findings from all 4 seats (coldread=0, assumption=0, attacker=0, citation=0) — converged`(4 席とも resume、実費 $2.65)。第 1 世代の収束。4 round の実費合計 $43.05(15.12 + 16.31 + 8.97 + 2.65、いずれも SuperGrok pool の notional)。

## 第 2 波(outside、ChatGPT desktop app、2026-09-18)

- grill-plan の契約どおり、第 1 世代の収束後に `rounds.py add-seat --seat outside` で参加させた(brief: `_dev/plan/grill-readings.audit-briefs/outside.txt`、材料は 65 所見を席名を剥いで埋め込み、repo と plan は見せない)。収束済の loop は `run` を拒むので `rounds.py resume` で開き直してから round 5。
- round 5 count: `seats-rounds grill-readings-80390a33 round 5: 0 findings but holes ['assumption', 'attacker', 'outside'] — a hole is not zero. DO NOT STOP`(grok 4 席 $1.04、outside は費用なし)
- 穴の原因(3 つとも plan の欠陥ではなく機構):
  - `outside`: 返答は完全な JSON だったが、app の innerText が各 URL の直前で改行するため `"url":"` の直後に生の改行が入り、`chatgpt.py` の `extract_payload` が `no JSON object in reply` で落とした(chatgpt runtime を rounds loop で走らせた最初の実測)。返答本文は app の最終 turn から `ask.py` の `last_assistant_text` で読み出し `_dev/plan/grill-readings.audit-briefs/outside.reply.txt` に保存(7711 bytes)。
  - `assumption` / `attacker`: 収束後の再実行なので plan の diff が空(`(no change to the plan since your last read)`)、1 turn で `[]` を返し、grok.py の single-turn 判定で穴。round 4 の零(diff あり)が 4 席の収束。
- outside の中身(台帳には載らないので手で検分): 世界で確かめられる 9 件を confirmed(unittest は stderr、redirect は左から右、`sys.stdlib_module_names` は 3.10 から、Python 3.14.7 は 2026-08-05 release、git commit の pathspec、zsh は word-split しない、codex の model id、それぞれ公式 docs の URL 付き)。残りは not checkable(repo 内の事実)。contradicted 2 件:
  - 「`--json-schema` が tool を抑止する」に対し xAI の headless-mode guide(`docs/user-guide/14-headless-mode.md`)は full tool access と書く ── refuted。repo の主張は文書ではなく計測(grok-manual.md §4.6: 2026-08-24 に 1.0.5 で 10 回、2026-09-10 に 1.0.24 で 6 回中 3 回が tool 無し、d-ah-20260910-005)。plan は `--json-schema` を tool-free の regen にだけ使う(Global Constraint、manual 38 行目)ので影響なし。
  - 「BSD/macOS grep は `\|` を読まない」に対し Apple の re_format(7) と grep.c(REG_ENHANCED)を引く ── seat が正しい。2026-09-18 に `/usr/bin/grep`(BSD grep 2.6.0-FreeBSD)へ `printf 'a\nb\nc\n' | grep 'a\|b'` を 3 経路(直接 / `command grep` / `-G`)で入れ、いずれも 2 行。この主張は plan ではなく brief の例に置いたもので、出所は `~/.claude/skills/grill-plan/SKILL.md` 152 行目「Alternation is `grep -E`; BSD grep does not read `\|`」。plan は全箇所 `grep -E` なので変更なし。skill 側の文の是正は本 plan の外。
- 処置: loop は `rounds.py pause` で止め、理由を記録。第 1 世代の収束(round 4)が plan の監査結果、第 2 波は機構の穴として owner に報告。seats に持ち帰る 2 点: (1) chatgpt.py の `extract_payload` は文字列内の生改行(URL 直前)を修復してから parse する、(2) 収束後の add-seat は resume 席に空 diff を送り single-turn 穴を必ず作るので、第 2 波は rounds の外で dispatch するか resume 席を免除する。

## 受理(2026-09-18)

- owner は plan 全文のやさしい言い換えを読み、Global Constraint の「stdlib only」の理由を質問した上で「OK.全てのplanが問題ないでしょう」(said #12)。seats loop は理由を付けて close。実行はこの stage の外で、owner の指示で始める。

## 実装の検査(seats、2026-09-18、Phase 1〜3 の diff に対して)

owner の「実行して. あなたがオーケストラとして, /seats 形式で」を、executor が plan どおり自分で実装し各段階の成果に検査役を並べる読みで進めた。seat set: attacker / repro / assumption / reach(実装の既定 4 席)。第 1 dispatch(`seats-impl/g1`): assumption のみ着地(6 findings)、attacker / repro / reach は 1800 秒の timeout で穴。穴は同じ重さで再送せず、scope を関数名・fake 4 本・repo 横断 grep に絞った brief で第 2 dispatch(`seats-impl/g1b`): 3/3 着地、穴なし(seats の表示 cost $5.83、2026-09-18、n=3 席、SuperGrok pool で notional)。

処置(第一次資料は plan 本文と code):
- assumption #1〜#5(said_index の 1 始まり、mark が最新 entry のみ、opening regen に asked 行が無い、grill-plan の 1 文、`readings: []` は fallback しない): いずれも受理済 plan の Phase 1・2・3 の逐語仕様そのもの ── refuted(plan の設計)。
- assumption #6(said_index の test が said 1 件でしか検査していない): folded ── `test_regen_said_index_is_last_said_number`(said 3 件で said_index == 3、`--list` の `#1 said#3`)。
- attacker #1(`"readings": null` は validator を通り `load` の setdefault が残し、最初の `record_readings` が `None.append` で落ちる): confirmed、folded ── `load` が null を `[]` に置き換える。test `test_readings_null_key_loads_and_records`。
- attacker #2(reading に `grill-slots` を含む値が hook の block を閉じる): regen の vet は落とすが `record_readings` は通していた。folded ── `record_readings` が `set` と同じく `FORBIDDEN_TOKEN` を `ValueError` で拒否。test `test_record_readings_refuses_hook_token`。validator(`_readings_ok`)の規則は plan どおり変えない。
- attacker #3(slot 値が長いと reading 行と規則行が 4000 bytes の clip に掛かる): slot 値に byte 上限は無く(`cmd_set`)、その表では質問も既に切られる。plan は reading 行を Floor 行の直前と定め、slot 値の上限は plan の外 ── refuted(plan の範囲外、unit の unknown-then に clip 頻度を残す)。
- attacker #4(`readings mark 2 --list` が list して mark を書かない): folded ── flag と verb の併用は usage exit 2。test `test_readings_list_with_mark_is_usage`。
- repro #1(over 300 bytes の dropped 行が instance 超過でも reading を引用する): folded ── 超過した側を引用。
- repro #2(dedupe が内部の空白違いを別 instance と数える): plan は `instance.strip().casefold()` と定める ── refuted(plan の設計)。docstring の「whitespace-insensitive」が過大だったので文言を直した。
- repro #3(`readings: []` は fallback せず exit 1): plan Phase 2 の仕様(list なら primary 成功、空なら何も書かず exit 1、Phase 4 は再実行 1 回)── refuted。
- reach #1(grill-plan SKILL.md が commit に含まれない): pathspec に含まれる ── refuted(brief の読み違い)。
- reach #2 / #4(grill-plan の Input gate が `readings taken` 行に触れない、Invariant の「readings」語が CLI と紛れる): plan は grill-plan を 46 行目の 1 文以外触らないと定める ── refuted(plan の制約)。
- reach #3(d-ah-20260906-004 の「one line per slot」と diff の履歴行): ledger は append-only、新 unit の choice が履歴行を記す ── refuted(no change)。
- reach #5(docs/STATUS.md が旧 regen を記す): plan の Global Constraints で STATUS.md は触らない ── refuted。

folded 5 件(test 4 本を追加)、refuted 13 件。第 2 波(completeness / outside)は実装検査には回さない: 検査対象は diff で、世界に問う主張が無い。
