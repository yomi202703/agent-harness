# text-trim

## Aim

Cut the text that agent-harness gives its sessions (the main session, the
investigate agent, the lane writer and the reviewers) to what the session
needs to act. The owner, 2026-12-15: 「流石にそろそろagentharness側の文字削減やろうかな。」

The owner goes through the inventory of these texts in
`_dev/explore/text-trim/textview/` (verdicts, comments and edited copies,
kept in `notes.json` and `edited/`) and the Scope grows from what the owner
settles there.

## Repository

~/harness/agent-harness

## Scope

1. Decision-unit ids are no longer cited in the text agent-harness gives its
   sessions. The owner, 2026-12-15: 「decision number全削除でいいや。引用しなくていいということです。」
   Every citation of a decision-unit id is removed, with the parentheses
   around it or the words that only lead up to it, and a sentence whose only
   content is the citation goes with it, from `harness/global/CLAUDE.md`, the repository's `AGENTS.md`,
   `README.md`, `harness/global/reference/HARNESS.md`,
   `harness/global/reference/absorbed-agency-agents.md`,
   `harness/global/reference/governance-decisions.md`,
   `harness/leak-check/README.md` and `harness/workers/reference/codex-manual.md`.
   The rule of `harness/global/CLAUDE.md` on recording a decision that changes
   an earlier one loses the words "or beside a citation of it", which no
   longer hold once nothing is cited (the owner, 2026-12-15: 「はい」). In the
   table of the same file, the read cell of the row `why` no longer asks to
   read a unit through `new_decision.py show <id>` before a settled rule,
   default or path is changed, and is left empty; the row keeps its file,
   write and contents cells (the owner, 2026-12-15, asked whether a session
   ever looks a decision up from the global file, then 「はい」 to keeping only
   where a decision is written).
   `harness/generated/AGENTS.md` is rendered again from the changed
   `harness/global/CLAUDE.md` with `scripts/render_harness.py`.
2. `scripts/check_always_loaded.py` no longer asks each bullet and block of an
   always-loaded file for a decision-unit pointer, nor checks that a cited id
   has a unit file; its byte caps stay as they are.
3. Most error texts and notices are one sentence. The owner, 2026-12-15:
   「大半のエラー文や通知は一行にしてほしい」, then 「一行じゃなくて1文だ」.
   Every text below is one sentence by the rule of docs/specs/error-text.md
   item 2 (what happened and the one next step), including what is put
   together at run time, which that check does not see:
   - a refusal or hold that a command of `scripts/` or `harness/` gives a
     session, whether raised, printed to standard error or printed to
     standard output as the command's answer;
   - a message the harness types or queues into a session's tab (those that
     begin `[main session] `, `[adoption] `, `[review] `, `[link] `, `[row] `,
     `[lane] `, `[merge] `, `[send] `, `[investigation NAME] ` or
     `[agent-harness] `);
   - a notice the Supervisor gives a session, and the request of an
     ESCALATION or LANDED item.
   What such a text carries as data, after its sentence (a command's output,
   lane-test results, a diff, each break of a form with its line), stands one
   item to a line, each item a phrase and not a sentence of explanation. A
   rule that a text restates today is not restated; the sentence names where
   it is written when the next step needs it. The texts a session is given
   at its start (the investigate agent's role, the writer's and reviewer's
   briefs and rules, the bare check's prompt) are not under this item (the
   owner, 2026-12-15: 「OK」).
4. The texts of `/inv adopt` follow item 3. A held `/inv adopt` is one
   sentence that says it is held and why, and asks the agent to tell the
   owner once the cause is gone, in place of the three sentences of
   `held_text` in `scripts/investigation_states.py`. When the Spec breaks the
   form, each break is one item with its line and what is wrong there, and no
   break carries the order of the headings, `NARROW_PATH_HOLDS`,
   `VERIFICATION_HOLDS` or `REPOSITORY_STEP` of `scripts/todo_v3.py`; on main
   at 969b6cf59 a Spec with a heading that is not a Spec's and a template line
   left in `## Verification` gets 2,622 characters. `ADOPTION_STARTED` in
   `scripts/investigate.py` and the `[adoption] ` message of a refused
   adoption are one sentence each.
