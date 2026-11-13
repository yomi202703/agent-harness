# doc-script-gate implementation plan

**Goal**: One gate stands between a rule and a governance document: a rule whose
truth one command decides becomes a script and the document keeps only the line
naming it, and the gate is enforced at the commit boundary rather than described.

**Approach**: The route is taught to announce its own registrations
(`scripts/check.py --list`), so a check can observe registration from the
route's runtime output instead of reading the route's source. A new
`scripts/check_doc_script_gate.py` then holds the gate's consequence as a table:
for each rule already turned into a script, the rule's content must not appear
in either governance document, the enforcing script must be named there, and
that script must appear in the route's `--list` output. The gate is registered
in the route the moment it exists, so the route itself reports the violations
that are already in the tree; the two governance documents are then brought into
compliance, the gate and the three existing checks are wired into
`scripts/git-hooks/pre-commit`, and real commits are attempted inside throwaway
clones to prove that both sides of the two-valued gate actually stop one.

**Input frame** (the grill slot table, verbatim):

- **outcome**: 規則が統治文書(md や json)に入る直前に走る段階を1つ設ける。対象は入ろうとしている一文。出力は2値だけ ── 「散文のまま」か「スクリプトになる、その file 名」。「検討した」という記録は出力にしない。例: codex の dispatch が model と effort を固定するという一文は「スクリプトになる」側 ── 4つの呼び出し箇所を grep すれば決まり、その規則が散文だったから4箇所が食い違った。
- **constraint**: 「スクリプトになる」と判定した規則の中身は文書から消し、文書に残すのはその file を名指す1行だけ。中身を二箇所に置かない ── 二箇所にある規則は自分と食い違える。残った1行は、誰が守らせるか(その script の名前)を名指す。だから「文書と file が食い違ったらどちらが正か」という問いは立たない。分ける基準は1つ: 一つの命令で真偽が決まるなら script、決まらないなら散文。その file は repo 自身の検証経路に登録し、登録は経路が実行時に刷った argv の行で観測する ── script の中身を grep しない。そして違反が止めるのは commit なので、検査は pre-commit hook に居なければならない。前向きなのは「書く関門」だけで、検査そのものは遡る ── 既存箇所で鳴っても commit は止め、検査を弱めるのではなく既存側を直す。直しきれない数なら日付の境目を入れて出し、比べるのは対象自身の日付、日付を持たないものは変更した時点。境目より前のものを後で実質的に書き直したときは対象に入る。
- **out_of_scope**: すでに統治文書に入っている規則を遡って棚卸しする作業は今回やらない。関門が当たるのは、これから入る一文と、実質的に書き直す一文だけ。検証経路を持たない repo への展開もしない。検査を作るだけで終わりにはせず、経路と commit の関門に載せるところまでは今回に含む。
- **done_criteria**: 7つ観測したとき完了。「スクリプトになる」側の実例は、doc-roles-3 が文章から落とした3つの規則 ── 常時ロード層の byte 上限と指差し必須、TODO の三欄と done の形、役は三つで退役した四つを役として書かないこと: (1) それぞれを判定する script が在る、(2) repo の検証経路に登録されている、(3) pre-commit hook からも呼ばれている、(4) 判定対象の file が実際に規則を満たしている、(5) 統治文書側には引き金の1行だけが残り規則の中身は無い、(6) わざと違反させた木で commit が実際に止まる ── 一度も落ちるのを見ていない検査は動いていないのと区別がつかない、(7) 「散文のまま」側の実例も1件通す ── 例は同じ計画が落とせなかった規則「読み手は小さい p から取る」「終わった項目は消す」で、どちらも検査が観測できないので文章に残し、検査できないと明記してある。2値の関門は片側だけ試しても半分しか試験されていない。例: scripts/check_todo.py は scripts/check.py の一覧に居るが scripts/git-hooks/pre-commit には居ず、その hook は check.py を一度も呼ばない ── 作った本人が繋いでいない穴で、これが「file を作っただけでは守られない」の現物。

The outcome slot's own example names a rule about codex dispatch. That example
is stale: the four call sites it describes were unified on 2026-09-30 by commits
`f321bd9c` and `ce2a36f7`, so the divergence it cites no longer exists. The
frame's done_criteria supplies the live example this plan is built on, and every
phase below traces to done_criteria, not to the outcome slot's example.

## Global Constraints

- Rule content judged script-decidable leaves the governance document; the
  document keeps one line naming the enforcing script — **one such line per
  document**, not one per mention. 「中身を二箇所に置かない ── 二箇所にある規則は
  自分と食い違える」
- The split criterion is one sentence: 「一つの命令で真偽が決まるなら script、
  決まらないなら散文」.
- Registration is observed from the route's runtime output, never by grepping
  the route's source: 「登録は経路が実行時に刷った argv の行で観測する ──
  script の中身を grep しない」.
- Violations stop the commit, so every check this plan adds runs from
  `scripts/git-hooks/pre-commit`: 「違反が止めるのは commit なので、検査は
  pre-commit hook に居なければならない」.
- The check is retroactive over the two documents in scope
  (`harness/global/CLAUDE.md`,
  `harness/global/reference/doc-governance-detail.md`); an existing violation
  stops the commit and the document is fixed, never the check weakened:
  「検査を弱めるのではなく既存側を直す」.
- Forward-only binds the gate's scope, not its strictness: the document set is
  not widened beyond those two, and no repository without a validation route is
  touched.
