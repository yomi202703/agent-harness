# grill 読み一覧(readings) 実装計画

**目的**: grill で owner が答えるたびに、その答えの読み方を外部 worker が列挙し、AI が黙って一つに決めた瞬間を owner がその場で見て検知できる一覧として返す。

**方式**: 既存の回答ごとの外部 worker(`skills/grill/scripts/regen.py`、grok-4.6 の一回 dispatch)に、質問の配列と並べて読みの配列を返させる。読みは状態ファイルに履歴として残り(`slots.py readings`)、regen の標準出力が「読み:」ブロックを印字し、main はそれを `Q:` の前に逐語で写す。読みが一つでも一行は必ず出す。二つ以上なら worker が最も妥当と置いた先頭に「← この読みで進める」の印が付き、AI は止まらずその読みの上で次の仮説に進む。hook は毎ターン、直前の印付き読み一行とこの規則を再注入する。

**入力 frame**: grill slot table(`~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wA2-p1/state.json`、2026-09-17、質問 15 件すべて disposition 済(resolved 5、dropped 10)、gate 通過)の 4 項目、逐語。

- outcome: owner の回答に複数の読みがある時、読みの一覧がそのターンで owner に表示され、人間が検知できる箇所になる。例: TDF の「はい、ただ逆算的に作れるはず」を入れると「資料が背骨」「資料から逆算して再構成」の二行が並んで見える
- constraint: 一覧が出ても AI は止まらず、一つの読みに「この読みで進める」と印を付けて次の仮説へ進む。owner は違う読みだと気づいた時だけ口を挟む。例: TDF なら「資料が背骨 ← この読みで進める」「資料から逆算して再構成」の二行のまま次の質問が来る
- out_of_scope: 読みの列挙を足すまでに限る。印を付けた読みが後で違った時の巻き戻し機構、一覧の行を否定する専用手段、質問文や計画本文の書き換えはやらない。例: 読みを間違えた時は次の返答に「違う、逆算で再構成の方」と書くだけで、専用コマンドは無い
- done_criteria: テストで TDF の「はい、ただ逆算的に作れるはず」を固定入力にして「資料が背骨」「資料から逆算して再構成」の二行が返り、生きた grill のターンで「ok」の直後に「読み: …」の一行が画面に出る。この二つを見たら終わり。例: この grill の続きで owner が答えた次のターンに一行が出れば二つ目の観測

