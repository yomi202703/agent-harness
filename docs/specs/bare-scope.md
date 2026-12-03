# bare-scope

## Scope

### The owner's words

- 2026-11-24, choosing among options for the lane round: 「1a」, under which
  `outside_check.py` leaves the round. That option also took out the lane
  review and added tests by the writer; `docs/specs/formal-spec.md`, which
  the last entry below makes the authority, takes only the bare agent out
  (item 5, `## Non-goals`).
- 2026-12-01, while a lane kept running outside checks:
  「いやこれbareなしpassを例外的に採用した方が良い費用対効果に見合ってない」;
  and for another lane: 「refactorに関しても, bareを回さない方針でやりたい」.
- 2026-12-02, in the investigation formal-spec: 「てかlaneからbare agentをなくす。」
- 2026-12-03, told that every lane outside check still runs on Opus:
  「あーまずいなぁ。これ消すideaどうなった？」
- 2026-12-03, asked how this work divides with formal-spec:
  「formalspecを正として認識してOK」. `docs/specs/formal-spec.md` settles what
  the investigation's review reads, finds and delivers, and names as its
  later work the test stage before the lane's first fixing reviewer, the
  end-to-end runs of a lane, and keeping a lane's round records. This work
  is the one it names as taking the bare agent out of the lane.

### Aim

No agent but the writer and the fixing reviewer reads a lane's work. A lane
no longer goes round after round, at several dollars a check, on points
that are mostly rare edge cases or work the Spec did not ask for. Of the 80
findings of a week of outside checks in five lanes (2026-11-17 to
2026-11-24), four were defects the owner would meet in normal use.

### The lane round

1. **The round has no outside check.** In `harness/workers/scripts/round.py`,
   once the fixing reviewer's report is read and its tab is closed, the round
   goes straight to the common check (the `acceptance_run` stage), which runs
   on the reviewer's last commit, the judged commit. The round records the
   judged commit, and whether the worktree was clean before the check, at the
   start of that stage.
   - A round is done when, on the judged commit, the reviewer's verdict is
     `ok`, the common check passed, the worktree is clean and no item is open.
     The open items are those of today without the outside findings: each
     finding the reviewer reported unfixed, a verdict other than `ok` with no
     finding, each failing test of the common check with its output, a main
     not yet merged that the round was asked to merge, and a worktree that is
     not clean.
   - A round that is not done hands its open items to the next round's
     reviewer, and a done round publishes the lane's PR, both as today.
   - The `outside_check` stage, `outside`, `outside_checks`,
     `outside_attempts` and `outside_choice` are no longer written, and the
     functions that made them are removed.

2. **The outside check is removed.** `harness/workers/scripts/outside_check.py`
   is removed, with what only it used: the `answered` mark of a child's error
   that `round.py` reads, and the `HERDR_OPS_CLAUDE_BIN` variable.

3. **Implementation verification is removed from the bare check.** With the
   outside check gone nothing in the tree calls it. From
   `harness/barecheck/scripts/bare.py` go its command line, `check`, the
   reconsidering turn, the answer form with kinds and sources, and what only
   they use, such as reading the tree with Read, Glob or Codex's read-only
   network access. From `harness/barecheck/reference/check.md` go the parts
   "Checking" and "Reconsidering", and its opening paragraph says only what
   the investigation review is sent. The investigation review itself is sent
   and answers exactly what it is sent and answers without this work.

4. **The `outside` role is removed.** `harness/config/models.toml` loses its
   `[outside]` table, and `harness/workers/scripts/providers.py` knows four
   roles: `investigate`, `bare`, `writer` and `reviewer`. A `models.toml` that
   still holds `[outside]` is refused as any table that is not a role is
   today. The registration of a check of kind `outside` goes.

5. **The lane review stays.** `harness/supervisor/farm.py` still stops a lane
   for the main session's judgment each third round that ended with open
   items, and the judgment still reaches every later worker of the lane. Its
   text calls those rounds the ones that ended with open items, no longer the
   ones that handed their outside check on. Without it, nothing would end a
   lane whose common check keeps failing.

6. **Rounds stored before this work.**
   - A lane open when this work lands goes on with its next round under item
     1. `round.py` reads its stored rounds, one that stopped at the
     `outside_check` stage included, and hands on the open items they hold,
     outside findings included.
   - `farm.py` tells a round stored before roles had a choice, whose worker it
     does not resume, by the asking worker's record holding no model, where
     today it looks for `outside_choice`, which new rounds no longer hold.
     `round.py` refuses such a round by the choices of the round's workers
     alone.

### Text and tests

