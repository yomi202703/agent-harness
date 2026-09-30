# docops implementation plan

**Goal**: one repo-agnostic governance check, shipped as the `docops` skill in
agent-harness and wired into the commit boundary, plus MSprimary converted from
its rival `report/` structure to the three-role `docs/` shape so that the check
actually stops a commit there.

**Approach**: the three checks that already exist and already take a path
(`check_always_loaded.py`, `check_todo.py`, `check_decision_records.py`) are
gathered behind one entry point that takes a repo root; the one grammar gap that
makes them unusable outside agent-harness — a decision pointer may only be a
unit id, while every pre-unit repo points into a frozen prose ledger — is closed
first. The launcher already exists and is empty: `scripts/git-hooks-global/pre-commit`
runs leak-check and then chains, and six of the eight repos already reach it.
MSprimary is not one of them — its `core.hooksPath` points straight at
agent-harness's leak-check hook — so Phase 3 repoints it at the dispatcher rather
than teaching the leak-check hook to chain, which would make agent-harness's own
hook call itself. MSprimary is then migrated ledger-first, because `check_always_loaded.py` exits 2 with
`no decisions root found` until a decisions root exists, so role 3 must land
before role 1 can be checked at all.

**Input frame** (grill slot table `agent-harness-3f162f04de-wAP-p1`, gate exit 0, 0 live questions, 9 owner utterances on record): the four slots, verbatim.

- **outcome**: MSprimary が3役の構成に揃い、揃っていることを commit の時に機械が見る。report/ が docs/ になり、退役した3役(knowledge / owner-rulings / STATUS)の中身がそれぞれの行き先に移り、残った規則を守らせる検査が MSprimary の commit を止める形で在る。その検査は MSprimary 専用ではなく path を引数に取る1本で、agent-harness の skill として他 repo に配れる。例: report/knowledge.md の「bytecompute は子会社」の一行を root AGENTS.md に移し、decisions への pointer を付けずに commit しようとすると commit が止まる。
- **constraint**: 境界は「役かどうか」で引く。3役は docs/ と root AGENTS.md へ、退役した役は観測可否で吸収か削除を決める。code は root の scripts/ へ。台帳も動かし、互換の旧 path は残さない。
- **out_of_scope**: 残り7 repo への適用は今回やらない ── 1件目を通したあと、別の仕事として全 repo に広げる。統治文書でないフォルダ(成果物/ 資料/ など)は触らない。凍結された散文台帳と unit 形式の2形式を統合する作業もしない ── 散文は読むだけの凍結物として置き場だけ移す。
- **done_criteria**: 完了は6つ観測したとき。(1) docs/ が在り report/ が無く、旧 path を名指す tracked file が0件 ── append-only の記録(凍結散文台帳と decisions の unit、過去の計画と移行記録)は数えない。移行前の実測は 22 file / 199 箇所、うち生きているのは 9 file / 57 箇所、残り 13 file / 142 箇所は過去の記録。(2) 3役の検査が commit を実際に止める ── わざと違反させた木で見る。一度も落ちるのを見ていない検査は動いていないのと区別がつかない。(3) 退役した3役が行き先に居る: knowledge(35086 byte) と owner-rulings(21243 byte) はどちらも always-loaded の byte 上限 32768 を超えるので条件読みの参照 file に分け、root AGENTS.md には「いつ読むか」の1行だけを pointer 付きで残す。役を廃止して置き場を移したという判断は decisions の unit 1本に記録する。STATUS は無い。(4) PreToolUse hook が退役し .claude/settings.json から decisions_gate.py の行が消えている。(5) meta 性の試験 ── 同じ検査を残り7 repo に読むだけで走らせ、7件すべてが crash せず exit 0/1/2 を返してその repo 自身の path を名指す。規則に合格する必要はない。(6) global md の tree のうち条件の成立する項目が全部在る ── 新設は docs/ と tests/ の2つ、data/ の中は既存名を認めて触らない、sources.md は sweep していないので不要。例: report/knowledge.md の「bytecompute は子会社」の一行を条件読みの参照 file に移し、root AGENTS.md の trigger 行に decisions への pointer を付けずに commit しようとすると commit が止まる。

## Global Constraints

- Two repositories are touched and nothing is copied between them. agent-harness
  receives Phases 1–3 and 6; MSprimary receives Phases 4–5. No file from
  MSprimary is copied into agent-harness (its `report/scripts/decisions_gate.py`
  and `decisions_index.py` in particular).
- `--no-verify` is never used; the `git_gate.py` PreToolUse hook blocks it. A
  leak-check hit is fixed, never suppressed with `leak-ok`.
- `git add -A` and `git add .` are never used. Each phase stages only the paths
  its own Targets list, enumerated explicitly.
- The git index in the agent-harness tree is shared with other sessions:
  `git reset --mixed` is not used, `git stash` is not used, and a foreign staged
  path is unstaged by name with `git restore --staged <path>`.
- No hand merge in the agent-harness main tree. Integration goes through
  `harness/farm/integrate.sh`. `git worktree add` is not used by name.
- Both decisions ledgers are append-only. A decision is corrected by a new unit
  plus a `supersedes` relation, never by editing a record in place. Ids come from
  `python3 scripts/new_decision.py unit`, never hand-picked.
- Owner-facing prose in this round's reports is plain Japanese. Files written
  into either repo follow the owner's language policy: model-facing docs
  (`SKILL.md`, `reference/`), governance ledgers and commit messages are English;
  existing Japanese docs are not bulk-translated (d-ah-20260930-031815).
- Every phase is capped at 200 lines; `rounds.py run` refuses a plan that breaks
  it. Implementation lives in a Target, never inline in this document.
- A Validation command never pipes a program into `grep`: a pipeline returns only
  the last command's status, so `prog | grep -q X` passes while `prog` dies.
  Write to a file, then check the file. Shell utilities are the BSD ones macOS
  ships: `xargs` has no `-a`, and alternation needs `grep -E`. A `~` is expanded
  only at the start of a word, so a home path inside a comma-separated argument is
  written `"$HOME/..."`: zsh leaves every tilde after the first comma of
  `--repos ~/a,~/b` literal, and the program then reports seven repositories it
  could not find rather than failing to parse.
- No Validation asserts a count this plan measured. Both repositories are worked
  by other sessions while this plan runs: between two measurements 40 minutes
  apart on 2026-09-30 MSprimary's decisions ledger went from 58 units to 67 and
  its `report/` reference inventory from 22 files to 39. A count is derived by the
  command at the moment it runs — measured before a move and compared after — and
  every count written into this document is dated context, never an expectation.
- A live run asserts a **property**; an exact expected value is asserted against a
  `tempfile` fixture inside a test module. Both repositories change under this plan,
  so a Validation that pins a number measured in a live tree fails on work that has
  nothing to do with it. Round 2 of the audit found this in five places after round
  1 had supposedly fixed it.
- Shell is used for control flow, never for judgement. `git … | sed | sort > f`
  reports `sort`'s status and hides git's; `test "$(wc -l < f)" = "1"` fails on BSD
  `wc`, which prints `       1`; `grep -l … > f; test ! -s f` passes when grep could
  not read its input. Every non-trivial assertion is a program in Targets or a
  `python3 -c` that raises on error, and numeric comparison uses `-eq`/`-ne`.
- Every Validation block opens with its own explicit `cd`. Phases run in sequence
  in one shell, and a phase that inherits its predecessor's directory looks for
  its test module in the wrong repository.
- The rival structure's own freeze pointer is authority for what a pointer may
  be. `MSprimary/report/decisions/README.md` states: "Pointers from
  `report/knowledge.md` / `report/owner-rulings.md` to a unit name the id
  (`→ d-ah-YYYYMMDD-NNN`); pointers to a frozen prose entry keep the old
  `→decisions 続N` form." Phase 1 implements that sentence; it does not invent it.

## Rejected alternatives