- **Each phase's Targets are committed before the next phase runs.**
  `scripts/hook_probe.py` observes the hook inside a clone of `HEAD`, so a
  change still sitting uncommitted in this working tree is invisible to every
  probe in Phases 4 and 5. Phase 4's own hook is the one exception, and it is
  not left to the executor to remember: the probe copies this working tree's
  `scripts/git-hooks/pre-commit` over the clone's before it commits, because
  the hook being edited is the thing the probe exists to observe.
- Every Validation block is run as a shell script under `set -e`, which the
  block's first line sets, and **no block joins a check to its token with
  `&&`**. `set -e` does not fire on the left of `&&`: measured 2026-09-30 in
  this shell, `sh -c 'set -e; false && echo A; true && echo B'` prints `B` and
  exits 0, so a failed check followed by a passing one is indistinguishable
  from a clean run. Each check is therefore its own command, which aborts the
  block when it fails, and its token is echoed on the line below it. A missing
  token is a failed phase.
- The hooks' verify-bypass flag is never used by an executor of this plan.
  `harness/config/hooks.toml` declares `harness/hooks/git_gate.py` on
  `PreToolUse` and it refuses that flag for an agent; the flag stays the owner's
  emergency escape, run in the owner's own terminal.
- `git add -A` and `git add .` are never used. Each phase stages only the paths
  its own Targets name.
- The git index in this working tree is shared with other sessions. Never
  `git reset --mixed` and never `git stash`; unstage a path that is not this
  phase's with `git restore --staged <path>`.
- The decisions ledger is append-only. A decision is corrected with a new unit
  written by `python3 scripts/new_decision.py unit` plus a relation record,
  never by editing a record in place.
- A new decision unit is dated on or after 20260731, so
  `scripts/check_decision_records.py` requires its `confirmation` field and a
  `model=` key inside `provenance` (`VERSIONED_UNIT_FIELDS`,
  `VERSIONED_PROVENANCE_KEYS`).
- Governance ledgers, model-facing documents and commit messages are English.
- `harness/global/CLAUDE.md` is an always-loaded document: the whole file and
  each top-level bullet stay inside the caps `scripts/check_always_loaded.py`
  enforces, and every top-level bullet keeps a decision pointer.
- No file from another repository is copied into this tree.

## Rejected alternatives

- **Keep the rule text in the document and add a test that document and script
  agree.** That is two copies plus a third thing to hold in step, and the frame
  kills it in one sentence: 「二箇所にある規則は自分と食い違える」.
- **Prove registration by grepping `scripts/check.py` for the enforcer's
  name.** Forbidden by the constraint: 「script の中身を grep しない」. It also
  passes on a name that appears only inside a comment.
- **Make the gate a conversational step that writes a "we considered it"
  record.** The outcome forbids that output: 「「検討した」という記録は出力に
  しない」.
- **Run the gate only from `scripts/check.py` and not from the hook.**
  「違反が止めるのは commit なので、検査は pre-commit hook に居なければ
  ならない」.
- **Register the gate in the route only after the documents are clean, so the
  route never goes red.** That is the circular order: the gate's own table
  requires every enforcer it names to be registered, so a gate that is not
  registered cannot pass, and a phase that waits for it to pass can never run.
  The route goes red for exactly one phase and that redness is the measurement
  Phase 2 exists to take.
- **Observe the hook by running `sh scripts/git-hooks/pre-commit` directly.**
  done_criteria's sixth item asks that a commit actually stop
  (「わざと違反させた木で commit が実際に止まる」); running the hook script by
  hand observes the script, not the commit, and would pass even if
  `core.hooksPath` were never wired.
- **Open with a dated cutoff.** The existing violations are bounded to two
  documents, so a cutoff is not needed to land; it stays Phase 3's alternative
  for the case where the count turns out larger than those two documents.
- **Widen the gate to every `.md` and `.json` in the repository.** out_of_scope:
  「すでに統治文書に入っている規則を遡って棚卸しする作業は今回やらない」.
- **Roll the gate out to other repositories in this work.** out_of_scope:
  「検証経路を持たない repo への展開もしない」.
- **Condition each new hook section on the staged paths it reads, as section 3
  does.** Measured 2026-09-30 by two routes — the shell's `time` over the three
  commands chained, and three `subprocess.run` repetitions timed with
  `time.perf_counter()` — the three existing checks together take 0.193s and
  0.164s (best of three) against `render_harness.py --check`'s 0.082s and
  0.072s, which section 2 already spends unconditionally. A condition that must
  name the union of every path a check reads is a second place for that list to
  go stale, and section 3 is conditional only because the decisions ledger is
  large. These run unconditionally.

### Phase 1: the route announces its own registrations

**Targets**:
- modify: `scripts/check.py`
- test: `tests/test_check_route_list.py` (create)

**Interfaces**:
- Consumes: nothing from an earlier phase.
- Produces:
  - `route_commands() -> list[list[str]]` in `scripts/check.py`: the single
    source of the route's command list, replacing the list currently inlined in
    `main()` at `scripts/check.py:15-23`.
  - `python3 scripts/check.py --list`: on **stdout**, one line per registered
    command, each the literal `CHECK ` followed by that command's argv joined by
    single spaces, in route order; **exit 0**; and no registered command is
    executed. This is the runtime argv line every later phase and the gate
    itself observe registration from. The first argv element is the running
    interpreter's absolute path (`sys.executable`), so a consumer matches on the
    script path inside the line, never on the line's second field.
  - `python3 scripts/check.py` with no argument keeps its present behaviour: it
    prints the same `CHECK ` line before each command, runs each in order, and
    returns the first non-zero return code, 0 when every command passed. Phases
    2 through 5 all invoke this form and read its exit code.

