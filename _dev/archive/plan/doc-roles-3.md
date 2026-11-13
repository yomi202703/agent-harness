# doc-roles-3 implementation plan

**Goal**: the fleet's documentation governance names three roles, not six, and two new
repository checks make the two rules that were never enforced ── a byte cap with a
decisions pointer on the always-loaded layer, and a three-key machine-readable TODO ──
fail the repository's own validation route when they are broken.

**Approach**: build the two checks first, as scripts with unit tests, against fixtures
only. Then convert this repository's own TODO to the new form so a check has something
real to run on. Then rewrite the role definition in `harness/global/CLAUDE.md` and its
reference file, and record the redraw as one decisions unit whose id the rewritten
bullets point at. Register both checks in `scripts/check.py` last, so the route turns
green only once every file it now guards already satisfies it.

**Input frame**: the grill slot table at
`~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wAP-p1/state.json`, copied verbatim.

- outcome ── 文書の役表を引き直したものを1枚作る。役は3つだけ。列は5つ ── 役 / file / いつ読まれるか / 書く引き金 / 中身。正本と更新主体は置かない、file 欄と重複し3行すべて同じ値になるため。いつ読まれるかは2値だけ、毎回 か 必要なとき。第1行は 常時ロード知識、file は repo 直下の AGENTS.md、毎回、書く引き金は tree の外の事実を知ったとき。第2行は 次に何をやるか、file は TODO.jsonl、必要なとき、書く引き金は 次の作業が決まったとき。第3行は なぜそうしたか、file は decisions の units、必要なとき、書く引き金は 決定が出たとき。STATUS.md は役として置かず完全廃止し表に行を残さない。archive と owner-rulings と reference も役ではない ── reference は規則が行き先として名指すが docs と report の下に1件も存在せず、常時ロード知識が自分の中で分割する動きにすぎない。knowledge は AGENTS.md に吸収する。tree から観測できる事実は書き留めない、理由は decisions が持つ。役表は規範であって説明一覧ではない。例: 第1行 = 役「常時ロード知識」/ file「repo 直下の AGENTS.md」/ いつ読まれるか「毎回」/ 書く引き金「tree の外の事実を知ったとき」/ 中身「西村さんは社内(自社)の人」
- constraint ── 常時ロード層に書くのは tree から観測できない事実に限る ── 人・紙の様式・客先の規約・engine の癖。tree から観測できる事実は書かない、書いた写しだけが古くなれる。常時ロード層の各行は decisions への pointer を持ち、pointer は d-<repo>-<日付>-<連番> の1形式だけ、日付だけは pointer と認めず、参照先の存在まで検査する。上限は UTF-8 byte で2段、全体 32,768 と 1 bullet 1,200、行数上限は撤去 ── 1行の長さが215倍ばらつき何も測らないため。上限ちょうどは許し超えた時だけ非0。1 bullet は top-level の印から次の top-level まで、入れ子と折り返しを含む。上限到達が reference への分割の引き金で、常時ロード層には引き金の1行が残る。TODO は md をやめ agent が解析できる形式にし、1行1件、人向けの md は生成しない。TODO の欄は3つだけ ── 本文 と 優先度 と 終わったと分かる観測。優先度は整数1から3で小さいほど先、同順位は file 内の並び。3つ目を「終わりの観測」にする理由は、TODO でないものが型に入る余地をなくすため ── 質問や測るだけの仕事は終わりを観測する式が書けないので、欄を埋めようとした時点で手が止まる。24件のうち7件がこれで入らない。決めた理由への参照は欄に持たない ── 10件が埋められず、埋められない理由は まだ決まっていないから で、決まった理由は decisions を grep すれば出る。開始条件の欄と 塞がれているかの欄も置かない ── Deferred の9件が53日間1件も解放されず、解放する機械が無い欄は写しにしかならないため。待っている内容は本文に入れる。Active と Deferred の区画も作らず1本の並びにする。終わった項目は消す。schema は global に1つ、repo 固有の欄の追加は許さない ── 16 file の差は必要の差ではなく誰も検査していないための漂流。
- out_of_scope ── 既存 repo の移行はしない ── STATUS.md は7 repo(docs/ _dev/ report/ 成果物/ の4通りの置き場)、archive/ は入れ子込みで十数箇所にあり、移行は定義確定後に repo ごとの別仕事として切る。decisions の2形式(units/ 343件と旧散文61件)の統合も今回はしない。
- done_criteria ── 完了は5つ観測したとき: (1) 役の定義を置いている global の CLAUDE.md が役を3つだけ名指し、STATUS / archive / owner-rulings / reference を役として名指す行が grep で0件、(2) 常時ロード層に UTF-8 byte 上限(全体 32,768 / 1 bullet 1,200)と decisions pointer 必須を強制する検査が在る、(3) 上限超過が実際に落ちる ── 例: 3,865 byte の作り物の bullet を足した file がその検査で非0 になる。他 repo の実データは持ち込まない、(4) docs/TODO.md の24項目のうち20件が docs/TODO.jsonl へ移り、1件は分割して前半だけ入り、owner の意図に行き着く3件は入らずに消え、原文は git が持ち commit message がその3件を名指しする。key は body と p と done の3つだけ、done は走らせられる形の式に限り検査は形だけ見て実行しない。欄が欠けた1件が非0 になり、変換後 docs/TODO.md は消えている。例: 1行 = {"body":"chatgpt-app: measure whether a second window from the app menu is a driveable page target","p":3,"done":"grep -q driveable docs/decisions/units/*.md"}、(5) decisions は形式を変えず、既存の書き手で新規1件を作れて既存検査が343件に対し exit 0 を保つ。

Owner rulings from the same session that bind this plan but sit outside the four slots
(`python3 ~/.claude/skills/grill/scripts/slots.py said --list`):

- said#35
  (`OK.todoでないものはそもそも型に見合ってないから入らない,入る余地がない、ai側も入れられると考えないみたいな状態がいいだろう`):
  excluding a non-TODO is the schema's job, not a checker's verdict after the fact. The
  third key is the finish observation for exactly this reason. The turn this answers ──
  the owner's `なんだこのくそtodoは。それ果たしてtodoなのか？` ── is not in the `said`
  ledger; it was asked and answered inside one exchange and only the answer was recorded,
  so it is cited here as the question said#35 replies to and not as a numbered entry.
- The corrected triage, resolved as question #99 in the grill ledger
  (`20件が入り、3件は入らず、1件は分割して前半だけ入る ── 7件ではなかった`): 20 of the 24 items
  in `HEAD` at that time move, 1 splits and only its front half moves, 3 do not move. An
  earlier count of 7 was wrong and is withdrawn. Those proportions are now read against the
  count taken at execution, per the owner's ruling of 2026-09-29 on the audit's round-1
  escalation.
- The holding place, resolved as question #101
  (`置き場は作らない。3件は消し原文は git が持つ。commit message に3件を名指しする`): the 3
  excluded items are deleted with no new file. `git` holds their text; the commit message
  names them.
- Each of said#36 through said#39 is a bare `OK`, so the number alone identifies nothing; the
  question it resolved is the evidence, and that is what is cited here.
- Ordering, this session, owner answer `A`: this plan does not touch
  `skills/rika-chan/reference/check_six_roles.py` or `skills/rika-chan/reference/repo-shape.md`.
  The owner-accepted `_dev/plan/rika-chan-retirement.md` (audit closed 2026-09-24, round
  12, 0 findings from 4 seats) deletes the whole skill. Editing a file that plan deletes is
  wasted work.