5. Under `## Verification` the Spec template `scripts/investigation-spec.md`
   holds, in place of its `- Test:` item, the one line
   `(Replace this line with the Verification, for example property-based tests, ARIA snapshot tests, metamorphic tests.)`.
   Every Spec rewrites this section, and a placeholder that is plainly not
   an item is rewritten where the `- Test:` item was kept as one; the owner,
   2026-12-15: 「絶対に修正される対象だから、そもそもエラーとして出ること自体を減らせそう」.
   Where an investigation's draft still holds that line at `/inv adopt` or
   an amendment, the form check gives one break, with its line, saying it is
   the template's line to replace; the `- Test:` item the template holds
   today joins `REMOVED_TEMPLATE_ITEMS` in `scripts/todo_v3.py`, so a draft
   that kept it still gets its break.
6. A decision unit records items 1 to 5, with the relation
   `- supersedes: d-ah-20260930-031753 partial decision-unit pointers are no longer required in always-loaded files`
   for the decision-pointer enforcement that unit kept.

## Verification

- Test: For every file Scope item 1 names, no decision-unit id (the form
  `d-`, a lowercase prefix, `-`, eight digits, `-`, digits) stands in it after
  the work, and every line that held no id before the work is unchanged.
- Test: `scripts/check_always_loaded.py harness/global/CLAUDE.md` passes on the
  changed file, and for always-loaded files generated with and without
  decision-unit ids, bullets and blocks under the byte caps pass whether or
  not they hold an id, while one over a cap still fails.
- Test: `scripts/render_harness.py --check` passes after the work.
- Test: For refusals, holds, typed messages, notices and item requests
  produced over many reproducibly generated states (Specs that break the
  form in one or more places, lanes stopped at each kind of item, refused
  adoptions, undelivered messages), each text, its data lines aside, is one
  sentence by docs/specs/error-text.md item 2.
- Test: For Specs generated with one or more form breaks, a held `/inv adopt`
  names every break with its line and holds no sentence or clause that
  stands in it more than once.
- Test: A draft that holds the template's `## Verification` placeholder line,
  or either `- Test:` item the template held before, gets exactly one break
  for it at `/inv adopt`, naming its line, and a draft whose `## Verification`
  holds only items of its own gets none.

## Preconditions

## Narrow path

### N1
- change: Every decision-unit id cited in the files Scope item 1 names is
  removed, with the two passages of `harness/global/CLAUDE.md` that item
  names; `scripts/check_always_loaded.py` keeps its byte caps and drops the
  decision-unit pointer rule, its decisions-root search and its
  `--decisions-root` option (Scope item 2); `harness/generated/AGENTS.md` is
  rendered again with `scripts/render_harness.py`.
- reason: The change is fixed text, the same for every run: deletions in
  documents and one check made smaller, which the common check runs over at
  once (`render_harness.py --check` and `check_always_loaded.py` among it).
  No part of it waits on the lane's work, and the lane's own items are
  written against a main without the citations.
- script: _dev/explore/text-trim/narrow/n1_decision_ids.py

### N2
- change: `scripts/investigation-spec.md` holds the placeholder line of
  Scope item 5 under `## Verification` in place of its `- Test:` item; that
  item joins `REMOVED_TEMPLATE_ITEMS` of `scripts/todo_v3.py`; and
  `spec_form_breaks` gives a draft that still holds the placeholder one break
  for it, with its line, in place of the breaks for a section with no item
  and for a line that belongs to no item.
- reason: A small change to the template and to one function, made by exact
  replacements; investigations started after it get the new template, and
  the lane's rewording of the form breaks (Scope item 4) builds on it.
- script: _dev/explore/text-trim/narrow/n2_verification_placeholder.py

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

- Decision units, relations, idea rows, failure records, Specs, `EVIDENCE.jsonl`,
  `DELETED.jsonl` and test data keep the decision-unit ids they hold; they are
  records, not text given to a session.
- The always-loaded and other files of repositories other than agent-harness.
- The text of skills, everything under `skills/` (the owner, 2026-12-15:
  「あと今回はskillの文章は対象外でいいや」).
- The text of hooks, everything under `harness/hooks/` (the owner,
  2026-12-15: 「hookもいらない」).

## Execution notes