**Acceptance**: `--list` prints the route in order and runs nothing; the
argument-less route still runs the whole suite and still exits 0.

**Validation**:
```sh
set -e
python3 scripts/check.py --list | grep -qE '^CHECK .* scripts/check_todo\.py docs/TODO\.jsonl$'
echo P1-LIST-OK
python3 -m unittest -q tests.test_check_route_list >/dev/null 2>&1
echo P1-TESTS-OK
python3 scripts/check.py >/dev/null
echo P1-ROUTE-OK
```
Expected: `P1-LIST-OK`, `P1-TESTS-OK`, `P1-ROUTE-OK`, all three.
`tests/test_check_route_list.py` asserts, with `subprocess.run` patched inside
`scripts/check.py`, that `--list` leaves it uncalled, that every line it prints
starts with `CHECK ` and that the printed lines correspond one-to-one and in
order with `route_commands()`.

**Escalation**: only a hole in this phase. `--list` is a new flag on a script
whose sole current behaviour is to run a fixed list, so nothing here is
irreversible.

**When it does not work**:
- `argparse` in `scripts/check.py` swallows an argument the route is already
  invoked with somewhere (visible condition: `grep -rn 'scripts/check\.py'`
  over the tree shows a call site passing an argument; measured 2026-09-30 the
  only live caller is `README.md:49`, which passes none — the other matches are
  under `_dev/archive/plan/`). Then parse `--list` positionally with
  `sys.argv[1:] == ["--list"]` and reject any other argument with exit 2,
  matching `scripts/check_doc_roles.py`'s "this command takes no arguments"
  behaviour.
- The patched-`subprocess.run` assertion cannot see the call because a later
  refactor moved execution out of `scripts/check.py` (visible condition: the
  test fails with the patch never invoked on the argument-less route either).
  Then assert instead that `--list` completes in under 5 seconds while the
  argument-less route does not, which separates the two without patching.

### Phase 2: the gate check, registered, reporting the violations that exist

**Targets**:
- create: `scripts/check_doc_script_gate.py`
- modify: `scripts/check.py` (add the gate to `route_commands()`, positioned
  immediately after `scripts/check_doc_roles.py` and before the unittest entry)
- test: `tests/test_check_doc_script_gate.py` (create)

**Interfaces**:
- Consumes:
  - `python3 scripts/check.py --list` from Phase 1: stdout, one `CHECK ` line
    per command, argv joined by single spaces, exit 0, nothing executed. This is
    the only evidence of registration the gate accepts.
  - `route_commands()` from Phase 1, as the place the gate's own entry is added.
  - `python3 scripts/check.py` with no argument, whose exit code this phase's
    Validation reads.
- Produces:
  - `python3 scripts/check_doc_script_gate.py`, no arguments: exit 0 printing
    `DOC-SCRIPT-GATE-OK` on stdout; exit 1 printing one violation per line on
    **stderr**; exit 2 when a document could not be read, when
    `scripts/check.py --list` could not be run, or when an argument was given.
  - The three violation message forms, fixed here because Phase 5 asserts on
    them:
    - `<path>:<line>: rule content enforced by <script> must not appear here`
    - `<path>:0: <script> is named in no document in scope`
    - `<path>:0: <script> is not registered in the route`
    - `<path>:<line>: <rule line> has no sentence saying no check observes it`
  - `scripts/check.py --list` naming `scripts/check_doc_script_gate.py` on a
    `CHECK ` line, which is what makes the gate's own table row resolve.

**The table the check holds.** One row per rule already turned into a script.
The scripted side:

| rule | enforcer | must not appear in either document | must appear, on exactly one line per document that states it |
| --- | --- | --- | --- |
| always-loaded byte caps, bullet boundary, pointer form, pointer target existence | `scripts/check_always_loaded.py` | `32768`, `32,768`, `32_768`, `1200`, `1,200`, `1_200`, and the pointer-form template `d-<repo>-<8 digits>-<digits>` | a line naming `scripts/check_always_loaded.py` |
| the TODO record shape: exactly three keys, `p`'s range, `done`'s runnable shape | `scripts/check_todo.py` | any one line naming all three of `` `body` ``, `` `p` `` and `` `done` ``; the range literal `1 through 3` | a line naming `scripts/check_todo.py` |
| exactly three documentation roles, retired names not presented as roles | `scripts/check_doc_roles.py` | nothing: the role table is the rule's subject, not a second copy of the rule | a line naming `scripts/check_doc_roles.py` |
| this gate's own consequence | `scripts/check_doc_script_gate.py` | nothing | a line naming `scripts/check_doc_script_gate.py` |

The prose side, which the same table carries so that one side cannot be tested
alone:

| rule line that must be present, verbatim | what must accompany it |
| --- | --- |
| `- A reader takes the lower \`p\` first.` | a sentence in the same document stating that the checker cannot enforce which item a reader takes |
| `- A finished item is deleted rather than marked complete.` | a sentence in the same document stating that the checker cannot know when an item has finished |