Marked readings this plan rests on, each with the `said` entry that confirmed it
(`slots.py readings --list`): reading #26, confirmed by said#33, is that the current
`docs/TODO.md` is deleted after conversion and no migration record is kept; reading #27,
confirmed by said#34, is that `docs/TODO.md` is the file name the owner meant. Reading #28,
confirmed by said#35, is that `docs/TODO.jsonl` is a type for work items only and that the
rule given to an agent also stops it offering a non-work line as a candidate. Neither the
three-role table nor the name `TODO.jsonl` rests on a marked reading: both are in the
`outcome` slot's own text, copied verbatim above. Earlier readings in the same ledger say
`TODO.json`; they predate said#33 and are superseded by it.

## Global Constraints

- Repository: `~/harness/agent-harness`, called `REPO` below. Every command runs from
  `REPO` unless the phase says otherwise.
- Byte counting is UTF-8 throughout. Whole-file cap 32768, one-bullet cap 1200. At the cap
  is allowed; only over the cap is non-zero.
- One bullet is the text from a top-level `- ` to the next top-level `- `, including its
  nested bullets and wrapped lines.
- A decisions pointer is a unit id `d-<prefix>-<8 digits>-<digits>` and nothing else (this
  repository's prefix is `ah`; `docs/decisions/units/d-ah-20260726-001.md` is the oldest
  unit-form record, while the frozen prose ledger reaches back to
  `_dev/archive/decisions/2026-07-15-ai-wiki-problem-set-restoration.md`). A prose-ledger filename is
  not a pointer and neither is a bare date (`2026-07-17` with no filename): neither identifies
  one unit record. Only the pointed-at unit file's existence is checked. Where the always-loaded
  layer carries a rule whose decision exists only in the frozen prose ledger, the phase that
  keeps that rule writes a unit record for it and points at the new id; it does not widen the
  pointer form. Owner ruling, 2026-09-29, on the audit's round-1 escalation.
- `docs/TODO.jsonl` keys are exactly `body`, `p`, `done`; English, because the language
  policy makes model-facing data English. `p` is an integer 1..3, lower first; order within
  the file is the order of equal priorities.
- `done` must match the runnable shape `scripts/check_todo.py` defines. The check reads its
  shape and never executes it: executing a line out of a data file would turn the queue
  into a script.
- No file from another repository is copied into `REPO`. The over-cap fixture is synthetic.
  `report/knowledge.md` in MSprimary holds a real 3865-byte bullet naming a real person; it
  is measured there, never copied here.
- `--no-verify` is never used. `git add` is never run over the whole tree; each phase stages
  only the paths its Targets list.
- No phase edits `skills/rika-chan/**`, `docs/decisions/units/**` (except through
  `scripts/new_decision.py`), or any file under `_dev/plan/` other than this one.

## Rejected alternatives

- Keep `STATUS.md` as a role. Killed by said#4 (`完全廃止する。`), after the measurement that
  only 4 of its 73 entries carried an `Open:` field and its leading durable claim (`Its sole
  branch is main`) was false against 17 branches.
- Keep `archive/` as a role. Killed because `git` already holds frozen content at its
  original path; the role was a copy, and only a copy can go stale.
- Keep `owner-rulings.md` as a role. Killed by said#7 and by the measurement that 6 of its
  49 bullets named a script or gate: it is a queue waiting to be mechanised, not a role.
- Keep `reference/` as a role. Killed by the measurement that no `reference/` directory exists
  under any repository's `docs/` or `report/`, that the 8 that exist (excluding worktree and
  lane copies of the same trees) are all under skills or `harness/global/`, and that the rule
  had named it as a destination without anything ever moving there.
- Line caps. Killed by the measurement that one bullet's length spans 215x (18 to 3865
  bytes), so a line count measures nothing. Replaced by the two byte caps.
- Convert `docs/decisions/units/` to JSON. Killed by measurement, not preference:
  `scripts/new_decision.py` writes it, `scripts/check_decision_records.py` validates it at
  exit 0, a 10-line parser recovers all six fields from every file, all but two carry a
  nested list field with zero wrapped values, and one record converted to
  JSON is 2383 bytes against 2387 ── four bytes for rewriting 893 lines of working script.
  Said#22, #23 and #24 accepted this.
- Adopt JSON because it shortens what an agent writes. Killed by measurement inside the
  already-fielded ledger: the `choice` field's median grew from 953 to 1229 bytes between the
  older and the newer half of the records measured, and the whole record from 4521 to 5139. A
  schema shortened nothing; only a cap does.
- Generate a human-readable Markdown view from `docs/TODO.jsonl`. Killed by the principle the
  whole frame rests on: a generated view is a copy, and only a copy can go stale.
- Give a TODO row a start-condition key. Killed by the measurement that the 9 Deferred items
  sat 53 days without one being released, that 38 of 38 Deferred items across two
  repositories carried a condition, and that 17 of 19 conditions are not machine-decidable.
  Said#29.
- Make the third key a decisions pointer. Killed during this plan's drafting by the
  measurement that 10 of the 24 items carry no decision id, that none of them predates the id
  scheme (the oldest item in either group is 2026-08-06; the scheme began 2026-07-26), and
  that 8 of the 10 are work to decide or to measure ── whose decision is the output, not the
  input. Requiring it asks for the answer before the work.
- Have `scripts/check_todo.py` execute the `done` string. Rejected in this session: it adds
  nothing to the authoring-time exclusion the owner asked for, and makes a data file an
  execution path.
- Update `skills/rika-chan/reference/check_six_roles.py` to know three roles. Rejected by
  owner answer `A`.
- Keep the 3 excluded items in a new holding file. Rejected by said#39, on the same grounds
  that removed `archive/` from the role table.

## Phases

### Phase 1: the always-loaded layer check

**Targets**:
- create: `scripts/check_always_loaded.py`
- test: `tests/test_check_always_loaded.py`

**Interfaces**:
- Consumes: nothing from an earlier phase. The four numbers and the pointer form come from
  Global Constraints.
- Produces: the command `python3 scripts/check_always_loaded.py <path>...`, exit 0 pass /
  1 a rule fired / 2 could not evaluate, and the token `ALWAYS-LOADED-SELFTEST-OK` printed
  by `--self-test`. Phase 4 runs it on `harness/global/CLAUDE.md`; Phase 5 registers it.

**What the script decides** (its implementation is the Target's, not this document's)
- Arguments are file paths. With no path it exits 2: there is no implicit target, because a
  default target is how a check ends up certifying a file nobody chose.
- Four rules, evaluated over every named file, each failure printing the file, the first 40
  characters of the offending bullet and the measured number:
  1. the file's UTF-8 size is over 32768 → exit 1
  2. one bullet's UTF-8 size is over 1200 → exit 1
  3. a top-level bullet carries no unit id `d-<prefix>-<8 digits>-<digits>` → exit 1. That is
     the only form, per Global Constraints. A frozen prose ledger filename is not a pointer:
     where an always-loaded rule's decision lives only in the prose ledger, the phase that
     keeps that rule writes a unit for it (Phase 4 does exactly this for the language policy).
  4. a pointer's target file does not exist at `<decisions root>/units/<id>.md` → exit 1, the
     root being the one the bullet below discovers ── `docs/decisions` in this repository
- Exactly 32768 and exactly 1200 pass. Only over the cap is non-zero.
- Neither a bare `20\d\d-\d\d-\d\d` nor a prose filename such as
  `2026-07-17-english-unification.md` satisfies rule 3: only a unit id does. A file whose
  bullets carry dates fails, which is the measured state of MSprimary's `report/owner-rulings.md`
  (48 of its 49 bullets carry a date, 14 carry an id).
