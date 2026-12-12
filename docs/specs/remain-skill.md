# remain-skill

## Aim

Today the owner sorts idea rows and failures through seven words of `/main`
(`ideas`, `failures`, `merge`, `discard`, `drop`, `split`, `reopen`), each
typed by the owner, the four that change anything taking full row and failure
ids. The owner reads no ids and wants one command that has the main session
list the ideas and failures, propose what to merge, discard and drop, and
carry it out (owner, 2026-12-12: 「こういうのってideaを出す、failureを出す、
merge候補出す、mergeするまで雑にやってほしいんだよな。というか1コマンドで十分だ。
分ける必要性がない。」, 「俺id知らないから,あんなコマンド出てもわからないからなぁ。」).
This work replaces those seven words with one, `sort`, whose proposal and
report the owner reads with no id in them, has `ready` answered the same
way, and shortens `investigate` to `inv` (owner, 2026-12-12:
「あとあれだinvestigateって長いからinvにしたいな。」).

## Scope

1. `/main sort` (`$main sort` in Codex), with no further words, is the one
   word for sorting (owner, 2026-12-12, choosing `/main sort` among a new
   word `sort`, `/main` with no word, and `/main tidy`). `scripts/main` writes
   into one new file outside the repository, whole and uncut: every idea row
   of the repository of the session's directory with its paragraphs, the
   failures it holds, and its investigation and lane; every failure no row
   has taken up, with its premise and how it broke; and, for each row that
   holds an investigation or a lane, the lines `harness/farm/row_save.py`
   `held_lines` gives for it. It then exits `AGENT_WRITES`, and the hook lets
   the line through with a note naming that file and the commands of item 3.
2. The skill `main` has the agent, in that turn, read the file to its last
   line: in Claude Code by one Read with `allow_large: true`, and in Codex
   in as many reads as its tools need (reviews of 2026-12-12; owner: 「OK」,
   then 「ok」), and show the owner one numbered proposal, in the language the owner writes in, that
   names no row or failure id. Each numbered item is one act, of three kinds:
   a merge of rows, with failures or not, into one row, or failures added to
   one row, with the gist of the row that results; a discard of failures,
   with why; a drop of a row, with why (owner, 2026-12-12, choosing merge and
   adding failures, discard and drop, and not split). Rows and failures the
   proposal leaves alone are counted, not listed. The agent then waits.