And one row per enforcer, over the `--list` text: the enforcer's path must
appear on some `CHECK ` line of `scripts/check.py --list`. All four enforcers,
including the gate, are checked this way, which is why this phase registers the
gate rather than leaving it to Phase 4.

`check_docs(global_doc: Path, detail_doc: Path, list_output: str) -> Result` is
the module's internal entry point, with `Result` carrying
`violations: tuple[str, ...]`, `errors: tuple[str, ...]` and a `returncode`
property exactly as `scripts/check_doc_roles.py:37-48` defines it. It exists so
`tests/test_check_doc_script_gate.py` can drive the check on fixtures without a
subprocess; no other phase calls it.

**Acceptance**: the gate is in the route's `--list` output, and run against the
tree as it stands it exits 1 and names both governance documents. The route
itself therefore goes red, and it goes red **at the gate** — every command
before the gate still passes. That redness is the measurement: it is the
existing violation the constraint says must stop a commit rather than be
exempted.

**Validation**:
```sh
set -e
python3 scripts/check.py --list | grep -qE '^CHECK .*scripts/check_doc_script_gate\.py$'
echo P2-REGISTERED-OK
s=0; python3 scripts/check_doc_script_gate.py >/dev/null 2>&1 || s=$?
[ "$s" -eq 1 ]
echo P2-EXIT1-OK
python3 scripts/check_doc_script_gate.py 2>&1 >/dev/null | grep -qE 'doc-governance-detail\.md:[0-9]+: rule content enforced by '
echo P2-FINDS-DETAIL-OK
python3 scripts/check_doc_script_gate.py 2>&1 >/dev/null | grep -qE 'CLAUDE\.md:[0-9]+: rule content enforced by '
echo P2-FINDS-GLOBAL-OK
python3 -m unittest -q tests.test_check_doc_script_gate >/dev/null 2>&1
echo P2-TESTS-OK
r=0; python3 scripts/check.py >/dev/null 2>&1 || r=$?
[ "$r" -ne 0 ]
echo P2-ROUTE-RED-OK
python3 scripts/check.py 2>/dev/null | grep '^CHECK ' | tail -1 | grep -q 'check_doc_script_gate\.py$'
echo P2-RED-AT-GATE-OK
```
Expected, all seven: `P2-REGISTERED-OK`, `P2-EXIT1-OK`, `P2-FINDS-DETAIL-OK`,
`P2-FINDS-GLOBAL-OK`, `P2-TESTS-OK`, `P2-ROUTE-RED-OK`, `P2-RED-AT-GATE-OK`.
The last command works because the route prints each command's `CHECK ` line
before running it and stops at the first failure, so the last line printed names
the command that failed.

**Escalation**: only a hole in this phase. Leaving the route red at the end of
this phase is the plan's instruction, not a hole, and Phase 3 clears it.

**When it does not work**:
- The check finds no violation in either document (visible condition:
  `P2-EXIT1-OK` does not print and `$s` was 0). Do not relax the table
  to manufacture a finding. Re-derive by hand which forbidden literals are
  present — measured 2026-09-30,
  `harness/global/reference/doc-governance-detail.md:90` reads "The whole file
  may contain at most 32,768 UTF-8 bytes, and one bullet may contain at most
  1,200 UTF-8 bytes" and `harness/global/CLAUDE.md:38` reads "one JSON object
  per line with exactly `body`, `p`, and `done`" — and fix the matcher until it
  sees them.
- The check exits neither 0 nor 1 (visible condition: `P2-EXIT1-OK` does not
  print and `$s` was 2 or higher). That is the check crashing, not finding: run
  it without the output redirection and read the traceback. Exit 1 means
  violations found and exit 0 means none; no other code is an accepted result.
- The route goes red before the gate (visible condition: `P2-ROUTE-RED-OK`
  prints but `P2-RED-AT-GATE-OK` does not). Something other than this phase
  broke; read the last `CHECK ` line the route printed, fix that, and re-run.
  Do not move the gate earlier in the list to hide it.
- A forbidden literal appears somewhere the rule does not intend, so the check
  fires on an unrelated line (visible condition: a violation names a line that
  is not stating the rule). Anchor that row on the whole line rather than the
  bare substring, keeping the literal in the message so the next reader can see
  what fired; do not add a per-line exemption list, which is the second place
  the rule would then live.

### Phase 3: bring the two governance documents into compliance

**Targets**:
- modify: `harness/global/CLAUDE.md`
- modify: `harness/global/reference/doc-governance-detail.md`
- modify: `scripts/check_doc_roles.py` (the wording of `_rule_three`'s message
  only: it currently reads "cap number belongs in the detail document", which
  stops being true once the caps leave that document)
- create: one decision unit under `docs/decisions/units/`, written by
  `python3 scripts/new_decision.py unit`
- create: one relation record under `docs/decisions/relations/`, written by
  `python3 scripts/new_decision.py relation`
- modify: `harness/generated/AGENTS.md`, only as
  `python3 scripts/render_harness.py` regenerates it

**Interfaces**:
- Consumes:
  - `python3 scripts/check_doc_script_gate.py` from Phase 2: no arguments, exit
    1 with one violation per line on stderr in the four forms Phase 2 fixes,
    exit 0 printing `DOC-SCRIPT-GATE-OK` on stdout. Its exit-1 output names
    every line this phase changes.
  - `python3 scripts/check.py` with no argument, red at the gate when this phase
    starts and green when it ends.