- The decisions root is what `scripts/new_decision.py` calls one: a directory holding both
  `units/` and `relations/`, found by walking up from each checked file's directory over the
  three names that file lists in order ── `docs/decisions`, `report/decisions`, `decisions`
  (`scripts/new_decision.py:67`, `LEDGER_DIRS`, and `find_root` below it). What is discovered is
  that root, never the units directory under it: `--decisions-root PATH` overrides the walk with
  a root of the same level, and rule 4 reads `<root>/units/`, which resolves to
  `docs/decisions/units/` here and to `report/decisions/units/` in MSprimary. Not found → exit 2,
  never exit 0. Rules 3 and 4 read only `<root>/units/`; the frozen prose files, which sit
  directly under `<root>`, are never consulted.
- `--self-test` builds its fixtures in a temporary directory, asserts each of the four rules
  fires and that the two at-the-cap cases pass, prints `ALWAYS-LOADED-SELFTEST-OK` and exits
  0. The over-cap fixture is generated, 3865 bytes of synthetic filler: that is the size of
  the largest real bullet in MSprimary's `report/knowledge.md`, measured there and not copied.

**What the tests cover** (`tests/test_check_always_loaded.py`, one test each)
- each of the four rules fires, exit 1, and the message contains the measured number
- exactly 32768 bytes passes; exactly 32769 fails
- exactly 1200 bytes passes; exactly 1201 fails
- a bullet carrying only a bare date fails rule 3
- a pointer to an absent unit file fails rule 4 and names the id
- no path given exits 2; an unreadable path exits 2; a missing decisions root exits 2

**Acceptance**: both files exist, `--self-test` prints its token, the module's tests pass, and
the script exits 2 when called with no path.

**Validation**:
```
cd ~/harness/agent-harness
out=$(python3 scripts/check_always_loaded.py --self-test); rc=$?
[ $rc -eq 0 ] && [ "$out" = ALWAYS-LOADED-SELFTEST-OK ] && echo P1-SELFTEST-OK
python3 -m unittest -q tests.test_check_always_loaded && echo P1-TESTS-OK
python3 scripts/check_always_loaded.py; [ $? -eq 2 ] && echo P1-NOARG-OK
python3 scripts/check_decision_records.py > /dev/null; [ $? -eq 0 ] && echo P1-LEDGER-BASE-OK
```
Expected: `P1-SELFTEST-OK`, `P1-TESTS-OK`, `P1-NOARG-OK` and `P1-LEDGER-BASE-OK`, each on its
own line. The token is captured rather than piped into `grep` so the script's own exit is
tested: piped, a zero from `grep` would hide a non-zero from the script. `P1-LEDGER-BASE-OK`
is the frame's "existing check is exit 0" baseline, taken here because this is the last phase
that runs before anything writes to the ledger.

**Escalation**: nothing here is irreversible. Escalate only if the repository has no
`docs/decisions/units` directory, which would mean the pointer rule has no target form to
check ── a hole this plan does not cover.

**When it does not work**:
- `python3 -m unittest discover -s tests` does not finish inside 120 s in this repository
  (measured this session). The Validation names the single module instead, which is the form
  to keep; do not fall back to full discovery here. Phase 5 pays for the full suite once.
- `--self-test` exits 2 because a temporary directory has no decisions root above it: the
  self-test passes `--decisions-root` at its own fixture root. Visible condition: exit 2 with
  the message naming the walk.
- A rule's message cannot name a number because the offending bullet is binary or undecodable
  UTF-8: the file fails rule 1 on its byte size first, which needs no decode. Keep rule 1
  before any decode.

### Phase 2: the TODO row checker

**Targets**:
- create: `scripts/check_todo.py`
- test: `tests/test_check_todo.py`

**Interfaces**:
- Consumes: nothing from Phase 1. The two scripts share no code; the key names, the `p` range
  and the `done` shape come from Global Constraints.
- Produces: the command `python3 scripts/check_todo.py <path>`, exit 0 pass / 1 a rule fired /
  2 could not evaluate, printing `TODO-OK` and the row count on success. Phase 3 runs it on the
  file it converts; Phase 5 registers it in the route.

**What the script decides**
- One JSON object per line. A line that is not a JSON object, or whose key set is not exactly
  `{body, p, done}`, fails: an extra key is the drift this schema exists to stop, and a
  missing key is an incomplete row.
- `body` is a non-empty string. No byte cap here: the `constraint` slot names exactly three
  keys and two byte caps, and both caps are on the always-loaded layer, not on a TODO row.
  A per-item cap is in neither the slot table nor the question ledger.
- `p` is an integer 1, 2 or 3. A string `"2"` fails.
- `done` is a string matching the runnable shape: after an optional leading `! `, it starts
  with `test `, `[ `, `grep -q `, or `python3 `, and contains none of `;`, `&&`, `||`, `$(`,
  a backtick, or a newline. The check reads the shape and never runs the string.
- The file's rows are read in order; the check does not sort and does not require sorting.
  Order within equal `p` is the file's order, which is data, not a rule to enforce. That a
  reader takes the lower `p` first is a rule for the reader, stated in Phase 4's role
  definition, not a property a checker can observe in the file.
- Exit 2 when the file is absent or unreadable; exit 1 for any rule above, naming the line
  number and the key at fault.