台帳で settle した既定(slot 本文に無いが frame の一部)。以下は state.json の disposition note の逐語。owner の言葉で settle した行には said 番号を付す(said は `slots.py said --list` の順、#1〜#11):

- q1(resolved、said #5「OK」): 一覧は検知面。AI は一つの読みに印を付けて進み、owner は違う時だけ口を挟む
- q2(dropped): 既定: 読みは worker の言い換えで、各行にその読みが含意する例示を付ける。原文分割では「はい」一語の二読みを表せない
- q3(dropped): 既定: 一覧は読み一行ずつで、その回答のターンにだけ出る。計画を読む代わりに、回答直後の数行を見るだけで済む形
- q4(dropped): 既定: /grill 中の owner 回答に限る。skill の境界そのもの
- q5(resolved、said #8「ok」): 観測は二つ: 固定入力テストで二行、生きた grill ターンで一行
- q6(dropped): 既定: 巻き戻し機構は作らない。訂正は既存の「bare no moves you」で次の仮説に反映する
- q7(dropped): 既定: 読みの列挙を足すまで。質問文の短縮や計画本文の書き換えは外
- q8(dropped): 既定: 次の返答に「違う、こっち」と書けば足りる。said に記録され breeder が拾う。専用手段は作らない
- q9(resolved、said #6「ok」): 印を付けた読みは状態ファイルに履歴として残り grill-plan と frame-doubt が読める。owner には毎ターンその回の一覧だけ。履歴は said --list と同じく求められた時だけ表示
- q10(dropped): 既定: 質問の長さは変えない。一覧は Q: の前に別ブロックで置き、埋もれない
- q11(resolved、said #7「ok」): 読みが一つでも「読み: …」の一行は必ず出す。二つ以上の時だけ複数行
- q12(dropped): 既定: 印は二行以上の時だけ。一行なら印は冗長
- q13(dropped): 既定: 判定規則は worker への指示に一つだけ書く。読みが含意する例示が違う時だけ別の読みと数える。それ以外は worker 判断
- q14(resolved、said #11「ok」): 範囲外。今回の機能が出て履歴が溜まってから、別の grill で「使い道」の枠を最初の仮説にする
- q15(dropped): q14 で後回しと決まったので前提が消えた
- 置き場所: seats の新 seat ではなく、既存の回答ごとの外部 worker(regen.py)に読み一覧を返させる。session が「既存の回答ごとの外部 worker に読み一覧を返させる ← この読みで進める / seats の catalogue に新しい seat を切る」の二読みを示し、owner の said #10 の冒頭「問題ないです」がその返答。said #10 自体は regen も seats も名指していない。

## Global Constraints

- `skills/grill/scripts/` は stdlib only。新しい import を足さない(現状の `slots.py` 先頭 docstring「stdlib only」)。Python は 3.10 以上を前提にする(この machine は 3.14.7、2026-09-18 計測。`sys.stdlib_module_names` は 3.10 で入った)。
- 状態ファイルの `schema` は 2 のまま。`readings` は省略可能な新 key で、この key を持たない既存の表(schema 1 / 2)は今まで通り読める。
- `hook_slots.py` は `slots.py` を import しない(hook は skill の install 状態と独立に動く、`hook_slots.py` docstring)。`readings` の形の検査は両方に書き、同時に変える。
- 値は一行。読み(`reading`)と例示(`instance`)は各 300 bytes(UTF-8)以内、一 entry の項目数は 1 以上 5 以下。
- vendor pin は `regen.py` の dispatch site にのみ置く: `MODEL = "grok-4.6"`, `EFFORT = "high"`, fallback `CODEX_MODEL = "gpt-5.6-sol"`, `CODEX_EFFORT = "high"`。変えない。
- `--json-schema` は tool-free の worker(`--deny Bash`、`--disallowed-tools Agent`)だから使ってよい(grok-manual.md 38 行目「`--json-schema` stays right for tool-free jobs, and there `structuredOutput` is still the field to read」)。`--permission-mode` は渡さない。
- unittest は offline(`REGEN_FAKE_RESULT` / `REGEN_FAKE_CODEX_RESULT` / `REGEN_SHOW_DISPATCH`)。実 dispatch は Phase 4 の Validation ブロックの中の 2 回(そのブロックが手順そのもの。別に手で走らせない)と、Phase 5 の owner のターンの 1 回(出なければ再実行 1 回まで)。それ以外に regen.py を fake 無しで走らせない。実 dispatch の前に `REGEN_FAKE_RESULT` / `REGEN_FAKE_CODEX_RESULT` / `REGEN_SHOW_DISPATCH` を `unset` する。
- `skills/grill/SKILL.md` は英語、本文に `**` を置かない(d-ah-20260906-003 confirmation「grill SKILL.md body carries no `**`」)。`skills/grill-plan/SKILL.md` は Input gate に 1 文を挿入するだけで、他の行(template の `**` を含む)は触らない。script が owner に見せる文字列(`読み:`、`例:`、`← この読みで進める`)は日本語。
- 作業 tree には別 session の未 commit 変更がある(2026-09-18 時点 `git status --short` に `docs/STATUS.md`、`harness/generated/AGENTS.md`、`harness/global/CLAUDE.md`、`skills/chatgpt-app/scripts/*`、`skills/exsource/*` ほか)。commit は pathspec のみ。`git add -A` / `git add .` / `git commit -a` は使わない。`docs/STATUS.md` はこの plan では触らない。
- Fable agent を dispatch しない。編集は executor 自身が行う。
- 各 Phase の Validation は自分の命令で判定する(`&& echo TOKEN`)。読者が比較する出力を期待値にしない。exit code は変数に取って token の条件に入れる。
- unittest の出力は stderr に出る。log に取る時は `> FILE 2>&1` の順(`2>&1 > FILE` は stderr を端末に残す)。

## 採らなかった案

- seats の catalogue に新 seat を切って回答ごとに dispatch する ── session が示した二読みのうち regen 拡張を owner が said #10「問題ないです」で取った。seats の rounds 機構は worktree と disposition 台帳を伴い、成果物一つを何往復も監査する器で、回答ごとに回す形ではない(d-ah-20260906-004 も catalogue を増やさず既存 seat を流用した)。
- 読みだけを返す別 script(`readings.py`)で二重 dispatch ── 入力(表、said 全文、台帳、回答)は regen と同一で、費用が回答ごとに 2 倍になる。一回の dispatch で二つの配列を返させ、読みの質が弱いと measured されたら分ける(retrigger に記す)。
- 一覧を台帳の質問に変換し一ターン一つずつ聞く ── owner said #4「一覧として出す、の方が良いと思います。人間が検知できる箇所を増やすという意味でも」で退けた。
- 読みが一つのターンは何も出さない ── q11 で owner が「一行は必ず出す」を取った(said #7)。最初の懸念「暗黙的にこうだろう」が検知面に乗らないため。
- hook に読みの全履歴を毎ターン出す ── hook の文脈上限は `CONTEXT_CAP_BYTES = 4000`(`hook_slots.py` 36 行目)で、超過は 206-207 行目で黙って切られる。今の live 表(生きた質問 0)の注入は 1590 bytes(2026-09-18、`hook_slots.render` 直接と hook 実行の 2 経路で一致)。履歴は `readings --list`(q9)。hook は直前の印付き一行だけを、生きた質問より前に置く(切られるなら質問の側)。
- `CONTEXT_CAP_BYTES` を上げる ── hook が足すのは一行(最大 600 bytes 強)と規則一行で、置く位置を質問より前にすれば規則が切られることはない。
- 読み一覧を breeder の prompt に流し込む ── 印を付けた読みは session の選択であって owner の言葉ではない。breeder に渡すと session 自身の読みを追認する質問を産む。d-ah-20260909-001 は breeder の源を said 全文と定めた(記録が slot digest に勝つ)。読みを prompt に入れない判断はこの plan のもの。
- 「said → set → regen」の順を維持する ── digest(set)が読みを見る前に書かれると、印を付けた読みと slot 値が食い違いうる。順を「said → regen → set」に変え、set は印付き読みと一致させる。
- 仮説文を保存する新 field を足す ── `q set <id> asked <note>` は既に note を取る(`slots.py` `cmd_q_set`)。仮説文を asked の note に置けば worker は「ok」が何への ok かを台帳から読める。
- 巻き戻し機構、一覧の行を否定する専用コマンド ── out_of_scope(q6、q8)。訂正は次の返答の一言で、`said` に記録され breeder が拾う。`slots.py readings mark <k>` は session が自分の印を動かす道具で、owner が行を否定する手段ではない(owner 向けの手段は作らない)。
- `slots.render`(表の描画)に読み履歴を出す ── 表は frame の digest で、breeder の prompt にも入る。読みは別 command で出す。件数の一行(`readings: N entries on record`)だけ足す。
- 実 dispatch を unittest に入れる ── 非決定で、費用が掛かる。実 dispatch は Phase 4 で 2 回だけ行い、返った行数と本文を decisions unit に記す。
- frame_doubt seat の brief に読み履歴を渡す ── coldread の withhold は「how this came about, the decisions already taken」(d-ah-20260906-004)で、印付き読みは decisions taken そのもの。q9 の「frame-doubt が読める」は `frame_doubt.py diff` が履歴を読んで slot ごとに印付き読みを並べる形で満たし、seat には見せない。
- 読みが空の時に質問だけ台帳に書いて exit 1 ── 再実行で質問が二重に入る(`cmd_q_add` は id を増やすだけで重複を見ない)。読みの検査を先にし、空なら何も書かずに exit 1。

## 一次資料

- `skills/grill/scripts/regen.py`(最終変更 commit 6c5403d、HEAD は 1854bde): `SCHEMA`(51 行目から)、`PROMPT`(73-89 行目)、`build_prompt`、`payload_questions`、`vet`(`dropped: malformed item` は本文無し、`truncated to 5` は `dropped:` 接頭辞無し)、`record`(件数を返す)、`main`(413-415 行目 `written = record(vet(items))` / `if written == 0: print("bred nothing")`、389-393 行目 `REGEN_FAKE_RESULT` が set なら両 runtime を抑止)。88 行目「Reply ONLY with JSON matching the schema, with 0..5 questions.」(ASCII のピリオド)。
- `skills/grill/scripts/slots.py`: `SCHEMA = 2`、`Q_TEXT_MAX_BYTES = 500`(51 行目)、`SAID_MAX_BYTES = 4000`(61 行目)、`_questions_ok`(None は偽)、`_said_ok`(None は真、211-212 行目)、`load` / `save` / `fresh_state` / `said_corpus` / `render` / `question_line`(241-243 行目) / `cmd_q_add`(`q{n}` を stdout に出す、id は max+1) / `cmd_q_set`(note を取る) / `cmd_said`(`--list` flag、501-504 行目) / `q` の nested subparsers(513-525 行目)。
- `skills/grill/scripts/hook_slots.py`: `READ_SCHEMAS = (1, 2)`、`CONTEXT_CAP_BYTES = 4000`(36 行目)、`_questions_ok`(slots と重複、docstring「Change both together」)、`render`、`main`、206-207 行目で clip。
- `skills/grill/scripts/frame_doubt.py`: `cmd_diff` が live state を読み slot ごとに一行出す。brief は said と paths だけ(89-91 行目)。
- `skills/grill/scripts/tests/test_regen.py`: JSON の fake fixture は `{"questions": [...]}` の形。JSON でない fixture(155 行目 `"this is not json"`、162 行目 `"{not json"`)は error 経路のためのもので触らない。`test_regen_dispatch_shape`(144 行目)が 88 行目の文を逐語で assert。`test_regen_from_said_takes_the_owner_verbatim` は said「はい。ただ工程表は ppt で得たが、逆算的に作れるはず」を使う(done_criteria の固定入力「はい、ただ逆算的に作れるはず」とは別の文。新 test は done_criteria の文を使う)。
- `skills/grill/scripts/tests/test_slots.py`: `SlotEnv`(`GRILL_STATE_ROOT` を tmp に向け chdir)、`HookInjection`、`schema1_state`。
- `skills/grill/SKILL.md`(39 行): Invariants 10-21 行目、The turn 25-31 行目、Lifecycle。
- `skills/grill-plan/SKILL.md`: Input gate 46 行目に `said --list` の文。
- `harness/global/reference/grok-manual.md` 38 行目(`--json-schema` は tool-free のみ)。
- 決定: d-ah-20260906-003(said / set 拒否 / 例示 gate / --from-said)、d-ah-20260906-004(frame-doubt seat、coldread の withhold)、d-ah-20260909-001(breeder は said 全文を読む)。
- baseline(2026-09-18 計測): `python3 -m unittest discover -s skills/grill/scripts/tests` は 49 tests OK(discover の末尾 `Ran 49 tests` と `-v` の ` ... ok` 行数 49 の 2 経路で一致)。`python3 scripts/skillctl.py validate grill grill-plan` は `VALID 2 skills`(`validate --all` は他 skill が壊れていると JSON を出して exit 1 になるので名前指定で判定する)。`python3 scripts/check_decision_records.py` は exit 0(同日早くは別 session の relation file で exit 1 だったが、その session が直した後は通る。script は defect だけを stderr に出し、通れば無出力)。`python3 scripts/render_harness.py --check` は `harness/generated/AGENTS.md` が別 session で dirty のままでも exit 0。

## 用語

- entry: 一回の regen が産む読みの束。`{"ts", "said_index", "born_from", "items", "marked"}`。
- item: 一つの読み。`{"reading", "instance"}`。
- 読みブロック(readings block): entry を owner 向けに描いた行群。一 item なら一行、複数なら item ごとに一行で、`marked` の行の末尾にだけ ` ← この読みで進める`。

```
読み: 資料が背骨(例: 03-30 の予定表の行をそのまま工程の行にする) ← この読みで進める
読み: 資料から逆算して再構成(例: 予定表には無い業務フローの行を資料から起こす)
```

一 item の時:

```
読み: 一覧は検知面で AI は止まらない(例: 「OK」の直後に次の質問が来る)
```

行の形は `読み: {reading}(例: {instance})` で、`marked` の行にだけ ` ← この読みで進める` を付け、item が 1 つなら付けない(q12)。

### Phase 1: slots.py に readings の記録・表示・印、hook に一行注入、frame_doubt.py diff に履歴

**対象**:
- modify: `skills/grill/scripts/slots.py`
- modify: `skills/grill/scripts/hook_slots.py`
- modify: `skills/grill/scripts/frame_doubt.py`(`cmd_diff` の末尾に履歴の行を足すだけ)
- test: `skills/grill/scripts/tests/test_slots.py`(追記)、`skills/grill/scripts/tests/test_frame_doubt.py`(1 test 追記)

**Interfaces**:
- Consumes: 現行の状態ファイル(`schema` 2、`slots` / `questions` / `said`)。`said` は `[{"ts", "text"}]`、1 始まりの番号は `said --list` の表示と同じ(list の index + 1)。
- Produces(`slots.py`):
  - 定数 `READING_MAX_BYTES = 300`、`READINGS_MAX = 5`、`READING_MARK = " ← この読みで進める"`、`READING_PREFIX = "読み: "`。
  - 状態 key `readings`: list of entry。entry = `{"ts": "<%Y-%m-%dT%H:%M:%SZ>", "said_index": <int ≥ 0>, "born_from": <SLOT_NAMES の一つ>, "items": [{"reading": <str>, "instance": <str>}, ...(1..5)], "marked": <int 1..len(items)>}`。`said_index` は entry が読んだ `said` の 1 始まり番号。0 は「said 無し(typed answer)」。
  - `_readings_ok(readings: object) -> bool`: `None` は真(`_said_ok` と同じ扱い。`_questions_ok` は None を偽とするので、そちらは真似ない)。list でなければ偽。各 entry は dict、`ts` str、`said_index` は bool でない int かつ ≥ 0、`born_from` ∈ `SLOT_NAMES`、`items` は 1..5 個の dict で `reading` / `instance` とも空でない一行の str かつ各 ≤ 300 bytes、`marked` は bool でない int で 1..len(items)。
  - `load(path)` は `_readings_ok(data.get("readings"))` が偽なら `None` を返し、真なら `data.setdefault("readings", [])`。
  - `fresh_state(cwd)` は `"readings": []` を持つ。
  - `record_readings(path: Path, born_from: str, items: list[dict], said_index: int) -> dict`: `path` から `load` し直し(`None` または期限切れなら `ValueError("no live slot table")`)、`born_from` を検査、`items` を `_readings_ok` と同じ規則で検査、`said_index` は int ≥ 0(違反は `ValueError`、メッセージに違反項目)、entry を `{"ts": stamp(now_utc()), "said_index": said_index, "born_from": born_from, "items": items, "marked": 1}` として `state["readings"]` に append、`save`、entry を返す。
  - `readings_block(entry: dict) -> str`: 上の「用語」の形。行区切りは `\n`、末尾改行なし。
  - CLI `readings`: `p_r = sub.add_parser("readings")`、`p_r.add_argument("--list", action="store_true")`、`p_r.add_argument("verb", nargs="?", choices=("mark",))`、`p_r.add_argument("k", nargs="?", type=int)`、`p_r.set_defaults(func=cmd_readings)`。`cmd_readings`: `--list` なら entry ごとに見出し行 `#{n} said#{said_index} [{born_from}] {ts}`(n は 1 始まり)と読みブロックを stdout に印字、entry が無ければ `(no readings on record)` を stdout に出し exit 0。`verb == "mark"` かつ `k` あり: 最新 entry の `marked` を k に。entry 無しは stderr `no readings on record` exit 1、k が 1..len(items) の外は stderr `k out of range 1..{len}` exit 1、成功時は読みブロックを stdout に印字し exit 0。それ以外(flag も verb も無い、`mark` に k が無い)は stderr `usage: readings --list | readings mark <k>` exit 2。
  - `render(state)` の末尾(said の件数行の後)に `readings: {len} entries on record` を、entry が 1 つ以上ある時だけ足す。
- Produces(`hook_slots.py`):
  - `_readings_ok` を `slots.py` と同じ規則で複製(docstring に「Duplicated from slots._readings_ok ── change both together」)。
  - `main` の `readable` 判定に、schema 2 の時 `_readings_ok(state.get("readings"))` を加える。偽なら既存の `unreadable schema` の `systemMessage` 経路。
  - `render(state)`: `Floor met` / `Floor not met` の行(表が live なら常にどちらかが出る。`filled:` ブロックは slot が一つも埋まっていない表では出ないので目印にしない)の直前に、`readings` の最新 entry があれば 1 行 `reading(last): {items[marked-1].reading}(例: {instance})` を出し、item が 2 つ以上なら同じ行の末尾に ` ── {len-1} more: slots.py readings --list` を付ける。その次の行に規則 `After regen.py, copy its 読み block into the reply verbatim, before Q:. It asks nothing; the hypothesis stands on the marked reading.` を出す(entry の有無に関わらず、表が live なら毎ターン)。clip は `main` の 206-207 行目のままで、位置が質問より前なので切られるのは質問の側。
- Produces(`frame_doubt.py`): `cmd_diff` が slot 4 行を出した後、live state の `readings` を slot ごとに集め、entry があれば `readings taken [{slot}]: {marked reading}(said#{said_index})` を entry ごとに一行出す(印付き item だけ)。exit code の規則は変えない(live-only 名か missing で 1)。`readings` が無ければ行は出ない。

**Acceptance**:
- `readings` key の無い既存 state が今まで通り load / hook 注入される。
- `record_readings` が entry を書き、`readings --list` がブロックを出し、`mark` が印を動かし、範囲外と entry 無しが exit 1。
- hook が最新の印付き読み一行と規則一行を注入し、壊れた `readings` は `unreadable schema` として報告する。
- `frame_doubt.py diff` が印付き読みを slot ごとに出す。
- 追加 test(`test_slots.py`、`class ReadingsTests(SlotEnv)`)。必須 test 名:
  - `test_readings_absent_key_loads`(既存 fixture `schema1_state` と、schema 2 で `readings` 無しの state が load でき、hook が注入する)
  - `test_record_readings_persists_entry`(said 2 件の後に `said_index=2` で 2 item を記録 → `said_index == 2`、`marked == 1`、`ts` が `%Y-%m-%dT%H:%M:%SZ` で parse できる。`said_index=0` も記録できる)
  - `test_record_readings_rejects_bad_items`(空 reading、改行入り、301 bytes、6 items、0 items、`said_index=-1` がそれぞれ `ValueError`)
  - `test_readings_block_marks_only_when_plural`(1 item に `← この読みで進める` が無く、2 item で `marked` の行にだけある。`readings mark 2` の後は 2 行目にだけある)
  - `test_readings_list_and_mark_cli`(`readings --list` の見出し行 `#1 said#2 [outcome]`、`mark 9` exit 1 と `out of range 1..2`、entry 無しの `mark 1` exit 1、entry 無しの `--list` は `(no readings on record)` exit 0、引数無しは exit 2)
  - `test_hook_shows_last_marked_reading_and_rule`(hook の additionalContext に `reading(last): ` 行、`1 more: slots.py readings --list`、規則行 `copy its 読み block into the reply verbatim, before Q:` があり、`reading(last)` 行が最初の `- q` 行より前にある。entry 無しでも規則行はある)
  - `test_hook_reports_bad_readings`(`readings` に `marked: 0` の entry を書いた state で hook が `systemMessage` に `unreadable schema`)
- 追加 test(`test_frame_doubt.py`): `test_diff_lists_readings_taken`(entry 1 件を持つ state と 4 finding の seat result で `diff` の stdout に `readings taken [outcome]: ` 行がある)。

**Validation**:

```bash
cd ~/harness/agent-harness
L=$(mktemp); python3 -m unittest discover -s skills/grill/scripts/tests -v > $L 2>&1; rc=$?
[ "$rc" = "0" ] && tail -1 $L | grep -q '^OK' && echo P1-SUITE-OK
n=$(grep -E '^test_(readings_absent_key_loads|record_readings_persists_entry|record_readings_rejects_bad_items|readings_block_marks_only_when_plural|readings_list_and_mark_cli|hook_shows_last_marked_reading_and_rule|hook_reports_bad_readings|diff_lists_readings_taken) .* \.\.\. ok$' $L | wc -l | tr -d ' '); [ "$n" = "8" ] && echo P1-TESTS-OK
grep -q '^def _readings_ok' skills/grill/scripts/hook_slots.py && python3 -c "import ast,sys;t=ast.parse(open('skills/grill/scripts/hook_slots.py').read());mods=[a.name.split('.')[0] for n in ast.walk(t) if isinstance(n,ast.Import) for a in n.names]+[(n.module or '').split('.')[0] for n in ast.walk(t) if isinstance(n,ast.ImportFrom)];sys.exit(1 if 'slots' in mods else 0)" && echo P1-HOOK-INDEPENDENT-OK
python3 - <<'PYEOF' && echo P1-BLOCK-OK
import sys; sys.path.insert(0, "skills/grill/scripts"); import slots
one = {"ts": "2026-09-18T00:00:00Z", "said_index": 1, "born_from": "outcome", "items": [{"reading": "A", "instance": "a"}], "marked": 1}
two = {**one, "items": [{"reading": "A", "instance": "a"}, {"reading": "B", "instance": "b"}], "marked": 1}
assert slots.readings_block(one) == "読み: A(例: a)"
assert slots.readings_block(two) == "読み: A(例: a) ← この読みで進める\n読み: B(例: b)"
assert slots.readings_block({**two, "marked": 2}) == "読み: A(例: a)\n読み: B(例: b) ← この読みで進める"
assert slots._readings_ok(None) and slots._readings_ok([]) and slots._readings_ok([two])
assert not slots._readings_ok([{**two, "marked": 3}]) and not slots._readings_ok("x")
PYEOF
```

期待: `P1-SUITE-OK`、`P1-TESTS-OK`、`P1-HOOK-INDEPENDENT-OK`、`P1-BLOCK-OK` の 4 token がすべて出る。

**Escalation**: 無し。この Phase は git で戻せる編集だけ。

**うまくいかない時**:
- 既存 test が `readings` の追加で落ちる(`render` の行が増えて `assertEqual` の全文比較が壊れる等)なら、その test の期待値を新しい出力に合わせて直す。`assertIn` で書かれた test は触らない。
- `test_hook_reports_bad_readings` で hook が `systemMessage` を出さないなら、`readable` 判定が `readings` を見ていない。`hook_slots.main` の `readable` 式に `_readings_ok` を足す。
- `test_frame_doubt.py` の既存 fixture が `said` 無しで `diff` を呼んでいるなら、新 test は自前で `said` と `readings` を書いた state を用意する(既存 test は触らない)。

### Phase 2: regen.py が読みを返し、記録し、印字する

**対象**:
- modify: `skills/grill/scripts/regen.py`
- test: `skills/grill/scripts/tests/test_regen.py`(JSON の既存 fixture の更新と追記)

**Interfaces**:
- Consumes(Phase 1 から): `slots.record_readings(path, born_from, items, said_index)`、`slots.readings_block(entry)`、`slots.READING_MAX_BYTES`、`slots.READINGS_MAX`、`slots.state_path`、CLI `slots.py readings --list`(Validation で使う)。
- Produces:
  - `SCHEMA` に `"readings"` を追加: `{"type": "array", "minItems": 1, "maxItems": 5, "items": {"type": "object", "properties": {"reading": {"type": "string", "minLength": 1}, "instance": {"type": "string", "minLength": 1}}, "required": ["reading", "instance"], "additionalProperties": false}}`。`required` は `["questions", "readings"]`。
  - `PROMPT` の 87 行目(`Each bred question must be ...`)と 88 行目(`Reply ONLY ...`)の間に次の段落を挿入し、88 行目を `Reply ONLY with JSON matching the schema: 0..5 questions and 1..5 readings.` に置き換える。挿入する段落(逐語):

    ```
    Also list the READINGS of the answer just recorded: every way the owner's words can be taken, read against the record and the ledger (the question whose status is `asked` and its note are what the answer replies to). Two readings are different only when the concrete instance each implies differs; readings that imply the same instance are one reading. Order them by plausibility, most plausible first: the session proceeds on the first unless it re-marks. Always return at least one reading and at most five. Each reading is one line in the owner's language, at most 300 bytes of UTF-8; each instance is one line naming the row, column, file, screen or event that reading implies, at most 300 bytes. Do not restate the answer; name what it is taken to mean.
    ```

  - `payload_questions` はそのまま。`payload_readings(payload) -> list` を追加: `payload["readings"]` が list でなければ `RuntimeError("worker reply carries no readings")`。`run_grok`、`run_codex`、`fake_reply` は `(questions, readings)` のタプルを返す(両方をここで呼ぶ。どちらかが欠ければ `RuntimeError` → fallback 経路)。
  - `vet_readings(items: list) -> list[dict]`: stderr の書式は `dropped: <reason>: <text[:60]!r>`(reason: `malformed reading` / `not a single non-empty line` / `over 300 bytes` / `contains 'grill-slots'` / `same instance as an earlier reading`。同一判定は `instance.strip().casefold()`)。5 件超は `truncated to 5`(接頭辞無し、既存 `vet` と同じ)。
  - `record(items) -> list[str]`: 台帳に書けた行(`q{n} [{slot}] {text}`)の list を返す。印字はしない(現行は印字して件数を返す。`main` が印字する形に変える)。
  - `main` の dispatch 後の順序: (1) `kept = vet_readings(readings)`; 空なら stderr `no valid reading in the worker reply; nothing recorded, run regen again` を出し exit 1(台帳にも readings にも何も書かない)。(2) `lines = record(vet(questions))`。(3) `said_index = len(state["said"])` if `--from-said` else `0`; `entry = slots.record_readings(slots.state_path(os.getcwd()), args.born_from, kept, said_index)`。(4) stdout に `slots.readings_block(entry)`、続けて `lines` を 1 行ずつ、`lines` が空なら `bred nothing`。exit 0。
  - `REGEN_SHOW_DISPATCH=1` の出力の形は変えない(prompt に新段落が含まれる)。
  - `test_regen.py`: JSON の既存 fake fixture(`{"questions": [...]}` を `fake_file` に渡している箇所)すべてに `"readings": [{"reading": "one reading", "instance": "one instance"}]` を足す。JSON でない fixture は触らない。`test_regen_dispatch_shape` の逐語 assert を `Reply ONLY with JSON matching the schema: 0..5 questions and 1..5 readings.` に置き換える。`test_regen_zero_yield_ok` は `bred nothing` が stdout にあることを引き続き assert する(`lines` が空の時に出る)。

**Acceptance**:
- 既存 10 test が fixture 更新後に通る。
- 追加 test(必須 test 名):
  - `test_regen_tdf_fixture_lists_two_readings`: said に「はい、ただ逆算的に作れるはず」(done_criteria の文、逐語)を記録し、fake が `readings: [{"reading": "資料が背骨", "instance": "03-30 の予定表の行をそのまま工程の行にする"}, {"reading": "資料から逆算して再構成", "instance": "予定表には無い業務フローの行を資料から起こす"}]` を返す → stdout の 1 行目が `読み: 資料が背骨(` で始まり ` ← この読みで進める` で終わる、2 行目が `読み: 資料から逆算して再構成(` で始まり印が無い、`← この読みで進める` は stdout 全体で 1 回、state の `readings[0]["items"]` が 2 件、`said_index == 1`、質問行は 3 行目以降。
  - `test_regen_single_reading_no_mark`: 1 件の readings → `読み: ` 行が 1 本、`← この読みで進める` が無い。
  - `test_regen_missing_readings_falls_back`: primary fake が `{"questions": []}`(readings 無し)、codex fake が readings 付き → stderr `falling back to codex`、state に entry 1 件。両方 readings 無し → exit 1、entry 0 件、台帳 0 件。
  - `test_regen_dedupes_same_instance`: 3 件のうち 2 件が同じ instance(大小・前後空白違い) → entry の items 2 件、stderr に `same instance` 1 回。
  - `test_regen_all_readings_invalid_exit1`: readings が全部改行入り → exit 1、stderr `no valid reading`、台帳 0 件、entry 0 件。
  - `test_regen_typed_answer_said_index_zero`: `said` を記録せず typed answer で走らせる → entry の `said_index == 0`。
  - `test_regen_prompt_carries_readings_rule`: `REGEN_SHOW_DISPATCH=1` の prompt に `READINGS` と `Two readings are different only when the concrete instance each implies differs` と `0..5 questions and 1..5 readings` がある。grok argv の `--json-schema` の値を `json.loads` すると `required` が `["questions", "readings"]`。

**Validation**:

```bash
cd ~/harness/agent-harness
L=$(mktemp); python3 -m unittest discover -s skills/grill/scripts/tests -v > $L 2>&1; rc=$?
[ "$rc" = "0" ] && tail -1 $L | grep -q '^OK' && echo P2-SUITE-OK
n=$(grep -E '^test_regen_(tdf_fixture_lists_two_readings|single_reading_no_mark|missing_readings_falls_back|dedupes_same_instance|all_readings_invalid_exit1|typed_answer_said_index_zero|prompt_carries_readings_rule) .* \.\.\. ok$' $L | wc -l | tr -d ' '); [ "$n" = "7" ] && echo P2-TESTS-OK
R=$(mktemp -d); T=$(mktemp -d); G=~/harness/agent-harness/skills/grill/scripts
cat > $R/fake.json <<'JSONEOF'
{"questions": [{"text": "逆算の起点は何か", "born_from": "outcome"}], "readings": [{"reading": "資料が背骨", "instance": "03-30 の予定表の行をそのまま工程の行にする"}, {"reading": "資料から逆算して再構成", "instance": "予定表には無い業務フローの行を資料から起こす"}]}
JSONEOF
( cd $T && GRILL_STATE_ROOT=$R python3 $G/slots.py open >/dev/null && GRILL_STATE_ROOT=$R python3 $G/slots.py said 'はい、ただ逆算的に作れるはず' >/dev/null && GRILL_STATE_ROOT=$R REGEN_FAKE_RESULT=$R/fake.json python3 $G/regen.py outcome --from-said > $R/out.txt 2> $R/err.txt ); rc=$?
[ "$rc" = "0" ] && [ "$(grep -c '^読み: ' $R/out.txt)" = "2" ] && sed -n 1p $R/out.txt | grep -q '^読み: 資料が背骨(.* ← この読みで進める$' && sed -n 2p $R/out.txt | grep -q '^読み: 資料から逆算して再構成(' && ! sed -n 2p $R/out.txt | grep -q '← この読みで進める' && sed -n 3p $R/out.txt | grep -q '^q1 \[outcome\] 逆算の起点は何か$' && echo P2-TDF-OK
( cd $T && GRILL_STATE_ROOT=$R python3 $G/slots.py readings --list ) | grep -q '^#1 said#1 \[outcome\]' && echo P2-LIST-OK
python3 - <<'PYEOF' && echo P2-STDLIB-OK
import ast, sys
assert sys.version_info >= (3, 10), sys.version
allowed = set(sys.stdlib_module_names) | {"slots", "gate"}
for f in ("slots.py", "regen.py", "hook_slots.py", "gate.py", "frame_doubt.py"):
    t = ast.parse(open(f"skills/grill/scripts/{f}", encoding="utf-8").read())
    mods = [a.name.split(".")[0] for n in ast.walk(t) if isinstance(n, ast.Import) for a in n.names]
    mods += [(n.module or "").split(".")[0] for n in ast.walk(t) if isinstance(n, ast.ImportFrom)]
    assert mods, f
    bad = [m for m in mods if m not in allowed]
    assert not bad, (f, bad)
PYEOF
```

期待: `P2-SUITE-OK`、`P2-TESTS-OK`、`P2-TDF-OK`、`P2-LIST-OK`、`P2-STDLIB-OK`。

**Escalation**: 無し。

**うまくいかない時**:
- `--json-schema` の値が長くなっても分割しない。`json.dumps(SCHEMA, separators=(",", ":"))` のまま(現行と同じ)。
- `record` を list 返しに変えて既存 test(`assertIn("q1 [outcome] first bred", proc.stdout)`)が落ちるなら、`main` の印字の行の形が `q{n} [{slot}] {text}` から変わっている。形を戻す。順序は読みブロックが先。
- codex fallback の `--output-schema` は `SCHEMA` をそのまま file に書く現行の経路で、`readings` の追加以外は触らない。

### Phase 3: SKILL.md の手順を「said → regen → set」に、読みブロックと仮説 note の規則

**対象**:
- modify: `skills/grill/SKILL.md`
- modify: `skills/grill-plan/SKILL.md`(Input gate の 46 行目に 1 文を挿入するだけ)

**Interfaces**:
- Consumes(Phase 1・2 から): `regen.py` の stdout が読みブロックを先頭に出すこと、`slots.py readings mark <k>` / `readings --list`、hook の規則行。
- Produces(`skills/grill/SKILL.md`、英語、`**` 無し):
  - Invariants に 1 項目追加(「Main does not author or edit question text」の直後):

    ```
    - Every answer is read aloud before it is digested. regen.py returns the readings of the owner's words ── every way they can be taken, distinct only when the instance differs, most plausible first ── and the reply carries that 読み block verbatim, before `Q:`. One reading is one line; two or more are a list with the reading the session proceeds on marked. The block is a detection surface for the owner, not a menu: it asks nothing, the hypothesis stays one and stands on the marked reading, the question keeps its length, and the owner speaks only when the marked reading is wrong ── in the next reply, in their own words; there is no command for it. Marked readings stay on record (`slots.py readings --list`) for grill-plan and for frame_doubt.py diff; the hook re-injects the last marked reading, never the history.
    ```

  - 「One hypothesis per turn. Never a menu.」の項目の末尾に ` The 読み block is not a menu: it lists how the answer was taken and asks nothing.` を足す。
  - Invariants 15 行目「After any recorded answer, run scripts/regen.py ── ...」を `Before any digest of an answer, run scripts/regen.py ── it lists the answer's readings and breeds its new questions into the ledger, reading the answer against the owner's whole `said` record so it can also ask what the frame as a whole still leaves open; a zero-yield breeding is a complete run, a run with no reading is not.` に置き換える。
  - The turn の 2〜5 を次に置き換える(番号は 1〜7 のまま。旧 3(Digest)と旧 5(Q)は新 5 に統合、旧 4(regen)は新 3 に移る。6・7 は変えない):

    ```
    2. Record the owner's words first, verbatim: `python3 scripts/slots.py said <their words>` ── every answer, including a bare はい and everything after a ただ. (`open` once at the start; paths are relative to this skill's base directory.)
    3. Read the answer before digesting it: `python3 scripts/regen.py <born_from> --from-said` (the opening statement of a grill breeds from outcome). It hands the breeder the owner's last recorded words rather than your paraphrase (a はい that carries a ただ breeds from the ただ), breeds the answer's new questions into the ledger, and prints the 読み block: the readings of the answer, the one the session proceeds on marked when there are two or more. If the reading you would proceed on is not the marked one, `python3 scripts/slots.py readings mark <k>` before anything else ── this moves the session's own mark; the owner corrects a reading only by replying. Copy the block into the reply verbatim, before `Q:`. Breeding is every time, from the answer, not only on slot writes; a zero-yield run is a complete run. Main does not edit or add to what comes back.
    4. Then record what got settled, consistent with the marked reading: `python3 scripts/slots.py set <slot> <value>`. The hook shows the fill state, the last marked reading and the live question count every turn; trust it, not memory.
    5. Digest your own doubts first: look it up → default it → only a real split reaches the owner. Each owner-facing question is drawn from the ledger, one per turn, at its usual length, ending `Q:` + hypothesis. Record it as asked with the hypothesis sentence as the note ── `python3 scripts/slots.py q set <id> asked <the hypothesis, verbatim>` ── so the breeder can read what a bare ok replies to; record the outcome with `q set <id> resolved|dropped`.
    ```

- Produces(`skills/grill-plan/SKILL.md` 46 行目): `Before drafting, read `python3 $G/slots.py said --list`: ...` の文の直後に 1 文を挿入: `Read `python3 $G/slots.py readings --list` beside it: each marked reading is the reading the grill session proceeded on, a session's choice and not the owner's word unless a later `said` entry confirms it ── a plan sentence that rests on a marked reading cites the said entry that confirmed it, or carries the reading as an open doubt.` 他の行は触らない。

**Acceptance**:
- `skills/grill/SKILL.md` に `readings mark <k>`、`Copy the block into the reply verbatim, before `Q:``、`asked <the hypothesis, verbatim>`、`The 読み block is not a menu`、`at its usual length` が現れ、本文に `**` が無い。
- `skills/grill-plan/SKILL.md` に `readings --list` が現れ、46 行目以外の diff が無い。
- `python3 scripts/skillctl.py validate grill grill-plan` が `VALID 2 skills`。
- `python3 scripts/render_harness.py --check` exit 0。

**Validation**:

```bash
cd ~/harness/agent-harness
grep -q 'readings mark <k>' skills/grill/SKILL.md && grep -q 'Copy the block into the reply verbatim, before `Q:`' skills/grill/SKILL.md && grep -q 'asked <the hypothesis, verbatim>' skills/grill/SKILL.md && grep -q 'The 読み block is not a menu' skills/grill/SKILL.md && grep -q 'at its usual length' skills/grill/SKILL.md && echo P3-GRILL-TEXT-OK
grep -q '^# grill$' skills/grill/SKILL.md && [ "$(sed -n '/^# grill$/,$p' skills/grill/SKILL.md | grep -c '\*\*')" = "0" ] && echo P3-NO-BOLD-OK
grep -q 'readings --list' skills/grill-plan/SKILL.md && [ "$(git diff HEAD --numstat -- skills/grill-plan/SKILL.md | awk '{print $1, $2}')" = "1 1" ] && echo P3-PLAN-TEXT-OK
grep -q '^3\. Read the answer before digesting it' skills/grill/SKILL.md && grep -q '^4\. Then record what got settled, consistent with the marked reading' skills/grill/SKILL.md && echo P3-ORDER-OK
[ "$(python3 scripts/skillctl.py validate grill grill-plan 2>&1 | tail -1)" = "VALID 2 skills" ] && echo P3-VALIDATE-OK
python3 scripts/render_harness.py --check && echo P3-RENDER-OK
```

期待: `P3-GRILL-TEXT-OK`、`P3-NO-BOLD-OK`、`P3-PLAN-TEXT-OK`、`P3-ORDER-OK`、`P3-VALIDATE-OK`、`P3-RENDER-OK`。

**Escalation**: 無し。

**うまくいかない時**:
- `P3-PLAN-TEXT-OK` の numstat が `1 1` でない(挿入で行が増えた)なら、挿入は 46 行目の同じ行の末尾に続ける(段落内の 1 文追加で、行数は変えない)。
- `render_harness.py --check` が失敗し、差分が `harness/generated/` の grill 由来なら `python3 scripts/render_harness.py`(引数無し)で再生成してから `--check`。再生成した file は Phase 4 の pathspec に足す。
- `skillctl.py validate grill grill-plan` が落ちるなら、出る JSON の message のとおり front-matter を直す(`name` / `description` の形は現行のまま)。

### Phase 4: 実 dispatch の観測、decisions unit、pathspec commit

**対象**:
- create: `docs/decisions/units/<UNIT>.md`(`<UNIT>` は Validation ブロックの先頭で導出する)
- modify: 無し(commit のみ)
- test: 実 dispatch 2 回(scratch の状態 root で、live 表に触らない)

**Interfaces**:
- Consumes: Phase 1〜3 の全成果と、その Validation token(P1-SUITE-OK / P1-TESTS-OK / P1-HOOK-INDEPENDENT-OK / P1-BLOCK-OK / P2-SUITE-OK / P2-TESTS-OK / P2-TDF-OK / P2-LIST-OK / P2-STDLIB-OK / P3-GRILL-TEXT-OK / P3-NO-BOLD-OK / P3-PLAN-TEXT-OK / P3-ORDER-OK / P3-VALIDATE-OK / P3-RENDER-OK)。`regen.py` の実 dispatch(grok-4.6、fallback codex)。`slots.py q add` の stdout `q{n}`。
- Produces: `docs/decisions/units/<UNIT>.md`(unit form: id / question / choice / rejected / unknown-then / retrigger / confirmation / provenance)、`$R/live-a.txt` / `$R/live-b.txt`(実 dispatch の stdout、unit の confirmation に逐語で写す)、commit 1 つ(subject `grill: readings of every answer listed before the digest (<UNIT>)`)。

**手順**: 下の Validation ブロックを、上から順に、一度だけ実行する。ブロックの途中で token が出なかったら、そこで「うまくいかない時」を読む。ブロックが unit を書く段と commit の段で止まるのは、executor が file を書く必要があるから(その段の指示は `# --` のコメント)。

- unit の書き方の制約: `check_decision_records.py` は staged の unit に `harness/metrics/gate_metrics.py` の数値 gate を掛ける。数字に単位(`%`、`倍`、`tokens`、`件`、`点`、`回`、`ms`、`$`)が付いた語は、同じ段落に凍結点(`YYYY-MM-DD` の日付、または「凍結」/「frozen」)と `n=<数>` の両方が無いと `numeric claim without freeze/n` で落ちる(`gate_metrics.py` の `qualified = bool(FREEZE.search(para)) and bool(SAMPLE.search(para))`。日付だけでは `no n in this paragraph`、`n=` だけでは `no freeze point in this paragraph`。2026-09-18 に `find_unqualified_claims` へ直接入れて計測、n=6 段落。日付、`file.py:123`、decision id、commit hash、version は除外)。unit の各 field は一段落なので、数字+単位を書く field には計測日と `n=<数>` の両方(例: `2026-09-18 計測、n=2`)を同じ field の中に入れる。「採らなかった案」を rejected に写す時は「2 倍」「2 回」「1 件」の形を避けて「二重」「二度」「一件」と書く(この形は gate に掛からないと同日に計測)。片方だけを置く書き方は無い。
- unit の中身: question は「grill の回答ごとに読み一覧を返させ、印付きで進み、履歴を残すという frame を、どこに、どの形で実装したか」。choice に regen の二配列・読みの先検査・記録・印字・hook の一行・frame_doubt diff の履歴行・手順順序の変更・asked の note に仮説を置く運用。rejected は本 plan の「採らなかった案」を写す。unknown-then に「grok-4.6 が同一 instance の重複をどれだけ返すか(vet の dedupe が何件落とすか)、読みが常に一件で終わって検知面が空転しないか、asked の note に仮説を置く運用が守られるか、hook の 4000 bytes 上限で質問が切られる頻度」。retrigger に「読みの列挙が単独 dispatch に分かれる時(読みの質が弱いと測られた時)、必須 4 枠の再検討(『使い道』の枠を最初の仮説にする別 grill)は readings の履歴が 3 grill 分溜まった時、次に第一印象で却下される成果物が出た時に `readings --list` の履歴で読み違いの位置を特定する」。confirmation に Phase 1〜3 の token 全部、`Ran N tests` の N(実測)、`live-a.txt` / `live-b.txt` の全行(逐語)、fallback の有無、cost(`regen.py` は cost を出さないので「SuperGrok pool、notional」)。provenance は `date=<実行日>; actor=<executor>; model=<model id>; owner exchange verbatim: said #1, #4, #5〜#8, #10, #11 を逐語で引用; basis=この plan、_dev/plan/grill-readings.audit.md、frame-doubt g1; kind=skill-revision`。

**Acceptance**:
- `live-a.txt` と `live-b.txt` に `読み: ` で始まる行が 1 本以上、それぞれの regen が exit 0。件数は記録するだけで gate にしない(非決定)。
- `<UNIT>.md` が unit form を満たし(`check_decision_records.py` が staged の状態で exit 0)、retrigger に「使い道」、confirmation に `live-b.txt` の `読み:` 行を含む。
- commit が 1 つ、その差分 file 一覧が下の allowed と一致(`harness/generated/` の再生成 file だけは任意)。

**Validation**:

```bash
cd ~/harness/agent-harness
unset REGEN_FAKE_RESULT REGEN_FAKE_CODEX_RESULT REGEN_SHOW_DISPATCH GRILL_STATE_ROOT
d=$(date +%Y%m%d); last=$(ls docs/decisions/units | grep -E "^d-ah-$d-[0-9]{3}\.md$" | sort | tail -1 | grep -oE '[0-9]{3}\.md$' | cut -c1-3); UNIT="d-ah-$d-$(printf '%03d' $((10#${last:-0}+1)))"; echo "UNIT=$UNIT"
R=$(mktemp -d); T=$(mktemp -d); G=~/harness/agent-harness/skills/grill/scripts; export GRILL_STATE_ROOT=$R
( cd $T && python3 $G/slots.py open >/dev/null && python3 $G/slots.py said 'はい、ただ逆算的に作れるはず' >/dev/null && qa=$(python3 $G/slots.py q add outcome '工程の行は 03-30 の予定表の行か' | tr -d 'q') && python3 $G/slots.py q set $qa asked '工程は資料の予定表を背骨にして写す' >/dev/null && python3 $G/regen.py outcome --from-said > $R/live-a.txt 2> $R/live-a.err ); rca=$?
[ "$rca" = "0" ] && [ "$(grep -c '^読み: ' $R/live-a.txt)" -ge 1 ] && echo P4-LIVE-A-OK
( cd $T && qb=$(python3 $G/slots.py q add outcome '一覧を出した後 AI は止まるか進むか' | tr -d 'q') && python3 $G/slots.py q set $qb asked '一覧は検知面で AI は止まらず一つの読みに印を付けて進む' >/dev/null && python3 $G/slots.py said 'ok' >/dev/null && python3 $G/regen.py constraint --from-said > $R/live-b.txt 2> $R/live-b.err ); rcb=$?
[ "$rcb" = "0" ] && [ "$(grep -c '^読み: ' $R/live-b.txt)" -ge 1 ] && echo P4-LIVE-B-OK
[ "$( cd $T && python3 $G/slots.py readings --list | grep -c '^#' )" = "2" ] && echo P4-HISTORY-OK
unset GRILL_STATE_ROOT
# -- ここで executor が docs/decisions/units/$UNIT.md を書く(live-a.txt / live-b.txt / *.err の全行を confirmation に逐語で写す)。書いたら続ける。
git add docs/decisions/units/$UNIT.md && python3 scripts/check_decision_records.py; rcu=$?
[ "$rcu" = "0" ] && grep -q '使い道' docs/decisions/units/$UNIT.md && grep -q '^- retrigger: ' docs/decisions/units/$UNIT.md && grep -qF "$(grep -m1 '^読み: ' $R/live-b.txt)" docs/decisions/units/$UNIT.md && echo P4-UNIT-OK
git add skills/grill/SKILL.md skills/grill/scripts/slots.py skills/grill/scripts/regen.py skills/grill/scripts/hook_slots.py skills/grill/scripts/frame_doubt.py skills/grill/scripts/tests/test_slots.py skills/grill/scripts/tests/test_regen.py skills/grill/scripts/tests/test_frame_doubt.py skills/grill-plan/SKILL.md
# -- Phase 3 の代替で harness/generated を再生成した時だけ: git add harness/generated/<その file>
git commit -m "grill: readings of every answer listed before the digest ($UNIT)" -m "Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>"; rcc=$?
[ "$rcc" = "0" ] && git log -1 --pretty=%s | grep -qF "grill: readings of every answer listed before the digest ($UNIT)" && echo P4-COMMIT-OK
git show --name-only --pretty=format: HEAD | sed '/^$/d' | grep -v '^harness/generated/' | sort > $R/committed.txt; printf '%s\n' docs/decisions/units/$UNIT.md skills/grill-plan/SKILL.md skills/grill/SKILL.md skills/grill/scripts/frame_doubt.py skills/grill/scripts/hook_slots.py skills/grill/scripts/regen.py skills/grill/scripts/slots.py skills/grill/scripts/tests/test_frame_doubt.py skills/grill/scripts/tests/test_regen.py skills/grill/scripts/tests/test_slots.py | sort > $R/allowed.txt; cmp -s $R/committed.txt $R/allowed.txt && echo P4-PATHSPEC-OK
```

期待: `UNIT=d-ah-...`、`P4-LIVE-A-OK`、`P4-LIVE-B-OK`、`P4-HISTORY-OK`、`P4-UNIT-OK`、`P4-COMMIT-OK`、`P4-PATHSPEC-OK`。

**Escalation**:
- 実 dispatch B(ok)が、下の再実行 1 回を含めて `読み:` 行を返さなかった時は止めて owner に報告し、commit しない。done_criteria の二つ目の観測はこの dispatch の形で取るので、取れない時は worker 側の穴で、plan で埋められない。
- 実 dispatch A・B の両方が primary と fallback の両方で失敗(`both workers failed`)した時も同じく止める。
- commit は git で戻せる(`git reset --soft HEAD~1`)ので escalation ではない。push はこの plan に無い。

**うまくいかない時**:
- 実 dispatch が `falling back to codex` を出して成功した場合は、そのまま進み、confirmation に fallback run と書く。
- 実 dispatch A が `no valid reading in the worker reply` で exit 1 なら(何も書かれていない)、同じ表で同じ `regen.py` 行をもう一度だけ実行し、両方の stderr を confirmation に残す。B も同じ。二回目も出なければ Escalation。
- `check_decision_records.py` が `$UNIT` を名指しで落とすなら、その message のとおり field を直して `git add` し直す(形の権威は script)。`$UNIT` 以外の file の error は、この plan の外の file を別 session が staged にしている時だけ起きうる。その時は `git restore --staged <その file>` はせず(他 session の作業)、その error 行を confirmation に写して P4-UNIT-OK の代わりに `python3 scripts/check_decision_records.py 2>&1 | grep -c "$UNIT"` が 0 であることを記録して進む。
- commit hook(leak-check / git_gate)が拒否したら、message が名指す file を読んで直す。staged が上の pathspec だけであることを `git diff --cached --name-only` で確認して再 commit。
- `P4-PATHSPEC-OK` が出ない時は `diff $R/committed.txt $R/allowed.txt` で足りない file か余分な file を見る。足りない(編集したのに staged し忘れ)なら `git add <file> && git commit --amend --no-edit` で同じ commit に足す(push 前なので戻せる)。余分(別 session の file)なら amend で外す(`git restore --staged` ではなく `git reset --soft HEAD~1` して pathspec で add し直す)。
- 別 session が同じ日の `NNN` を先に取っていたら、ブロック先頭の導出を再実行して次番号を取り直す(file 名と id を揃える)。

### Phase 5: owner の観測(生きた grill のターン)

**対象**:
- modify: 無し。live 表 `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wA2-p1/state.json`(この grill の表)に、owner の次のターンで regen が entry を 1 件書く。

**Interfaces**:
- Consumes: Phase 4 の commit(新 `regen.py` / `slots.py` / `hook_slots.py` / SKILL.md が `~/.claude/skills/grill` の symlink 先に入っていること)。live 表の slug は pane 付き(`agent-harness-3f162f04de-wA2-p1`)なので、この grill と同じ pane(`HERDR_PANE_ID=wA2:p1`)の shell で、repo の tree から走らせる。
- Produces: live 表の `readings` に、owner のターンの `said` 番号(ターンの後に `slots.py said --list | wc -l` で読んだ件数 S。regen は `len(state["said"])` を書くので、その entry の `said_index` は S に等しい)を持つ entry。owner の画面に `読み: ` の行。

**手順**: この plan の受理後、この grill の session で owner が一言答える(内容は何でもよい。done_criteria の例は「ok」)。session は新しい手順(said → regen → 読みブロックを reply に写す)で一ターン進める。owner は reply に `読み: ` の行があるかを見る。

**Acceptance**: 二つの半分から成る。(a) owner の返答の直後の reply に `読み: ` で始まる行が 1 本以上ある ── これは owner の目の観測で、token にならない。owner が「出た」または「出ていない」と言った言葉を session が次のターンに `slots.py said` で逐語記録する。(b) live 表の `readings` の最新 entry が、その返答の `said` 番号 S を持つ ── これが機械の観測で、下の token。(b) が出て (a) が出ない時は、Phase 3 の規則(reply に写す)が守られていない。

**Validation**(owner のターンの後に session が走らせる):

```bash
cd ~/harness/agent-harness
export HERDR_PANE_ID=wA2:p1   # この grill の表の pane。別 pane の shell から走らせる時に必要
G=~/.claude/skills/grill/scripts
[ -f ~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wA2-p1/state.json ] && echo P5-TABLE-OK
S=$(python3 $G/slots.py said --list | wc -l | tr -d ' ')
python3 $G/slots.py readings --list | grep -q "^#[0-9]* said#$S \[" && echo P5-ENTRY-OK
```

期待: `P5-TABLE-OK`、`P5-ENTRY-OK`。owner の目視は token にならず、owner の言葉として `said` に残る。owner が「出た」と言ったことを session が decisions unit `<UNIT>` の confirmation に追記せず(unit は append-only)、grill の `said` に記録する。

**Escalation**: 無し。owner のターンは owner のもの。

**うまくいかない時**:
- 行が出なかった(regen が exit 1、または reply に写し忘れ)なら、それは Phase 3 の規則が守られていないか worker の穴。session は `regen.py` を同じ `--from-said` でもう一度走らせ、出た読みブロックを reply に写す。二度目も出なければ、Phase 4 の Escalation と同じ穴として owner に報告する。

## 完了条件と slot の対応

| slot の文 | 担う Phase | 判定 |
|---|---|---|
| outcome「読みの一覧がそのターンで owner に表示され」 | Phase 2(regen 印字)/ Phase 3(reply に逐語で写す規則)/ Phase 1(hook が規則を毎ターン再注入) | P2-TDF-OK、P3-GRILL-TEXT-OK、P1-TESTS-OK(`test_hook_shows_last_marked_reading_and_rule`) |
| outcome 例「二行が並んで見える」 | Phase 2 | P2-TDF-OK(`読み:` 2 行、両方の本文を検査) |
| constraint「AI は止まらず、一つの読みに印を付けて次の仮説へ進む」 | Phase 1(`marked`、`readings mark`)/ Phase 3(手順 3・4) | P1-BLOCK-OK、P3-ORDER-OK |
| constraint「owner は違う読みだと気づいた時だけ口を挟む」 | Phase 3(Invariant「asks nothing」「in the next reply, in their own words; there is no command for it」) | P3-GRILL-TEXT-OK(`The 読み block is not a menu`) |
| q6 / q8「巻き戻し機構、否定の専用手段は作らない。訂正は次の返答」 | Phase 3(Invariant の同じ文)/ 全 Phase の対象 file(owner 向け command を足さない) | P3-GRILL-TEXT-OK、P4-PATHSPEC-OK |
| q10「質問の長さは変えない。一覧は Q: の前に別ブロック」 | Phase 3(手順 5「at its usual length」、手順 3「before `Q:`」) | P3-GRILL-TEXT-OK(`at its usual length`) |
| q11「読みが一つでも一行は必ず出す」 | Phase 2(schema minItems 1、空なら何も書かず exit 1) | P2-TESTS-OK(`test_regen_single_reading_no_mark`、`test_regen_all_readings_invalid_exit1`) |
| q12「印は二行以上の時だけ」 | Phase 1 | P1-BLOCK-OK |
| q13「例示が違う時だけ別の読み」 | Phase 2(prompt の規則、vet の dedupe) | P2-TESTS-OK(`test_regen_dedupes_same_instance`、`test_regen_prompt_carries_readings_rule`) |
| q9「履歴は状態ファイルに残り grill-plan と frame-doubt が読める。owner には毎ターンその回の一覧だけ」 | Phase 1(`readings --list`、hook は一行、`frame_doubt.py diff` の履歴行)/ Phase 3(grill-plan の 1 文) | P1-TESTS-OK(`test_diff_lists_readings_taken`)、P2-LIST-OK、P3-PLAN-TEXT-OK、P4-HISTORY-OK |
| out_of_scope(巻き戻し・否定コマンド・質問文と計画本文の書き換え無し) | 全 Phase の対象 file 一覧 | P4-PATHSPEC-OK |
| done_criteria「テストで TDF の「はい、ただ逆算的に作れるはず」を固定入力にして二行が返る」 | Phase 2(test と Validation とも done_criteria の文を逐語で入力) | P2-TESTS-OK(`test_regen_tdf_fixture_lists_two_readings`)、P2-TDF-OK |
| done_criteria「生きた grill のターンで「ok」の直後に「読み: …」の一行が画面に出る」 | Phase 4(実 dispatch B が executor 側の観測、出なければ commit しない)/ Phase 5(owner 自身の観測、この grill の次のターン) | P4-LIVE-B-OK、P5-ENTRY-OK(状態の半分)。画面の半分は owner の言葉で、token にならない |
| q14「4 枠で足りるかは範囲外、後で別 grill」 | Phase 4(unit の retrigger に「使い道」) | P4-UNIT-OK(`使い道` を grep) |