- Produces: both governance documents in the state the gate accepts, and a
  decisions ledger that carries this change.

**The edits, by line as measured 2026-09-30.**
- `harness/global/CLAUDE.md:15`, the tree line for `TODO.jsonl`, carries "what
  is next: exactly body, p, and done". The rule content goes and the line
  becomes "what is next" alone. It does **not** gain an enforcer name: the
  constraint asks for one naming line per document, and in this document that
  line is the role row below.
- `harness/global/CLAUDE.md:38`, the role row's last cell, carries "one JSON
  object per line with exactly `body`, `p`, and `done`". The rule content goes;
  the cell names `scripts/check_todo.py` as the enforcer. This is the one
  naming line in this document. The cell holding `docs/TODO.jsonl` is not
  touched: `scripts/check_doc_roles.py`'s `_rule_two` requires that string in
  exactly one role row.
- `harness/global/reference/doc-governance-detail.md:90-92` state the two caps,
  the bullet boundary and the pointer form. All three are what line 95 already
  says `scripts/check_always_loaded.py` enforces, so they go and line 95 stays
  as this document's naming line for that rule. Line 93, the instruction to
  split at the cap and leave a trigger line, stays: no single command decides
  whether an author split when they should have.
- `harness/global/reference/doc-governance-detail.md:99` states the record
  shape. That clause goes; the sentence's remaining halves — one work item per
  line, and that a question or measurement prompt does not enter the queue —
  stay, because no command decides whether a line is work. Line 105 is already
  this document's naming line for `scripts/check_todo.py`.
- Lines 101, 102 and 103 of the same document (`A reader takes the lower \`p\`
  first.`, `Items with the same \`p\` stay in file order.`, `A finished item is
  deleted rather than marked complete.`) stay untouched, and so does line 105's
  sentence, which reads "The checker cannot enforce which item a reader takes or
  know when an item has finished, so the three reader-and-writer rules above
  bind the writer and reader directly." Those three bullets plus that sentence
  are the prose side the gate's table requires; the table names the first and
  the third, and line 105 covers all three.
- A new section is added to the same document, and it is the authoring stage
  itself rather than a description of one. It states the single question —
  does one command decide whether this rule holds? — and names the two answers
  it may have and nothing else: **"prose"**, or **"script"** together with the
  file name that will hold it. It says in as many words that no third answer
  exists and that nothing records the question having been asked. It names
  `scripts/check_doc_script_gate.py` as what enforces the consequence, and it
  is this document's naming line for the gate. The gate's own table row for
  `scripts/check_doc_script_gate.py` is what keeps the section present.
- The new decision unit records this gate and the removal of rule content from
  both documents. Its `question`, `choice`, `rejected`, `unknown-then`,
  `retrigger`, `confirmation` and `provenance` fields are all required
  (`scripts/check_decision_records.py:34-58`), `confirmation` names the commands
  in this phase's Validation, and `provenance` carries both `model=` and the
  literal `basis=doc-script-gate`, which is how the Validation finds this
  record rather than an older one that happens to mention the script.
- The relation record is `constrained-by` with the new unit as `subject` and
  `d-ah-20260930-031753` as `object`, and its `provenance` carries the same
  literal `basis=doc-script-gate`. That unit's `choice` says "Keep byte caps,
  decision-pointer enforcement, and splitting detail behind one conditional-read
  trigger"; the caps are still kept and still enforced, now in one place only,
  so the earlier decision is narrowed rather than replaced. `supersedes` would
  claim the whole decision fell, which it did not, and the Validation below
  tests the type rather than only the endpoints.

**Acceptance**: the gate exits 0, the route is green again, the three checks
that were already green stay green, and the ledger carries one new
`constrained-by` edge onto `d-ah-20260930-031753` written by this work.

**Validation**:
```sh
set -e
python3 scripts/check_doc_script_gate.py
echo P3-GATE-OK
python3 scripts/check_always_loaded.py harness/global/CLAUDE.md
echo P3-ALWAYS-OK
python3 scripts/check_todo.py docs/TODO.jsonl >/dev/null
echo P3-TODO-OK
python3 scripts/check_doc_roles.py >/dev/null
echo P3-ROLES-OK
python3 scripts/check_decision_records.py >/dev/null
echo P3-LEDGER-OK
r=$(grep -l 'basis=doc-script-gate' docs/decisions/relations/*.md)
[ "$(printf '%s\n' "$r" | wc -l)" -eq 1 ]
grep -q '^- type: constrained-by$' "$r"
grep -q '^- object: d-ah-20260930-031753$' "$r"
s=$(sed -n 's/^- subject: //p' "$r")
grep -q 'basis=doc-script-gate' "docs/decisions/units/$s.md"
echo P3-RELATION-OK
python3 scripts/check.py >/dev/null
echo P3-ROUTE-OK
```
Expected, in order: `DOC-SCRIPT-GATE-OK`, `P3-GATE-OK`, `P3-ALWAYS-OK`,
`P3-TODO-OK`, `P3-ROLES-OK`, `P3-LEDGER-OK`, `P3-RELATION-OK`, `P3-ROUTE-OK`.
The relation block derives the unit from the relation's own `subject` field
rather than searching the units directory, so an older record that merely
mentions the script cannot be selected, and it tests the edge's type rather
than only its endpoints.