**What the tests cover** (`tests/test_check_todo.py`, one test each)
- a valid one-row file passes and prints `TODO-OK`
- a row missing `body`, missing `p`, or missing `done` fails, exit 1, naming the key
- a row with a fourth key fails, naming the extra key
- `p` as `0`, `4`, `"2"` and `2.0` each fail
- `done` as free prose (`the owner decides`) fails
- `done` containing `;`, `&&`, `` ` `` or `$(` fails
- `done` as `! grep -q X path` passes
- a line that is not JSON fails, exit 1, naming the line number
- an absent file exits 2
- the check does not run `done`: a row whose `done` is
  `python3 -c "open('<tmp>/todo-exec-canary','w')"` ── a valid shape, since it begins `python3 `
  and carries none of the forbidden characters ── is checked, and the test asserts
  `<tmp>/todo-exec-canary` does not exist after the check returns. The canary is not created
  beforehand: running this `done` is the only thing that can bring it into existence, so its
  absence is the assertion. An mtime assertion would prove nothing, because `test ! -e` neither
  writes nor reads the file it names.
  This is the one rule of the three-key schema that a shape test cannot observe from outside

**Acceptance**: the module and its test module exist, the tests pass, and the module exits 2
rather than 0 on a path it cannot read.

**Validation**:
```
cd ~/harness/agent-harness
python3 -m unittest -q tests.test_check_todo && echo P2-TESTS-OK
python3 scripts/check_todo.py /nonexistent/todo.jsonl > /dev/null 2>&1; [ $? -eq 2 ] && echo P2-NOARG-OK
```
Expected: `P2-TESTS-OK` and `P2-NOARG-OK`, each on its own line. `P2-NOARG-OK` is asserted here
and not left to the test module alone, because it is the contract Phase 5's route depends on: a
checker that exits 0 on a file it never read is a green route over an absent file.

**Escalation**: none. One new module and one new test module, both revertable from git.

**When it does not work**:
- The module cannot separate an unreadable file from a rule violation, because both leave by the
  same error path. Visible condition: `python3 scripts/check_todo.py /nonexistent/todo.jsonl`
  exits 1 and names a rule. Then open the file before any rule runs and exit 2 on `OSError`;
  the three-valued contract is what Phase 5's route reads, and a 1 there means a real row failed.
- `python3 -m unittest -q tests.test_check_todo` cannot import the module, because this
  repository carries no `tests/__init__.py` and relies on the working directory being on
  `sys.path`. Visible condition: `ModuleNotFoundError: No module named 'tests'`. Then run it by
  path, `python3 -m unittest -q tests/test_check_todo.py`, which needs no package; both forms
  were run against `tests/test_check_decision_records.py` in this tree and both reported `OK`.

### Phase 3: converting docs/TODO.md to docs/TODO.jsonl

**Targets**:
- create: `docs/TODO.jsonl`
- delete: `docs/TODO.md`

**Interfaces**:
- Consumes: from Phase 2, the command `python3 scripts/check_todo.py <path>` with its three exit
  codes and its `TODO-OK <row count>` line, and the three keys `body`, `p` and `done`.
- Produces: `docs/TODO.jsonl` with `SRC - DEL` rows, where `SRC` is the top-level bullet count of
  `docs/TODO.md` read at this phase's start and preserved at `git show HEAD~1:docs/TODO.md`, and
  `DEL` is the number of `dropped: ` lines in the converting commit's message. Phase 4's rewritten
  role table names `docs/TODO.jsonl`.

**What goes into `docs/TODO.jsonl`**
- The source count is counted at execution, not frozen here. Owner ruling, 2026-09-29, on the
  audit's round-1 escalation: `docs/TODO.md` is edited by other sessions in this same tree ──
  it held 24 bullets in `HEAD` and 30 in the working tree on the day this plan was written,
  six having been appended that day by another session's audit. So the phase counts
  `grep -c '^- ' docs/TODO.md` first, calls that `SRC`, and converts what is there. Every
  count below is written against `SRC`, and the frame's "24 のうち20件" is read as
  "`SRC` minus the items that are not work". `DEL` is the number of those items, measured at
  execution by the rule below; on the day this plan was written it is 3, and the Validation
  derives it from the commit message rather than assuming it.
- `SRC - DEL` rows, from the `SRC` bullets of `docs/TODO.md` at execution:
  - `SRC - DEL - 1` rows carry one item each, `body` holding the item's text with its `P<n>:` prefix and
    its trailing `[...]` bracket removed, the bracket's words folded into `body` where they
    carry information the body does not already hold.
  - 1 row carries the front half of the item beginning
    ``- P2: exsource `web-chatgpt` after the smoke``: its `measure ensure_temporary` half.
    The half beginning `decide whether exsource returns to --temporary so the chats leave the
    owner's history` is the owner's call about their own history and is deleted with the three
    below.
- 3 items are not converted and are deleted, because each one's finish is the owner's intent
  and no observation of the tree can state it:
  - the item beginning ``- P2: Decide whether the codex half of the fleet is meant to be ungated``
  - the item beginning ``- P2: Decide whether a write-path ownership test is wanted for `scripts/seams.py` ``
  - the item beginning ``- P3: herdr-ops: measure dual-client per-client Done badges`` ── a second
    herdr client does not exist and attaching one is the owner's act, so the work cannot start
- No holding file is created. This phase makes exactly two commits, in this order:
  - **the preserving commit**: `docs/TODO.md` alone, staged exactly as the working tree holds it,
    with no edit of any kind, and made with `--allow-empty` so that it exists even where the
    working tree already matches `HEAD` and there is nothing to stage. Its only job is to put the source into history before the next
    commit removes it. It is needed because the file is dirty at execution ── on 2026-09-29 it
    held 24 bullets in `HEAD` and 30 in the working tree, six appended that day by another
    session ── and a delete commit records its diff against `HEAD`, so those six would never
    enter history and would be unrecoverable. Its message says it commits another session's
    uncommitted additions unchanged, so the authorship is readable from the log.
    Owner ruling, 2026-09-29, on the audit's round-2 escalation. It is made as a pathspec commit,
    `git commit --allow-empty -- docs/TODO.md`, which takes that one path's working-tree state and
    ignores the rest of the index; nothing is staged for it. This tree's index is shared, so a
    bare `git commit` ── with or without a preceding `git add` ── would carry in whatever another
    session had staged.
  - **the converting commit**: `docs/TODO.jsonl` and the deletion of `docs/TODO.md`. The two
    scripts were committed by Phase 2 and are not restaged here. `docs/TODO.jsonl` is new, so it
    is added first; the commit itself is again a pathspec one,
    `git commit -- docs/TODO.jsonl docs/TODO.md`. Measured on a fixture with a foreign path staged
    throughout: both commits touched only their own paths and that path was still staged after. Its message lists the deleted
    items as `dropped: ` lines and the deleted half as a `split-dropped: ` line, by their
    opening words, so `git log --grep` finds them, plus one line `source-blob: <sha>` holding
    `H0`, the `git hash-object` of `docs/TODO.md` as the conversion read it, taken in the same
    step as `SRC`.
  After both, `git show HEAD~1:docs/TODO.md` reads the working tree's original in full, and
  `HEAD~1` is the preserving commit whether or not it carried a change. `--allow-empty` is what
  makes that unconditional: the scope of `HEAD~1` is then read from the commit's own file list,
  which is `docs/TODO.md` or nothing at all, and never from a line the phase wrote about itself.
  An earlier draft recorded `preserving-commit: <sha>|none` in the converting commit and trusted
  it; `none` was then the executor's word for its own scope, which no command could check.
- Every row's `done` is written from what the item itself already states. The three deletions
  and the one split above are named because they were measured; the rule that selects them is
  that the item's finish is the owner's own intent and no observation of the tree can state it.
  If a bullet added after this plan was written meets that same rule, it is deleted too. The
  commit message carries one line per whole-item deletion, each beginning `dropped: ` followed
  by the item's opening words, and one line beginning `split-dropped: ` for the half of the
  split item that goes. The row count is then `SRC` minus the number of `dropped: ` lines, which
  the Validation derives rather than naming, and `split-dropped: ` is counted separately because
  the split leaves one row behind and does not change the arithmetic. The six bullets another
  session appended on 2026-09-29 were read against the rule and none meets it: each one's finish
  is a file, a measurement or a decision record that a command can observe.

**Acceptance**: `docs/TODO.jsonl` holds one row per converted bullet and passes the check, the
split item's front half is present and its back half absent where the source still held that
item, each of the three deleted items appears in no row and, where the source still held it, in
the converting commit's message, `docs/TODO.md` no longer exists but its full working-tree text
is readable at `git show HEAD~1:docs/TODO.md`, and neither commit touches a path outside this
phase's Targets.

**Validation**:
```
cd ~/harness/agent-harness
msg=$(git log -1 --format=%B); pre=$(git show HEAD~1:docs/TODO.md)
src=$(printf '%s\n' "$pre" | grep -cE '^- P[123]: ')
rows=$(grep -c '[^[:space:]]' docs/TODO.jsonl)
out=$(python3 scripts/check_todo.py docs/TODO.jsonl); rc=$?
[ $rc -eq 0 ] && [ "$out" = "TODO-OK $rows" ] && echo P3-CHECK-OK
[ ! -e docs/TODO.md ] && echo P3-MD-GONE
del=$(printf '%s\n' "$msg" | grep -c '^dropped: ')
[ "$src" -gt 0 ] && [ "$rows" -eq "$((src - del))" ] && echo P3-COUNT-OK
blob=$(printf '%s\n' "$msg" | sed -n 's/^source-blob: //p')
[ -n "$blob" ] && [ "$(git rev-parse HEAD~1:docs/TODO.md)" = "$blob" ] && echo P3-PRESERVE-OK
pf=$(git show --name-only --format= HEAD~1); pok=$?
[ $pok -eq 0 ] && { [ "$pf" = docs/TODO.md ] || [ -z "$pf" ]; } && echo P3-PRESCOPE-OK
files=$(git show --name-only --format= HEAD); grc=$?
[ $grc -eq 0 ] && [ -n "$files" ] && [ -z "$(printf '%s\n' "$files" | grep -vE '^docs/TODO\.(jsonl|md)$')" ] && echo P3-SCOPE-OK
sp=$(printf '%s\n' "$pre" | grep -c 'ensure_temporary')
if [ "$sp" -gt 0 ]; then grep -q 'ensure_temporary' docs/TODO.jsonl && ! grep -q 'leave the owner' docs/TODO.jsonl && printf '%s\n' "$msg" | grep -q '^split-dropped: .*decide whether exsource returns' && echo P3-SPLIT-OK
else [ -n "$pre" ] && echo P3-SPLIT-OK; fi
grep -qE 'codex half of the fleet|write-path ownership test|dual-client per-client' docs/TODO.jsonl; drc=$?
[ -s docs/TODO.jsonl ] && [ $drc -eq 1 ] && echo P3-DROPPED-OK
c=0; for k in 'codex half of the fleet' 'write-path ownership test' 'dual-client per-client'; do
printf '%s\n' "$pre" | grep -q "$k" || { c=$((c+1)); continue; }
printf '%s\n' "$msg" | grep -q "^dropped: .*$k" && c=$((c+1)); done
[ -n "$pre" ] && [ "$c" = 3 ] && echo P3-COMMIT-OK
```
Expected: `P3-CHECK-OK`, `P3-MD-GONE`, `P3-COUNT-OK`, `P3-PRESERVE-OK`, `P3-PRESCOPE-OK`,
`P3-SCOPE-OK`, `P3-SPLIT-OK`, `P3-DROPPED-OK` and `P3-COMMIT-OK`.
`src` is read from the preserved blob, the text this phase converted; `git show HEAD --
docs/TODO.md` would instead count the deletion diff against the previous commit, which on
2026-09-29 is 24 lines against 30 bullets, so a correct execution would fail. No count and no
item name is fixed here. `del` counts the commit's own `dropped: ` lines unfloored, since another
session may have removed every excluded bullet first; `P3-COMMIT-OK` asks of each excluded item
that the preserved source held it and the message named it, or that it was already gone; and
`P3-SPLIT-OK` asks for the front half, the absent back half and a `split-dropped: ` line naming
the deleted half by its opening words, and asks for all three only where the preserved source
still held the half this phase keeps. It is gated on `ensure_temporary`, not the item's opening
words, which another session's rewrite left behind without the half (measured 2026-09-30: 1, 0). `P3-PRESERVE-OK` compares the preserved blob against `source-blob: `
and fails on stale text. `P3-PRESCOPE-OK` reads `HEAD~1`'s own file list, which `--allow-empty`
makes unconditionally the preserving commit's: `docs/TODO.md` alone, or nothing where there was
nothing to preserve. Every one of them is gated on its own input being readable, so an absent
`HEAD~1` or an unreadable message makes them fail rather than print.

**Escalation**: deleting `docs/TODO.md` is reversible from git and is not an escalation. Escalate
only if a bullet cannot be assigned a `done` from its own text and is not one of the four named
above ── that is a hole, and it comes back as the item's text plus the two candidate readings of
its finish.

**When it does not work**:
- One of the four named exclusions is no longer in the file, because another session removed it.
  Visible condition: any of the four
  `grep -c 'codex half of the fleet' docs/TODO.md`,
  `grep -c 'write-path ownership test' docs/TODO.md`,
  `grep -c 'dual-client per-client' docs/TODO.md` or
  `grep -c 'ensure_temporary' docs/TODO.md`
  prints 0 before conversion. Then that deletion has already happened and gets no `dropped: ` or
  `split-dropped: ` line. Nothing in this document is edited for it: every token above reads the
  preserved source first, so an item the source no longer held satisfies its token, and
  `P3-COUNT-OK` counts the `dropped: ` lines the message actually carries. The plan is read-only
  to its executor.
- Another session edits `docs/TODO.md` between the count and the commit. Visible condition: the
  executor takes `H0=$(git hash-object docs/TODO.md)` in the same step it takes `SRC`, and
  `git hash-object docs/TODO.md` differs from `H0` immediately before the delete is staged.
  A `git diff` against HEAD cannot serve here: this tree already carries that file dirty, so a
  non-empty diff is the standing state and says nothing about an intervening write. Then re-take
  `SRC` and `H0` and re-convert; the conversion is mechanical and re-running it costs nothing.
  If the preserving commit was already made it now holds stale text: amend it with its pathspec,
  `git commit --amend --no-edit -- docs/TODO.md`, before re-converting ── it is this phase's own
  unpushed commit, so the amend rewrites nothing anyone else holds. The pathspec is not optional
  here for the same reason it is not optional above: a bare `--amend` commits the whole index, so
  it would fold another session's staged paths into this phase's commit. Measured on a fixture
  with a foreign path staged: the amend took the new text, touched only `docs/TODO.md`, kept its
  subject, and left the foreign path staged. Without the amend `P3-PRESERVE-OK` fails, because
  `HEAD~1` would preserve a text the conversion did not read.
- An item's `[...]` bracket holds the only information about its finish. Then the bracket's words
  go into `done` if they fit the shape, and into `body` if they do not. Visible condition: the
  body without the bracket names no file, command or test.
- `P3-PRESCOPE-OK` does not print. Visible condition: `git show --name-only --format= HEAD~1`
  lists a path other than `docs/TODO.md`. That means the preserving commit carried another
  session's staged work, which means it was made without its pathspec: the index is shared, so a
  bare `git commit` carries in whatever was staged before this phase started. Both commits are
  this phase's own and unpushed. First, before anything is moved, the path must be absent both
  ways: `[ ! -e docs/TODO.md ] && [ ! -L docs/TODO.md ] &&
  [ -z "$(git diff --cached --name-only -- docs/TODO.md)" ]`. `-L` is there because `-e` follows
  the link and is false for a dangling one, which the checkout would then replace with a file.
  The converting commit deleted that file, so anything there now was put back by another session:
  the recovery stops and is reported ── a path overlap this session does not resolve alone. Both
  halves are needed because `git checkout "$P" -- docs/TODO.md` below writes that path's
  working-tree file and its index entry, and neither half sees the other's case. Measured on a
  fixture reproducing the accident: clean gives absent and empty; an unstaged recreation gives
  present and empty, and the checkout did overwrite it; a staged-only recreation gives absent and
  `docs/TODO.md`. Being this phase's Target makes neither this phase's to overwrite. Then take `P=$(git rev-parse HEAD~1)` and `git reset --soft HEAD~2`,
  which moves HEAD back two commits and touches neither the index nor the working tree ──
  `--mixed` must not be used here, because it clears the whole index and this index carries other
  sessions' staged paths. Then `git checkout "$P" -- docs/TODO.md` puts the preserved text back;
  the foreign work that caused this recovery is inside `$P` and returns with it. The
  preserving commit is remade in the pathspec form above, `git rm docs/TODO.md` takes the
  restored file back out of the working tree, and the converting commit is remade. The delete is
  a step of its own because `git commit -- <paths>` takes each path's working-tree state: with the
  file restored and not removed again, the commit records no deletion and `P3-MD-GONE` fails.
  Go back two commits only: `HEAD~3` is Phase 2's own commit.
- `P3-SCOPE-OK` does not print. Visible condition: `git show --name-only --format= HEAD` lists a
  path outside this phase's two Targets ── again a commit made without its pathspec.
  `git reset --soft HEAD~1` moves HEAD back one commit without touching the index or the tree,
  and `git commit -- docs/TODO.jsonl docs/TODO.md` remakes it in the pathspec form. `--mixed`
  would clear the whole index, including paths another session had staged, which is the one thing
  this phase must not do. Go back one commit only: `HEAD~2` would undo the
  preserving commit and put another session's additions back out of history. The check reads the commit's own file
  list rather than `git status`, because this tree carries other sessions' uncommitted work ── on
  2026-09-29 it held fifteen such paths ── and a whole-tree status cannot tell this phase's
  changes from theirs.

### Phase 4: the role definition, and the decisions unit its bullets point at

**Targets**:
- modify: `harness/global/CLAUDE.md`
- modify: `harness/global/reference/doc-governance-detail.md`
- create: `scripts/check_doc_roles.py`
- test: `tests/test_check_doc_roles.py`
- create, through `python3 scripts/new_decision.py unit`: two records under
  `docs/decisions/units/`. Their ids are allocated by the tool and are not chosen here. The
  first records the three-role rule; its `question` field contains the exact phrase
  `three roles replace the four-role rule`. The second moves the language policy into unit
  form, because the always-loaded layer's two language bullets need a pointer and the pointer
  form admits only a unit id (Global Constraints); its `question` field contains the exact
  phrase `the language policy decision moves to unit form`, and its `provenance` names
  `_dev/archive/decisions/2026-07-17-english-unification.md` as its basis. Owner ruling, 2026-09-29.
- modify: `harness/generated/AGENTS.md`, regenerated by `python3 scripts/render_harness.py`.
  It is generated from `harness/global/CLAUDE.md` (`scripts/render_harness.py` lines 149-152
  build the text, line 179 binds it to that path), so editing the source makes it stale and
  `render_harness.py --check` fails until it is regenerated. It is a Target, not an alternative.

**Interfaces**:
- Consumes: from Phase 1, the command `python3 scripts/check_always_loaded.py <path>` and its
  exit codes. From Phase 3, the name `docs/TODO.jsonl`, and from Phase 2 the three keys `body`,
  `p` and `done`, which the rewritten role table and the reference file both name.
- Produces: `harness/global/CLAUDE.md` naming three roles and passing
  `check_always_loaded.py`; the command `python3 scripts/check_doc_roles.py`, taking no
  argument, printing `ROLES-OK` on success and exiting 0, exiting 1 with the offending line
  named when a retired role is named as a role or a role is missing, and exiting 2 when either
  of the two files it checks ── `harness/global/CLAUDE.md` or
  `harness/global/reference/doc-governance-detail.md` ── cannot be read, which is the same case
  the script contract below states ── the same three-valued contract as Phase 1's
  script, because Phase 5 registers both in the same list and `scripts/check.py` distinguishes
  them; the two new unit ids, which Phase 5 does not read but whose files Phase 5's
  `P5-LEDGER-OK` validates; and a regenerated `harness/generated/AGENTS.md`.

**What `harness/global/CLAUDE.md` becomes**
- `## Language policy` keeps its two bullets unchanged in substance. Each gains a pointer to
  the second unit this phase writes. The policy's own decision exists only in the frozen prose
  ledger (`_dev/archive/decisions/2026-07-17-english-unification.md`, whose `Language line:` bullet
  states it); every unit under `docs/decisions/units/` was searched this session and none
  decides it. Since the pointer form admits only a unit id, the phase writes the unit rather
  than widening the form ── the owner's ruling of 2026-09-29 on the audit's round-1
  escalation. This is what makes the file pass Phase 1's rule 3; the file carries 4 bullets
  and 0 pointers today, measured this session.
- `## Documentation governance` becomes the three-role table and nothing else. The table carries
  the five columns the outcome slot names ── role, file, when it is read, when it is written, what
  it holds ── and the third column takes only two values, `every time` or `when needed`, because
  one row is the first and every other row is the second. `STATUS`, `archive`, `owner-rulings` and
  `reference` are not named as roles anywhere in the file.
  - always-loaded knowledge ── the repository's root `AGENTS.md` ── every time ── when a fact from
    outside the tree is learned ── a fact no command in the tree can reproduce: who is inside the
    company, a form's printed variants, a client's convention, an engine's quirk
  - what is next ── `docs/TODO.jsonl` ── when needed ── when the next work is decided ── one JSON
    object per line with exactly `body`, `p`, `done`
  - why it was decided ── `docs/decisions/units/` ── when needed ── when a decision is reached ──
    the fixed-field record `scripts/new_decision.py` writes
- The `what it holds` column carries a description, not a borrowed datum. The outcome slot's
  instance for this cell (`西村さんは社内(自社)の人`) is a real person's fact living in another
  repository; Global Constraints forbid copying it here, so the cell names the kind of fact instead.
- The first row's file is the repository's root `AGENTS.md`, which is the norm for a repository.
  This repository has no root `AGENTS.md`: the file that is always loaded here is
  `harness/global/CLAUDE.md` itself, reached through the `~/.claude/CLAUDE.md` symlink. That is why
  Phase 5 points `check_always_loaded.py` at `harness/global/CLAUDE.md` and not at a root
  `AGENTS.md` this repository does not have.
- The caps, the pointer rule and the split rule do not go in this file. One trigger line points
  at `harness/global/reference/doc-governance-detail.md`, which is the same two-tier pattern the
  section already used. A rule enumerated in the always-loaded layer goes stale in 7 repositories
  the moment it changes; a trigger line does not.
- Every bullet in the file carries a pointer, because Phase 1's rule 3 admits no exception.
  The governance bullets point at the first unit this phase writes, the language bullets at
  the second.
- `## Repository shape` keeps the tree but drops every line that names a retired role:
  `STATUS.md`, `archive/`, `knowledge.md`, `owner-rulings.md` and `reference/` lines are removed,
  and `TODO.md` becomes `TODO.jsonl` with its description rewritten to the three keys. The
  directories may still exist in a repository; what goes is the claim that they are governance
  roles. This is the section commit `3362925e` added and it is the reason done_criteria (1) is
  a grep and not a reading.

**What `harness/global/reference/doc-governance-detail.md` becomes**
- `## must-read-minimum state layer (knowledge + rulings, with why-pointers)` is replaced by the
  always-loaded layer's rules: the two byte caps, at-the-cap allowed, one bullet's definition, the
  pointer forms, existence checked, and the cap as the split trigger with a trigger line left
  behind. It names `scripts/check_always_loaded.py` as what enforces them. `rulings` is not a role
  and the section does not name it as one; the 80-line cap it cited is gone.
- A new section `## the TODO queue's three keys` states the rules no checker can observe, and
  states that they are for the writer and the reader, not for the check: `p` is 1, 2 or 3 and
  the reader takes the lower number first, order within one `p` is the file's own order, and a
  finished item is deleted from the file rather than marked ── the frame's 「終わった項目は消す」.
  A check cannot enforce any of the three: it cannot see which item a reader took, and it cannot
  know an item is finished without running its `done`, which the schema forbids. The section
  says so, so that a later reader does not mistake the silence for an omission.
- `## what is not TODO` keeps its list, because the measurement that 3 of this repository's own 24
  items violated it is evidence the list is right, and loses the sentence
  `TODO is work this repo can start (Active) or will start when a named trigger fires (Deferred)`,
  which names two sections `docs/TODO.jsonl` does not have. Its closing pointer to
  `skills/rika-chan/reference/repo-shape.md` and `check_six_roles.py` is left as it is: the
  retirement plan clears it, and clearing it here would collide with an accepted plan.
- `## optional roles`, `## the "won't do" lookup`, `## per-unit decision record (unit form)` and
  `## decisions ledger split (once large)` are unchanged. None of them names a retired role as a
  role; `sources` is described as optional and is not one of the four names.

**What `scripts/check_doc_roles.py` decides**
- It checks two files, `harness/global/CLAUDE.md` and
  `harness/global/reference/doc-governance-detail.md`, named in the script, not on argv: this
  check is about two specific documents, so a path argument would only let a caller point it
  somewhere it means nothing.
- Rule 1: in either file, a line that names `STATUS`, `archive`, `owner-rulings` or `reference`
  as a role fails. "As a role" is decidable as: the line matches `-\s+\S*(STATUS|archive|
  owner-rulings|reference)\S*\s*(=|──|--|:)` , which is the shape every role line in both files
  uses today. A prose mention that is not a role line passes, which is why
  `## what is not TODO`'s pointer to `repo-shape.md` survives.
- Rule 2: `harness/global/CLAUDE.md`'s `## Documentation governance` section names exactly three
  roles, matched by their three file names `AGENTS.md`, `docs/TODO.jsonl` and
  `docs/decisions/units`. Four or two fails.
- Rule 3: that section contains no cap number. `32768` or `1200` appearing there fails: the
  numbers live behind the trigger line, and a number in two places is a number that disagrees
  with itself.
- Rule 4: `harness/global/CLAUDE.md`'s repository-shape tree names no retired role as an entry.
  Rule 1 cannot reach these lines: it anchors on `-\s+`, and a tree line begins with a
  box-drawing character. The `docs/` block is the run of tree lines after the entry `docs/` and
  before the next line matching `^[│├└]── `; inside it, an entry named `STATUS.md`,
  `owner-rulings.md`, `knowledge.md`, `archive/` or `reference/` fails. Outside it nothing is
  checked, so `_dev/archive/` passes, and the `reference/` inside `## Language policy` is not a
  tree line at all.
- Prints `ROLES-OK` and exits 0 when all four hold; exits 1 naming the file, the line number and
  the rule; exits 2 when either file is missing.

**What the tests cover** (`tests/test_check_doc_roles.py`, one test each)
- a fixture pair satisfying all four rules, its `docs/` tree block naming no retired entry,
  prints `ROLES-OK`
- a role line naming `STATUS.md` fails rule 1 and names the line number
- a prose sentence containing the word `archive` outside a role line passes
- a governance section naming four file names fails rule 2; naming two fails rule 2
- `32768` inside the governance section fails rule 3
- a tree whose `docs/` block still carries `STATUS.md` fails rule 4 and names the line number
- a tree carrying `_dev/archive/` outside the `docs/` block passes rule 4
- a missing file exits 2

**Acceptance**: both documents are rewritten, the unit exists, `check_doc_roles.py` prints
`ROLES-OK`, `check_always_loaded.py` passes on `harness/global/CLAUDE.md`, and the tests pass.

**Validation**:
```
cd ~/harness/agent-harness
out=$(python3 scripts/check_doc_roles.py); rc=$?
[ $rc -eq 0 ] && [ "$out" = ROLES-OK ] && echo P4-ROLES-OK
python3 scripts/check_always_loaded.py harness/global/CLAUDE.md && echo P4-LAYER-OK
python3 -m unittest -q tests.test_check_doc_roles && echo P4-TESTS-OK
[ "$(grep -cE 'STATUS\.md|owner-rulings|knowledge\.md|frozen history|a subject that outgrew' harness/global/CLAUDE.md)" = 0 ] && echo P4-GREP-OK
python3 scripts/render_harness.py --check && echo P4-RENDER-OK
[ "$(grep -rlF 'three roles replace the four-role rule' docs/decisions/units/ | wc -l | tr -d ' ')" = 1 ] && echo P4-UNIT-OK
[ "$(grep -rlF 'the language policy decision moves to unit form' docs/decisions/units/ | wc -l | tr -d ' ')" = 1 ] && echo P4-LANG-UNIT-OK
```
Expected: `P4-ROLES-OK`, `P4-LAYER-OK`, `P4-TESTS-OK`, `P4-GREP-OK`, `P4-RENDER-OK`,
`P4-UNIT-OK` and `P4-LANG-UNIT-OK`. `P4-GREP-OK` greps the whole file, not only its bullet
lines, and it spells the retired names the way the repository-shape tree spells them ── bare
`STATUS.md`, `owner-rulings.md`, `knowledge.md`, `archive/` and `reference/`, with no `docs/`
prefix, as `harness/global/CLAUDE.md` lines 26 and 31-34 carry them today. A `docs/`-anchored
regex counts zero while every one of those lines stays. `archive/` and `reference/` are reached
through their tree comments (`frozen history`, `a subject that outgrew`) rather than by the
bare word, because `_dev/archive/` and the language policy's own `reference/` both survive this
phase and a bare word would fail on them. The two unit assertions are on
content, not on a file count: another session writes to this same ledger ── it added
`docs/decisions/units/d-ah-20260929-215049.md` on 2026-09-29 ── so a count proves nothing
about who wrote what, while a phrase this phase put in its own `question` field does.

**Escalation**: writing a decisions unit is append-only and its id is allocated by the tool, so it
cannot overwrite another session's record ── not an escalation. Escalate only if
`scripts/new_decision.py unit` rejects the body twice for different reasons, which would mean the
unit form's required fields are not what this plan read them to be ── a hole.

**When it does not work**:
- `P4-RENDER-OK` fails because `harness/generated/AGENTS.md` is still stale after the regenerate
  step. Visible condition: `--check` naming `harness/generated/AGENTS.md`. Then the regenerate
  step did not run or did not land; run `python3 scripts/render_harness.py` again and stage that
  one path, which is this phase's declared Target. If `--check` instead names any other path,
  stop: `expected()` at `scripts/render_harness.py:178-182` would be building a second output
  from this file that this plan did not read, and staging an undeclared path would break the
  Global Constraint that a phase stages only its own Targets. That is a hole ── report the path
  `--check` named and the line of `expected()` that produced it.
- `P4-LANG-UNIT-OK` does not print because `scripts/new_decision.py unit` rejects a record whose
  basis is a frozen prose entry. Visible condition: the tool exits non-zero naming `provenance`
  or `basis`. Then the `provenance` field carries the prose filename as free text in `basis=`
  rather than as a structured reference; the field is a string and the repository's own oldest
  unit `d-ah-20260726-001` already carries a filesystem path there.
- Rule 1's regex also matches a line in `## per-unit decision record` that names
  `docs/decisions/relations/`. Visible condition: `check_doc_roles.py` fails on a line inside that
  section. Then rule 1 is scoped to the two sections that hold role lines
  (`## Documentation governance`, `## Repository shape`) rather than the whole file, and the test
  for the surviving prose mention is extended to cover the relations line.

### Phase 5: register both checks and prove nothing else moved

**Targets**:
- modify: `scripts/check.py`

**Interfaces**:
- Consumes, each with the three-valued exit contract (0 pass, 1 rule broken, 2 could not be
  evaluated) its own phase declares:
  - from Phase 1: `python3 scripts/check_always_loaded.py <path>`, and its no-argument mode
    `python3 scripts/check_always_loaded.py --self-test`, which prints the single line
    `ALWAYS-LOADED-SELFTEST-OK` and exits 0
  - from Phase 2: `python3 scripts/check_todo.py <path>`, printing `TODO-OK <row count>`
  - from Phase 3: the path `docs/TODO.jsonl`, which is the argument the route gives that command
  - from Phase 4: `python3 scripts/check_doc_roles.py`, taking no argument and printing
    `ROLES-OK`; the two rewritten documents `harness/global/CLAUDE.md` and
    `harness/global/reference/doc-governance-detail.md`; and the two decision units it wrote, whose
    `question` fields contain `three roles replace the four-role rule` and
    `the language policy decision moves to unit form` ── this phase asserts them but does not
    read their ids; and `harness/generated/AGENTS.md`, which Phase 4 regenerates and the route's
    own `render_harness.py --check` reads
- Produces: `python3 scripts/check.py` exiting 0 with the three new checks in its route. Nothing
  later consumes this; it is the last phase.

**What changes in `scripts/check.py`**
- Three commands join the existing four-entry `commands` list, after
  `scripts/check_decision_records.py` and before the unittest discovery, so a governance failure
  is reported before the suite's runtime is spent:
  - `[sys.executable, "scripts/check_always_loaded.py", "harness/global/CLAUDE.md"]`
  - `[sys.executable, "scripts/check_todo.py", "docs/TODO.jsonl"]`
  - `[sys.executable, "scripts/check_doc_roles.py"]`
- Nothing else in the file changes. The loop, the exit handling and the print already do what
  these three need.

**Acceptance**: `scripts/check.py` runs the three new checks, each exactly once and each with the
argument declared above, runs every command already in its route, lists no command twice, and
exits 0. The decisions ledger is untouched in form: its existing validator still passes over its records, and a new record can
still be written by the existing writer.

**Validation**:
```
cd ~/harness/agent-harness
route=$(python3 scripts/check.py); rrc=$?
[ $rrc -eq 0 ] && echo P5-ROUTE-OK
py=$(python3 -c 'import sys; print(sys.executable)')
w=0; for a in 'check_always_loaded.py harness/global/CLAUDE.md' \
              'check_todo.py docs/TODO.jsonl' 'check_doc_roles.py'; do
  printf '%s\n' "$route" | grep -qxF "CHECK $py scripts/$a" && w=$((w+1)); done
[ "$w" = 3 ] && echo P5-WIRED-OK
o=0; for s in check_always_loaded check_todo check_doc_roles; do
  [ "$(printf '%s\n' "$route" | grep -cE "^CHECK .*scripts/$s\.py( |\$)")" = 1 ] && o=$((o+1)); done
[ "$o" = 3 ] && echo P5-ONCE-OK
k=0; for a in 'scripts/render_harness.py --check' 'scripts/skillctl.py validate --all' \
              'scripts/check_decision_records.py' '-m unittest discover -s tests'; do
  printf '%s\n' "$route" | grep -qxF "CHECK $py $a" && k=$((k+1)); done
[ "$k" = 4 ] && echo P5-KEPT-OK
[ -z "$(printf '%s\n' "$route" | grep '^CHECK ' | sort | uniq -d)" ] && echo P5-NODUP-OK
python3 scripts/check_decision_records.py > /dev/null; [ $? -eq 0 ] && echo P5-LEDGER-OK
[ "$(grep -rlF 'three roles replace the four-role rule' docs/decisions/units/ | wc -l | tr -d ' ')" = 1 ] && echo P5-UNIT-WRITTEN-OK
[ "$(grep -rlF 'the language policy decision moves to unit form' docs/decisions/units/ | wc -l | tr -d ' ')" = 1 ] && echo P5-LANG-UNIT-WRITTEN-OK
out=$(python3 scripts/check_always_loaded.py --self-test); rc=$?
[ $rc -eq 0 ] && [ "$out" = ALWAYS-LOADED-SELFTEST-OK ] && echo P5-CAP-FIRES-OK
```
Expected: `P5-ROUTE-OK`, `P5-WIRED-OK`, `P5-LEDGER-OK`, `P5-UNIT-WRITTEN-OK`,
`P5-ONCE-OK`, `P5-KEPT-OK`, `P5-NODUP-OK`, `P5-LANG-UNIT-WRITTEN-OK` and `P5-CAP-FIRES-OK`. Phase 4 produces two units and this phase
asserts both, because one of them is what makes the always-loaded layer's language bullets
pointable at all. Four notes on why these are written the way they are. The alternation is
`grep -E`, because BSD grep ── which is what macOS ships and what this plan runs on ── reads
`\|` as a literal, so the basic form would count zero. `P5-WIRED-OK` reads the route's own
`CHECK <argv>` lines rather than grepping `scripts/check.py`, because a comment or a docstring
naming a checker satisfies a line count while wiring nothing; only a command the loop actually
ran prints that line. It tests the three names one at a time rather than counting three matching
lines, because one checker wired twice would satisfy a count while another is missing, and each
pattern carries the argument that checker is declared to take rather than its name alone:
`scripts/check.py` prints the whole argv on the `CHECK ` line (`scripts/check.py:22`), so a
checker wired against some other file, or a `scripts/check_todo.py.bak`, is visible there and
fails the token. The comparison is `grep -qxF` against the whole line, with `$py` taken from the
same interpreter that ran the route, so it is the exact argv and not a suffix of it: a
`CLAUDE.md.bak`, a `docs/TODO.jsonl.bak`, an argument handed to the no-argument
`check_doc_roles.py`, and a line whose argv[0] is something other than that interpreter ──
`CHECK /bin/echo scripts/check_todo.py docs/TODO.jsonl`, which runs no checker ── all fail it.
`P5-NODUP-OK` refuses a route that lists any command twice, and `P5-ONCE-OK` refuses a second
invocation of a new checker under a different argument, which two different lines would hide from
`P5-NODUP-OK` while `P5-WIRED-OK` still found the right one. `P5-KEPT-OK` names the four commands
`scripts/check.py` already ran (`scripts/check.py:15-20`), because this phase's own name is
"prove nothing else moved" and no other token notices a deletion. None of them asks for a total,
because this phase adds three commands to a route other sessions also edit, and a fixed count
would fail on their unrelated addition while proving nothing this phase owes. `P5-UNIT-WRITTEN-OK` asserts a phrase
rather than a file count: the ledger already held 344 unit files before this plan begins
(343 tracked plus `d-ah-20260929-215049.md`, which another session wrote untracked on
2026-09-29), so any threshold of 344 would pass before Phase 4 ran. The frame's baseline of
"exit 0 over 343 records" is taken in Phase 1 as `P1-LEDGER-BASE-OK`, before anything here
writes to the ledger; `P5-LEDGER-OK` is the after-state, which is what "keeps exit 0" means.
Both self-test tokens are captured into a variable instead of piped into `grep`, so the
script's own exit is tested: in a pipeline without `pipefail`, `grep` finding the token
returns 0 no matter what the script exited with.

**Escalation**: none. Every change here is one list in one file, revertable from git.

**When it does not work**:
- `python3 scripts/check.py` does not finish inside the executor's timeout because the unittest
  discovery is slow (measured this session: `discover -s tests` over 53 modules did not finish in
  120 s). Visible condition: a timeout rather than a non-zero exit. Then run the route's commands
  one at a time in the order the file lists them and report each exit; the route is a loop with no
  shared state, so running it stepwise certifies the same thing.
- `P5-ROUTE-OK` fails on a pre-existing red that this plan did not cause. Visible condition: the
  failing command `C` ── one of the original four, spelled exactly as `scripts/check.py` printed
  it on its own `CHECK ` line ── fails the same way at the commit before this plan began. That
  commit is derivable, because `scripts/check_always_loaded.py` did not exist before Phase 1
  created it. Take
  `base=$(git log --diff-filter=A --format=%H -- scripts/check_always_loaded.py | tail -1)^`,
  then `wt=$(mktemp -d)/base` and `git worktree add "$wt" "$base"`, then run `C` with `$wt` as
  the working directory and read its exit, then `git worktree remove "$wt"`. The path is taken
  from `mktemp -d` rather than fixed, because a fixed one left behind by an interrupted run is
  refused by `git worktree add` two ways ── `already exists` while its checkout is still on disk,
  `is a missing but already registered worktree` once that is deleted but not pruned ── and either
  stops the diagnosis instead of running it. An existing empty directory is not refused (git's own
  `t/t2400-worktree-add.sh` tests that case), so a fresh path is the guard, not emptiness. A worktree is used rather than `git show`, which prints a file and runs nothing. Then report both exits and
  stop: a route this plan did not break is not this plan's to fix. `git stash` must not be used
  for this: the tree is shared and carries other sessions' uncommitted work ── fifteen paths on
  2026-09-29 ── and a stash would take theirs with it and is not restored by the diagnosis.
- `P5-LEDGER-OK` fails because Phase 4's unit body is malformed. Visible condition:
  `check_decision_records.py` names the new id. The record is append-only, so correct it by
  writing a second unit with a `supersedes` relation through
  `python3 scripts/new_decision.py relation`, never by editing the first in place.