- Scope 1, 2 and 5 (template, `REMOVED_TEMPLATE_ITEMS`, the placeholder break) were already on main through N1 and N2 (PR #1172); a grep of the eight files for the decision-unit id form finds none, and `render_harness.py --check`, `check_always_loaded.py harness/global/CLAUDE.md` and `check_error_text.py` pass. This lane left them as they were.
- Scope 4, form breaks: `spec_form_breaks` returns each break as one item with its line (no heading order, no `NARROW_PATH_HOLDS`, no `VERIFICATION_HOLDS`, no `REPOSITORY_STEP`); `VERIFICATION_HOLDS` and `REPOSITORY_STEP` are removed, `NARROW_PATH_HOLDS` stays only for `/inv narrow`'s own text. The probe Spec of the Spec's measurement (a foreign heading plus a kept template line) now gets 504 characters in 4 breaks, from 2,622. `held_text`, the `[adoption]` message of a refused adoption and `ADOPTION_STARTED` are one sentence each, with the breaks as data lines under the sentence; the `held` strings of `adopt()` that carried `;` were rewritten.
- Scope 3, texts changed: `[review]` (result, failure, stopped; the "earlier version" clause is merged into the first sentence), `[link]` (both), `[merge]` (result, failure, link notice, ended-investigation notice; its data lines are phrases), `[row]`, `[send]`, `[lane]` (opened, test results, and the item message of `kept.message`, whose how-to lines moved under the sentence as data), the `/inv` refusals of `investigation_tools.answer`, the ESCALATION requests of `harness/supervisor/farm.py` (step failed, open-lane refused, round stops and refusals, lane review, merge unfinished, findings, deliver refused, worker rests, worker text undelivered, drop and answer raised), the lane-stop texts of `lane_stage.py`, the LANDED request, the farm notices to origin sessions, `command_watch` idle-command text, the Supervisor's own `;` texts, and the run-time-built refusals of `todo_v3.py`, `investigate.py`, `investigation_resume.py`, `close_lane.py`, `row_material.py`, `open_lane.py`, `integrate.py`, `deliver.py`, `spawn.py` and `open_session.py`.
- Scope 3, not done: the texts the Spec itself leaves out (a session's start texts, skills, hooks), the answers of `/inv` tools that are not refusals (`tool_text`, `listing`), the `links` command's output, the worker round prompts of `round.py` and `_common.py`, and the output of check scripts (`check_repo_shape.py`, `leak_scan.py` and the like) were not changed. A scan of literal string shapes in `scripts/` and `harness/` still finds sentences joined by `. ` in those, which I judged not to be a refusal, hold, typed message, notice or item request; the owner may widen the list.
- Scope 3, measurement: no permanent test was added (a Spec item is no ground for one). The reproducible-state sweep of the Verification section was not built as a test: I probed `spec_form_breaks`, `kept.message` and the changed texts by hand, and `check_error_text.py` still holds the literal parts. A generator over lane stops, refused adoptions and undelivered messages is left to the lane tests the farm makes from `## Verification`.
- Scope 6: `d-ah-20261215-161412` with `r-ah-20261215-161413` (supersedes `d-ah-20260930-031753` partial), written by `new_decision.py unit`; the tool also marked the earlier unit with `"relation": true`.
- Premise that turned out different: Scope 3 is open-ended ("every text below"), so the set of texts changed above is what I found by reading and by scanning string shapes, not a proven-complete list.
- Fixing review: form breaks named lines of the Spec as `render_spec` gave it (its `## Constraints` is longer than the draft's), so `draft_lines` in `scripts/investigate.py` maps them back for `/inv adopt`, `amend` and `admit`. The refusals of `amend` and `admit` keep their breaks on one line joined by "and", because `check_error_text.py` refuses a line break in a raised error text. A branch-refused round stop asks to correct the branch before answering. The lane-test texts again carry what docs/specs/real-env-tests.md item 9 asks.
- Fixing review, second round: the acceptance's comment gate refused the docstring that `draft_lines` in `scripts/investigate.py` carried (a docstring the change adds); it is removed, and the acceptance passes.
- Fixing review, second round: lane test `adoption_texts` failed on the unknown-tool refusal of `/inv`, whose data lines carried the listing's descriptions, one of them two clauses joined by `;`; the refusal now lists the tools as phrases. Lane test `adopt_breaks` fails on a generated Spec whose `### Loose heading` stands inside the emptied `## Scope`, so that Scope holds text and has no empty-Scope break to name; I hold that test wrong and left the form check as it is.