**Escalation**:
- The decisions ledger is append-only and a written record is not removable by
  this plan. If `scripts/new_decision.py` writes a unit that
  `scripts/check_decision_records.py` then rejects, that is recoverable — the
  script validates before creating the file, so a rejected body leaves nothing
  behind — but a committed record is not. Nothing else here is irreversible.
- A hole: the gate names a line whose rule content cannot be removed without
  losing something no script holds. That returns here as options, not as a
  question.

**When it does not work**:
- The gate still exits 1 after the edits and names a document outside these two
  (visible condition: a violation path is neither `harness/global/CLAUDE.md` nor
  `harness/global/reference/doc-governance-detail.md`). The document set is
  fixed by out_of_scope; that path is out of scope and the table's document list
  is corrected, not extended.
- The violations turn out to be more numerous than these two documents can
  absorb in one phase (visible condition: the gate's exit-1 output names more
  than twenty distinct lines). Then the dated cutoff the constraint allows is
  used: each row of the table carries a date, a subject is compared on its own
  recorded date and, having none, on its last modification time, and a violation
  older than the cutoff is not a violation. The cutoff narrows what counts as a
  violation; it does not exempt a violation, so no line is weakened, and a
  subject substantively rewritten later comes back into scope.
- Removing the caps from the detail document breaks a test (visible condition:
  `python3 -m unittest discover -s tests` names a failing test). Measured
  2026-09-30 across every `test_*.py` in the tree, three files hold a cap
  number as a cap: `tests/test_check_always_loaded.py:71` and `:82` use
  `32_768` and `1_200` as boundary fixtures for the checker itself, and
  `tests/test_check_doc_roles.py:114` puts `32768` into a fixture of the
  *global* document to prove `_rule_three` fires, asserting only the string
  `rule 3` (line 119) and not the message's wording. None of the three reads
  `harness/global/reference/doc-governance-detail.md`, so none should break; if
  one does, change its fixture, never the rule. Other files matching those
  digits hold an archive.org timestamp, a `WAVE_TIMEOUT` of 1200 seconds and a
  token count of 12000.
- `harness/global/CLAUDE.md` grows a bullet without a decision pointer because
  the new unit id is not known until `new_decision.py` has run (visible
  condition: `P3-ALWAYS-OK` does not print and the failure names a pointerless
  bullet). Write the unit first, then the bullet; the id is on stdout.

### Phase 4: put the checks on the commit boundary and watch a commit stop

**Targets**:
- modify: `scripts/git-hooks/pre-commit`
- create: `scripts/hook_probe.py`
- test: `tests/test_hook_wiring.py` (create) — one blocked-commit case per newly
  wired section, each fixture built inside the test rather than in this document

**Interfaces**:
- Consumes:
  - `route_commands() -> list[list[str]]` and `python3 scripts/check.py --list`
    from Phase 1, in the forms Phase 1 declares.
  - The four passing checks from Phase 3, and a `HEAD` that already contains
    Phase 3's committed edits: `scripts/hook_probe.py` clones `HEAD`, so a phase
    whose work is still uncommitted is invisible to it.
- Produces:
  - `scripts/git-hooks/pre-commit` sections 4 through 7, running
    `scripts/check_always_loaded.py harness/global/CLAUDE.md`,
    `scripts/check_todo.py docs/TODO.jsonl`, `scripts/check_doc_roles.py` and
    `scripts/check_doc_script_gate.py`, in that order. Each is unconditional,
    each is fail-closed on a missing validator in the manner sections 1 and 3
    already use, and each blocks with a message whose **first word is the
    section's own tag** — `always-loaded:`, `todo:`, `roles:`, `doc-script-gate:`
    — followed by what to run and the owner's emergency bypass line, matching
    the shape sections 1 through 3 already end with. Those tags are how a probe
    attributes a block to a section.
  - `python3 scripts/hook_probe.py [--replace REPO_PATH=LOCAL_FILE ...]
    [--stage REPO_PATH ...] [--keep]`: clones this repository into a temporary
    directory with `git clone --local`, sets `core.hooksPath scripts/git-hooks`
    inside the clone, and then, in this order, (a) copies this working tree's
    `scripts/git-hooks/pre-commit` over the clone's, (b) writes each
    `--replace` source file over that path in the clone, (c) copies each
    `--stage` path from this working tree into the clone, (d) runs
    `python3 scripts/render_harness.py` inside the clone, (e) `git add`s every
    path it wrote or that render rewrote, and (f) runs a real
    `git commit --allow-empty -m "hook probe"` there. It prints the commit's
    combined output, then `HOOK-CLONE <absolute path of the clone>`, then one
    line `HOOK-EXIT <n>` carrying **the commit's** exit code — not the probe's.
    The probe removes the clone unless `--keep` is given, and it exits 0
    whenever the probe itself ran, whatever the commit did. It never commits in
    this working tree, never writes outside its own temporary directory and
    never touches this tree's index or this tree's git configuration. Measured
    2026-09-30 by two routes, `git clone --local` of this repository with a
    checkout takes 1.48s and leaves 59M (`time` around the command, and a
    `time.time()` pair around it); without a checkout it is 1.23s and 37M, but
    the hook reads `$top/scripts/...` from a working tree, so the probe takes
    the checkout.