- **Name the skill `repoops`.** Killed by collision: rika-chan ships a live
  `reposhape` gate (`skills/rika-chan/reference/shape_gate.py`, imported by
  `harness/hooks/shape_guard.py`), and rika-chan is awaiting a retirement redo
  (`docs/TODO.jsonl` row 2), so a second repo-shaped name would land in the
  middle of that. `docops` also matches the vocabulary already in the tree:
  `check_doc_roles.py`, `check_doc_script_gate.py`, `doc-governance-detail.md`.
- **Reuse the frozen `skills/doc-ops/` design.** `_dev/archive/plan/doc-ops-skill.md`
  (776 lines) was frozen by `d-ah-20260930-034441` because it allocated six roles
  and doc-roles-3 reduced them to three. Its `unknown-then` asked "whether any
  part of doc-ops survives at all once the three roles need no extraction skill."
  The answer this plan gives is: the extraction skill does not survive, the
  per-repo *check* does. Different deliverable, so a different name and a new plan.
- **Author a decision unit for every pointer-less bullet.** Measured 2026-09-30
  by running the checker's own `_bullets` over both files: `report/owner-rulings.md`
  has 51 bullets, 35 of them with no unit id; 14 of those 35 carry `続N`, one
  already carries an accepted form-3 pointer (`（→decisions 2026-08-28 PoC再開・ow`),
  and the remaining 20 carry a bare date. Every one of those 20 dates exists as a
  `## <date>` heading in the frozen `report/decisions.md`, so all 20 are a
  mechanical rewrite and none is a new record. `report/knowledge.md` has 33
  bullets, 21 with no unit id, and **all 21 carry `続N`** — its residue under
  Phase 1's grammar is 0, not 1: the `- **qwen235B**（本番採用・固定）:` header
  reads as one bullet together with its sub-items, which carry the pointers.
  The frozen ledger holds 222 `## ` headings, 221 of them dated across 28
  distinct dates; the 222nd is `## 標準ガイド（恒久・同じ罠を踏まないため）`, which
  carries no date and is not a pointer target. Authoring ~21 units would also be
  the ledger-format integration that out_of_scope forbids. New units required
  to resolve a pointer: 0. The two units this plan does create are records of its
  own decisions, not pointer targets — Phase 1's grammar change in agent-harness's
  ledger, and Phase 5's retirement record in MSprimary's.
- **Move `knowledge.md` wholesale into root `AGENTS.md`.** Physically impossible:
  `report/knowledge.md` is 35,086 bytes and `FILE_CAP` in
  `scripts/check_always_loaded.py` is 32,768. `harness/global/reference/doc-governance-detail.md`
  gives the sanctioned response — "Reaching either cap triggers a split into a
  conditional-read reference file. Leave one trigger line in `AGENTS.md` that says
  when to read the split subject."