3. The owner's next message answers the proposal: all of it, some of its
   numbers, or changes. The agent carries out what the answer names and
   nothing else (owner, 2026-12-12, choosing one proposal carried out on one
   answer over merging without asking and over acting without asking): a
   merge by `todo_v3.py merge`, a discard by `todo_v3.py discard` and a drop
   by `todo_v3.py drop`, each with `--root` the main checkout the file was
   written for. The `--reason` of a discard or a drop holds the item's why
   and the owner's answer as written. The merges and discards one answer
   names land on main as one records PR, whose body lists each of them; one
   its command refuses is left out of it and the others still land (owner,
   2026-12-12, choosing one PR for one sort over one PR for each act, as the
   eight merges of that day landed as #1048 to #1055). Where that PR does
   not land, what the merges wrote into the main checkout's store reaches
   main through `records.py carry`, as it does today (review of 2026-12-12;
   owner: 「ok」). A drop is written as
   `todo_v3.py drop` writes it today, into the store that `records.py carry`
   takes to main (review of 2026-12-12; owner: 「OK」, to this over making a
   drop a commit of that PR). The agent then tells the
   owner, with no id, what each numbered item did, and which failed with
   what the command printed.
4. A proposed drop of a row that holds an investigation or a lane says,
   from that row's lines of item 1, that its material leaves the main
   checkout and is saved into `outputs/removed/ROW-ID/`; no text of the
   skill or of the proposal says that the material stays
   (f-ah-20261211-012515).
5. `ideas`, `failures`, `merge`, `discard`, `drop`, `split` and `reopen`
   are removed from `scripts/main`'s table of WORDs and from the skill's
   table of commands, so that `/main` with one of them is refused as no
   WORD of main, naming the WORDs (owner, 2026-12-12, choosing to remove
   all seven). The modes of `todo_v3.py` stay as they are, apart from what
   item 3's one PR needs. The listing `held_lines` gives moves with `drop`
   from `scripts/main` into item 1. The skill says that the agent splits a
   row with `todo_v3.py split` or reopens a dropped one with
   `todo_v3.py reopen` when the owner asks for it in plain words, and on no
   judgment of its own (owner, 2026-12-12, choosing this over doing it only
   when asked in an answer to `sort`, and over not doing it).
6. `/main ready` is let through as `sort` is: `scripts/main` writes into one
   new file outside the repository, whole, every row `todo_v3.py ready`
   lists with its Spec's title, and exits `AGENT_WRITES`; the skill has the
   agent tell the owner, in the owner's language and with no row id, what
   is ready (owner, 2026-12-12, choosing this over leaving `ready` as it is
   and over rewording every WORD's output, when told that the other WORDs
   still show their output under 「UserPromptExpansion operation blocked by
   hook:」).
7. The WORD `investigate` of `/main` is named `inv`: `/main inv NAME
   [WORDS]` starts an investigation as `/main investigate NAME [WORDS]`
   does today, and `investigate` is no WORD of main. Every file outside
   `docs/`, `_dev/` and `contracts/` that names `/main investigate` or
   `scripts/main investigate` names `/main inv` or `scripts/main inv`
   instead. The skill `inv`, typed in an investigation's tab, is unchanged
   (owner, 2026-12-12, told that `/main inv` and the tab's `/inv` stand
   side by side: 「むしろ統一感がある気がするんだけど」).

## Verification

- Test: in a repository the test makes, holding idea rows with
  paragraphs longer than `IDEA_CUT`, a row with an investigation whose
  `_dev/explore/NAME/` holds a draft Spec, and failures one taken up by a
  row and others not, `scripts/main --line CWD sort` exits `AGENT_WRITES`;
  its file holds each idea row's paragraphs equal to `todo_v3.py ideas
  --row`'s, each failure of `todo_v3.py failures` and no other, and the
  investigation row's `held_lines`; its note names that file and
  `todo_v3.py merge`, `discard` and `drop`; nothing in the repository
  changed. Run from a linked worktree, the file is of the main checkout.
- Test: the hook script, given a `UserPromptExpansion` input for
  `sort` and a Codex `UserPromptSubmit` input `$main sort`, lets the line
  through with the note as `additionalContext`; `scripts/main` with no WORD
  lists `sort` and none of the seven words of item 5; `/main` with each of
  the seven is refused, naming the WORDs.
- Test: two merges and a discard run as the skill has the agent run one
  answer's acts, in a repository the test makes with a remote the test
  makes, land on its main as one records PR listing the three; with one
  merge made to refuse, the other merge and the discard still land in one
  PR, and the refused merge is reported. A drop run in the same answer
  writes the row's state into the store, as `todo_v3.py drop` does, and
  adds nothing to that PR.
- Test: `scripts/main --line CWD ready` exits `AGENT_WRITES` and its file
  holds each row `todo_v3.py ready` lists and no other; `scripts/main
  --line CWD inv NAME` exits `AGENT_WRITES` with the note naming
  `scripts/main inv NAME`, and run so with an understanding on standard
  input starts the investigation as `investigate` did; `investigate` is
  refused as no WORD; no file outside `docs/`, `_dev/` and `contracts/`
  names `/main investigate` or `scripts/main investigate`.
- Test: `skills/main/SKILL.md` holds the table without the seven words,
  with `sort`; it names `outputs/removed/` for a drop and no sentence that
  material stays; `scripts/skill_shape/shape_gate.py skills/main` and
  `scripts/check_skill_lifecycle.py` pass.
- Test: End to end, measured in a real Claude Code main session and a real
  Codex one, each in a disposable repository holding rows and failures that
  call for a merge, a discard and a drop, among them a row holding an
  investigation: the owner's typed `/main sort` gets one numbered proposal
  with no `t-` or `f-` id in it, whose drop item names `outputs/removed/`;
  the answer naming some numbers carries out those and no other, the
  merges and discards among them landing as one records PR and the drops
  written into the store, and the report names no id. The item says what
  was seen.
- Test: a property, over repositories generated from fixed seeds, each
  holding idea rows of varied paragraph counts and lengths, Japanese text,
  quotes and newlines among them, rows holding failures, investigations
  and lanes, and failures taken up by rows or not: the file `scripts/main
  --line CWD sort` writes holds, for every idea row, paragraphs equal to
  those `todo_v3.py ideas --row` prints for it, and every failure
  `todo_v3.py failures` prints, and no row or failure besides; the file
  `scripts/main --line CWD ready` writes holds every row `todo_v3.py ready`
  prints and no other. The result depends neither on chance nor on how
  fast the test runs.
## Preconditions

- docs/specs/main-skill.md (landed 2026-12-11, 32e6c0514): the hook carries
  out a `/main` line and blocks it with what `scripts/main` printed, which
  Claude Code shows under 「UserPromptExpansion operation blocked by hook:」;
  for a line that needs the agent's text, `scripts/main` exits
  `AGENT_WRITES` and the hook lets it through with what it printed as
  `additionalContext`. No hook refuses the agent's own runs of
  `todo_v3.py`. Item 8 there: a drop saves the row's worktrees and
  `_dev/explore/NAME/` into `outputs/removed/ROW-ID/` before removing
  them; `harness/farm/row_save.py` has no command line, and
  `held_lines` is called only by `scripts/main drop`.
- f-ah-20261211-012515 (2026-12-11, about 01:22 JST) came before
  main-skill's item 8 landed (2026-12-11 15:03 JST).
- Measured 2026-12-12: `todo_v3.py ideas` cuts each paragraph at
  `IDEA_CUT` with 「…」; `ideas --row ID` prints a row's paragraphs whole.
  In agent-harness the 22 idea rows printed whole come to 81277 bytes
  (29187 cut) and `failures` prints none; in TDF the idea rows come to
  30067 bytes whole and `failures` prints 26 lines, 16771 bytes. Each
  `merge` lands as its own records PR (#1048 to #1055 for the eight merges
  of 2026-12-12). One Claude Code Read of the whole idea rows of
  agent-harness, written as one file of 22 lines and 81294 bytes, showed
  lines 1 to 15 (31262 tokens against a cap of 25000) with a notice naming
  the offset of the next page. Claude Code's tools reference: one Read
  returns at most 25000 tokens by default and refuses a whole file over
  256 KB; a read with `offset` or `limit` past the token limit is an error;
  from v2.1.296, `allow_large: true` reads a whole file in one call, sized
  to the room left in the context window.
- In a repository holding `.agent-harness.json`, `todo_v3.py merge`
  (`run_rows`, `store_rows`) writes the rows it changes into the main
  checkout's git-ignored store `_dev/farm/records/` through
  `records.write_row_note`, commits them in a worktree of its own on a
  branch `records/merge-…`, and lands that through
  `scripts/land_records.py` `land_quietly`; what does not land stays in the
  store for `records.py carry`. `todo_v3.py discard` commits on a branch
  `records/discard-…` and lands it through `land_quietly` (`land_row`).
  `todo_v3.py drop` commits nothing: it writes the row's state into the
  main checkout's git-ignored store `_dev/farm/records/`, which
  `records.py carry` takes to main (`scripts/todo_v3.py` `drop`,
  `scripts/records.py` `write` and `STORED_DIRS`);
  `land_records.land` lands a records-only branch of several commits as
  one PR.
- Outside `docs/`, `_dev/` and `contracts/`, `/main investigate` is named
  in `README.md`, `skills/main/SKILL.md`, `scripts/investigate.py` and
  `scripts/investigation_states.py`, and `scripts/main` holds the WORD.
- `todo_v3.py discard` refuses an empty `--reason`, which its message calls
  the owner's words.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- `sort` proposing a split or a reopen (owner, 2026-12-12); item 5 has
  them done on the owner's plain words.
- The output of the WORDs the hook still carries out (`new`, `idea`,
  `tell`, `receive`, `install`, `restart`), and the line
  「UserPromptExpansion operation blocked by hook:」 Claude Code shows above
  it (owner, 2026-12-12, choosing `ready` alone with `sort`).
- Mutation testing of this work (owner, 2026-12-12, after the lane's two
  mutation tests took about eight and a half minutes a run: 「あまりにも
  時間がかかりすぎているこれはテストをもう削って良いと思います」).

## Follow-ups

## Execution notes

What was done, per item of Scope:

- 1, 6: `scripts/main` writes `sort` and `ready` into a new file outside the
  repository (`main-sort-*.json`, `main-ready-*.json` in the temporary
  directory), whole and uncut, and exits AGENT_WRITES; the hook lets the line
  through with the note. The note of `sort` names the file, the commands of
  item 3 and a batch name of that run.
- 2, 3, 4: `skills/main/SKILL.md` has the agent read the file, show the one
  numbered proposal, wait, and carry out the answer. The report numbers each
  item as `(3)`, not `3.`: measured in Codex, the screen renumbered a `3.` list
  that skipped a number as `1. 2. 3.`, which would have told the owner that an
  item they had not named was done.
- 3, one PR: `todo_v3.py merge` and `discard` take `--batch NAME`, which holds
  their commit on the branch `records/sort-NAME` and stores their records in the
  main checkout as before; `todo_v3.py land --batch NAME` lands that branch as
  one records PR, whose body lists the acts. A merge the command refuses leaves
  nothing on the branch. Where the PR does not land, the stored records reach
  main through `records.py carry`, and the printed hint says so; a discard is
  on the branch only until `land` is run again. `drop` is unchanged.
- 5, 7: the seven WORDs are gone from the table of `scripts/main` and of the
  skill; `investigate` is `inv` in `scripts/main`, `README.md`,
  `scripts/investigate.py`, `scripts/investigation_states.py` and the skill. The
  other modes of `todo_v3.py` are unchanged.
- `harness/global/reference/governance-failures.md` said a discard is of
  failures the owner named "by id"; it now also says "or by the number of a
  `/main sort` proposal item that names them", since the owner reads no ids.

Premises that turned out not to hold, and what was done:

- Item 4 has the proposal say `outputs/removed/ROW-ID/`, item 2 forbids any id
  in it. The proposal names `outputs/removed/` and "a folder of that row's own".
  The `drop_saves_into` of the file does hold the path with the id, for the
  agent.
- `todo_v3.py drop` moves no material: the Supervisor removes it later
  (`row_material.py`), saving into `outputs/removed/ROW-ID/` as it does. A real
  Claude Code session reported the saving as done while `_dev/explore/…` was
  still there. The skill now has the agent report it as what happens next.
- Item 3 has all the answer's merges and discards land as one PR with the
  modes of `todo_v3.py` unchanged "apart from what the one PR needs". What
  the PR needs is `--batch` and `land`, above.

Measured in real sessions (Verification 6), each in a disposable repository
with two merge-able CSV rows, a row with a failure to add, a failure to
discard, a row with an investigation and its draft, and a row to drop:

- Claude Code 2.1.345 (Opus 5.5), `/main sort`: one numbered proposal of five
  items in Japanese, no id, the drop item naming the directory and the draft
  and that they go to `outputs/removed/`. The answer "1と3と4だけやって。"
  ran the merge of the two CSV rows, the discard and the drop, nothing else; one local
  PR listing the merge and the discard; the drop in the store only; the report
  named (1), (3), (4) and no id, and said the material is moved after. Also
  `/main ready`: told the owner nothing is ready, in Japanese, no id.
- Codex 0.177.1 (GPT-6.2-Sol), `$main sort`: the same, the file read to its end
  before the proposal; each of its four commands needed the owner's approval
  outside the sandbox (git lock writes), and was given.
- The first Claude Code run used a wording of the skill without its paragraph on
  what a drop moves, and the first Codex run one without the numbering rule; the
  two faults above came from them, and both agents were run again, in fresh
  repositories, on the final wording.
- A later Claude Code run proposed the discard of the failure about the build
  machine ci-old as one about "the old build machine", naming nothing the record
  says. The skill now has the proposal keep the names a row or failure gives,
  such as a machine's. Then two Claude Code runs and one Codex run each named
  ci-old in the proposal and the report, and passed.

Mutation testing was run under a Verification item that the amendment of
755097c5d removed, on the owner's words, for its run time; the lane's two
mutation tests went with it. What it led to stays: two assertions (a merge
leaves no branch of its own; the ready file names the repository), the property
test run for a lane row's `held_lines`, and the guard in `sort_listing` that
gave the same empty list, taken out.