**Why (a), (d) and `--allow-empty`.** Each closes a way the probe would report
something other than the hook.

  - (a) the hook overlay: a clone carries `HEAD`, and Phase 4's own hook is
    still uncommitted while Phase 4 validates. Without the overlay every probe
    in this phase would exercise the three-section hook this phase replaces.
    The overlay is observed rather than assumed: `P4-WIRED-OK` asserts the new
    sections' own tags, which can only appear if the clone is running the new
    hook.
  - (d) the render step: `scripts/render_harness.py` generates
    `harness/generated/AGENTS.md` from `harness/global/CLAUDE.md` (`expected()`
    at `scripts/render_harness.py:186-191`), and hook section 2 runs
    `render_harness.py --check`. A fixture that edits `CLAUDE.md` and stops
    there is stale by construction, so section 2 would block every such probe
    before sections 4 through 7 ever run. The cost is stated rather than
    hidden: no probe in this plan can observe section 2, because the probe
    repairs the one staleness a fixture creates.
  - `--allow-empty`: measured 2026-09-30 in a throwaway repository, a clone
    with nothing staged runs the pre-commit hook and then exits 1 with
    `nothing to commit, working tree clean`, so `HOOK-EXIT 0` would be
    unreachable for the clean case; the same commit with `--allow-empty` runs
    the hook and exits 0. The flag is passed on every probe, and it changes
    nothing when a fixture has staged something.

**Why a real commit.** done_criteria's sixth item is
「わざと違反させた木で commit が実際に止まる」. Running the hook script by hand
observes the script; only `git commit` under `core.hooksPath` observes the
boundary, and it is the only form that would still fail if the hook were never
wired to git at all.

**Acceptance**: the route lists four documentation checks, of which this plan
added one and Phase 1 preserved three; a clean clone commits; and a clone
carrying one deliberate violation per newly wired section fails to commit, each
time with that section's own tag. That last part is what observes the wiring:
a clean commit alone would pass with no new section present.

**Validation**:
```sh
set -e
for s in check_always_loaded check_todo check_doc_roles check_doc_script_gate; do
  python3 scripts/check.py --list | grep -qE "^CHECK .*scripts/$s\.py( |$)"
done
echo P4-ROUTE-OK
python3 scripts/hook_probe.py | grep -qx 'HOOK-EXIT 0'
echo P4-CLEAN-OK
python3 -m unittest -q tests.test_hook_wiring >/dev/null 2>&1
echo P4-WIRED-OK
python3 scripts/check.py >/dev/null
echo P4-ROUTE-GREEN
```
Expected, all four: `P4-ROUTE-OK`, `P4-CLEAN-OK`, `P4-WIRED-OK`,
`P4-ROUTE-GREEN`.

`tests/test_hook_wiring.py` holds one case per newly wired section. Each builds
its fixture under `tempfile.mkdtemp()` from the real document, passes it to
`scripts/hook_probe.py` as `--replace`, and asserts a non-zero `HOOK-EXIT`
together with a line beginning with that section's tag. Each violation is chosen
to be the one its section catches and no other's:

| section tag | the fixture | the check it must reach |
| --- | --- | --- |
| `always-loaded:` | `harness/global/CLAUDE.md` plus a top-level bullet carrying no decision pointer | `scripts/check_always_loaded.py` |
| `todo:` | `docs/TODO.jsonl` plus a row whose `p` is the string `"2"` rather than the integer `2` | `scripts/check_todo.py` |
| `roles:` | `harness/global/CLAUDE.md` with a retired role name put back on a role line | `scripts/check_doc_roles.py` |
| `doc-script-gate:` | `harness/global/reference/doc-governance-detail.md` with the line naming `scripts/check_always_loaded.py` deleted, so the rule is left with no enforcer named anywhere | `scripts/check_doc_script_gate.py` |

The test also asserts each `HOOK-CLONE` path is gone when the probe returns.
The gate's fixture here is the missing-pointer row of its table; Phase 5 takes
the other two rows — rule content put back, and the prose side's declaration
stripped — so the three cases exercise three different rows rather than the
same one twice.

**Escalation**: only a hole. Every change here is a file in this repository and
`scripts/hook_probe.py` writes only under a temporary directory it created, so
nothing is outside git's reach.

**When it does not work**:
- A blocked case prints the wrong section's tag (visible condition: the
  `grep -q '^<tag>:'` that fails names a section other than the intended one).
  The fixture is catching two checks at once. Narrow the fixture until only the
  intended section fires; do not reorder the hook's sections to make a fixture
  land, because the order is what Phase 5 depends on.
- The clean case fails for a reason that is not this plan's (visible condition:
  `HOOK-EXIT` is non-zero on the no-argument probe and the output names the
  leak-check section, which is the only section step (d) does not repair).
  Read that section's message and fix its cause; a real leak-check hit is
  fixed, never suppressed with a `leak-ok` marker.
- `git clone --local` is refused by this git, or the clone is too slow to sit in
  a validation (visible condition: the probe prints git's refusal, or takes over
  60 seconds). Fall back to `git clone --no-local <repo> <tmp>`, which copies
  the objects instead of hardlinking them and keeps the clone a separate
  repository. Do not fall back to `git worktree add`: measured 2026-09-30 in a
  throwaway repository, a worktree shares the main repository's `.git/config`,
  so the probe's `git -C <worktree> config core.hooksPath ...` wrote the value
  into the main repository and it survived `git worktree remove --force`. Do
  not fall back to running the hook in this working tree either: it would read
  this tree's shared index.