7. **What describes the outside check is brought up to date.**
   - In Markdown: `README.md` ("Models and providers": four roles, and `bare`
     as the investigation's review), `harness/barecheck/reference/check.md`
     (item 3) and `skills/codex-ops/reference/codex-manual.md` (the workflow
     roles of its section 3).
   - In code, the docstrings, comments and worker briefs that name the outside
     check or five roles as current: in `round.py`, `providers.py`, `bare.py`,
     `models.toml`, `farm.py`, `harness/farm/integrate.py` and
     `scripts/status_view.py`.

8. **Tests whose subject is gone are removed**, with their lines in
   `EVIDENCE.jsonl`, and recorded in `tests/DELETED.jsonl`:
   `test_outside_material_names_bulk_added_records_without_their_text` of
   `harness/workers/scripts/tests/test_guards.py`, and the resumed reviews of
   `test_codex_workflow_runs_the_choice_for_fresh_and_resumed_reviews` of
   `tests/test_codex_workflow.py`. A kept test that only passes through the
   outside check on its way to another subject, such as the one that a
   finished reviewer's tab is closed before the long check that follows, keeps
   that subject without it.

9. **Decision units.** The work records one decision unit for items 1 to 5,
   its provenance the owner's words above, and its `supersedes` relations:
   - whole: d-ah-20261016-164935, d-ah-20261016-165641, d-ah-20261019-170502,
     d-ah-20261019-215321, d-ah-20261020-164830 and d-ah-20261028-211649,
     which are only about the outside check;
   - partial: d-ah-20261013-124703 (the outside check as a step of the round
     and a source of open items), d-ah-20261018-042133 (what the outside check
     looks for), d-ah-20261026-125053 (which agent runs it),
     d-ah-20261129-151152 (that the bare check's files stay for the outside
     check), d-ah-20261129-151219 (that implementation verification keeps its
     sources) and d-ah-20261203-003916 (the `outside` role and its two clean
     checks).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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

- The work does not change the investigation's review: what it reads, its
  findings and their passages, and how they reach the investigate agent are
  settled by `docs/specs/formal-spec.md`.
- The work adds nothing in the outside check's place: no test stage, no
  property-based or end-to-end test, and no change to what the writer and the
  fixing reviewer are asked to do.
- The work changes nothing in what is kept of a lane after it closes.
- The work adds no command by which the owner ends a lane's checks: the
  outside check was what the owner wanted to end.
- The work does not change the access modes of the codex-ops client, the one
  only `outside_check.py` uses today included.
- The work does not restart the resident Supervisor, which runs the code it
  started with until it is restarted.

## Follow-ups

- Let an investigation's review also read the Specs of the other
  investigations running at the same time, so that contradictions and gaps
  between Specs worked in parallel are found while each investigation keeps
  its one Spec and its own tab. It is done on the review as
  `docs/specs/formal-spec.md` leaves it, and settles which tab gets a finding
  about two Specs and whether a Spec already in a lane counts as running.

## Execution notes

- Items 1 to 9 are implemented. The decision unit is d-ah-20261203-135445,
  with its 12 `supersedes` relations.
- Item 6, one difference from its wording (f-ah-20261203-135501): rounds
  stored before roles had a choice do hold a `model` for a Claude writer and
  for Codex workers, so `farm.py` treats the asking worker as pre-choice when
  its record lacks any of provider, model or effort.
- `round.py` writes no `outside_check` stage and still reads it: a stored
  record at that stage is treated as past its workers.
- Item 7 also reached `smoke_live.py`, `render_harness.py` and a comment in
  codex-ops' `remeasure.py`, which named five roles or the outside check
  (f-ah-20261203-135502). `docs/specs/formal-spec.md` is not in this tree
  (f-ah-20261203-135503); the investigation review was left as it was.
- Measured: the investigation review's command, input, schema and parsed
  answer are identical before and after, on Claude and on Codex, with the
  provider process stubbed. No live model call was made.
- After landing, restart the resident Supervisor before answering any lane
  worker's question. The running one looks for `outside_choice`, so it would
  treat a new round as pre-choice, not deliver the answer, and the round would
  stop on the same question again. Until restarted it also still expects an
  `[outside]` table in `models.toml`.
- Item 9 against the common check (f-ah-20261203-135732): the whole
  supersede of d-ah-20261019-215321 made `check_superseded_citations.py` fail
  on `contracts/chatgpt-cont-1.toml:1`, which this lane's contract forbids
  editing. The owner removed that dead contract on main (PR #624) instead, and
  the lane touches nothing under `contracts/` but its own contract.
- The same merge of main brought idea row t-ah-20261203-140624, whose text
  cited d-ah-20261019-215321 without its successor, so the check failed on
  `docs/rows/20261203-140626.json` (f-ah-20261203-141949). The main session
  merged that row into t-ah-20261203-142147, which names the successor
  (PR #627), and the lane merged that main.