- **Retire `owner-rulings.md` into a single decision unit and delete the file.**
  Killed by the file's own line 3: 「役割: 毎セッション**必ず読むべき最小単位**＝
  現在有効なオーナーの意志だけ（原文＋運用ルールの対）。経緯・理由は decisions」.
  It declares itself always-loaded material, not history, and
  `doc-governance-detail.md` forbids re-bundling several decisions into one file.
  Deleting it would drop 51 standing rules out of every session's reading. Owner
  confirmed the split treatment (said #9).
- **Port `decisions_gate.py`'s 2-gram duplicate detector into agent-harness.**
  `MSprimary/report/scripts/decisions_gate.py` blocks a unit whose body
  rediscovers the frozen prose or an existing unit (`BLOCK_COVER = 0.40`,
  `BLOCK_JACCARD = 0.15`); `scripts/check_decision_records.py` has no equivalent,
  so Phase 5 loses that guard. Not ported here: the source cannot be copied
  (Global Constraints), a clean re-implementation is new scope this round's
  done_criteria never asks for, and out_of_scope ends the round at one repo. The
  loss is recorded as an accepted risk in the Phase 5 decision unit, which names
  the two conditions that reopen it. No `docs/TODO.jsonl` row is added: a queue
  row asserts work this round's frame does not authorise, and the accepted loss is
  a decision, which is what the decisions ledger is for.
- **Take the opt-in signal from the presence of `docs/`.** Measured 2026-09-30:
  `trawl` and `xlsx-jsf` already have a `docs/` directory with neither
  `docs/TODO.jsonl` nor `docs/decisions/`, so that signal would fire the new gate
  on two repos this round is scoped out of. The signal is
  `docs/TODO.jsonl` present **or** `docs/decisions/` a directory, which today
  fires on agent-harness alone and on MSprimary only after Phase 4.

- **Teach `skills/leak-check/hooks/pre-commit` to chain to a repo hook.** This was
  the plan's route to MSprimary and TDF, whose `core.hooksPath` names that hook
  directly. It is a loop: `scripts/git-hooks/pre-commit` line 52 is
  `sh "$leak_hook" || exit 1` with `$leak_hook` resolved to
  `$top/skills/leak-check/hooks/pre-commit`, so a chain from the leak-check hook
  back to `<top>/scripts/git-hooks/pre-commit` makes agent-harness's own commit
  gate call itself without bound. It also puts governance logic in another skill's
  file. Phase 3 repoints MSprimary's `core.hooksPath` at the dispatcher instead:
  one reversible config write, and the dispatcher already runs leak-check as its
  step 1, so MSprimary's existing behaviour is preserved.
- **Move `report/scripts/decisions_index.py` and `decisions_gate.py` to
  `scripts/`.** Three things kill it. `decisions_index.py` line 18 is
  `ROOT = Path(__file__).resolve().parents[2]` with lines 19–20 hardcoding
  `report/decisions.md` and `report/decisions-index.md`, so the move breaks it and
  leaves `report/` literals that done_criteria (1) forbids. `decisions_gate.py`
  imports from it (`from decisions_index import similar` at line 83,
  `parse_bodies, _bigrams` at line 173), so the pair cannot be split. And both
  belong to the role being retired: the prose ledger is frozen, so the index it
  regenerates never needs regenerating again. Phase 5 deletes both and the
  retirement unit records it; git history keeps them recoverable.
- **Hard-code the ledger's file counts in a Validation.** The first draft
  asserted `UNITS 58 RELATIONS 16`. Re-measured 40 minutes later the same
  directories held 67 and 22, 14 of the units created that day, so a lossless
  migration would have failed the check. Counts are derived by the command, before
  and after, and compared to each other.

### Phase 1: the pointer grammar a pre-unit repo can satisfy

**Targets**:
- modify: `scripts/check_always_loaded.py`
- modify: `tests/test_check_always_loaded.py`
- create: one decision unit via `python3 scripts/new_decision.py unit` (id from
  the clock; the file lands under `docs/decisions/units/`)

**Interfaces**:
- Consumes: nothing from earlier phases.
- Produces: `check_always_loaded.py --json` prints one object with a `violations`
  array of `{path, rule, bullet}`, where `bullet` is the **whole** bullet and not the
  40-character preview the human message carries. The existing stderr messages are
  unchanged, so `scripts/check.py`, `scripts/git-hooks/pre-commit` and the three
  decision units that name this script keep reading what they read today. This flag
  exists because without it no Validation over this checker can be decided: the
  human diagnostic is `bullet first 40 characters '…' has 0 decision unit pointers`,
  and a pointer sits at the **end** of a bullet, so a rule asserted against the
  message text is asserted against a string the pointer cannot appear in. Measured
  2026-09-30 against the unmodified checker: `--decisions-root
  ~/Projects/MSprimary/report/decisions report/owner-rulings.md` reports 35 bullets
  and a regex for all three accepted forms matches 0 of those 35 message lines, so
  the no-false-positive assertion an earlier draft wrote here passed before a single
  line of the grammar had been written.
- Produces: `check_always_loaded.py` accepts a decision pointer in any of three
  forms, and `--decisions-root PATH` keeps its current meaning.
  1. a unit id matching the existing `UNIT_ID_RE`
     (`d-[a-z][a-z0-9]*-\d{8}-\d+`) — unchanged;
  2. `続<N>` where `<N>` is a decimal run of digits, accepted only when the
     decisions root holds a freeze pointer `README.md` and the frozen ledger it
     names contains the literal `続<N>`;
  3. the token `decisions` followed by optional spaces and a `YYYY-MM-DD` date,
     accepted only when that frozen ledger contains a line `## <date>`.
  Forms 2 and 3 require the freeze pointer to exist; a repo with no freeze
  pointer keeps the unit-id-only rule it has today. A bare trailing date is not
  a pointer — requiring the literal `decisions` or `続` is what keeps the rule
  from passing every bullet in a dated file.
- Produces: exit codes unchanged — 0 all files pass, 1 a rule fired, 2 the files
  could not be evaluated.

**Acceptance**: the exact behaviour is asserted against `tempfile` fixtures in
`tests/test_check_always_loaded.py`, one per accepted form and one per rejection:
a unit id resolves; `続N` resolves when the freeze pointer names a frozen ledger
containing that literal and fails when it does not; `decisions 2026-08-29` resolves
when the frozen ledger has that `## ` heading and fails when it does not; a bare
`（2026-08-29）` with no `decisions` token fails. One further fixture case asserts
that `--json` carries the whole bullet: a fixture bullet longer than 40 characters
whose pointer sits after character 40 appears in `violations[].bullet` in full when
it is reported. Fixture text is written for the purpose — no file is copied out of
MSprimary.

Against the live `MSprimary/report/owner-rulings.md` (21,243 bytes, under
`FILE_CAP`), only the property, and read from `--json` so the whole bullet is in
hand: every bullet the checker still reports carries none of the three accepted
forms, and at least one bullet is still reported. As dated
context, measured 2026-09-30: of its 51 bullets, 35 carry no unit id; 14 of those
carry `続N`, 1 already carries `（→decisions 2026-08-28 …）` which form 3 accepts,
and the remaining 20 carry a bare date. So today's 35 violations become 20 — not
21, as an earlier draft said. That 20 is context, not an expectation: MSprimary is
edited by other sessions while this plan runs.

`report/knowledge.md` is deliberately **not** a target here. At 35,086 bytes it is
over `FILE_CAP` (32,768) and `check_always_loaded.py` line 111 `continue`s after
recording a file-size violation — the comment there says the size check runs before
decoding on purpose — so it emits one size violation and inspects no bullets at
all. Any pointer expectation on that file is unobservable until Phase 5 splits it.

**Validation**:
```sh
cd ~/harness/agent-harness
python3 -m unittest -q tests.test_check_always_loaded
python3 scripts/check_always_loaded.py harness/global/CLAUDE.md
python3 scripts/check_decision_records.py
python3 scripts/check_always_loaded.py --json --decisions-root "$HOME/Projects/MSprimary/report/decisions" "$HOME/Projects/MSprimary/report/owner-rulings.md" > /tmp/docops-p1.json 2>/tmp/docops-p1.err; test $? -eq 1
python3 -c "import json,re; V=[v for v in json.load(open('/tmp/docops-p1.json'))['violations'] if v['rule']=='no-pointer']; assert V, 'no pointer violations reported: the check is vacuous here'; assert any(len(v['bullet'])>40 for v in V), 'the bullet field is truncated: the JSON is carrying the preview, so this assertion would be vacuous'; bad=[v['bullet'][:60] for v in V if re.search(r'd-[a-z][a-z0-9]*-\d{8}-\d+|続\s*\d+|decisions\s*\d{4}-\d{2}-\d{2}', v['bullet'])]; assert not bad, bad"
```
The first three exit 0. The fourth asserts the checker exited 1 rather than
crashing, and the fifth asserts the property: at least one bullet is still
reported, and no reported bullet carries any of the three accepted pointer forms —
a false positive is what would make the new grammar wrong. No count is pinned. The unittest module carries the new cases, including the negative
one: a bullet whose only pointer is a bare `（2026-08-29）` still fails, and a
`続99` absent from the frozen ledger still fails.

**Escalation**: none. Every change is inside one script and its test file, and
git reverts it.

**When it does not work**:
- If `parents`-walking to the freeze pointer finds two candidate roots (a repo
  with both `docs/decisions` and `report/decisions`), take the first match in the
  existing `LEDGER_DIRS` order and say so in the diagnostic; `--decisions-root`
  already overrides.
- If the frozen ledger named by the freeze pointer does not exist, forms 2 and 3
  are refused with a message naming the missing path, and the run exits 2, not 1:
  an unevaluatable pointer is not a violated pointer.

### Phase 2: the docops skill — one entry, one repo root

**Targets**:
- create: `skills/docops/SKILL.md`
- create: `skills/docops/scripts/check_repo.py`
- create: `skills/docops/scripts/check_tree.py`
- create: `skills/docops/scripts/verify_migration.py` — the assertion program
  Phases 4 and 5 call instead of writing shell. `--root <repo>` plus
  `--absent <path>…`, `--no-literal <string> --scope <pathspec>…` and
  `--json-valid <path>…`; it exits 0 only when every named path is absent, no file
  in the scoped set contains the literal, and every named JSON file parses. It
  raises on a git failure rather than reporting an empty result, which is the whole
  reason it exists
- create: `skills/docops/scripts/sweep_fleet.py` — the read-only fleet sweep, in
  two modes. `--repos <csv> --out <json>` records; `--check <json> --expect-rows <n>`
  judges what was recorded. The recording mode asserts nothing and opens no file for
  writing inside any repo; the judging mode is where done_criteria (5) is decided, so
  it is a tested program rather than an assertion typed into a Validation. The file it
  writes is `{"rows": [{"root": <absolute real path>, "argv": [<string>…],
  "exit": <int>, "stdout": <string>, "stderr": <string>}…]}`, one row per `--repos`
  entry in the order given. The schema is written down because `--check` is not its
  only reader: Phase 6 renders `_dev/plan/docops-fleet-observations.md` from the same
  file
- create: `tests/test_docops_check_repo.py`
- create: `tests/test_docops_check_tree.py`
- create: `tests/test_docops_verify_migration.py`
- create: `tests/test_docops_sweep_fleet.py`

**Interfaces**:
- Consumes: Phase 1's pointer grammar.
- Produces: `python3 skills/docops/scripts/check_repo.py --root <path> [--json]
  [--no-staged-only]`. `--no-staged-only` is declared here and forwarded verbatim
  to check 3; `check_decision_records.py` carries it already (its
  `staged_only: bool = True` at line 445, the flag at line 614), and a cross-repo
  read must pass it so the append-only rewrite guard does not read the wrong git
  index. Phase 6's sweep is the only caller that uses it.
  `--root` defaults to walking up from the working directory to the git
  toplevel. It runs exactly three checks against that root and nothing else:
  1. `scripts/check_always_loaded.py <root>/AGENTS.md --decisions-root <root's decisions root>`
  2. `scripts/check_todo.py <root>/docs/TODO.jsonl`
  3. `scripts/check_decision_records.py --root <root's decisions root>`
  Each is located relative to `check_repo.py`'s own installed position, resolved
  through the symlink, so a run from `~/.claude/skills/docops/` finds the same
  scripts as a run from `~/harness/agent-harness/skills/docops/`.
- Produces: exit 0 every check passed, 1 at least one check reported a
  violation, 2 at least one check could not be evaluated and none reported a
  violation. Every diagnostic line begins with the path inside `<root>` that it
  concerns, never a path inside agent-harness. `--json` prints one object with a
  `checks` array of `{name, argv, exit, lines}`.
- Produces: **every** human-mode run names the root it inspected on stdout, on its
  first line, as an absolute real path — a passing run, a wholly skipped run and a
  failing run alike. done_criteria (5) reads 「7件すべてが…その repo 自身の path を
  名指す」, and a repo that passes all three checks emits no diagnostic, so a root
  line that only appears on failure would make the criterion unreachable for a clean
  repo rather than satisfied by it. Phase 6's sweep runs exactly this mode
  (`--root <path> --no-staged-only`, no `--json`), which is where that criterion is
  decided. Under `--json` the root is the object's `root` key instead and no bare
  line is printed: stdout in JSON mode is one object and nothing else, in
  `check_repo.py` and `check_tree.py` alike, because this phase's own Validation
  runs `json.load` over both. A root line ahead of the object makes that call raise
  `JSONDecodeError: Expecting value: line 1 column 1` — reproduced 2026-09-30 over
  `"<root>\n{\"checks\": []}"` — so the unconditional form would break the phase
  that declares it. Nothing is written to stderr except a Python-level error, which
  is why the JSON Validation lines send stderr to its own file and assert it empty
  rather than merging it into the file they parse.
- Produces: a check whose **own** target is absent is `skipped`, not `failed` — a
  repo with no `docs/TODO.jsonl` yet is not in violation of the queue rules. The
  three checks skip independently: a missing `AGENTS.md` skips check 1 only, and an
  existing `docs/TODO.jsonl` or decisions root is still checked and can still
  report a violation. Exit 2 is for a check that was attempted and could not be
  decided. A run in which all three were skipped exits 0 and prints one line
  saying so, because there was nothing to judge; that line begins with `<root>`
  like every other line, since `--check` below reads every non-empty line.
- Produces: in `verify_migration.py`, each `--no-literal` opens an independent
  group and every `--scope` following it belongs to that group alone; scopes never
  accumulate across groups, and a `--scope` with no preceding `--no-literal` exits 2.
  Each group runs its own `git grep` with only its own pathspecs. This is stated
  because the alternative silently passes: measured 2026-09-30 in MSprimary,
  `git grep -l -F 'report/' -- ':!:_dev/plan' ':!:_dev/archive'` names 32 files, and
  the same command with Phase 5's second group appended — a single *positive*
  pathspec, `.claude/settings.json` — names 1. A global scope set therefore reduces
  the `report/` sweep that done_criteria (1) rests on to one file and reports a clean
  migration while 32 files still name the old path.
- Produces: `python3 skills/docops/scripts/sweep_fleet.py --check <json>
  --expect-rows <n>`. It exits 0 only when the row count equals `--expect-rows`,
  every row's exit is in {0,1,2}, no row's **stdout or stderr** contains
  `Traceback`, the row's first stdout line is its own root, and every remaining
  non-empty line of either stream begins with a path under that same root. That
  last rule is positive — *under this row's root* — and not the negative *under no
  other row's root*, because agent-harness is not one of the rows: these three
  checks are invoked from inside agent-harness, so the path a wrong implementation
  leaks is `<agent-harness>/AGENTS.md`, which no rule quantified over the seven
  rows can see. The positive form rejects that row; the negative form passes it and
  certifies done_criteria (5) over a sweep that never looked at the foreign repo.
  Both streams are judged, because a diagnostic
  written to stderr escapes a stdout-only rule while breaking the same criterion.
  `--expect-rows` is passed by the caller rather than counted from the file, so a
  sweep that silently recorded fewer repos than it was given cannot pass.
- Produces: `python3 skills/docops/scripts/check_tree.py --root <path> [--json]`,
  a separate program and not a fourth role check. It reads the repository shape
  from the owner's global `CLAUDE.md` and reports each item of that tree as
  `present`, `absent` or `not-required`. Unconditional items are `README.md`,
  `.gitignore`, `.env.example`, `data/`, `docs/`, `docs/TODO.jsonl`,
  `docs/decisions/units/`, `docs/decisions/relations/`, `tests/` and a `source/`
  directory under one of its permitted existing names (`src/`, `scripts/`, or
  module directories). Conditional items — `data/raw/`, `data/received/`,
  `docs/sources.md`, `docs/decisions/README.md`, `_dev/`, `_dev/plan/`,
  `_dev/archive/` — each carry a condition the program evaluates against the tree:
  `docs/decisions/README.md` is required once `docs/decisions/units/` exists,
  `_dev/plan/` and `_dev/archive/` once `_dev/` exists, `docs/sources.md` once
  `data/raw/` exists. An item whose condition is **false** is `not-required` and
  cannot fail the run. An item whose condition is **true** and which is absent is
  `absent`, and fails the run exactly like an unconditional one — otherwise exit 0
  would say nothing about the conditional half of the tree, which is the whole of
  done_criteria (6). `.env` is never reported, because it is gitignored and
  a check that names it in output is a check that leaks its existence into logs.
  Exit 0 when every required item — unconditional, or conditional with a true
  condition — is present; 1 when one is absent; 2 when `--root` is not a git work
  tree. `--json` prints an `items` array of `{name, state, condition}`. It is kept out of `check_repo.py` because the
  three roles are the commit gate and the tree is a completeness observation:
  a repo may legitimately sit at exit 1 here for a whole round without its
  commits being stopped.

**Acceptance**: two different kinds of claim, checked in two different places.

Against `tempfile` fixtures, the exact behaviour: a repo whose one bullet carries a
valid pointer exits 0; one whose bullet carries none exits 1 naming that fixture's
`AGENTS.md`; one with no decisions root at all exits 2; a conditional tree item
exits `not-required` with its condition false and `absent` with it true.

Two fixture cases exist because their absence is what a passing run would hide.
`test_docops_verify_migration.py` builds a git fixture holding the forbidden literal
in a file outside the second group's positive pathspec, calls the program with two
`--no-literal` groups in Phase 5's order, and asserts exit 1 naming that file — the
group-independence contract, which a global scope set fails while reporting success.
`test_docops_sweep_fleet.py` builds a recorded-JSON fixture whose foreign-root
diagnostic sits in **stderr** and asserts `--check` exits 1 on it, a second whose
row count is one short of `--expect-rows` and asserts exit 1 there too, and a third
whose leaked path is under a root belonging to **no** row — the agent-harness case,
which the negative rule this contract replaced accepted.

Against the live agent-harness tree, only properties: `check_repo.py --root .`
exits 1 (its `AGENTS.md` carries the two pointer-less symlink facts at lines 10–11,
which this plan does not repair — done_criteria (5) says passing the rules is not
required), and **every** diagnostic path begins with the agent-harness root. No
count of live diagnostics is asserted anywhere: agent-harness is worked by other
sessions, and `check_tree.py` against it reports both `.env.example` and `data/`
absent today, so any pinned list is wrong by the next commit.

**Validation**:
```sh
cd ~/harness/agent-harness
python3 -m unittest -q tests.test_docops_check_repo tests.test_docops_check_tree
python3 -m unittest -q tests.test_docops_verify_migration tests.test_docops_sweep_fleet
python3 skills/docops/scripts/check_repo.py --root . --json > /tmp/docops-p2r.json 2>/tmp/docops-p2r.err; test $? -eq 1
python3 -c "import json,os; e=open('/tmp/docops-p2r.err').read(); assert e=='', e[:400]; d=json.load(open('/tmp/docops-p2r.json')); r=os.path.realpath('.'); assert d['root']==r, (d.get('root'), r); L=[l for c in d['checks'] for l in c['lines']]; assert L, 'no diagnostics: the property was never exercised'; assert all(l.split(':')[0].startswith(r) for l in L), L"
python3 skills/docops/scripts/check_tree.py --root . --json > /tmp/docops-p2t.json 2>/tmp/docops-p2t.err; test $? -eq 1
python3 -c "import json,os; e=open('/tmp/docops-p2t.err').read(); assert e=='', e[:400]; d=json.load(open('/tmp/docops-p2t.json')); assert any(i['state']=='absent' for i in d['items']); assert all(i['state'] in ('present','absent','not-required') for i in d['items'])"
```
Every line exits 0. The two unittest lines carry all the exact expectations. The
four live lines assert only properties: exit 1, an empty stderr, the `root` key
equal to the real path of the tree, at least one diagnostic so the check is not
vacuous, every diagnostic path under the repo root, and every tree item in one of
the three declared states. Stderr goes to its own file because merging it into the
file the next line parses turns a diagnostic into a `JSONDecodeError` and hides
which of the two happened. The `python3 -c` form is used rather than
shell because an `assert` raises and a raise is a non-zero exit, where a shell
comparison of a `grep` count silently accepts a `grep` that never ran.

**Escalation**: none.

**When it does not work**:
- If a delegated check writes a path relative to its own cwd rather than to
  `<root>`, run it with `cwd=<root>` and pass absolute script paths; that is the
  single change, and the test for the path prefix is what catches it.
- If `check_decision_records.py --staged-only` (its default) reads the git index
  of the wrong repo when invoked with a foreign `--root`, pass
  `--no-staged-only` for a read-only cross-repo run and record that the numeric
  claim gate does not run in that mode. Phase 6's read-only sweep uses this form.

### Phase 3: the commit-time launcher

**Targets**:
- modify: `scripts/git-hooks-global/pre-commit`
- modify: `tests/test_hook_wiring.py`
- config: `MSprimary`'s **local** `core.hooksPath` override is removed, so the repo
  falls back to the global value, which is the dispatcher (a git config change, not
  a tracked file; the old value is captured into the phase's receipt first)
- keep: `skills/leak-check/hooks/pre-commit` — not modified. An earlier draft had
  it gain a chain; see Rejected alternatives for why that is a loop
- keep: `tests/test_pre_commit_gate.py` — not modified, and must keep passing;
  it is the existing regression test for the commit boundary this phase edits

**Interfaces**:
- Consumes: Phase 2's `check_repo.py` and its exit codes.
- Produces: in `scripts/git-hooks-global/pre-commit`, a third step between the
  existing step 1 (leak-check) and step 2 (chain). It runs docops only when the
  repo has opted in — `<top>/docs/TODO.jsonl` is a file, or `<top>/docs/decisions`
  is a directory — and is fail-closed the same way step 1 is: for an opted-in
  repo a `check_repo.py` that cannot be found stops the commit, because a check
  that cannot run is not a passed check. A repo that has not opted in skips the
  step silently. Exit 1 from `check_repo.py` stops the commit; exit 2 stops it
  and says the check could not be evaluated.
- Produces: the chain in step 2 gains a tracked candidate ahead of the untracked
  one. Today it chains only to `$gitdir/hooks/pre-commit`, which git does not
  track, so a repo-local gate placed there exists on one machine and leaves no
  evidence in the repo. The new order is `<top>/scripts/git-hooks/pre-commit`
  first when executable, then `$gitdir/hooks/pre-commit`. Only the last one
  reached is `exec`-ed; an earlier one is run and its non-zero status stops the
  commit. `exsource-shelf` is the one repo in the fleet with a real
  `.git/hooks/pre-commit` (83 lines, a leak-check email guard) and it keeps
  running.
- Produces: `MSprimary` reaches the dispatcher. Measured 2026-09-30 by reading
  `config --local --get` and `config --get` separately in all nine repos, because
  the two answer different questions and an earlier draft of this plan conflated
  them. **Only three repos carry a local override**: `agent-harness` →
  `scripts/git-hooks` (its own, which delegates to leak-check as its step 1);
  `MSprimary` → `~/harness/agent-harness/skills/leak-check/hooks`; `TDF` →
  `~/.claude/skills/leak-check/hooks`. The other six — `exsource-shelf`, `ivy`,
  `lab_akatsuki_pipeline`, `trawl`, `vault`, `xlsx-jsf` — have **no local value** and
  inherit `~/harness/agent-harness/scripts/git-hooks-global` from `--global`. So the
  dispatcher is already the machine's default and MSprimary is one of two repos
  opting out of it. MSprimary also has neither `scripts/git-hooks/` nor
  `.git/hooks/pre-commit`, so nothing repo-local runs there today.
- Produces: the change is therefore a **removal**, not a rewrite:
  `git -C ~/Projects/MSprimary config --local --unset core.hooksPath`. MSprimary then
  inherits the same dispatcher as the other six, and no second copy of that path is
  stored anywhere to drift. This also sidesteps a representation trap the audit
  found: `git config` returns the value with the tilde **unexpanded**
  (`~/harness/…`), so a validation comparing against `$HOME/harness/…` would fail
  against a correctly configured repo. With the override removed there is no local
  value to compare, and the effective value is asserted against
  `config --global --get` rather than against a literal. The dispatcher's step 1
  resolves the same leak-check hook MSprimary runs now, so its present behaviour is
  preserved and the new step 3 is the gate. `TDF` is left alone: it is one of the
  seven repos out of this round's scope.

**Acceptance**: in a throwaway git repo with `docs/decisions/units/` and an
`AGENTS.md` bullet carrying no pointer, `git commit` stops and prints a line
naming that repo's `AGENTS.md`; in the same repo with the bullet fixed, the
commit succeeds; in a throwaway repo with no `docs/` the commit succeeds and
prints nothing from docops. In MSprimary, `git config --local --get core.hooksPath`
exits non-zero (no local override) and `git config --get core.hooksPath` returns the
same string as `git config --global --get core.hooksPath`.

**Validation**:
```sh
cd ~/harness/agent-harness
python3 -m unittest -q tests.test_hook_wiring
python3 -m unittest -q tests.test_pre_commit_gate
python3 -c "import subprocess as s, os; R=os.path.expanduser('~/Projects/MSprimary'); g=lambda a: s.run(['git','-C',R,'config']+a,capture_output=True,text=True); assert g(['--local','--get','core.hooksPath']).returncode != 0, 'a local override is still set'; eff=g(['--get','core.hooksPath']).stdout.strip(); glo=g(['--global','--get','core.hooksPath']).stdout.strip(); assert eff and eff==glo, (eff, glo)"
```
All three exit 0. The third asserts both halves in one program: no local override
remains, and the effective value is exactly what `--global` holds — compared
against the global value itself, never against a literal path, because `git config`
returns the tilde unexpanded. `tests.test_hook_wiring` carries the three cases above, each in its
own `tempfile` repo with `core.hooksPath` set to the dispatcher under test, and
asserts on the commit's exit status and on its captured output written to a file
— never on a pipeline's status.

**Escalation**: none. The one config change is reversible: the old value
(`~/harness/agent-harness/skills/leak-check/hooks`, tilde included, copied
verbatim) goes into the phase's receipt before the `--unset`, and restoring it is
`git config --local core.hooksPath '<that string>'`. It is a change outside the
tree, so git does not revert it — which is why the old value is recorded rather
than trusted to memory.

**When it does not work**:
- If `git rev-parse --show-toplevel` is empty (a bare or broken repo), skip the
  docops step and fall through to the chain, as step 1 already does for its
  `$top`-relative candidate.
- If running two chained hooks breaks a repo that assumed `exec` semantics, keep
  `exec` for the last candidate only and run the earlier one under `sh`; that is
  the shape specified above, and the throwaway-repo case in the test file is what
  proves it on `exsource-shelf`'s hook shape.
- If the fail-closed rule is too strict for a repo that opted in by accident,
  the remedy is to remove the opt-in marker, not to soften the gate.
- If removing the override changes any observable behaviour other than adding the
  docops step — leak-check firing differently, or the `.gitignore` shape warning
  appearing — restore the recorded old value and report that done_criteria (2)
  cannot be observed in MSprimary without a second decision. The dispatcher's step 1
  resolves the same leak-check hook by absolute candidate, so this branch is not
  expected to fire; it exists because the config change is the one part of this
  phase git cannot undo.
- If the global `core.hooksPath` is itself changed by another session mid-phase, the
  Validation compares effective against global and so still passes while pointing
  somewhere new. Record the global value in the receipt alongside the old local one,
  so the receipt says which dispatcher was in force.

### Phase 4: MSprimary — the ledger and the queue move first

Ledger-first is forced, not chosen: `scripts/check_always_loaded.py` exits 2 with
`no decisions root found while walking upward (looked for docs/decisions,
report/decisions, decisions containing units/ and relations/); pass
--decisions-root` until a decisions root exists, so role 3 must be in place
before role 1 can be checked at all.

**Targets**:
- create: `MSprimary/docs/`, `MSprimary/tests/` (may be empty), `MSprimary/scripts/`
  — measured 2026-09-30, these are the only tree items MSprimary lacks. Present
  already: `README.md`, `.gitignore`, `.env.example`, `.env`, `data/`, `_dev/`,
  `_dev/plan/`, `_dev/archive/`, and `source/` satisfied by the module
  directories `qwen_loop/`, `demo/`, `prompts/`, `object-canvas/`,
  `業務アプリモック/`. `docs/sources.md` is not required: no sweep of outside
  material has happened.
- move: `MSprimary/report/decisions/` → `MSprimary/docs/decisions/` (whole
  directory: `units/`, `relations/`, `README.md`. Measured 2026-09-30 20:40 it held
  67 units and 21 relation records; 14 of the units were created that day, so the
  count is not an expectation — the Validation derives it before the move and
  compares after)
- move: `MSprimary/report/decisions.md` (2,667 lines, frozen) and
  `MSprimary/report/decisions-index.md` (223 lines) → `MSprimary/docs/decisions/`
- move: `MSprimary/report/archive/` (3 files) → `MSprimary/_dev/archive/`
- create: `MSprimary/docs/TODO.jsonl` from `MSprimary/report/TODO.md` (43 lines)
- delete: `MSprimary/report/TODO.md`
- modify: `MSprimary/docs/decisions/README.md` — the freeze pointer's own paths.
  It holds 11 `report/` literals, including two that name
  `report/scripts/decisions_gate.py` (lines 34 and 39) for a gate Phase 5 retires.
  It is live documentation, not an append-only record, so done_criteria (1) applies
  to it: every literal is repointed or the sentence that carries it is removed
- modify: `MSprimary/.gitignore`. Its shape is allow-list — line 10 is `/*`, which
  ignores everything not explicitly restored — so line 24's `!/report/` becomes
  `!/docs/` **and** `!/scripts/` and `!/tests/` are added. Without those two, nothing
  this plan creates under `scripts/` or `tests/` can be staged at all: checked
  2026-09-30, `git check-ignore -v scripts/repoint_decisions.py docs/TODO.jsonl
  tests/x.py` reports all three ignored by `.gitignore:10:/*`. This is the first
  edit of the phase, before any file is created, because a created-then-unstageable
  file looks like a hook refusing the commit

**Interfaces**:
- Consumes: Phase 2's `check_repo.py`.
- Produces: `MSprimary/docs/decisions/{units,relations}/` as the decisions root,
  `MSprimary/docs/decisions/decisions.md` as the frozen prose ledger, and
  `MSprimary/docs/decisions/README.md` as the freeze pointer naming both — which
  is what Phase 1's pointer forms 2 and 3 read.
- Produces: `MSprimary/docs/TODO.jsonl`, one object per line with exactly the
  keys `body`, `p`, `done`. `p` is an integer 1, 2 or 3. `done` starts with an
  optional `! ` then one of `test `, `[ `, `grep -q `, `python3 `, and contains
  none of `;` `&&` `||` `$(` backtick newline. A line in the old `TODO.md` that
  cannot supply an observation showing the work is finished does not enter the
  queue; it goes to the decisions ledger or nowhere, per
  `doc-governance-detail.md` ("what is not TODO").
- Produces: every moved path is moved with `git mv` so the rename is visible in
  history, and no compatibility path is left at the old name.

**Acceptance**: `MSprimary/report/` contains only `knowledge.md`,
`owner-rulings.md`, `STATUS.md` and `scripts/`, which Phase 5 consumes; every file
that was under `report/decisions/` is under `docs/decisions/` and none was lost.
The count is whatever it was immediately before the move — the ledger is written
by other sessions while this plan runs, so the check is conservation, not a
number.

**Validation**: record the inventory before the first `git mv`, then assert
conservation against that recording.

```sh
cd ~/Projects/MSprimary
python3 -c "import subprocess,json; r=subprocess.run(['git','ls-files','-z','--','report/decisions'],capture_output=True,text=True,check=True); names=sorted(p.split('report/decisions/',1)[1] for p in r.stdout.split(chr(0)) if p); assert names; json.dump(names,open('/tmp/docops-ledger-before.json','w'))"
# … the .gitignore edit and the git mv steps run here …
python3 -c "import subprocess,json; r=subprocess.run(['git','ls-files','-z','--','docs/decisions'],capture_output=True,text=True,check=True); after=sorted(p.split('docs/decisions/',1)[1] for p in r.stdout.split(chr(0)) if p); before=json.load(open('/tmp/docops-ledger-before.json')); moved_in={'decisions.md','decisions-index.md'}; assert set(before) - set(after) == set(), sorted(set(before)-set(after)); assert set(after) - set(before) == moved_in, sorted(set(after)-set(before))"
python3 ~/harness/agent-harness/skills/docops/scripts/verify_migration.py --root . --absent report/decisions --absent report/TODO.md --absent report/archive
python3 ~/harness/agent-harness/scripts/check_todo.py docs/TODO.jsonl
python3 ~/harness/agent-harness/scripts/check_decision_records.py --root docs/decisions
```
Every line exits 0. Three things the shape of this is deliberate about:

- `subprocess.run(..., check=True)` raises when git fails, where
  `git ls-files | sed | sort > f` reports `sort`'s status and records an empty
  inventory as a success. The audit reproduced that: `git ls-files -- nosuchdir | sed
  | sort` exits 0 with an empty file.
- The comparison is directional, not a `diff`. Nothing in the before-set may be
  missing from the after-set, and the only permitted additions are
  `decisions.md` and `decisions-index.md` — which sat **outside** `report/decisions/`
  and move **into** `docs/decisions/`, so a symmetric diff would fail on a correct
  migration.
- `verify_migration.py` raises on a git failure too, and it is the program that
  carries the absence assertions so no phase re-implements them in shell.

**Escalation**: none for the moves — `git mv` is revertable. The `.gitignore`
change is a tracked-file edit and reverts with it. Escalate only if a
line in `report/TODO.md` is an owner-authored instruction whose destination is
genuinely undecidable; surfacing it is the job, deleting it is not.

**When it does not work**:
- If `check_decision_records.py` reports a form violation that predates the move,
  it predates this plan: record it and leave the record alone, because the ledger
  is append-only. Run with `--no-staged-only` to separate a form failure from the
  staged numeric-claim gate.
- If a `report/TODO.md` line has no observable completion condition, it leaves
  the queue rather than acquiring a fabricated `done`: a `done` that cannot fail
  is worse than an absent row.
- If `git mv` refuses a path because another session has it staged, unstage that
  one path by name with `git restore --staged <path>` and retry; never
  `git reset --mixed` in a shared index.
- If `git add` reports a created file as ignored, the `.gitignore` allow-list entry
  for its top-level directory is missing. Add the `!/<dir>/` line; never reach for
  `git add -f`, which stages the file while leaving the next one broken.
- If another session adds a file under `report/decisions/` between the before
  recording and the move, the directional comparison reports it as missing from the
  after-set. Move that file too and re-record, rather than widening the permitted
  additions.

### Phase 5: MSprimary — the three retired roles reach their destinations

**Targets**:
- create: `MSprimary/docs/reference/knowledge.md` (from `report/knowledge.md`,
  35,086 bytes)
- create: `MSprimary/docs/reference/owner-rulings.md` (from
  `report/owner-rulings.md`, 21,243 bytes)
- delete: `MSprimary/report/knowledge.md`, `MSprimary/report/owner-rulings.md`,
  `MSprimary/report/STATUS.md` (55 lines), `MSprimary/report/scripts/decisions_gate.py`
  and `MSprimary/report/scripts/decisions_index.py`, and the now-empty
  `MSprimary/report/`. The two scripts retire with the role rather than moving to
  `scripts/`; see Rejected alternatives. Both stay recoverable from git history
- modify: `MSprimary/AGENTS.md` (16 lines, 4,384 bytes, 10 bullets)
- modify: `MSprimary/CLAUDE.md`, `MSprimary/README.md`,
  `MSprimary/.claude/settings.json`, `MSprimary/OCRエンジン/README.md`
- modify: `MSprimary/_dev/bpmn/build_bpmn.py`, `MSprimary/_dev/bpmn/flow_meta.json`,
  `MSprimary/_dev/bpmn/bpmn.html`
- create: `MSprimary/scripts/repoint_decisions.py` — the one-shot rewriter for the
  20 dated bullets, with its assertion that every rewritten pointer resolves
- create: one decision unit via `python3 ~/harness/agent-harness/scripts/new_decision.py unit`

**Interfaces**:
- Consumes: Phase 4's `docs/decisions/README.md` freeze pointer and Phase 1's
  pointer grammar. Also Phase 2's two programs by the exact contract declared
  there: `check_repo.py --root <path>` exiting 0/1/2 with every diagnostic naming a
  path inside `<path>`, and `check_tree.py --root <path>` exiting 0 only when every
  required item — including a conditional one whose condition holds — is present.
  Also `verify_migration.py` by that contract's group rule: the two `--no-literal`
  groups in this phase's Validation are scanned independently, and the second
  group's single positive pathspec must not narrow the first group's tree-wide
  `report/` sweep. If Phase 2 built it otherwise, this phase's first Validation line
  passes while the migration is incomplete.
- Produces: `AGENTS.md` gains exactly two trigger lines, one per split subject,
  each a top-level bullet saying when to read that reference and carrying a
  pointer in one of Phase 1's three forms. `knowledge.md` is split because it
  must be: at 35,086 bytes it is over `FILE_CAP` (32,768) by itself, which is the
  trigger `doc-governance-detail.md` names. `owner-rulings.md` is 21,243 bytes and
  **under** that cap, so size is not its reason — it is split because the owner
  chose the same treatment for it (said #9), and because merging both into a
  4,384-byte `AGENTS.md` would put 60,713 bytes in an always-loaded file. Its own
  line 3 declares it always-loaded material, which is why it becomes a
  conditional-read reference with a trigger line rather than history.
- Produces: `AGENTS.md`'s own 6 pointer-less bullets are resolved. They are a
  correct description of the retired `report/` system (lines 6–9 name
  `STATUS=今 / TODO=次 / decisions=なぜ / knowledge=恒久ドメイン資産 /
  owner-rulings=オーナー裁定集`, and line 9 names the PreToolUse hook), so each
  is either rewritten to describe the `docs/` structure or dropped — not given a
  pointer to a record that does not describe it.
- Produces: pointer repairs in `owner-rulings.md` only, and no new decision record.
  Measured 2026-09-30 with the checker's own `_bullets`: of its 51 bullets, 35 carry
  no unit id; 14 of those carry `続N`, 1 already carries
  `（→decisions 2026-08-28 …）` which Phase 1's form 3 accepts, and the remaining
  **20** carry a bare date that exists as a `## <date>` heading in the frozen ledger.
  The count is dated context, not a target: `repoint_decisions.py` rewrites whatever
  it finds and reports what it did. It rewrites the trailing `（YYYY-MM-DD）` to
  `（→decisions YYYY-MM-DD）`, skips a bullet that already carries an accepted form,
  and refuses to rewrite any date it cannot find as a heading. `knowledge.md` needs **no** repair: all 21 of its pointer-less bullets
  carry `続N`, which Phase 1's form 2 accepts, so its residue is 0. The earlier
  draft named `- **qwen235B**（本番採用・固定）:` as a residue; that header reads as
  one bullet together with its sub-items, and the sub-items carry the pointers.
- Produces: `.claude/settings.json` (366 bytes) keeps its `prompts/lint_prompts.py`
  PreToolUse entry and loses the `python3 report/scripts/decisions_gate.py` entry.
  This is done_criteria (4). The entry is removed **before** the executable it
  names is deleted, in that order within this phase: an `Edit|Write` hook pointing
  at a missing script would fail every edit in MSprimary, including the edits this
  phase still has to make.
- Produces: the decision unit records three things — the retirement of the
  `report/` five-role structure in favour of the three roles; the accepted loss
  of the 2-gram rediscovery guard (`BLOCK_COVER = 0.40`, `BLOCK_JACCARD = 0.15`)
  that `scripts/check_decision_records.py` does not have, together with the
  deletion of the two scripts that implemented it; and the two conditions that
  would reopen it. No `docs/TODO.jsonl` row is added — see Rejected alternatives.
- Produces: `_dev/bpmn/build_bpmn.py`'s evidence table retargeted. Measured
  2026-09-30 by literal count: 11 `report/` occurrences, of which **10** are
  evidence pointers in the table at lines 43–75 (5 into `report/knowledge.md`, 5
  into `report/decisions/units/`) and the 11th is a metadata string at line 178.
  Its `src_line`
  raises `SystemExit(f'evidence not found: {rel} /{pattern}/')` when a pointer
  misses, so it is a self-checking consumer of the moved files and its own exit
  status is this phase's strongest validation.

**Acceptance**: `report/` does not exist as a path at all; `AGENTS.md` passes the
always-loaded check; `.claude/settings.json` names no `decisions_gate.py`;
`AGENTS.md` carries exactly two trigger lines, one per split reference, each with a
resolving pointer; one new decision unit records the retirement;
`python3 _dev/bpmn/build_bpmn.py` runs to completion; no live file names `report/`.

**Validation**:
```sh
cd ~/Projects/MSprimary
python3 ~/harness/agent-harness/skills/docops/scripts/verify_migration.py --root . \
  --absent report \
  --no-literal 'report/' --scope ':!:_dev/plan' --scope ':!:_dev/migration-2026-07-23' \
  --scope ':!:_dev/archive' --scope ':!:archive' --scope ':!:docs/decisions/units' \
  --scope ':!:docs/decisions/relations' --scope ':!:docs/decisions/decisions.md' \
  --scope ':!:docs/decisions/decisions-index.md' \
  --no-literal 'decisions_gate' --scope '.claude/settings.json' \
  --json-valid .claude/settings.json
python3 ~/harness/agent-harness/skills/docops/scripts/check_repo.py --root .
python3 ~/harness/agent-harness/skills/docops/scripts/check_tree.py --root .
python3 _dev/bpmn/build_bpmn.py
python3 scripts/repoint_decisions.py --verify
python3 -c "import re; L=[l for l in open('AGENTS.md',encoding='utf-8') if re.match(r'^- .*docs/reference/', l)]; assert len(L)==2, L"
python3 -c "import subprocess; r=subprocess.run(['git','diff','--cached','--name-only','--diff-filter=A','-z','--','docs/decisions/units'],capture_output=True,text=True,check=True); n=[p for p in r.stdout.split(chr(0)) if p]; assert len(n)==1, n"
```
Every line exits 0. What the less obvious parts are for:

- `verify_migration.py` carries three of the six criteria in one call, and it is a
  program rather than shell for one reason: the previous draft's
  `grep -l 'report/' $(cat list) > hits; test ! -s hits` still passed when `grep`
  could not read its input, because an empty output file and a failed run look
  identical from the outside. The program raises instead.
- `--absent report` is done_criteria (1)'s first half and is separate from the
  literal sweep, because an empty leftover directory names no `report/` literal and
  would pass the sweep alone.
- The `decisions_gate` sweep plus `--json-valid` is done_criteria (4): the literal is
  gone from `.claude/settings.json` and the file still parses after the edit.
- The sweep's exclusions are only the genuinely append-only records — units,
  relations and the two frozen prose files. `docs/decisions/README.md` is
  deliberately **not** excluded: it is live documentation and carries 11 `report/`
  literals today.
- The last two lines are done_criteria (3): exactly two trigger lines naming
  `docs/reference/`, and exactly one file added under `docs/decisions/units`. Both
  are counted in Python against a `-z`-separated list, because `wc -l` on BSD prints
  `       1` and a string comparison against `"1"` fails for exactly one line.

`--verify` re-reads both split files and asserts every pointer resolves into the
frozen ledger or into `docs/decisions/units/`.

**Escalation**: one item only — deciding that a specific `AGENTS.md` bullet
describing the retired structure should be dropped rather than rewritten removes
owner-authored text. Surface each such bullet with its line and the proposed
replacement; do not delete owner-authored prose unasked.

**When it does not work**:
- If `AGENTS.md` exceeds `BULLET_CAP` (1,200 bytes) on a trigger line, shorten
  the trigger to when-to-read plus the pointer and move the rest into the split
  file; a trigger line that summarises the subject has become a copy of it.
- If `repoint_decisions.py` finds a date with no `## <date>` heading, it leaves
  that bullet untouched and lists it. A bullet that cannot be repointed
  mechanically is reported, not given a pointer that resolves to nothing.
- If `build_bpmn.py` cannot find a phrase after the move because the phrase moved
  between files, retarget that one entry to the file the phrase now sits in; the
  program names the missing `rel` and `pattern` in its own exit message. Its
  evidence table is the authority for how many entries there are, not the count
  written above: re-derive it with
  `grep -c "report/" _dev/bpmn/build_bpmn.py` before editing.
- If another session stages a decision unit of its own while this phase runs, the
  added-file count is 2 and the check fails. Unstage the foreign path by name with
  `git restore --staged <path>` — never `git reset --mixed` in a shared index — and
  re-run.
- If an `Edit|Write` in MSprimary starts failing mid-phase, the `.claude/settings.json`
  entry was removed after its executable rather than before. Restore
  `report/scripts/decisions_gate.py` from `git show HEAD:` into place, remove the
  settings entry, then delete the script again.
- `docs/reference/` cannot collide: MSprimary has no `docs/` at all until Phase 4
  creates it. An earlier draft offered flat `docs/reference-knowledge.md` /
  `docs/reference-owner-rulings.md` names as a fallback; that alternative is removed,
  because the Validation below asserts the trigger lines name `docs/reference/` and
  the two would contradict each other — the fallback would fail the check it was
  supposed to survive.

### Phase 6: the commit actually stops, and the check travels

**Targets**:
- create: `tests/test_docops_fleet_readonly.py` (agent-harness)
- create: `_dev/plan/docops-fleet-observations.md` (agent-harness) — the recorded
  output of the read-only sweep, one row per repo

**Interfaces**:
- Consumes: Phases 1–5 complete, MSprimary migrated and its hook wired.
- Produces: the observation for done_criteria (2). In MSprimary, a bullet is
  added to `AGENTS.md` with no pointer, the file is staged, `git commit` is
  attempted, and the commit is refused with a line naming `AGENTS.md`. Both
  attempts write **two** receipts each — the captured output and the numeric exit
  status, each to its own file — because a non-empty output file proves only that
  something was printed: a `git commit` that fails for an unrelated reason also
  prints. The refused attempt must exit non-zero and the cleared attempt must exit
  0, and both are asserted numerically. The tree is then restored with
  `git restore --staged AGENTS.md` and `git checkout -- AGENTS.md`. The example the frame names is used verbatim:
  the 「bytecompute は子会社」 line, moved to the split reference, is what the
  trigger line points at, and the trigger line without its pointer is the
  deliberate violation.
- Produces: the observation for done_criteria (5). `check_repo.py --root <path>`
  is run read-only against each of the seven repos this round does not migrate —
  `~/Projects/exsource-shelf`, `~/Projects/ivy`,
  `~/Projects/lab_akatsuki_pipeline`, `~/Projects/trawl`,
  `~/Projects/vault`, `~/Projects/TDF`,
  `~/harness/xlsx-jsf` — with `--no-staged-only` so no foreign git
  index is read. The sweep is `sweep_fleet.py` from Phase 2, which records argv,
  exit status, stdout and stderr per repo into one JSON file and asserts nothing
  itself. The judging is `sweep_fleet.py --check`, also from Phase 2, so the same
  properties are checked for **every** row rather than sampled: the exit status is
  in {0,1,2}; neither stream contains `Traceback`; the first stdout line is that
  row's own root; and every other non-empty line of either stream begins with a
  path under that same root — the positive form, which also rejects a leaked
  agent-harness path that belongs to no row. The root-naming property is reachable
  for all seven rather than only for the ones that report something, because
  `check_repo.py` names the root it inspected on every human-mode run, passing or
  failing — and this sweep runs that mode — which is what makes done_criteria (5)'s
  「7件すべてが…その repo 自身の path を名指す」 an assertion and not a sample.
  Passing the rules is not required. No file in any of the seven is written, which
  is a property of `sweep_fleet.py` and is asserted against fixtures in
  `tests/test_docops_sweep_fleet.py`, not against the owner's repos.
- Produces: `tests/test_docops_fleet_readonly.py` asserts the same property
  against `tempfile` fixture repos rather than against the owner's live repos, so
  the property stays checked after the seven change.

**Acceptance**: the MSprimary commit is refused — non-zero exit, output naming
`AGENTS.md` — and then, with the violation removed, succeeds with exit 0; both
outcomes captured as receipt files carrying the exit status, not read off a
terminal. The seven-repo sweep has seven rows, every one with an exit status in
{0,1,2}, no `Traceback` in either stream, and **every** row naming its own root —
which is reachable for all seven, including a repo that passes every check, because
`check_repo.py` names the root it inspected on every run. No line of either stream
names a path under another row's root.

**Validation**:
```sh
cd ~/harness/agent-harness
python3 -m unittest -q tests.test_docops_fleet_readonly
python3 scripts/check.py
python3 skills/docops/scripts/sweep_fleet.py --repos "$HOME/Projects/exsource-shelf,$HOME/Projects/ivy,$HOME/Projects/lab_akatsuki_pipeline,$HOME/Projects/trawl,$HOME/Projects/vault,$HOME/Projects/TDF,$HOME/harness/xlsx-jsf" --out /tmp/docops-fleet.json
python3 skills/docops/scripts/sweep_fleet.py --check /tmp/docops-fleet.json --expect-rows 7
python3 -c "assert int(open('/tmp/docops-refused-rc.txt').read().strip()) != 0; assert 'AGENTS.md' in open('/tmp/docops-refused-out.txt',encoding='utf-8').read(); assert int(open('/tmp/docops-cleared-rc.txt').read().strip()) == 0"
```
All five exit 0. The fourth line is where done_criteria (5) is actually decided,
and it is a program rather than an assertion typed here: two seats attacked the
inline form and both were right — it read only `stdout`, so a foreign-root
diagnostic on `stderr` passed it, and its closing `any(...)` let six of the seven
rows go unobserved while the criterion asks for all seven. `--expect-rows 7` is
given on the command line rather than counted from the file, so a sweep that
recorded fewer repos than it was handed cannot pass. The fifth is the deliberate
violation, asserted on the **exit statuses** and not on file sizes — the refused
commit must exit non-zero with `AGENTS.md` in its output, and the cleared commit
must exit 0. An earlier draft tested only that the receipt files were non-empty,
which a commit failing for an unrelated reason also satisfies.
`_dev/plan/docops-fleet-observations.md` is written from
`/tmp/docops-fleet.json` as the human-readable record; the JSON is what is checked. The seven-repo sweep's own evidence is
`_dev/plan/docops-fleet-observations.md`, which records for each repo the argv,
the exit status and the first diagnostic line; it is a recorded observation, not
a check, because the seven repos are outside this round's scope and their content
moves without this plan.

**Escalation**: one item — if a read-only run against one of the seven writes
anything, stop and report before touching the next repo. A check that mutates a
repo it was asked only to read is not a scoping bug, it is a data loss risk.

**When it does not work**:
- If a repo has no `AGENTS.md`, **check 1 alone** is skipped, per Phase 2's
  contract; an existing `docs/TODO.jsonl` or decisions root in that same repo is
  still checked and may still report a violation. A row with exit 0 and zero
  diagnostics is valid only when all three of that repo's targets are absent. This
  is why the assertion above requires at least one row across the seven to carry a
  diagnostic: all eight repos have an `AGENTS.md`, so a sweep in which nothing was
  reported anywhere means the checks did not run.
- If `check_decision_records.py` still reads a git index with `--no-staged-only`,
  run the sweep with `GIT_DIR` and `GIT_WORK_TREE` unset and `cwd` set to the
  repo under inspection, and record in the table that the numeric-claim gate did
  not run.
- If the deliberate-violation commit in MSprimary succeeds, the gate is not
  wired: re-check that `git -C ~/Projects/MSprimary config --local --get core.hooksPath`
  **fails** — Phase 3's config action is an `--unset`, so a local value present here
  means the override came back — and that `config --get core.hooksPath` equals
  `config --global --get core.hooksPath`, and that `docs/TODO.jsonl` or
  `docs/decisions/` exists so the opt-in fires. Do not re-add a local value to fix
  this: a second copy of the dispatcher path is the drift Phase 3 removed. Do not conclude
  the check works from a green `check_repo.py` run — done_criteria (2) exists
  because a check never seen to fail is indistinguishable from one that does not
  run.