- `git commit` in the clone refuses for want of an identity (visible condition:
  the output carries `Please tell me who you are`). The probe passes
  `-c user.name=... -c user.email=...` to the clone's commit; this is a commit
  that is thrown away with its clone.
- The hook cannot find `python3` because it runs under a login shell without the
  repository's environment (visible condition: the hook's output carries
  `python3: not found`). Sections 2 and 3 already call bare `python3`, so this
  would be a pre-existing condition rather than one this phase introduced; the
  new sections match their form and the cause is reported, not worked around
  with an absolute interpreter path that only this machine has.

### Phase 5: hold both sides of the gate in a committed test

**Targets**:
- create: `tests/test_pre_commit_gate.py`

**Interfaces**:
- Consumes:
  - `python3 scripts/hook_probe.py` from Phase 4, with its flags
    `--replace REPO_PATH=LOCAL_FILE`, `--stage REPO_PATH` and `--keep`; its
    three output lines, of which `HOOK-CLONE <path>` names the clone and
    `HOOK-EXIT <n>` carries the commit's exit code, not the probe's; and its own
    exit code, which is 0 whenever the probe ran. Three of its behaviours this
    phase relies on: it overlays this working tree's
    `scripts/git-hooks/pre-commit` onto the clone, it runs
    `scripts/render_harness.py` in the clone after applying `--replace` so a
    `CLAUDE.md` fixture is not blocked by hook section 2, and it commits with
    `--allow-empty` so case 1 can reach `HOOK-EXIT 0`.
  - The four hook sections from Phase 4 with their tags `always-loaded:`,
    `todo:`, `roles:` and `doc-script-gate:`, by which the test attributes a
    block.
  - The gate's violation message forms from Phase 2, one of which the test
    asserts on.
  - The compliant governance documents from Phase 3, which case 1 relies on.
- Produces: a test in the repository's suite, so the observation is re-taken on
  every run of the route rather than once by hand. It leaves nothing behind: the
  violating variants are written under `tempfile.mkdtemp()` and removed, and the
  test asserts that the path each probe printed as `HOOK-CLONE` no longer
  exists.

**The three cases.** All three go through `scripts/hook_probe.py`, so all three
observe a real `git commit`, not the hook script.
1. Clean: the probe with no `--replace` prints `HOOK-EXIT 0`.
2. The scripted side put back: a copy of
   `harness/global/reference/doc-governance-detail.md` with the byte-cap
   sentence reinserted. The probe prints a non-zero `HOOK-EXIT`, and the output
   carries a line beginning `doc-script-gate:` and a gate violation in the form
   `<path>:<line>: rule content enforced by scripts/check_always_loaded.py must
   not appear here`.
3. The prose side stripped: a copy of the same document with line 105's
   sentence — the one saying the checker can enforce neither reader rule —
   removed. The probe prints a non-zero `HOOK-EXIT` and the output carries a
   line beginning `doc-script-gate:`. This is the half of a two-valued gate
   that testing the scripted side alone leaves untested:
   「2値の関門は片側だけ試しても半分しか試験されていない」.

**Acceptance**: the test module passes. Case 1 passing beside cases 2 and 3
failing is done_criteria's sixth item taken for both values of the gate, and
case 3 is its seventh: the prose side is a rule the gate actively protects, not
merely a rule it declines to check.

**Validation**:
```sh
set -e
before=$(git status --porcelain --untracked-files=all | sort)
python3 -m unittest -q tests.test_pre_commit_gate >/dev/null 2>&1
echo P5-TESTS-OK
[ "$before" = "$(git status --porcelain --untracked-files=all | sort)" ]
echo P5-NO-RESIDUE
python3 scripts/check.py >/dev/null
echo P5-ROUTE-OK
```
Expected: `P5-TESTS-OK`, `P5-NO-RESIDUE`, `P5-ROUTE-OK`. The residue check
compares the tree to itself across the test run, so another session's existing
uncommitted work does not make it fire. It is deliberately weak in two ways the
test itself closes: porcelain compares statuses rather than contents, so a file
already modified before the run and modified again during it would not show,
and it cannot see outside the repository at all. The clone leak is what actually
matters there, and the test asserts each `HOOK-CLONE` path is gone rather than
relying on this comparison to notice.

**Escalation**: only a hole. Nothing here writes outside a temporary directory.

**When it does not work**:
- Case 2 or 3 prints `HOOK-EXIT 0` (visible condition: the test fails asserting
  a non-zero exit). The hook is not reaching the gate. Re-run the same case with
  `--keep` and run `git commit` by hand inside the kept clone; the tags in the
  output name which section returned. Do not weaken the assertion.
- Cases 2 and 3 are non-zero but the output carries a tag other than
  `doc-script-gate:` (visible condition: the tag assertion fails). An earlier
  hook section is catching the fixture first. Narrow the fixture so only the
  gate fires, which is why the assertions name the tag and the message and not
  only the exit code.
- `P5-NO-RESIDUE` does not print and the path that moved belongs to another
  session (visible condition: the path is in no phase's Targets). Leave it
  alone and report it; the comparison raced a parallel session's write rather
  than catching this test. Re-run the before/after pair to confirm. Never
  `git stash` and never `git reset --mixed` in this tree.
- A `HOOK-CLONE` path still exists after the run (visible condition: the test
  fails on that assertion). `scripts/hook_probe.py` failed to clean up; put the
  removal in a `finally` inside the probe, not in the test.
